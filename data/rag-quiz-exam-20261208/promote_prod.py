"""Promote the reviewed RAG migration only; requires explicit --apply.

Uses the locally authenticated CLI, with a separate Prod-linked scratch directory.
No schema, grants, other migrations, app functions or operational data are changed.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from corpus_io import APP, BACKUP, PACKAGE, DEV, PROD, canonical_hash, dev_query, write_json
import prepare

VERSION = '20261208174645'
MIGRATION = APP / ('supabase/migrations/' + VERSION + '_add_rag_quiz_strategies_exam_2026.sql')
PROD_WORKDIR = BACKUP / 'prod-readonly'


def prod_query(sql):
    assert (PROD_WORKDIR / 'supabase/.temp/project-ref').read_text().strip() == PROD
    with tempfile.NamedTemporaryFile(mode='w', suffix='.sql', dir=BACKUP, delete=False) as handle:
        handle.write(sql)
        path = Path(handle.name)
    try:
        for attempt in range(3):
            result = subprocess.run(['supabase', 'db', 'query', '--linked', '-f', str(path), '-o', 'json'],
                                    cwd=PROD_WORKDIR, capture_output=True, text=True)
            if result.returncode == 0 or 'Transport error' not in result.stderr or attempt == 2:
                break
            time.sleep(attempt + 1)
        if result.returncode:
            raise RuntimeError('Prod SQL failed; no credentials or raw response logged')
        return json.loads(result.stdout)['rows']
    finally:
        path.unlink(missing_ok=True)


EXPORT = "select jsonb_agg(to_jsonb(m) order by chunk_id) chunks from public.manual_chunks m;"
CORPUS_HASH = "select count(*) n,md5(string_agg(md5(to_jsonb(m)::text),'' order by id)) h from public.manual_chunks m"


def build_transaction(sql, new_rows, baseline_md5, dev_md5):
    # Preserve the reviewed Dev creation/update timestamps as well as IDs/text/vectors.
    payload = json.dumps(new_rows, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    assert '$promotion_rows$' not in payload
    return f"""BEGIN;
SET LOCAL lock_timeout='10s';
LOCK TABLE public.manual_chunks IN SHARE ROW EXCLUSIVE MODE;
DO $promotion$
DECLARE item jsonb; desired public.manual_chunks%rowtype; actual_count integer; actual_hash text;
BEGIN
 SELECT n,h INTO actual_count,actual_hash FROM ({CORPUS_HASH}) s;
 IF actual_count=590 AND actual_hash='{dev_md5}' THEN RETURN; END IF;
 IF actual_count<>568 OR actual_hash IS DISTINCT FROM '{baseline_md5}' THEN
  RAISE EXCEPTION 'Prod drift before promotion; nothing written';
 END IF;
 FOR item IN SELECT value FROM jsonb_array_elements($promotion_rows${payload}$promotion_rows$::jsonb) LOOP
  SELECT * INTO desired FROM jsonb_populate_record(NULL::public.manual_chunks,item);
  INSERT INTO public.manual_chunks SELECT desired.*;
 END LOOP;
END $promotion$;
{sql}
DO $verify_promotion$
DECLARE actual_count integer; actual_hash text;
BEGIN
 SELECT n,h INTO actual_count,actual_hash FROM ({CORPUS_HASH}) s;
 IF actual_count<>590 OR actual_hash IS DISTINCT FROM '{dev_md5}' THEN
  RAISE EXCEPTION 'Promoted corpus differs from reviewed Dev; entire transaction aborted';
 END IF;
