#!/usr/bin/env python3
"""Prepare additive, guarded corpus SQL. Never applies migrations or writes to Supabase."""
import argparse
import hashlib
import importlib.util
import json
import math
import os
import http.client
import time
import urllib.error
from pathlib import Path
import uuid
from datetime import datetime, timezone

from corpus_io import PACKAGE, ROOT, PARENT, BACKUP, write_json, load_env

spec = importlib.util.spec_from_file_location('reference_embedding', ROOT / 'data/rag-corpus-20261031/prepare.py')
reference = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reference)
DIM = 768
VERSION = '09072026'
FIELDS = reference.MUTABLE
RELEASE = 'rag-quiz-exam-20261208'


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def content_digest():
    return hashlib.sha256((PACKAGE / 'content.json').read_bytes() + (PACKAGE / 'sources.json').read_bytes()).hexdigest()


def build_rows():
    content = json.loads((PACKAGE / 'content.json').read_text())
    sources = json.loads((PACKAGE / 'sources.json').read_text())
    assert len(content) == 22 and len({c['slug'] for c in content}) == 22
    assert sum(c['kind'] == 'study_tip' for c in content) == 10
    for sid, source in sources.items():
        if source['kind'] != 'official_legal_text':
            assert sum(len(c['text'].split()) for c in content if sid in c['sources']) <= 200, sid
    rows = []
    for i, item in enumerate(content):
        assert item['text'].strip() and item['sources'] and all(s in sources for s in item['sources'])
        assert all('$rag' not in value for value in (item['text'], item['section']))
        is_study = item['kind'] == 'study_tip'
        chapter = 'Metodo di lettura dei quiz della patente' if is_study else 'Patente B: iscrizione ed esami, verifica 2026'
        chapter_id = 'cap-study' if is_study else 'cap-procedures'
        chunk_id = 'v1/' + item['slug'] + '/001'
        prefix = ('Suggerimento didattico per i quiz: non è una regola automatica di Vero/Falso. ' if is_study
                  else 'Procedura patente B. Fonti verificate il 08/12/2026. ')
        body = prefix + item['text']
        urls = list(dict.fromkeys(sources[s]['url'] for s in item['sources']))
        text = body + '\nFonti: ' + ' ; '.join(urls)
        embedding_text = f"{chapter}. {item['section']}.\n" + body
        row = dict.fromkeys(FIELDS)
        row.update(id=str(uuid.uuid5(uuid.NAMESPACE_URL, 'https://quizpatenteitaliana.it/rag/' + VERSION + '/' + chunk_id)),
                   chunk_id=chunk_id, manual_version=VERSION, language='it', chapter=chapter,
                   chapter_id=chapter_id, section=item['section'], section_id=chapter_id+'-'+item['slug'].split('/')[-1],
                   chunk_type=item['kind'], chunk_index=i+1, text=text, embedding_text=embedding_text,
                   llm_context=f"[{item['kind']}; verifica 2026-12-08]\n{item['section']}\n{text}",
                   token_count=math.ceil(len(embedding_text.split())*1.3), char_count=len(text), source_file=urls,
                   article_ref=item['article_ref'], keywords=item['keywords'])
        rows.append(row)
    return rows


def validate(bundle):
    assert bundle['status'] == 'ready' and bundle['content_sha256'] == content_digest()
    expected = build_rows()
    assert len(bundle['rows']) == len(expected) == 22
    for row, original in zip(bundle['rows'], expected):
        assert {k:v for k,v in row.items() if k != 'embedding'} == {k:v for k,v in original.items() if k != 'embedding'}
        assert reference.valid_vector(row['embedding'])
    audit = bundle['embedding_audit']
    assert audit['provider'] == 'cloudflare' and audit['model'] == reference.CLOUDFLARE_MODEL
    assert len(audit['reference_cosines']) == 3 and min(audit['reference_cosines']) >= .98
    assert audit['inputs_sha256'] == sha(json.dumps([r['embedding_text'] for r in bundle['rows']], ensure_ascii=False, separators=(',',':')))
    assert bundle['baseline']['chunks'] == 568


