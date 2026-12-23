"""Generate the offline three-provider report from six run-cloud batches and indexed extras."""
import hashlib
import json
import re
import runpy
from collections import Counter
from html import escape
from itertools import product
from pathlib import Path
from urllib.parse import quote

# Keep the sealed R2 script intact. Its case lists, stage counts and presentation
# are the contract shared by the two storage runners.
R2 = runpy.run_path(str(Path(__file__).with_name('report-r2.py')))
ROOT = R2['ROOT'].with_name('spark-1224-three-cloud')
STORES = {'qns3': '七牛云 S3', 'oss': '阿里云 OSS', 'cos': '腾讯云 COS'}
SHELLS = R2['SHELLS']
STAGES = R2['STAGES']
CASES = R2['expected_cases']()
link = R2['link']


def label(run):
    return STORES[run['store']] + ' · ' + SHELLS[run['shell']]


def validate_index(index):
    if not all(isinstance(index[k], str) and index[k].strip() for k in ('base', 'tree', 'build')):
        raise ValueError('缺少基线、源码树或构建版本')
    runs = index['runs']
    if (Counter((run['store'], run['shell']) for run in runs) != Counter(product(STORES, SHELLS))
            or len({run['id'] for run in runs}) != len(runs)
            or any(not re.fullmatch('kqqa-' + run['store'] + '-[a-f0-9]{14}', run['id']) for run in runs)):
        raise ValueError('每家云都需要一次 WebOS 和一次 Classic 记录，编号必须唯一且与云服务匹配')


def verify_stage(run, stage, rows):
    store = run['store']
    count = STAGES[stage][0]
    expected = [case.replace('r2.', store + '.', 1) for case in CASES[stage]]
    if len(expected) != count:
        raise ValueError('检查项定义与约定数量不符 ' + stage)
    # Signed GET/PUT may return different 2xx codes. Preserve the provider
    # prefix, operation and multiplicity of every check, including cleanup.
    codes = re.compile(r'^(' + store + r'\.url\.(?:GET|PUT)\.)2[0-9]{2}$')
    names = [codes.sub(r'\g<1>2xx', row['case']) for row in rows]
    passed = sum(row.get('ok') is True for row in rows)
    problems = []
    if Counter(names) != Counter(expected):
        problems.append('检查项缺失、重复或与提供商不符')
    if passed != len(rows):
        problems.append('存在未通过项')
    if stage == 'browser':
        events = {row['case']: row for row in rows}

        def event(name):
            return events.get('ui.' + store + '.' + name, {})

        if (event('backend').get('mode') != 'cloud'
                or event('backend').get('storage_uri') != f"vault://data/storage/{run['id']}-{store}"
                or event('preview').get('evidence') != f"storage-{run['id']}-opened.png"
                or event('download').get('browser_download_exact_text') is not True
                or event('removed').get('http') != 404):
            problems.append('资源绑定、预览图、下载内容或删除回执与本轮不符')
    return dict(expected=count, recorded=len(rows), passed=passed, problems=problems)


def summarize(root):
    files = R2['inventory'](root)
    index = json.loads(files['traces/index.json'].read_text(encoding='utf-8'))
    validate_index(index)
    groups = []

    def add(title, status, detail, names, photos, **fields):
        if status not in {'PASS', 'OBSERVED', 'CONTROL', 'FAIL', 'BLOCKED', 'PENDING'}:
            raise ValueError('未知检查状态')
        if not isinstance(names, list) or not names or not all(isinstance(v, str) for v in (title, detail)):
            raise ValueError('需要标题、说明和至少一份证据')
        evidence = ['traces/' + name for name in names]
        gallery = [dict(path='screenshots/' + name, caption=caption) for name, caption in photos]
        for path in evidence + [item['path'] for item in gallery]:
            if path not in files or files[path].stat().st_size == 0:
                raise ValueError('证据缺失或为空 ' + path)
        groups.append(dict(title=title, status=status, detail=detail, evidence=evidence, gallery=gallery,
                           screenshot=gallery[0]['path'] if gallery else None, **fields))

    for run in index['runs']:
        prefix = 'storage-' + run['id'] + '-'
        if 'traces/' + prefix + 'stages.jsonl' in files:
            raise ValueError('执行器记录了阶段错误 ' + run['id'])
        for stage, (count, title, note) in STAGES.items():
            name = prefix + stage + '.jsonl'
            lines = files['traces/' + name].read_text(encoding='utf-8').splitlines()
            result = verify_stage(run, stage, [json.loads(line) for line in lines])
            status = 'FAIL' if result['problems'] else 'PASS'
            detail = f"{result['passed']} / {count}　" + note.replace('R2', STORES[run['store']])
            if result['problems']:
                detail += f'实际记录 {len(lines)} 项。' + '。'.join(result['problems']) + '。'
            photos = []
            if stage == 'browser':
                for key, caption in R2['PHOTOS'].items():
                    suffix = run['store'] if key == 'r2' else key
                    photos.append((prefix + suffix + '.png', caption))
            add(label(run) + ' · ' + title.removeprefix('R2 '), status, detail, [name], photos,
                run=run['id'], stage=stage, **result)

    for extra in index['extra']:
        photos = [(extra['photo'], extra['title'])] if extra.get('photo') else []
        add(extra['title'], extra['status'], extra['detail'], extra['evidence'], photos)
        # Historical failures may be retained as controls, but cannot back a passing claim.
        group = groups[-1]
        for path in group['evidence']:
            if group['status'] == 'PASS' and path.endswith('.jsonl'):
                records = [json.loads(line) for line in files[path].read_text(encoding='utf-8').splitlines() if line.strip()]
                if not records or any('ok' in row and row['ok'] is not True for row in records):
                    group['status'] = 'FAIL'
                    group['detail'] += ' 专项证据为空或包含未通过的检查。'
    # Show the indexed MP4 checks before the longer stage-by-stage evidence.
    groups.sort(key=lambda group: 'run' in group)
    state = 'INCOMPLETE' if any(g['status'] in ('FAIL', 'PENDING', 'BLOCKED') for g in groups) else 'PASS'
    digests = [dict(path=name, sha256=hashlib.sha256(file.read_bytes()).hexdigest()) for name, file in files.items()]
    images = sum(name.startswith('screenshots/') for name in files)
    return dict(run_id=root.name, phase='三家云存储 · 双界面与专项复测', status=state,
                build=index['build'], base=index['base'], tree=index['tree'], runs=index['runs'],
                groups=groups, screenshots=images, traces=len(files) - images, files=digests)


