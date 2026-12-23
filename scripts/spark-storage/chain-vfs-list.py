"""Read-only isolation checks. Run via stdin in the Spark A QA session directory."""
import hashlib
import json
import pathlib
import re
import urllib.request as client
from collections import Counter
from urllib.parse import urlsplit

BASE = 'http://127.0.0.1:22772'
METHODS = ('vfs.list', 'console.catalog.files')


class NoRedirect(client.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def report(case, ok, **details):
    print(json.dumps(dict(case=case, ok=ok, **details)), flush=True)
    if not ok:
        raise SystemExit(1)


def main():
    token = pathlib.Path('token')
    if token.stat().st_mode & 0o077:
        raise PermissionError
    scope = pathlib.Path('scope').read_text()
    plan = json.loads(pathlib.Path('plan').read_text())
    if (not re.fullmatch(r'kqqa-llm-[a-f0-9]{16}', scope) or plan['scope'] != scope
            or not re.fullmatch(r'incoming/[a-f0-9]{10}\.json', plan['key'])):
        raise ValueError
    http = client.build_opener(client.ProxyHandler({}), NoRedirect())
    headers = {'Content-Type': 'application/json', 'Origin': BASE,
               'Cookie': 'kernuq_session=' + token.read_text().strip()}

    def call(method, *, invalid=False, **params):
        if method not in (*METHODS, 'cortex.runtime_profile'):
            raise PermissionError
        body = dict(jsonrpc='2.0', id=1, method=method, params=params)
        req = client.Request(BASE + '/rpc', json.dumps(body).encode(), headers)
        with http.open(req, timeout=30) as response:
            obj = json.load(response)
        if invalid:
            return ('result' not in obj and
                    obj.get('error', {}).get('ksp_code') == 'ERR_INVALID_ARGUMENT')
        return obj['result']

    report('isolated.node', call('cortex.runtime_profile')['node_id'] == 'kq-qa-cloudflow')
    rows = call(METHODS[0])
    report('visible.nonempty', isinstance(rows, list) and bool(rows))
    prefixes = set()
    for row in rows:
        u = urlsplit(row['uri'])
        if u.scheme != 'vfs' or not u.netloc or not u.path.startswith('/'):
            raise ValueError
        parts = u.path[1:].split('/')
        # Include all ancestor directories. OSS roots require a storage id.
        for n in range(int(u.netloc == 'oss'), len(parts)):
            prefixes.add('/'.join(['vfs://' + u.netloc, *parts[:n], '']))

    def identities(items):
        return Counter((row['asset_id'], row['uri']) for row in items)

    root = 'vfs://oss/' + scope + '/'
    incoming = root + 'incoming/'
    for method in METHODS:
        all_rows = call(method)
        report(method + '.all', identities(all_rows) == identities(rows), count=len(all_rows))
        for index, prefix in enumerate(sorted(prefixes), start=1):
            expected = [r for r in rows if r['uri'].startswith(prefix)]
            for label, uri in [('slash', prefix), ('no_slash', prefix[:-1])]:
                result = call(method, uri=uri)
                report(method + '.directory.' + label, isinstance(result, list)
                       and identities(result) == identities(expected), directory=index,
                       expected=len(expected), count=len(result))
        for label, uri in [('oss.incoming', incoming), ('oss.incoming.no_slash', incoming[:-1]),
                           ('oss.unused', root + 'empty-probe/')]:
            report(method + '.' + label, call(method, uri=uri) == [])
        for label, uri in [('vault', 'vault://data/storage/' + scope),
                           ('traversal', incoming + '../'), ('encoded', incoming + '%2e%2e/'),
                           ('empty', ''), ('null', None)]:
            report(method + '.invalid.' + label, call(method, invalid=True, uri=uri),
                   expected='ERR_INVALID_ARGUMENT')
    report('complete', True, methods=len(METHODS), directories=len(prefixes), assets=len(rows),
           scope_sha256=hashlib.sha256(scope.encode()).hexdigest(),
           source_sha256=hashlib.sha256(plan['key'].encode()).hexdigest())


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        report('execution', False, category=type(exc).__name__)
