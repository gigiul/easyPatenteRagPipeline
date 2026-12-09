"""Freeze verified Dev corpus locally; never uploads, writes Prod or publishes Git changes."""
import hashlib
import json
from pathlib import Path
from corpus_io import ROOT,PACKAGE,BACKUP,DEV,PROD,dev_query,prod_read,canonical_hash,write_json

RELEASE='2026-12-08_quiz-exam_dev'


def main():
    application=json.loads((PACKAGE/'application.json').read_text())
    evaluation=json.loads((PACKAGE/'retrieval_comparison.json').read_text())
    assert application['status']=='applied_to_dev' and application['migration_history']=='registered'
    assert evaluation['passed']==evaluation['total']==19 and not evaluation['failures']
    rows=dev_query('select jsonb_agg(to_jsonb(m) order by chunk_id) chunks from public.manual_chunks m;')[0]['chunks']
    ids={r['id']for r in json.loads((PACKAGE/'patch.json').read_text())['rows']}
    original=[r for r in rows if r['id']not in ids]
    before=json.loads((BACKUP/'before_metrics.json').read_text())
    assert len(rows)==590 and len(original)==568 and canonical_hash(original)==before['dev_sha256']
    prod=prod_read('manual_chunks?select=*&order=chunk_id&limit=1000')
    assert len(prod)==568 and canonical_hash(prod)==before['prod_sha256']
    protected=dev_query((PACKAGE/'protected.sql').read_text())[0]['metrics']
    assert protected==json.loads((BACKUP/'protected_before.json').read_text())
    mappings=dev_query('select jsonb_agg(to_jsonb(s) order by sign_name,chunk_id) mappings from public.sign_to_chunk s;')[0]['mappings']
    assert len(mappings)==204
    release=ROOT/'data/releases'/RELEASE
    write_json(release/'manual_chunks_embedded.json',rows)
    write_json(release/'manual_chunks.json',[{k:v for k,v in row.items()if k!='embedding'}for row in rows])
    write_json(release/'sign_to_chunk.json',mappings)
    files={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in release.glob('*.json')if p.name!='manifest.json'}
    manifest={'release':RELEASE,'release_stage':'dev_only','review_status':'pending_user_review','source_project':DEV,
              'allowed_project_refs':[DEV], 'prod_project_not_modified':PROD,
              'previous_approved_release':'2026-12-03_v4',
              'manual_chunks':{'file':str((release/'manual_chunks_embedded.json').relative_to(ROOT)),'count':590,'sha256':files['manual_chunks_embedded.json']},
              'embedding_dimensions':768,'embedding_model':'@cf/google/embeddinggemma-300m','sign_mappings':204,'files':files,
              'revision_package':'data/rag-quiz-exam-20261208','migration':application['migration'],'migration_sha256':application['migration_sha256'],
              'base_568_sha256':before['dev_sha256'],'prod_baseline_sha256':before['prod_sha256']}
    write_json(release/'manifest.json',manifest)
    old=ROOT/'data/approved_release.json';previous=PACKAGE/'previous_approved_release.json'
    if not previous.exists():
        assert json.loads(old.read_text())['release']=='2026-12-03_v4'
        previous.write_bytes(old.read_bytes())
    write_json(old,manifest)
    write_json(PACKAGE/'verification.json',{'dev_count':590,'prod_count':568,'base_568_unchanged':True,'prod_unchanged':True,
       'dev_sha256':canonical_hash(rows),'base_sha256':canonical_hash(original),'prod_sha256':canonical_hash(prod),
       'protected_unchanged':protected,'retrieval_cases_passed':evaluation['passed'],'snapshot_sha256':files['manual_chunks_embedded.json']})
    print(json.dumps({'snapshot':str(release.relative_to(ROOT)),'dev_chunks':590,'prod_chunks':568,'allowed_project_refs':[DEV]}))


if __name__=='__main__':main()