def render(data):
    phase = escape(data['phase'])
    groups = data['groups']
    status = data['status']
    page = ['<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width,initial-scale=1">',
            f'<title>Kernuq · {phase}</title><style>{R2["CSS"]}</style></head><body><main>',
            '<small>KERNUQ QA　/　DGX SPARK　/　2026-12-24</small><h1>云存储与 Cortex</h1>',
            f'<strong>{phase}</strong>',
            f'<p>基线 dev-film @ {escape(data["base"][:10])}　·　{data["screenshots"]} 张截图　·　'
            f'{data["traces"]} 份记录　·　{link("summary.json")}</p>',
            f'<p>部署版本 <code>{escape(data["build"])}</code><br>源码树 <code>{escape(data["tree"])}</code></p>',
            f'<nav><strong><b class="{status}">{status}</b>'
            + ('本轮三云检查通过' if status == 'PASS' else '本轮仍有未完成项') + '</strong>']
    for run in data['runs']:
        stages = [g for g in groups if g.get('run') == run['id']]
        result = '通过' if all(g['status'] == 'PASS' for g in stages) else '需核对'
        page.append(f'{label(run)}　{sum(g["passed"] for g in stages)} / '
                    f'{sum(g["expected"] for g in stages)} 项　{result}　<code>{escape(run["id"])}</code><br>')
    page += ['每轮覆盖 8 个阶段，检查点可涉及同一业务场景。专项证据单列，不计入六轮检查点。<br>',
             link('../../cases/spark-storage/lifecycle.md', '生命周期用例') + '　',
             link('../spark-1224-r2/report.html', 'Cloudflare R2 复测') + '　',
             link('../spark-1223-retest/report.html', '前轮全套复测') + '　',
             link('traces/index.json', '本轮清单') + '</nav>']
    for group in groups:
        status = group['status']
        page.append(f'<article><h2><b class="{status}">{status}</b>{escape(group["title"])}</h2>'
                    f'<p>{escape(group["detail"])}</p>')
        if group['gallery']:
            page.append('<div class="photos">')
            for item in group['gallery']:
                url, caption = quote(item['path']), escape(item['caption'])
                page.append(f'<a href="{url}"><img alt="{caption}" src="{url}"><span>{caption}</span></a>')
            page.append('</div>')
        page.append('<details><summary>查看证据</summary>' + ''.join(link(p) for p in group['evidence']) + '</details></article>')
    for title, folder in [('所有截图', 'screenshots/'), ('所有执行记录', 'traces/')]:
        page.append('<details><summary>' + title + '</summary>')
        page.extend(link(f['path']) for f in data['files'] if f['path'].startswith(folder))
        page.append('</details>')
    page.append('<footer>点击缩略图查看原图。summary.json 列出每份执行记录及截图的 SHA-256，供离线核对。</footer></main></body></html>')
    return '\n'.join(page) + '\n'


def main():
    data = summarize(ROOT)
    page = render(data)
    (ROOT / 'summary.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (ROOT / 'report.html').write_text(page, encoding='utf-8')
    print(data['run_id'], data['status'], data['screenshots'], '张截图', data['traces'], '份记录')
    if data['status'] != 'PASS':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
