"""Offline verification of a three-cloud MP4 batch. Never opens media or credentials."""
import argparse
import json
import math
import re
import struct
import sys
from itertools import product
from pathlib import Path


STORES = ('qns3', 'oss', 'cos')
SAMPLES = ('demo', 'series')
SHELLS = ('webos', 'classic')
STEM = re.compile(r'storage-kqqa-(qns3|oss|cos)-([0-9a-f]{14})-(demo|series)-(webos|classic)-(video|sdk)\.jsonl')
SHA = re.compile('[a-f0-9]{64}')
UI = ('input precheck backend upload-cloud asset-index files uploaded-card metadata first-frame '
      'seek media-range tail-range download gate-wait gate confirm delete removed restored').split()
SDK = 'head range range range exact removed'.split()
SHOTS = {'uploaded-card': 'uploaded', 'seek': 'seek', 'confirm': 'confirm'}


class Invalid(Exception):
    pass


def require(valid, msg):
    if not valid:
        raise Invalid(msg)


def fields(row, **expected):
    for key, value in expected.items():
        require(type(row.get(key)) is type(value) and row[key] == value, 'invalid ' + key)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), 'duplicate field')
    return result


def records(path, cases):
    require(not path.is_symlink() and path.is_file(), 'missing regular trace ' + path.name)
    lines = path.read_text(encoding='utf-8').splitlines()
    require(len(lines) == len(cases), f'{path.name} needs {len(cases)} rows')
    rows = []
    for i, (line, case) in enumerate(zip(lines, cases), 1):
        row = json.loads(line, object_pairs_hook=unique)
        require(isinstance(row, dict) and row.get('case') == case and row.get('ok') is True,
                f'{path.name} row {i} must pass {case}')
        rows.append(row)
    return rows


def source(traces, sample):
    name = f'sample-{sample}.mp4'
    row, = records(traces / (name + '.jsonl'), ['video.source'])
    fields(row, file=name)
    stream = row['streams'][0]
    fmt = row['format']
    size, duration = int(fmt['size']), float(fmt['duration'])
    require(SHA.fullmatch(row['sha256']) and size >= 65536 and math.isfinite(duration) and duration > 0,
            'invalid source size, duration or digest')
    require('mp4' in fmt['format_name'].split(',') and stream['width'] > 0 and stream['height'] > 0,
            'invalid video format or dimensions')
    return size, row['sha256'], duration, stream['width'], stream['height']


def png(path):
    require(not path.is_symlink() and path.is_file(), 'missing screenshot ' + path.name)
    with path.open('rb') as f:
        head = f.read(24)
        require(len(head) == 24 and head[:16] == b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
                and min(struct.unpack('>II', head[16:])) > 0, 'invalid PNG header ' + path.name)
        f.seek(-12, 2)
        require(f.read() == b'\x00\x00\x00\x00IEND\xaeB\x60\x82', 'truncated PNG ' + path.name)


def playback(ui, source_info):
    size, _, duration, width, height = source_info
    meta, first, seek = (ui[k] for k in ('metadata', 'first-frame', 'seek'))
    for row in (meta, first, seek):
        fields(row, muted=True, width=width, height=height)
    length = meta['duration']
    require(abs(length - duration) < 0.25, 'metadata duration differs from source')
    require(first['target'] == 0 and 0 <= first['media_time'] < length * 0.5
            and 0 < first['presented'] < seek['presented'] and 0 < first['decoded'] <= seek['decoded'],
            'missing first frame or advancing frame counters')
    require(abs(seek['target'] - length * 0.76) < 0.001 and length * 0.60 <= seek['media_time'] <= length,
            'missing late seek')
    ranges = ui['media-range']['ranges']
    require(isinstance(ranges, list) and ranges, 'missing media ranges')
    for item in ranges:
        fields(item, http=206, total=size)
        start, end = item['start'], item['end']
        require(type(start) is int and type(end) is int and 0 <= start <= end < size, 'invalid media interval')
        request = re.fullmatch(r'bytes=(\d+)-(\d*)', item['range'])
        require(request and int(request[1]) == start and end == min(int(request[2] or size - 1), size - 1),
                'media request and response disagree')
    tail = ui['tail-range']
    fields(tail, http=206, start=size - 65536, end=size - 1, bytes=65536)
    require(SHA.fullmatch(tail['sha256']), 'invalid tail digest')
    return tail['sha256']