END $verify_promotion$;
COMMIT;
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    bundle = json.loads((PACKAGE / 'patch.json').read_text())
    sql = MIGRATION.read_text()
    assert sql == prepare.render(bundle)
    digest = hashlib.sha256(sql.encode()).hexdigest()
    assert digest == json.loads((PACKAGE / 'application.json').read_text())['migration_sha256']
    assert digest == json.loads((PACKAGE / 'database_tests.json').read_text())['migration_sha256']
    assert json.loads((PACKAGE / 'retrieval_comparison.json').read_text())['passed'] == 19

    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = BACKUP / ('prod-promotion-' + stamp)
    backup.mkdir(parents=True, exist_ok=False)
    dev = dev_query(EXPORT)[0]['chunks']
    prod = prod_query(EXPORT)[0]['chunks']
    write_json(backup / 'dev_before.json', dev)
    write_json(backup / 'prod_before.json', prod)
    verified = json.loads((PACKAGE / 'verification.json').read_text())
    assert len(dev) == 590 and canonical_hash(dev) == verified['dev_sha256'], 'Reviewed Dev drift'
    assert len(prod) == 568 and canonical_hash(prod) == bundle['baseline']['prod_sha256'], 'Prod drift'
    protected_before = prod_query((PACKAGE / 'protected.sql').read_text())[0]['metrics']
    write_json(backup / 'protected_before.json', protected_before)
    dev_md5 = dev_query(CORPUS_HASH)[0]['h']
    prod_md5 = prod_query(CORPUS_HASH)[0]['h']
    assert prod_md5 == bundle['baseline']['full_md5']
    ids = {row['id'] for row in bundle['rows']}
    added = [row for row in dev if row['id'] in ids]
    assert len(added) == 22
    for row in added:
        if isinstance(row['embedding'], list):
            row['embedding'] = json.dumps(row['embedding'], separators=(',', ':'))
    transaction = build_transaction(sql, added, prod_md5, dev_md5)
    (backup / 'promotion.sql').write_text(transaction)
    # Verify the exact promotion transaction on Prod while rolling back every insert.
    prod_query(transaction.removesuffix('COMMIT;\n') + 'ROLLBACK;\n')
    assert canonical_hash(prod_query(EXPORT)[0]['chunks']) == canonical_hash(prod)
    print('PASS: verified Prod backup, unchanged Dev, exact promotion roundtrip rollback', flush=True)
    if not args.apply:
        print('No persisted changes. Use --apply only for the authorized release.')
        return

    prod_query(transaction)
    after = prod_query(EXPORT)[0]['chunks']
    assert canonical_hash(after) == canonical_hash(dev)
    protected_after = prod_query((PACKAGE / 'protected.sql').read_text())[0]['metrics']
    assert protected_after == protected_before, 'Changes outside corpus: stop before any next step'
    write_json(backup / 'prod_after.json', after)
    result = {'status': 'applied_to_prod', 'dev_project': DEV, 'prod_project': PROD,
              'applied_at': datetime.now(timezone.utc).isoformat(), 'chunks': 590, 'added': 22,
              'identical_complete_corpus_rows': True, 'dev_prod_sha256': canonical_hash(after),
              'migration': MIGRATION.name, 'migration_sha256': digest,
              'promotion_transaction_sha256': hashlib.sha256(transaction.encode()).hexdigest(),
              'protected_before': protected_before, 'protected_after': protected_after,
              'backup_directory': str(backup), 'migration_history': 'pending_registration'}
    write_json(PACKAGE / 'prod_application.json', result)
    target = PROD_WORKDIR / 'supabase/migrations' / MIGRATION.name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(MIGRATION, target)
    registration = subprocess.run(['supabase', 'migration', 'repair', '--linked', '--status', 'applied', VERSION],
                                  cwd=PROD_WORKDIR, capture_output=True, text=True)
    if registration.returncode:
        raise RuntimeError('Corpus promoted; register only version ' + VERSION + ' before proceeding')
    assert prod_query("select exists(select from supabase_migrations.schema_migrations where version='" + VERSION + "') registered;")[0]['registered']
    result['migration_history'] = 'registered'
    write_json(PACKAGE / 'prod_application.json', result)
    print(json.dumps({k:result[k]for k in ['status','chunks','added','identical_complete_corpus_rows','dev_prod_sha256','migration_history']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
