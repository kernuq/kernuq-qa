"""Read-only SDK verification of one Spark MP4, before and after browser removal."""
import hashlib
import json
import logging
import os
import re
import sys
from contextlib import closing, contextmanager
from pathlib import Path


STORE = os.environ.get('KQ_BROWSER_STORE', 'r2')
SERVICES = {
    'qns3': ('qiniu', 'cn-south-1', 's3.cn-south-1.qiniucs.com'),
    'oss': ('aliyun_oss', 'cn-shenzhen', 'oss-cn-shenzhen.aliyuncs.com'),
    'cos': ('tencent_cos', 'ap-guangzhou', 'cos.ap-guangzhou.myqcloud.com'),
}
PART = 32768


def quoted(tag):
    assert tag
    value = tag.strip('"')
    assert value and '"' not in value and '\r' not in value and '\n' not in value
    return '"' + value + '"'


def s3_reader(cfg, base, key, deleted):
    import boto3
    from botocore.config import Config
    from botocore.exceptions import ClientError

    s3 = boto3.client('s3', endpoint_url=cfg['endpoint'], region_name=cfg['region'],
                      aws_access_key_id=cfg['access_key_id'], aws_secret_access_key=cfg['secret_access_key'],
                      config=Config(signature_version='s3v4', connect_timeout=15, read_timeout=75,
                                    s3={'addressing_style': 'path' if STORE == 'r2' else 'virtual'}))
    params = dict(Bucket=cfg['bucket'], Key=key)
    listing = s3.list_objects_v2(Bucket=cfg['bucket'], Prefix=base, MaxKeys=5)
    assert not listing['IsTruncated']
    assert [x['Key'] for x in listing.get('Contents', [])] == ([] if deleted else [key])
    try:
        head = s3.head_object(**params)
    except ClientError as exc:
        assert deleted and exc.response['ResponseMetadata']['HTTPStatusCode'] == 404
        assert exc.response['Error']['Code'] in ('404', 'NoSuchKey', 'NotFound', 'NoSuchObject')
        return None
    assert not deleted and head['ResponseMetadata']['HTTPStatusCode'] == 200

    @contextmanager
    def read(start=None):
        kwargs = {} if start is None else {'Range': f'bytes={start}-{start+PART-1}'}
        obj = s3.get_object(**params, IfMatch=quoted(head['ETag']), **kwargs)
        with closing(obj['Body']) as stream:
            yield obj['ResponseMetadata']['HTTPStatusCode'], obj.get('ContentRange'), stream

    return head['ContentLength'], read


def oss_reader(cfg, base, key, deleted):
    import oss2

    client = oss2.Bucket(oss2.AuthV4(cfg['access_key_id'], cfg['secret_access_key']),
                         cfg['endpoint'], cfg['bucket'], region=cfg['region'], connect_timeout=75)
    listing = client.list_objects(prefix=base, max_keys=5)
    assert not listing.is_truncated
    assert [x.key for x in listing.object_list] == ([] if deleted else [key])
    try:
        head = client.head_object(key)
    except oss2.exceptions.ServerError as exc:
        assert deleted and exc.status == 404
        return None
    assert not deleted and head.status == 200

    @contextmanager
    def read(start=None):
        interval = None if start is None else (start, start + PART - 1)
        obj = client.get_object(key, byte_range=interval, headers={'If-Match': quoted(head.etag)})
        with closing(obj.resp.response):
            yield obj.status, obj.content_range, obj

    return head.content_length, read


def cos_reader(cfg, base, key, deleted):
    from qcloud_cos import CosConfig, CosS3Client
    from qcloud_cos.cos_exception import CosServiceError

    client = CosS3Client(CosConfig(Region=cfg['region'], SecretId=cfg['access_key_id'],
                                   SecretKey=cfg['secret_access_key'], Scheme='https', Timeout=75))
    params = dict(Bucket=cfg['bucket'], Key=key)
    listing = client.list_objects(Bucket=cfg['bucket'], Prefix=base, MaxKeys=5)
    assert str(listing['IsTruncated']).lower() == 'false'
    assert [x['Key'] for x in listing.get('Contents') or []] == ([] if deleted else [key])
    try:
        head = client.head_object(**params)
    except CosServiceError as exc:
        assert deleted and int(exc.get_status_code()) == 404
        return None
    assert not deleted
    headers = {k.lower(): v for k, v in head.items()}

    @contextmanager
    def read(start=None):
        kwargs = {} if start is None else {'Range': f'bytes={start}-{start+PART-1}'}
        obj = client.get_object(**params, IfMatch=quoted(headers['etag']), **kwargs)
        with closing(obj['Body'].get_raw_stream()) as stream:
            yield stream.status, stream.headers.get('Content-Range'), stream

    return int(headers['content-length']), read


