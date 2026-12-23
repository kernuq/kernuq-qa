"""Replay one Qiniu S3, Aliyun OSS or Tencent COS run on a disposable Kernuq instance."""
import argparse
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

here = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('stores', type=Path, help='0600 JSON with a single qns3, oss or cos objectStorageSpec')
parser.add_argument('out', type=Path, help='trace directory for a fresh batch')
parser.add_argument('--driver', type=Path, help='optional compiled QA object-store driver')
parser.add_argument('--cortex', type=Path, help='optional compiled QA Cortex test')
parser.add_argument('--browser', action='store_true', help='run the Playwright browser checks')
args = parser.parse_args()
os.umask(0o077)
if not __debug__:
    parser.error('Use Python without optimization so safety checks are active')
providers = {
    'qns3': ('qiniu', ('s3-{region}.qiniucs.com', 's3.{region}.qiniucs.com')),
    'oss': ('aliyun_oss', ('oss-{region}.aliyuncs.com',)),
    'cos': ('tencent_cos', ('cos.{region}.myqcloud.com',)),
}


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        parser.error('Duplicate configuration fields')
    return result


if not args.stores.is_file() or args.stores.stat().st_mode & 0o077:
    parser.error('The credential file must be private to its owner')
try:
    raw = args.stores.read_bytes()
    conf = json.loads(raw, object_pairs_hook=unique)
except (ValueError, OSError):
    parser.error('Cannot read the private single-store JSON')
if not isinstance(conf, dict) or len(conf) != 1:
    parser.error('Use exactly one qns3, oss or cos storage definition')
alias, spec = next(iter(conf.items()))
if (alias not in providers or not isinstance(spec, dict)
        or os.environ.get('KQ_BROWSER_STORE', alias) != alias):
    parser.error('The single storage definition and KQ_BROWSER_STORE must agree')
if not all(isinstance(spec.get(key), str) and spec[key].strip()
           for key in ('endpoint', 'region', 'bucket', 'access_key_id', 'secret_access_key')):
    parser.error('Provide a region, endpoint, bucket and nonempty S3 credentials')
provider, hosts = providers[alias]
region = spec['region']
host = spec['endpoint'].removeprefix('https://').removesuffix('/')
if (spec.get('provider') != provider or spec.get('use_ssl', True) is not True
        or spec.get('path_style', False) is not False
        or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)+', region)
        or host not in {h.format(region=region) for h in hosts}):
    parser.error('Expected matching regional S3 service, TLS and virtual-host addressing')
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
run = 'kqqa-' + alias + '-' + uuid.uuid4().hex[:14]
args.out.mkdir(parents=True, exist_ok=True)
(args.out.parent / 'screenshots').mkdir(exist_ok=True)
env = dict(os.environ, KQ_STORES=str(args.stores.resolve()), KQ_OUT=str(args.out.resolve()),
           KQ_TEST_ID=run, KQ_BROWSER_PREFIX='storage-' + run, KQ_BROWSER_STORE=alias)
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
        result = subprocess.run(command, input=raw, capture_output=True,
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
                and re.fullmatch(rf'{alias}\.[a-zA-Z0-9._-]+', str(row.get('case')))
                and not row.keys() - {'case', 'at', 'ok', 'error', 'cause'}
                and all(secret.encode() not in line for secret in (spec['access_key_id'], spec['secret_access_key']))):
            rows.append(row)
    with (args.out / f'storage-{run}-{label}.jsonl').open('x') as trace:
        for row in rows:
            print(json.dumps(row), file=trace)
    if code is None:
        raise subprocess.TimeoutExpired(command, 300)
    expected = alias + ('.prefix.clean' if label == 'check' else '.cleanup.empty')
    if code or not any(row['case'] == expected for row in rows):
        raise RuntimeError(label + ' did not complete')

def rpc(stage):
    subprocess.run([sys.executable, str(here / 'live.py'), stage], check=True, capture_output=True, env=env, timeout=600)
    if not (args.out / f'storage-{run}-{stage}.jsonl').stat().st_size:
        raise RuntimeError('Missing RPC trace')

def browser():
    subprocess.run(['node', str(here / 'browser.cjs')], check=True, capture_output=True, env=env, timeout=600)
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
