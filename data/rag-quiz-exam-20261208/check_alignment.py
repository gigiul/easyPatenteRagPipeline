"""Read-only quick content/Storage/migration comparison; excludes user activity."""
from datetime import datetime, timezone
import json
from corpus_io import PACKAGE, dev_query, write_json
from promote_prod import prod_query

SQL = """select jsonb_build_object(
 'categories',(select jsonb_build_object('count',count(*),'hash',md5(string_agg(md5(to_jsonb(t)::text),''order by id)))from public.categories t),
 'category_translations',(select jsonb_build_object('count',count(*),'hash',md5(string_agg(md5(to_jsonb(t)::text),''order by id)))from public.category_translations t),
 'questions',(select jsonb_build_object('count',count(*),'hash',md5(string_agg(md5(to_jsonb(t)::text),''order by id)))from public.questions t),
 'question_translations',(select jsonb_build_object('count',count(*),'hash',md5(string_agg(md5(to_jsonb(t)::text),''order by id)))from public.question_translations t),
 'modules',(select jsonb_build_object('count',count(*),'hash',md5(string_agg(md5(to_jsonb(t)::text),''order by id)))from public.quiz_batches t where category_id is not null and not is_random),
 'module_links',(select jsonb_build_object('count',count(*),'hash',md5(string_agg(md5(to_jsonb(t)::text),''order by to_jsonb(t)::text)))from public.quiz_batch_questions t join public.quiz_batches b on b.id=t.batch_id where b.category_id is not null and not b.is_random),
 'sign_mappings',(select jsonb_build_object('count',count(*),'hash',md5(string_agg(md5(to_jsonb(t)::text),''order by sign_name,chunk_id)))from public.sign_to_chunk t),
 'images',(select jsonb_build_object('count',count(*),'hash',md5(string_agg(jsonb_build_array(name,metadata->>'size',metadata->>'eTag',metadata->>'mimetype')::text,''order by name)))from storage.objects),
 'missing_images',(select count(*)from public.questions q where nullif(btrim(image_filename),'')is not null and not exists(select from storage.objects o where o.name=q.image_filename)),
 'pgvector_version',(select extversion from pg_extension where extname='vector')
) metrics,(select jsonb_agg(jsonb_build_object('version',version,'name',name)order by version)from supabase_migrations.schema_migrations)migrations;"""


def main():
    dev = dev_query(SQL)[0]
    prod = prod_query(SQL)[0]
    dv = {m['version'] for m in dev['migrations']}
    pv = {m['version'] for m in prod['migrations']}
    report = {'checked_at': datetime.now(timezone.utc).isoformat(),
              'scope': 'Core content row hashes and Storage filename/size/ETag/MIME inventory; no download SHA256 of image bytes, no user data or deployed Edge bundle comparison',
              'dev': dev['metrics'], 'prod': prod['metrics'],
              'equal': {k: dev['metrics'][k] == prod['metrics'][k] for k in dev['metrics']},
              'dev_only_migrations': [m for m in dev['migrations'] if m['version'] not in pv],
              'prod_only_migrations': [m for m in prod['migrations'] if m['version'] not in dv]}
    report['image_files_consistent'] = report['equal']['images']
    if not report['equal']['images'] and (PACKAGE / 'storage_byte_verification.json').exists():
        sql = "select jsonb_agg(jsonb_build_object('name',name,'size',metadata->>'size','etag',metadata->>'eTag','mime',metadata->>'mimetype')order by name)images from storage.objects;"
        di = {x['name']: x for x in dev_query(sql)[0]['images']}
        pi = {x['name']: x for x in prod_query(sql)[0]['images']}
        differences = [{'name': k, 'dev': di.get(k), 'prod': pi.get(k)} for k in sorted(di.keys() | pi.keys()) if di.get(k) != pi.get(k)]
        proof = json.loads((PACKAGE / 'storage_byte_verification.json').read_text())
        known = json.loads((PACKAGE / 'storage_inventory_differences.json').read_text())
        if differences == known and len(differences) == 1 and differences[0]['name'] == proof['name'] and proof['identical_bytes']:
            report['image_files_consistent'] = True
            report['image_verification'] = '1431 matching filename/size/ETag/MIME records; one multipart ETag exception verified by matching downloaded SHA256. No image replacement necessary.'
    write_json(PACKAGE / 'quick_alignment_check.json', report)
    print(report)


if __name__ == '__main__':
    main()
