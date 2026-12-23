"""Offline regression checks. No live account, remote service or helper binary is used."""
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
TEST_ID = 'kqqa-r2-offline'
BINDING = 'vault://data/storage/' + TEST_ID + '-r2'
TITLE = 'QA R2 ' + TEST_ID


class OfflineStorage(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / 'traces'
        self.spec = self.root / 'stub.json'
        self.spec.write_text(json.dumps({'r2': {
            'endpoint': 'https://' + '0' * 32 + '.r2.cloudflarestorage.com',
            'provider': 'cloudflare_r2', 'region': 'auto', 'bucket': 'offline',
            'use_ssl': True, 'path_style': True,
            'access_key_id': 'offline-placeholder-id', 'secret_access_key': 'offline-placeholder-secret',
        }}))
        session = self.root / 'session'
        session.write_text('offline-placeholder-session')
        env = patch.dict(os.environ, dict(KQ_QA_URL='http://127.0.0.1:1', KQ_DISPOSABLE_URL='http://127.0.0.1:1',
                                        KQ_SESSION_FILE=str(session), KQ_STORES=str(self.spec),
                                        KQ_OUT=str(self.out), KQ_TEST_ID=TEST_ID), clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.calls = []

    def evidence(self):
        lines = [line for log in self.out.glob('*.jsonl') for line in log.read_text().splitlines()]
        self.assertNotIn('offline-placeholder', str(lines))
        return {r['case']: r['ok'] for r in map(json.loads, lines)}

    def script(self, script, *args):
        with patch.object(sys, 'argv', [script, *map(str, args)]), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            runpy.run_path(str(HERE / script), run_name='__main__')

    def run_wrapper(self, failures=()):
        def call(cmd, **kw):
            if cmd[-1] == '--preflight':
                label = 'preflight'
            elif 'input' in kw:
                label = 'check' if kw['env'].get('KQ_VERIFY_EMPTY') == '1' else 'cortex' if '-test.run' in cmd else 'driver'
            else:
                label = 'browser' if cmd[0] == 'node' else cmd[-1]
            self.calls.append(label)
            if label == 'preflight':
                if label in failures:
                    raise subprocess.CalledProcessError(1, cmd)
                return subprocess.CompletedProcess(cmd, 0)
            env = kw['env']
            run = env['KQ_TEST_ID']
            self.assertEqual('r2', env['KQ_BROWSER_STORE'])
            self.assertEqual('storage-' + run, env['KQ_BROWSER_PREFIX'])
            if 'input' in kw:
                self.assertEqual(self.spec.read_bytes(), kw['input'])
                if label == 'driver':
                    self.assertEqual(cmd[-1], run)
                case = 'r2.prefix.clean' if label == 'check' else 'r2.cleanup.empty'
                output = b'ignored\n' + json.dumps(dict(case=case, ok=True, at='offline')).encode() + b'\n'
                if label in failures:
                    raise subprocess.TimeoutExpired(cmd, 300, output=output + b'{"at":')
                return subprocess.CompletedProcess(cmd, 0, stdout=output)
            if label in failures:
                raise subprocess.CalledProcessError(1, cmd, stderr=b'offline-placeholder-secret')
            log = self.out / f'storage-{run}-{label}.jsonl'
            log.write_text(json.dumps(dict(case='offline.' + label, ok=True)) + '\n')
            return subprocess.CompletedProcess(cmd, 0)

        with patch('subprocess.run', side_effect=call):
            self.script('run-r2.py', self.spec, self.out, '--browser', '--driver', sys.executable, '--cortex', sys.executable)

    def test_complete_order(self):
        self.run_wrapper()
        self.assertEqual(self.calls, ['preflight', 'driver', 'cortex', 'prepare', 'browser', 'vfs', 'archive', 'clean', 'check'])
        self.assertTrue(all(self.evidence().values()))

    def test_missing_browser_prevents_writes(self):
        with self.assertRaises(SystemExit) as exc:
            self.run_wrapper({'preflight'})
        self.assertEqual(exc.exception.code, 2)
        self.assertEqual(self.calls, ['preflight'])

    def test_invalid_credential_type_prevents_writes(self):
        spec = json.loads(self.spec.read_text())
        spec['r2']['access_key_id'] = 1
        self.spec.write_text(json.dumps(spec))
        with self.assertRaises(SystemExit) as exc:
            self.run_wrapper()
        self.assertEqual(exc.exception.code, 2)
        self.assertEqual(self.calls, [])

    def test_public_session_file_prevents_writes(self):
        Path(os.environ['KQ_SESSION_FILE']).chmod(0o644)
        with self.assertRaises(SystemExit) as exc:
            self.run_wrapper()
        self.assertEqual(exc.exception.code, 2)
        self.assertEqual(self.calls, [])

    def test_independent_failures_do_not_skip_cleanup(self):
        with self.assertRaises(SystemExit) as exc:
            self.run_wrapper({'driver', 'cortex', 'browser', 'clean'})
        self.assertEqual(exc.exception.code, 1)
        self.assertEqual(self.calls[-4:], ['vfs', 'archive', 'clean', 'check'])
        evidence = self.evidence()
        self.assertEqual({case for case, passed in evidence.items() if not passed},
                         {'runner.driver', 'runner.cortex', 'runner.browser', 'runner.clean'})
        self.assertTrue(evidence['r2.cleanup.empty'])  # partial stdout survived timeout
        self.assertTrue(evidence['r2.prefix.clean'])

    def test_failed_registration_does_not_skip_prefix_check(self):
        with self.assertRaises(SystemExit):
            self.run_wrapper({'prepare'})
        self.assertEqual(self.calls[-3:], ['prepare', 'clean', 'check'])
        self.assertFalse(self.evidence()['runner.prepare'])

    def run_rpc(self, stage, initial='', title=TITLE, failures=()):
        binding = initial
        storages = [{'uri': BINDING, 'title': title}]
        uploads = []

        def reply(result):
            raw = json.dumps(result).encode()
            response = io.BytesIO(raw)
            response.status = 200
            response.headers = {}
            return response

        def handle(request, timeout):
            nonlocal binding
            if request.full_url.startswith('http://127.0.0.1:1/vfs/upload?'):
                key = str(len(uploads))
                uploads.append(key)
                return reply({'asset_id': key, 'vfs_uri': 'vfs://asset/uploads/' + key + '/stub'})
            self.assertEqual(request.full_url, 'http://127.0.0.1:1/rpc')
            req = json.loads(request.data)
            op, params = req['method'], req['params']
            if op == 'console.infra.status':
                result = dict(can_manage=True, object_storages=storages, asset_backend={
                    'mode': 'cloud' if binding else 'local', 'storage_uri': binding})
            elif op == 'console.infra.asset_switch':
                binding = params.get('storage_uri', '')
                self.calls.append(params['mode'])
                if params['mode'] in failures:
                    raise TimeoutError('switch timed out after applying')
                result = dict(mode=params['mode'], storage_uri=binding)
            elif op == 'resource.delete':
                self.assertEqual(params['uri'], BINDING)
                self.assertNotEqual(binding, BINDING)
                self.calls.append('unregister')
                storages.clear()
                result = dict(deleted=True)
            elif op == 'console.catalog.remove':
                removal = 'remove-' + params['uri'].split('/')[4]
                self.calls.append(removal)
                if removal in failures:
                    raise TimeoutError('removal timed out')
                result = dict(ok=True)
            else:
                raise RuntimeError('unexpected offline operation')
            return reply({'result': result})

        with patch('urllib.request.urlopen', side_effect=handle):
            self.script('live.py', stage)

    def test_switch_response_lost(self):
        with self.assertRaises(TimeoutError):
            self.run_rpc('archive', failures={'cloud'})
        self.assertEqual(self.calls, ['cloud', 'local'])
        self.assertTrue(self.evidence()['r2.local'])

    def test_archive_cleanup_continues(self):
        with self.assertRaises(TimeoutError):
            self.run_rpc('archive', failures={'local', 'remove-0'})
        self.assertEqual(self.calls, ['cloud', 'local', 'remove-0', 'remove-1'])
        self.assertFalse(self.evidence()['r2.remove.0'])
        self.assertTrue(self.evidence()['r2.remove.1'])

    def test_cleanup_recovers_own_mount(self):
        self.run_rpc('clean', initial=BINDING)
        self.assertEqual(self.calls, ['local', 'unregister'])
        self.assertTrue(self.evidence()['cleanup'])

    def test_cleanup_does_not_switch_another_mount(self):
        self.run_rpc('clean', initial='vault://data/storage/unrelated')
        self.assertEqual(self.calls, ['unregister'])

    def test_cleanup_rejects_another_title(self):
        with self.assertRaises(AssertionError):
            self.run_rpc('clean', initial=BINDING, title='unrelated')
        self.assertEqual(self.calls, [])


if __name__ == '__main__':
    unittest.main()