def render(bundle):
    validate(bundle)
    payload = json.dumps(bundle, ensure_ascii=False, separators=(',',':'), allow_nan=False)
    assert '$rag_payload$' not in payload
    columns = ','.join(['id'] + FIELDS)
    values = ','.join('desired.'+k for k in ['id'] + FIELDS)
    inputs = {r['id']:sha(r['embedding_text']) for r in bundle['rows']}
    input_payload = json.dumps(inputs, separators=(',',':'))
    return f'''-- Additive corpus revision {RELEASE}: 10 study tips and 12 exam procedures.
-- No schema, RPC, permissions, cache, quiz, explanation or user-data changes.
-- Embeddings: {reference.CLOUDFLARE_MODEL}, raw embedding_text, 768 dimensions.
-- Prepared for Dev review only. Prod promotion requires a separate explicit release.
DO $rag_apply$
DECLARE
 bundle jsonb := $rag_payload${payload}$rag_payload$::jsonb;
 input_hashes jsonb := '{input_payload}'::jsonb;
 item jsonb; desired public.manual_chunks%rowtype; actual public.manual_chunks%rowtype;
 base_hash text; base_count integer; found_count integer;
BEGIN
 PERFORM set_config('lock_timeout','10s',true);
 PERFORM pg_advisory_xact_lock(hashtext('quizPatente:rag:20261208'));
 LOCK TABLE public.manual_chunks IN SHARE ROW EXCLUSIVE MODE;
 SELECT count(*),md5(string_agg(md5(to_jsonb(m)::text),'' order by id)) INTO base_count,base_hash
 FROM public.manual_chunks m
 WHERE id NOT IN (SELECT (value->>'id')::uuid FROM jsonb_array_elements(bundle->'rows'));
 IF base_count<>568 OR base_hash IS DISTINCT FROM bundle->'baseline'->>'full_md5' THEN
   RAISE EXCEPTION 'Base corpus drift: expected 568 unchanged rows; no content written';
 END IF;
 IF bundle->>'status' IS DISTINCT FROM 'ready' OR jsonb_array_length(bundle->'rows')<>22
    OR bundle->'embedding_audit'->>'model' IS DISTINCT FROM '{reference.CLOUDFLARE_MODEL}'
    OR jsonb_array_length(bundle->'embedding_audit'->'reference_cosines') IS DISTINCT FROM 3
    OR EXISTS(SELECT FROM jsonb_array_elements_text(bundle->'embedding_audit'->'reference_cosines') v WHERE v::float8<0.98)
 THEN RAISE EXCEPTION 'Unverified corpus package'; END IF;
 -- Validate every row and every collision before the first insert.
 FOR item IN SELECT value FROM jsonb_array_elements(bundle->'rows') LOOP
   SELECT * INTO desired FROM jsonb_populate_record(NULL::public.manual_chunks,
     item || jsonb_build_object('embedding',(item->'embedding')::text));
   IF public.vector_dims(desired.embedding) IS DISTINCT FROM 768 OR public.vector_norm(desired.embedding) IS NULL
      OR public.vector_norm(desired.embedding)=0 OR desired.embedding::text ~ '(NaN|Infinity)'
      OR encode(sha256(convert_to(desired.embedding_text,'UTF8')),'hex') IS DISTINCT FROM input_hashes->>desired.id::text
   THEN RAISE EXCEPTION 'Invalid embedding/input for %',desired.chunk_id; END IF;
   SELECT count(*) INTO found_count FROM public.manual_chunks m
     WHERE m.id=desired.id OR (m.chunk_id=desired.chunk_id AND m.manual_version=desired.manual_version);
   IF found_count>1 THEN RAISE EXCEPTION 'Identifier collision: %',desired.chunk_id; END IF;
   IF found_count=1 THEN
     SELECT * INTO actual FROM public.manual_chunks m WHERE m.id=desired.id OR (m.chunk_id=desired.chunk_id AND m.manual_version=desired.manual_version);
     IF (to_jsonb(actual)-'created_at'-'updated_at') IS DISTINCT FROM (to_jsonb(desired)-'created_at'-'updated_at') THEN
       RAISE EXCEPTION 'New chunk collision or drift: %',desired.chunk_id;
     END IF;
   END IF;
 END LOOP;
 FOR item IN SELECT value FROM jsonb_array_elements(bundle->'rows') LOOP
   SELECT * INTO desired FROM jsonb_populate_record(NULL::public.manual_chunks,
     item || jsonb_build_object('embedding',(item->'embedding')::text));
   INSERT INTO public.manual_chunks ({columns}) SELECT {values}
     WHERE NOT EXISTS(SELECT FROM public.manual_chunks WHERE id=desired.id);
 END LOOP;
 IF (SELECT count(*) FROM public.manual_chunks)<>590 THEN RAISE EXCEPTION 'Unexpected corpus count after release'; END IF;
END $rag_apply$;
'''


