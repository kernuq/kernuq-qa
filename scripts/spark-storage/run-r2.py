"""Replay the R2 checks against a disposable Kernuq instance and a QA bucket."""
import argparse
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path
from urllib.parse import urlsplit

here = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('stores', type=Path, help='0600 JSON with a single r2 objectStorageSpec')
parser.add_argument('out', type=Path, help='trace directory for a fresh batch')
parser.add_argument('--driver', type=Path, help='optional compiled QA object-store driver')
parser.add_argument('--cortex', type=Path, help='optional compiled QA Cortex test')
parser.add_argument('--browser', action='store_true', help='run the Playwright browser checks')
args = parser.parse_args()
os.umask(0o077)
if not __debug__:
    parser.error('Use Python without optimization so safety checks are active')
if args.stores.stat().st_mode & 0o077:
    parser.error('The credential file must be private to its owner')
conf = json.loads(args.stores.read_text())
if not isinstance(conf, dict) or list(conf) != ['r2'] or not isinstance(conf['r2'], dict):
    parser.error('Use one r2 storage definition')
r2 = conf['r2']
if not all(isinstance(r2.get(key), str) and r2[key].strip()
           for key in ('endpoint', 'bucket', 'access_key_id', 'secret_access_key')):
    parser.error('Provide an R2 endpoint, bucket and nonempty S3 credentials')
endpoint = urlsplit(r2.get('endpoint', ''))
if (r2.get('provider') != 'cloudflare_r2' or r2.get('region', 'auto') != 'auto'
        or r2.get('use_ssl', True) is not True or endpoint.scheme != 'https'
        or endpoint.path not in ('', '/') or endpoint.query or endpoint.fragment
        or not isinstance(r2.get('path_style', True), bool)
        or not re.fullmatch(r'[a-f0-9]{32}(?:\.(?:eu|fedramp))?\.r2\.cloudflarestorage\.com', endpoint.netloc)):
    parser.error('Expected an R2 S3 account endpoint, region auto, QA bucket and S3 credentials')
base = os.environ.get('KQ_QA_URL', '')
if not re.fullmatch(r'http://127\.0\.0\.1:[0-9]+', base) or base != os.environ.get('KQ_DISPOSABLE_URL'):
    parser.error('Set KQ_QA_URL and KQ_DISPOSABLE_URL to the same isolated loopback instance')
token = Path(os.environ.get('KQ_SESSION_FILE', ''))
if not token.is_file() or token.stat().st_mode & 0o077 or not token.read_text().strip():
    parser.error('The session file must be nonempty and private to its owner')
for binary in (args.driver, args.cortex):
    if binary and not (binary.is_file() and os.access(binary, os.X_OK)):
        parser.error('Each requested helper must be an executable file')
if args.browser:
    try:
        subprocess.run(['node', str(here / 'browser.cjs'), '--preflight'],
                       capture_output=True, check=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        parser.error('Browser preflight failed. Install Node and Chrome, and set NODE_PATH to the trusted node_modules containing playwright.')
run = 'kqqa-r2-' + uuid.uuid4().hex[:14]
args.out.mkdir(parents=True, exist_ok=True)
(args.out.parent / 'screenshots').mkdir(exist_ok=True)
env = dict(os.environ, KQ_STORES=str(args.stores.resolve()), KQ_OUT=str(args.out.resolve()),
           KQ_TEST_ID=run, KQ_BROWSER_PREFIX='storage-' + run, KQ_BROWSER_STORE='r2')
for mode in ('KQ_NATIVE_ONLY', 'KQ_VERIFY_EMPTY'):
    env.pop(mode, None)
print(run, flush=True)
stage_errors = []

def stage(label, action):
    try:
        action()
        return True
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError) as exc:
        # Raw child streams may contain credentials or signed URLs.
        stage_errors.append(dict(case='runner.' + label, ok=False, error=type(exc).__name__))
        return False

def executable(label, command, **overrides):
    try:
        result = subprocess.run(command, input=args.stores.read_bytes(), capture_output=True,
                                env=dict(env, **overrides), timeout=300)
        output = result.stdout
        code = result.returncode
    except subprocess.TimeoutExpired as exc:
        output = exc.stdout or b''
        code = None
    rows = []
    for line in output.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if (isinstance(row, dict) and 'at' in row and isinstance(row.get('ok'), bool)
                and re.fullmatch(r'r2\.[a-zA-Z0-9._-]+', str(row.get('case')))
                and not row.keys() - {'case', 'at', 'ok', 'error', 'cause'}
                and all(secret.encode() not in line for secret in (r2['access_key_id'], r2['secret_access_key']))):
            rows.append(row)
    with (args.out / f'storage-{run}-{label}.jsonl').open('x') as trace:
        for row in rows:
            print(json.dumps(row), file=trace)
    if code is None:
        raise subprocess.TimeoutExpired(command, 300)
    expected = 'r2.prefix.clean' if label == 'check' else 'r2.cleanup.empty'
    if code or not any(row['case'] == expected for row in rows):
        raise RuntimeError(label + ' did not complete')

def rpc(stage):
    subprocess.run([sys.executable, str(here / 'live.py'), stage], check=True, env=env, timeout=600)
    if not (args.out / f'storage-{run}-{stage}.jsonl').stat().st_size:
        raise RuntimeError('Missing RPC trace')

def browser():
    subprocess.run(['node', str(here / 'browser.cjs')], check=True, env=env, timeout=600)
    if not (args.out / f'storage-{run}-browser.jsonl').stat().st_size:
        raise RuntimeError('Missing browser trace')

started = False
try:
    if args.driver:
        stage('driver', lambda: executable('driver', [str(args.driver.resolve()), run]))
    if args.cortex:
        stage('cortex', lambda: executable('cortex', [str(args.cortex.resolve()), '-test.run', '^TestSparkCloudTools$', '-test.timeout', '4m']))
    started = True
    if stage('prepare', lambda: rpc('prepare')):
        if args.browser:
            stage('browser', browser)
        stage('vfs', lambda: rpc('vfs'))
        stage('archive', lambda: rpc('archive'))
finally:
    try:
        if started:
            stage('clean', lambda: rpc('clean'))
    finally:
        if args.driver:
            stage('check', lambda: executable('check', [str(args.driver.resolve()), run], KQ_VERIFY_EMPTY='1'))
        if stage_errors:
            with (args.out / f'storage-{run}-stages.jsonl').open('x') as trace:
                for row in stage_errors:
                    print(json.dumps(row), file=trace)
rows = [json.loads(line) for file in args.out.glob(f'storage-{run}-*.jsonl')
        for line in file.read_text().splitlines()]
failed = [row['case'] for row in rows if not row.get('ok')]
print('Checks', len(rows), 'failed', len(failed))
if failed:
    print(*failed)
    sys.exit(1)
