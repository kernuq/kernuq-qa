"""After live.py prepare, round-trip text previews on one isolated R2 backend."""
import hashlib
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

if not __debug__:
    sys.exit(2)
base = os.environ['KQ_QA_URL']
identity = os.environ['KQ_TEST_ID']
session = Path(os.environ['KQ_SESSION_FILE'])
assert base == os.environ['KQ_DISPOSABLE_URL'] and re.fullmatch(r'http://127\.0\.0\.1:\d+', base)
assert re.fullmatch('kqqa-r2-[a-f0-9]{14}', identity) and not session.stat().st_mode & 0o077
vault = 'vault://data/storage/' + identity + '-r2'
headers = {'Cookie': 'kernuq_session=' + session.read_text().strip(), 'Origin': base}


def call(route, data=None, **extra):
    req = urllib.request.Request(base + route, data, {**headers, **extra})
    with urllib.request.urlopen(req, timeout=65) as res:
        assert res.status == 200
        return res.read(), res.headers.get('X-Kernuq-Trace-Id')


def rpc(method, **params):
    data = json.dumps(dict(jsonrpc='2.0', id=18, method=method, params=params)).encode()
    body, trace = call('/rpc', data, **{'Content-Type': 'application/json'})
    reply = json.loads(body)
    assert not reply.get('error')
    return reply['result'], trace


def record(label, ok, **details):
    print(json.dumps(dict(case='r2.preview.' + label, ok=bool(ok), **details)), flush=True)
    assert ok


def test():
    assert rpc('cortex.runtime_profile')[0]['node_id'] == 'kq-qa-cloudflow'
    status = rpc('console.infra.status')[0]
    store, = status['object_storages']
    assert store['uri'] == vault and store['title'] == 'QA R2 ' + identity
    assert status['can_manage'] and status['asset_backend']['mode'] == 'local'
    try:
        assert rpc('console.infra.asset_switch', mode='cloud', storage_uri=vault,
                   migrate_existing=False)[0]['storage_uri'] == vault
        for n in (0, 19, 59, 4096, 524288, 524289):
            raw = (b'Kernuq R2. ' * (n // 11 + 1))[:n]
            name = 'r2-preview-%d.txt' % n
            path = '/vfs/upload?' + urllib.parse.urlencode(dict(filename=name, folder='uploads'))
            body, trace = call(path, raw, **{'X-Kernuq-File': '1', 'Content-Type': 'text/plain'})
            row = json.loads(body)
            uri = row['vfs_uri']
            assert re.fullmatch('[a-f0-9-]{36}', row['asset_id']) and uri == 'vfs://asset/uploads/' + row['asset_id'] + '/' + name
            try:
                view, ref = rpc('console.catalog.preview', uri=uri)
                record('text', view['kind'] == 'text' and view['bytes'] == n and
                       view['truncated'] == (n > 524288) and view['text'].encode() == raw[:524288],
                       size=n, returned=len(view['text'].encode()), truncated=view['truncated'], trace_id=ref, upload_trace=trace)
                data, ref = call('/vfs/raw?' + urllib.parse.urlencode({'uri': uri}))
                record('raw', data == raw, size=n, sha256=hashlib.sha256(data).hexdigest(), trace_id=ref)
            finally:
                removed, ref = rpc('console.catalog.remove', uri=uri)
                record('delete', removed['ok'], size=n, trace_id=ref)
    finally:
        status = rpc('console.infra.status')[0]['asset_backend']
        if status.get('storage_uri') == vault:
            record('restored', rpc('console.infra.asset_switch', mode='local')[0]['mode'] == 'local')


if __name__ == '__main__':
    try:
        test()
    except Exception as exc:
        print(json.dumps(dict(case='r2.preview.failure', ok=False, error=type(exc).__name__)))
        sys.exit(1)