def rollback_sql(bundle):
    validate(bundle)
    payload = json.dumps(bundle, ensure_ascii=False, separators=(',',':'), allow_nan=False)
    return f'''-- Selective rollback, tested only in an aborted transaction. Never restore the whole database.
DO $rag_rollback$
DECLARE bundle jsonb := $rag_payload${payload}$rag_payload$::jsonb;
 item jsonb; desired public.manual_chunks%rowtype; actual public.manual_chunks%rowtype; result_hash text;
 fk record; has_reference boolean;
BEGIN
 PERFORM set_config('lock_timeout','10s',true);
 LOCK TABLE public.manual_chunks IN SHARE ROW EXCLUSIVE MODE;
 FOR item IN SELECT value FROM jsonb_array_elements(bundle->'rows') LOOP
  SELECT * INTO desired FROM jsonb_populate_record(NULL::public.manual_chunks,item||jsonb_build_object('embedding',(item->'embedding')::text));
  SELECT * INTO STRICT actual FROM public.manual_chunks WHERE id=desired.id;
  IF (to_jsonb(actual)-'created_at'-'updated_at') IS DISTINCT FROM (to_jsonb(desired)-'created_at'-'updated_at')
    OR EXISTS(SELECT FROM public.sign_to_chunk s WHERE to_jsonb(s)::text LIKE '%'||desired.chunk_id||'%' OR to_jsonb(s)::text LIKE '%'||desired.id::text||'%')
  THEN RAISE EXCEPTION 'Rollback refused: changed or referenced chunk %',desired.chunk_id; END IF;
  -- Inspect the live schema rather than assuming an obsolete linking table exists.
  FOR fk IN
   SELECT c.conrelid::regclass relation_name,
    string_agg(format('to_jsonb(r)->>%L = $1->>%L',a.attname,b.attname),' AND ' ORDER BY k.ordinality) conditions
   FROM pg_catalog.pg_constraint c
   CROSS JOIN LATERAL unnest(c.conkey,c.confkey) WITH ORDINALITY k(src,dst,ordinality)
   JOIN pg_catalog.pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=k.src
   JOIN pg_catalog.pg_attribute b ON b.attrelid=c.confrelid AND b.attnum=k.dst
   WHERE c.contype='f' AND c.confrelid='public.manual_chunks'::regclass
   GROUP BY c.oid,c.conrelid
  LOOP
   EXECUTE format('SELECT EXISTS(SELECT FROM %s r WHERE %s)',fk.relation_name,fk.conditions)
    INTO has_reference USING to_jsonb(desired);
   IF has_reference THEN RAISE EXCEPTION 'Rollback refused: foreign reference to %',desired.chunk_id; END IF;
  END LOOP;
 END LOOP;
 DELETE FROM public.manual_chunks WHERE id IN (SELECT (value->>'id')::uuid FROM jsonb_array_elements(bundle->'rows'));
 SELECT md5(string_agg(md5(to_jsonb(m)::text),'' order by id)) INTO result_hash FROM public.manual_chunks m;
 IF result_hash IS DISTINCT FROM bundle->'baseline'->>'full_md5' THEN RAISE EXCEPTION 'Rollback baseline mismatch'; END IF;
END $rag_rollback$;
'''


def embed_verified(texts, force=False):
    cache_file = BACKUP / 'embedding_cache.json'
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    result = []
    for text in texts:
        key = sha(reference.CLOUDFLARE_MODEL + '\n' + text)
        vector = None if force else cache.get(key)
        if vector is None:
            for attempt in range(3):
                try:
                    vector = reference.embed_cloudflare([text])[0]
                    break
                except (http.client.RemoteDisconnected, TimeoutError, urllib.error.URLError, ConnectionError):
                    if attempt == 2:
                        raise RuntimeError('Embedding provider temporarily unavailable; no database changes') from None
                    time.sleep(attempt + 1)
            if not reference.valid_vector(vector):
                raise ValueError('Invalid generated embedding')
            cache[key] = vector
            write_json(cache_file, cache)
        result.append(vector)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--embed', action='store_true')
    parser.add_argument('--migration',type=Path,required=True)
    parser.add_argument('--credentials-file',type=Path,default=PARENT/'easyPatente/supabase/functions/.env.production')
    args=parser.parse_args()
    if args.embed:
        os.environ.update(load_env(args.credentials_file, {'CLOUDFLARE_ACCOUNT_ID','CLOUDFLARE_API_TOKEN'}))
        refs=json.loads((ROOT/'data/rag-corpus-20261031/embedding_references.json').read_text())
        vectors=embed_verified([r['embedding_text'] for r in refs], force=True)
        scores=[reference.cosine(v,r['embedding']) for v,r in zip(vectors,refs)]
        if min(scores)<.98: raise ValueError('Embedding space incompatible; nothing generated or applied')
        rows=build_rows()
        for start in range(0,len(rows),8):
            batch=rows[start:start+8]
            for row,vector in zip(batch,embed_verified([r['embedding_text'] for r in batch])):row['embedding']=vector
            print(f'Embedded {min(start+8,len(rows))}/{len(rows)}',flush=True)
        bundle={'status':'ready','release':RELEASE,'content_sha256':content_digest(),
                'baseline':json.loads((BACKUP/'before_metrics.json').read_text()),'rows':rows,
                'embedding_audit':{'provider':'cloudflare','model':reference.CLOUDFLARE_MODEL,'dimensions':768,
                 'preprocessing':'raw embedding_text; no automatic prompt prefix','reference_cosines':scores,
                 'inputs_sha256':sha(json.dumps([r['embedding_text'] for r in rows],ensure_ascii=False,separators=(',',':'))),
                 'generated_at':datetime.now(timezone.utc).isoformat()}}
        validate(bundle)
        write_json(PACKAGE/'patch.json',bundle)
    bundle=json.loads((PACKAGE/'patch.json').read_text())
    args.migration.write_text(render(bundle))
    (PACKAGE/'rollback.sql').write_text(rollback_sql(bundle))
    print('Rendered',args.migration.name)


if __name__=='__main__':main()
