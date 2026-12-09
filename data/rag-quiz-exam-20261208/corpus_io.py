"""Read-only corpus exports and shared release checks. Credentials never leave memory."""
from pathlib import Path
import hashlib
import os
import json
import subprocess
import tempfile
import re
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = Path(__file__).resolve().parent
PARENT = ROOT.parent
APP = Path(os.environ.get('EASYPATENTE_APP_REPO', str(PARENT / 'easyPatente'))).expanduser().resolve()
BACKUP = PARENT / '_local_backups/rag-20261208'
DEV = 'mvkxafzywzuohnbqjqmo'
PROD = 'pydwxyxvnkytelbapbsk'


def load_env(path, allowed):
    result = {}
    for line in Path(path).read_text().splitlines():
        key, sep, value = line.partition('=')
        if sep and key.strip() in allowed:
            result[key.strip()] = value.strip().strip('\"\'')
    return result


def dev_query(sql):
    """Use only for reads, aborted test transactions, or the idempotent corpus patch."""
    assert (APP / 'supabase/.temp/project-ref').read_text().strip() == DEV
    BACKUP.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', suffix='.sql', dir=BACKUP, delete=False) as handle:
        handle.write(sql)
        query = Path(handle.name)
    try:
        for attempt in range(3):
            result = subprocess.run(['supabase', 'db', 'query', '--linked', '-f', str(query), '-o', 'json'], cwd=APP, capture_output=True, text=True)
            if result.returncode == 0 or 'Transport error' not in result.stderr or attempt == 2:
                break
            time.sleep(attempt + 1)
    finally:
        query.unlink(missing_ok=True)
    if result.returncode:
        diagnostic = re.sub(r'postgres(?:ql)?://[^\s]+', '[connection redacted]', result.stderr)
        (BACKUP / 'last_sql_error.txt').write_text(diagnostic)
        raise RuntimeError('Dev SQL query failed; diagnostic saved in the local backup directory')
    return json.loads(result.stdout)['rows']


def prod_read(path, body=None):
    # Deliberately no general SQL, writes, Auth calls or deployment methods for Prod.
    if path not in ('manual_chunks?select=*&order=chunk_id&limit=1000', 'sign_to_chunk?select=*&limit=1000', 'rpc/match_manual_chunks'):
        raise ValueError('Prod read path not permitted')
    if body is not None and path != 'rpc/match_manual_chunks':
        raise ValueError('Only the existing read-only retrieval RPC accepts a body')
    env = load_env(PARENT / 'quizConverter/.env.prod', {'SUPABASE_URL', 'SUPABASE_SECRET_KEYS'})
    origin = env['SUPABASE_URL'].rstrip('/')
    assert origin == 'https://' + PROD + '.supabase.co'
    key = env['SUPABASE_SECRET_KEYS']
    if key.startswith('{'):
        key = next(iter(json.loads(key).values()))
    req = urllib.request.Request(origin + '/rest/v1/' + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={'apikey': key, 'Content-Type': 'application/json'}, method='POST' if body is not None else 'GET')
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f'Prod read-only request HTTP {exc.code}; response/credentials not logged') from None


def write_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def canonical_hash(rows):
    # HTTP and SQL exports can differ only in timestamp notation or vector formatting.
    normalized = []
    for row in sorted(rows, key=lambda x: x['id']):
        item = dict(row)
        if isinstance(item.get('embedding'), str):
            item['embedding'] = json.loads(item['embedding'])
        for field in ('created_at', 'updated_at'):
            if item.get(field):
                item[field] = item[field].replace('Z', '+00:00')
        normalized.append(item)
    return hashlib.sha256(json.dumps(normalized, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def export_before():
    if (BACKUP / 'before_metrics.json').exists():
        raise FileExistsError('Pre-apply backup already exists; preserve it and use separate post-apply exports')
    dev = dev_query('select jsonb_agg(to_jsonb(m) order by chunk_id) chunks from public.manual_chunks m;')[0]['chunks']
    prod = prod_read('manual_chunks?select=*&order=chunk_id&limit=1000')
    write_json(BACKUP / 'dev_before.json', dev)
    write_json(BACKUP / 'prod_before.json', prod)
    metrics = dev_query("select count(*) chunks, md5(string_agg(md5(to_jsonb(m)::text),'' order by id)) full_md5 from public.manual_chunks m;")[0]
    metrics.update(dev_sha256=canonical_hash(dev), prod_sha256=canonical_hash(prod), prod_count=len(prod))
    write_json(BACKUP / 'before_metrics.json', metrics)
    print(json.dumps(metrics))
    return dev, prod


if __name__ == '__main__':
    export_before()
