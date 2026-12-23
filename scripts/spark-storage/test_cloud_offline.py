"""Exercise both cloud entry points using synthetic files and isolated fake clients only."""
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent
SERVICES = {
    'qns3': ('qiniu', 'cn-south-1', 's3-cn-south-1.qiniucs.com'),
    'oss': ('aliyun_oss', 'cn-shenzhen', 'oss-cn-shenzhen.aliyuncs.com'),
    'cos': ('tencent_cos', 'ap-guangzhou', 'cos.ap-guangzhou.myqcloud.com'),
}
BASE = 'http://127.0.0.1:1'
NODE = 'kq-qa-isolated'
IDENTITY = 'kqqa-video-offline'


class CloudOffline(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.out = root / 'traces'
        self.spec = root / 'fixture.json'
        session = root / 'session'
        session.write_text('offline-placeholder-session')
        env = patch.dict(os.environ, dict(KQ_QA_URL=BASE, KQ_DISPOSABLE_URL=BASE,
                         KQ_SESSION_FILE=str(session), KQ_TEST_ID=IDENTITY, KQ_NODE_ID=NODE,
                         KQ_NATIVE_ONLY='1', KQ_VERIFY_EMPTY='1'), clear=True)
        env.start()
        self.addCleanup(env.stop)
        blocker = patch('socket.socket.connect', side_effect=AssertionError('No network'))
        blocker.start()
        self.addCleanup(blocker.stop)

    def configure(self, name, **overrides):
        self.name = name
        os.environ['KQ_BROWSER_STORE'] = name
        provider, region, endpoint = SERVICES[name]
        cfg = dict(provider=provider, region=region, endpoint=endpoint, bucket='offline',
                   path_style=False, use_ssl=True, access_key_id='offline-placeholder-id',
                   secret_access_key='offline-placeholder-secret')
        self.spec.write_text(json.dumps({name: dict(cfg, **overrides)}))

    def wrapper(self, failed=()):
        self.steps = []
        def child(cmd, **opts):
            self.assertTrue(opts['capture_output'])
            if cmd[-1] == '--preflight':
                label = 'preflight'
            else:
                env = opts['env']
                run = env['KQ_TEST_ID']
                self.assertRegex(run, '^kqqa-' + self.name + '-[a-f0-9]{14}$')
                self.assertEqual(env['KQ_BROWSER_STORE'], self.name)
                self.assertEqual(env['KQ_BROWSER_PREFIX'], 'storage-' + run)
                self.assertNotIn('KQ_NATIVE_ONLY', env)
                self.assertEqual(env['KQ_STORES'], str(self.spec.resolve()))
                if 'input' in opts:
                    self.assertEqual(opts['input'], self.spec.read_bytes())
                    label = 'check' if env.get('KQ_VERIFY_EMPTY') else 'cortex' if '-test.run' in cmd else 'driver'
                    if label != 'cortex':
                        self.assertEqual(cmd[-1], run)
                else:
                    self.assertNotIn('KQ_VERIFY_EMPTY', env)
                    label = 'browser' if cmd[0] == 'node' else cmd[-1]
            self.steps.append(label)
            if label in failed:
                raise subprocess.CalledProcessError(1, cmd, stderr=b'offline-placeholder-secret')
            if label == 'preflight':
                return subprocess.CompletedProcess(cmd, 0)
            case = self.name + ('.prefix.clean' if label == 'check' else '.cleanup.empty')
            row = json.dumps(dict(case=case, at='fixture', ok=True))
            if 'input' in opts:
                output = 'ignored\n' + row + '\n' + json.dumps(dict(case=case, at='offline-placeholder-id', ok=True))
                return subprocess.CompletedProcess(cmd, 0, stdout=output.encode())
            (self.out / f'storage-{run}-{label}.jsonl').write_text(row + '\n')
            return subprocess.CompletedProcess(cmd, 0)

        argv = ['run-cloud.py', str(self.spec), str(self.out), '--browser',
                '--driver', sys.executable, '--cortex', sys.executable]
        buf = io.StringIO()
        with patch('subprocess.run', side_effect=child), patch.object(sys, 'argv', argv), \
                redirect_stdout(buf), redirect_stderr(buf):
            runpy.run_path(str(HERE / argv[0]), run_name='__main__')
        self.assertNotIn('offline-placeholder', buf.getvalue())
        return buf.getvalue().splitlines()[0]

    def test_three_independent_buckets(self):
        for alias in SERVICES:
            with self.subTest(alias=alias):
                self.configure(alias)
                if alias == 'cos':
                    os.environ.pop('KQ_BROWSER_STORE')  # infer a unique alias
                run = self.wrapper()
                self.assertEqual(self.steps, ['preflight', 'driver', 'cortex', 'prepare', 'browser',
                                              'vfs', 'archive', 'clean', 'check'])
                logs = list(self.out.glob('storage-' + run + '-*.jsonl'))
                self.assertEqual(len(logs), 8)
                for log in logs:
                    row = json.loads(log.read_text())
                    self.assertTrue(row['case'].startswith(alias + '.'))
                    self.assertNotIn('offline-placeholder', str(row))

    def test_reject_before_launch(self):
        for update in (dict(provider='s3'), dict(endpoint='http://oss-cn-shenzhen.aliyuncs.com'),
                       dict(endpoint='oss-cn-shenzhen.aliyuncs.com.invalid'), dict(region='cn-other'),
                       dict(use_ssl=False), dict(path_style=True), dict(access_key_id='')):
            self.configure('oss', **update)
            with self.assertRaises(SystemExit):
                self.wrapper()
            self.assertEqual(self.steps, [])
        self.configure('oss')
        os.environ['KQ_BROWSER_STORE'] = 'qns3'
        with self.assertRaises(SystemExit):
            self.wrapper()
        self.assertEqual(self.steps, [])
        self.spec.write_text('{"oss":{},"qns3":{}}')
        with self.assertRaises(SystemExit):
            self.wrapper()
        self.assertEqual(self.steps, [])

    def test_failures_still_check_prefix(self):
        self.configure('qns3')
        with self.assertRaises(SystemExit):
            self.wrapper({'preflight'})
        self.assertEqual(self.steps, ['preflight'])
        with self.assertRaises(SystemExit):
            self.wrapper({'browser', 'cortex'})
        self.assertEqual(self.steps[-2:], ['clean', 'check'])
        log, = self.out.glob('*-stages.jsonl')
        self.assertEqual([json.loads(x)['case'] for x in log.read_text().splitlines()],
                         ['runner.cortex', 'runner.browser'])
        self.assertNotIn('offline-placeholder', log.read_text())

    def preview(self, wrong_body=False):
        vault = 'vault://data/storage/' + IDENTITY + '-' + self.name
        registration = dict(uri=vault, title='QA ' + self.name.upper() + ' ' + IDENTITY)
        self.actions, objects = [], {}
        backend = dict(mode='local')

        def answer(raw):
            response = io.BytesIO(raw)
            response.status, response.headers = 200, {'X-Kernuq-Trace-Id': 'trc_fixture'}
            return response

        def request(req, timeout):
            nonlocal backend
            self.assertTrue(req.full_url.startswith(BASE + '/'))
            route = urlsplit(req.full_url)
            query = parse_qs(route.query)
            if route.path == '/vfs/upload':
                self.assertEqual(backend['storage_uri'], vault)
                aid = 'a' * 36
                name = query['filename'][0]
                self.assertEqual(name, self.name + '-preview-' + str(len(req.data)) + '.txt')
                uri = 'vfs://asset/uploads/' + aid + '/' + name
                objects[uri] = req.data
                return answer(json.dumps(dict(asset_id=aid, vfs_uri=uri)).encode())
            if route.path == '/vfs/raw':
                return answer(objects[query['uri'][0]])
            self.assertEqual(route.path, '/rpc')
            data = json.loads(req.data)
            op, params = data['method'], data['params']
            if op == 'cortex.runtime_profile':
                result = dict(node_id=NODE)
            elif op == 'console.infra.status':
                result = dict(can_manage=True, object_storages=[registration], asset_backend=backend)
            elif op == 'console.infra.asset_switch':
                self.actions.append(params['mode'])
                backend = result = params
            elif op == 'console.catalog.preview':
                raw = objects[params['uri']]
                result = dict(kind='text', bytes=len(raw), truncated=len(raw)>524288,
                              text='changed' if wrong_body else raw[:524288].decode())
            elif op == 'console.catalog.remove':
                self.actions.append('delete')
                del objects[params['uri']]
                result = dict(ok=True)
            else:
                self.fail('Unexpected operation')
            return answer(json.dumps({'result': result}).encode())

        output = io.StringIO()
        with patch('urllib.request.build_opener') as opener, redirect_stdout(output):
            opener.return_value.open.side_effect = request
            runpy.run_path(str(HERE / 'preview-cloud.py'), run_name='__main__')
        self.assertFalse(objects)
        self.assertNotIn('offline-placeholder', output.getvalue())
        return [json.loads(line) for line in output.getvalue().splitlines()]

    def test_preview_edges(self):
        for alias in SERVICES:
            self.configure(alias)
            rows = self.preview()
            self.assertEqual(len(rows), 19)
            self.assertTrue(all(r['ok'] and r['case'].startswith(alias + '.preview.') for r in rows))
            self.assertEqual([(r['size'], r['returned'], r['truncated']) for r in rows if 'returned' in r],
                             [(n, min(n, 524288), n > 524288) for n in (0, 19, 59, 4096, 524288, 524289)])
            self.assertEqual(self.actions, ['cloud'] + ['delete'] * 6 + ['local'])

    def test_preview_failure_deletes_and_restores(self):
        self.configure('cos')
        with self.assertRaises(SystemExit):
            self.preview(wrong_body=True)
        self.assertEqual(self.actions, ['cloud', 'delete', 'local'])
        os.environ['KQ_NODE_ID'] = 'other'
        with self.assertRaises(SystemExit):
            self.preview()
        self.assertEqual(self.actions, [])


if __name__ == '__main__':
    unittest.main()
