"""Create and run transaction-aborted migration, idempotency, rollback and collision tests."""
import json
import hashlib
from pathlib import Path
from corpus_io import APP, BACKUP, dev_query, write_json

MIGRATION=APP/'supabase/migrations/20261208174645_add_rag_quiz_strategies_exam_2026.sql'
PACKAGE=Path(__file__).resolve().parent


def main():
    migration=MIGRATION.read_text()
    rollback=(PACKAGE/'rollback.sql').read_text()
    count=dev_query('select count(*) n from public.manual_chunks;')[0]['n']
    assert count in (568,590)
    restore_base=rollback if count==590 else ''
    tests="""
DO $check$
DECLARE h text;
BEGIN
 IF (SELECT count(*) FROM public.manual_chunks)<>590 THEN RAISE EXCEPTION 'count'; END IF;
 IF EXISTS(SELECT FROM public.manual_chunks WHERE embedding IS NULL OR public.vector_dims(embedding)<>768 OR public.vector_norm(embedding)=0)THEN RAISE EXCEPTION 'vector';END IF;
 SELECT md5(string_agg(md5(to_jsonb(m)::text),'' order by id))INTO h FROM public.manual_chunks m;
 IF h IS DISTINCT FROM(SELECT hash FROM rag_before_repeat)THEN RAISE EXCEPTION 'Idempotence changed content or timestamps';END IF;
END $check$;
"""
    sql='BEGIN;\n'+migration+"\nCREATE TEMP TABLE rag_before_repeat ON COMMIT DROP AS SELECT md5(string_agg(md5(to_jsonb(m)::text),'' order by id))hash FROM public.manual_chunks m;\n"+migration+tests+rollback+'\nROLLBACK;'
    (BACKUP/'test_roundtrip.sql').write_text(sql)
    dev_query(sql)
    result={'roundtrip':'pass','idempotence_including_timestamps':'pass','rollback_exact_baseline':'pass'}
    # Each deliberate fault is enclosed in its own subtransaction; exceptions undo it.
    uid=json.loads((PACKAGE/'patch.json').read_text())['rows'][0]['id']
    for name,mutation,expected in [
        ('base_drift',"UPDATE public.manual_chunks SET text=text||' drift fixture' WHERE id=(SELECT id FROM public.manual_chunks ORDER BY id LIMIT 1);",'Base corpus drift'),
        ('id_collision',f"INSERT INTO public.manual_chunks(id,chunk_id,manual_version,text,embedding_text,llm_context) VALUES('{uid}','collision-fixture','09072026','fixture','fixture','fixture');",'New chunk collision or drift'),
    ]:
        body=f"""BEGIN;
{restore_base}
DO $test$
BEGIN
 BEGIN
 {mutation}
 EXECUTE $embedded_migration${migration}$embedded_migration$;
 RAISE EXCEPTION 'missing guard';
 EXCEPTION WHEN raise_exception THEN
 IF SQLERRM NOT LIKE '{expected}%' THEN RAISE;END IF;
 END;
END $test$;
ROLLBACK;"""
        dev_query(body)
        result[name]='pass'
    result['migration_sha256']=hashlib.sha256(migration.encode()).hexdigest()
    write_json(PACKAGE/'database_tests.json',result)
    print(json.dumps(result))


if __name__=='__main__':main()