def verify():
    identity, prefix = os.environ['KQ_TEST_ID'], os.environ['KQ_BROWSER_PREFIX']
    stores, video = (Path(os.environ[name]) for name in ('KQ_STORES', 'KQ_VIDEO_FILE'))
    gate = Path(os.environ['KQ_VIDEO_GATE'])
    deleted = sys.argv[1:] == ['deleted']
    assert sys.argv[1:] in ([], ['deleted'])
    assert STORE == 'r2' or STORE in SERVICES
    assert re.fullmatch('kqqa-' + STORE + '-[a-f0-9]{14}', identity) and re.fullmatch('storage-[a-z0-9-]+', prefix)
    assert not stores.is_symlink() and stores.is_file() and not stores.stat().st_mode & 0o077 and gate.is_absolute()
    assert not video.is_symlink() and video.is_file() and video.suffix.lower() == '.mp4'
    defs = json.loads(stores.read_text())
    assert set(defs) == {STORE}
    cfg = defs[STORE]
    base = 'kernuq-qa/' + identity + '-' + STORE + '/'
    assert cfg.get('key_prefix', base) == base
    assert cfg['path_style'] is (STORE == 'r2') and cfg['use_ssl'] is True
    if STORE == 'r2':
        assert cfg['provider'] == 'cloudflare_r2' and cfg['region'] == 'auto'
        assert re.fullmatch(r'https://[a-f0-9]{32}(?:\.(?:eu|fedramp))?\.r2\.cloudflarestorage\.com/?', cfg['endpoint'])
    else:
        provider, region, host = SERVICES[STORE]
        assert cfg['provider'] == provider and cfg['region'] == region
        endpoint = cfg['endpoint'].removeprefix('https://').rstrip('/')
        assert endpoint == host or (STORE == 'qns3' and endpoint == 's3-cn-south-1.qiniucs.com')
        cfg['endpoint'] = 'https://' + endpoint
    trace = Path(os.environ['KQ_OUT']) / (prefix + '-video.jsonl')
    row, = [r for r in map(json.loads, trace.read_text().splitlines()) if r['case'] == f'ui.{STORE}.video.upload-cloud']
    assert row['ok'] is True and re.fullmatch('KQ-' + STORE.upper() + r'-[0-9a-f]{14}\.mp4', row['alias'])
    assert re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', row['asset_id'])
    path = 'uploads/' + row['asset_id'] + '/' + row['alias']
    assert row['uri'] == 'vfs://asset/' + path
    key = base + 'asset/' + path
    reader = {'oss': oss_reader, 'cos': cos_reader}.get(STORE, s3_reader)
    result = reader(cfg, base, key, deleted)
    if deleted:
        assert result is None
        emit('removed', http=404, remaining=0)
        return
    size, read = result
    n = video.stat().st_size
    assert size == row['bytes'] == n and n >= PART * 2
    emit('head', size=n, objects=1)
    with video.open('rb') as f:
        for start in [0, n // 2, n - PART]:
            f.seek(start)
            with read(start) as (status, content_range, stream):
                assert status == 206 and content_range == f'bytes {start}-{start+PART-1}/{n}'
                assert stream.read() == f.read(PART)
            emit('range', start=start, size=PART, http=206)
        digest = hashlib.sha256()
        f.seek(0)
        with read() as (status, _, stream):
            assert status == 200
            while chunk := stream.read(1024*1024):
                assert chunk == f.read(len(chunk))
                digest.update(chunk)
            assert not f.read(1) and digest.hexdigest() == row['sha256']
        emit('exact', sha256=digest.hexdigest(), size=n)
    with gate.open('x') as f:
        f.write('checked\n')


def emit(label, **data):
    print(json.dumps(dict(case=STORE + '.video.' + label, ok=True, **data)), flush=True)


if __name__ == '__main__':
    if not __debug__:
        sys.exit(2)
    logging.disable(logging.CRITICAL)
    try:
        verify()
    except Exception as exc:
        name = STORE if STORE in ('r2', *SERVICES) else 'unknown'
        print(json.dumps(dict(case=name + '.video.sdk', ok=False, cause=type(exc).__name__)))
        sys.exit(1)
