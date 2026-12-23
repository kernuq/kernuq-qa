"""After live.py prepare, round-trip text previews on one isolated Qiniu S3, OSS or COS backend."""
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
alias = os.environ['KQ_BROWSER_STORE']
assert alias in ('qns3', 'oss', 'cos')
node = os.environ.get('KQ_NODE_ID', 'kq-qa-cloudflow')
assert re.fullmatch(r'[a-zA-Z0-9_-]{1,80}', node)
session = Path(os.environ['KQ_SESSION_FILE'])
assert base == os.environ['KQ_DISPOSABLE_URL'] and re.fullmatch(r'http://127\.0\.0\.1:\d+', base)
assert re.fullmatch('kqqa-[a-z0-9-]{6,36}', identity)
assert session.is_file() and not session.stat().st_mode & 0o077
token = session.read_text().strip()
assert token and not re.search(r'[\s;]', token)
vault = 'vault://data/storage/' + identity + '-' + alias
headers = {'Cookie': 'kernuq_session=' + token, 'Origin': base}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


http = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def call(route, data=None, **extra):
    req = urllib.request.Request(base + route, data, {**headers, **extra})
    with http.open(req, timeout=65) as res:
        assert res.status == 200
        return res.read(), res.headers.get('X-Kernuq-Trace-Id')


def rpc(method, **params):
    data = json.dumps(dict(jsonrpc='2.0', id=18, method=method, params=params)).encode()
    body, trace = call('/rpc', data, **{'Content-Type': 'application/json'})
    reply = json.loads(body)
    assert not reply.get('error')
    return reply['result'], trace


def record(label, ok, **details):
    line = json.dumps(dict(case=alias + '.preview.' + label, ok=bool(ok), **details))
    assert token not in line
    print(line, flush=True)
    assert ok


def test():
    assert rpc('cortex.runtime_profile')[0]['node_id'] == node
    status = rpc('console.infra.status')[0]
    store, = status['object_storages']
    assert store['uri'] == vault and store['title'] == 'QA ' + alias.upper() + ' ' + identity
    assert status['can_manage'] and status['asset_backend']['mode'] == 'local'
    try:
        assert rpc('console.infra.asset_switch', mode='cloud', storage_uri=vault,
                   migrate_existing=False)[0]['storage_uri'] == vault
        unit = ('Kernuq ' + alias.upper() + '. ').encode('ascii')
        for n in (0, 19, 59, 4096, 524288, 524289):
            raw = (unit * (n // len(unit) + 1))[:n]
            name = alias + '-preview-%d.txt' % n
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
            status = rpc('console.infra.asset_switch', mode='local')[0]
        record('restored', status['mode'] == 'local')


if __name__ == '__main__':
    try:
        test()
    except Exception as exc:
        print(json.dumps(dict(case=alias + '.preview.failure', ok=False, error=type(exc).__name__)))
        sys.exit(1)
