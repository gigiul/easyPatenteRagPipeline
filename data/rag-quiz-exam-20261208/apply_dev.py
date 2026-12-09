"""Apply exactly the verified migration to the explicitly linked Dev project."""
import argparse
import hashlib
import json
from datetime import datetime,timezone
import subprocess
from corpus_io import APP,BACKUP,PACKAGE,DEV,dev_query,prod_read,canonical_hash,write_json
import prepare

MIGRATION=APP/'supabase/migrations/20261208174645_add_rag_quiz_strategies_exam_2026.sql'


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    bundle=json.loads((PACKAGE/'patch.json').read_text());sql=MIGRATION.read_text()
    assert prepare.render(bundle)==sql,'Migration does not match the reviewed package'
    tests=json.loads((PACKAGE/'database_tests.json').read_text())
    assert tests['migration_sha256']==hashlib.sha256(sql.encode()).hexdigest()
    assert all(tests[name]=='pass'for name in ['roundtrip','idempotence_including_timestamps','rollback_exact_baseline','base_drift','id_collision'])
    assert (APP/'supabase/.temp/project-ref').read_text().strip()==DEV
    if not args.apply:print('Verified; use --apply for the authorized Dev-only release');return
    dev_query(sql)
    protected=dev_query((PACKAGE/'protected.sql').read_text())[0]['metrics']
    assert protected==json.loads((BACKUP/'protected_before.json').read_text()),'Unexpected changes outside the corpus; stop before proceeding'
    metrics=dev_query("select count(*) chunks,min(public.vector_dims(embedding)) min_dim,max(public.vector_dims(embedding))max_dim,count(*)filter(where embedding is null)null_vectors,md5(string_agg(md5(to_jsonb(m)::text),''order by id))full_md5 from public.manual_chunks m;")[0]
    assert metrics['chunks']==590 and metrics['min_dim']==metrics['max_dim']==768 and metrics['null_vectors']==0
    before=json.loads((BACKUP/'before_metrics.json').read_text())
    prod=prod_read('manual_chunks?select=*&order=chunk_id&limit=1000')
    assert canonical_hash(prod)==before['prod_sha256'] and len(prod)==568,'Prod drift; do not promote'
    result={'status':'applied_to_dev','dev_project':DEV,'prod_unchanged':True,'applied_at':datetime.now(timezone.utc).isoformat(),'migration':MIGRATION.name,'migration_sha256':tests['migration_sha256'],'metrics':metrics,'protected_unchanged':protected,'prod_sha256':canonical_hash(prod)}
    write_json(PACKAGE/'application.json',result)
    repair=subprocess.run(['supabase','migration','repair','--linked','--status','applied','20261208174645'],cwd=APP,capture_output=True,text=True)
    if repair.returncode:raise RuntimeError('Dev data applied; migration history repair needs investigation. Do not retry on Prod.')
    result['migration_history']='registered'
    write_json(PACKAGE/'application.json',result)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