def verify_group(root, store, shell, stem, source_info):
    size, digest, *_ = source_info
    traces = root / 'traces'
    rows = records(traces / (stem + '-video.jsonl'), [f'ui.{store}.video.{k}' for k in UI])
    ui = dict(zip(UI, rows))
    for label, row in ui.items():
        fields(row, shell=shell)
        if label in SHOTS:
            name = stem + '-' + SHOTS[label] + '.png'
            fields(row, evidence=name)
            png(root / 'screenshots' / name)
        else:
            require('evidence' not in row, 'unexpected screenshot reference')
    identity = stem.removeprefix('storage-').rsplit('-', 2)[0]
    fields(ui['backend'], storage_uri=f'vault://data/storage/{identity}-{store}')
    upload = ui['upload-cloud']
    aid, alias = upload['asset_id'], upload['alias']
    require(re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', aid), 'invalid asset ID')
    require(re.fullmatch('KQ-' + store.upper() + r'-[0-9a-f]{14}\.mp4', alias), 'invalid alias')
    fields(ui['input'], alias=alias)
    fields(upload, uri=f'vfs://asset/uploads/{aid}/{alias}', http=200)
    require(upload['source'] == 'upload-response' or
            (upload['source'] == 'asset.query' and upload.get('asset_query_trace_id')), 'missing upload receipt')
    for label in ('asset-index', 'files', 'gate-wait', 'gate', 'removed'):
        fields(ui[label], asset_id=aid)
    for label in ('input', 'upload-cloud', 'asset-index', 'download'):
        fields(ui[label], bytes=size, sha256=digest)
    fields(ui['download'], http=200, source='fetch')
    fields(ui['removed'], http=404)
    tail = playback(ui, source_info)
    head, *ranges, exact, removed = records(traces / (stem + '-sdk.jsonl'), [f'{store}.video.{k}' for k in SDK])
    fields(head, size=size, objects=1)
    for row, start in zip(ranges, (0, size // 2, size - 32768)):
        fields(row, start=start, size=32768, http=206)
    fields(exact, size=size, sha256=digest)
    fields(removed, http=404, remaining=0)
    return aid, alias, tail


def verify(root):
    traces = root / 'traces'
    for folder in (traces, root / 'screenshots'):
        require(not folder.is_symlink() and folder.is_dir(), 'missing directory ' + folder.name)
    samples = {sample: source(traces, sample) for sample in SAMPLES}
    require(len({info[1] for info in samples.values()}) == len(samples), 'samples must be distinct')
    pairs = {}
    for path in traces.iterdir():
        match = STEM.fullmatch(path.name)
        if not match:
            continue
        store, _, sample, shell, kind = match.groups()
        pair = pairs.setdefault((store, sample, shell), {})
        require(kind not in pair, f'duplicate {store}/{sample}/{shell}/{kind}')
        pair[kind] = path.name.rsplit('-', 1)[0]
    assets, aliases, tails = set(), set(), {}
    for group in product(STORES, SAMPLES, SHELLS):
        store, sample, shell = group
        pair = pairs.get(group, {})
        require(len(pair) == 2 and pair['sdk'] == pair['video'], 'missing or mismatched pair ' + '/'.join(group))
        try:
            aid, alias, tail = verify_group(root, store, shell, pair['video'], samples[sample])
            require(aid not in assets and alias not in aliases, 'duplicate asset or alias')
            require(tails.setdefault(sample, tail) == tail, 'tail digest disagrees across runs')
        except (Invalid, KeyError, ValueError, TypeError, IndexError, OSError, OverflowError) as exc:
            reason = str(exc) if isinstance(exc, Invalid) else type(exc).__name__
            raise Invalid('/'.join(group) + ' ' + reason) from None
        assets.add(aid)
        aliases.add(alias)
    return dict(ok=True, groups=len(pairs), browser=len(UI)*len(pairs), sdk=len(SDK)*len(pairs),
                screenshots=len(SHOTS)*len(pairs), samples=len(samples))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    try:
        print(json.dumps(verify(parser.parse_args().run)))
    except (Invalid, KeyError, ValueError, TypeError, IndexError, OSError, OverflowError) as exc:
        print(json.dumps(dict(ok=False, error=str(exc) if isinstance(exc, Invalid) else type(exc).__name__)),
              file=sys.stderr)
        sys.exit(1)
