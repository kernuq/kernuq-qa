"""Build the offline R2 evidence index from sanitized run-r2.py outputs."""
import hashlib
import json
import re
from collections import Counter
from html import escape
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2] / 'runs' / 'spark-1224-r2'
SHELLS = {'webos': 'WebOS 深色', 'classic': 'Classic 浅色'}
STAGES = {
    'driver': (42, 'R2 驱动与对象工具', '检查防覆盖写入、中文文件名、空文件、分段读取、预签名 GET 与 PUT、资产迁移和删除。'),
    'cortex': (107, 'Cortex 工具与附件', '用工具直接生成文本、DOCX、XLSX、PPTX 和 PDF，检查显式路径、写租约、附件去重、跨账号隔离、下载及删除后失效。'),
    'prepare': (5, '资源注册与探测', '核对 founder 管理能力、R2 注册与连通性、资源树凭据封存标记和备份列表。'),
    'browser': (7, '浏览器上传、预览与删除', '切换到 R2，上传带中文文件名的文本。核对预览中的创建者和 SHA-256、下载内容、删除后原地址的 404 响应及本地后端恢复。'),
    'vfs': (20, '两类 VFS 路径', '分别通过 vfs://oss/ 和 vfs://asset/ 上传，检查目标地址、目录、资产摘要、引用关系、文本和分段读取，再删除并核对失效。'),
    'archive': (9, '切回本地后访问云端归档', '上传空文件和二进制文件，切回本地后检查末尾 100 字节、越界范围和 ZIP 内两份文件的完整内容，移除测试文件。'),
    'clean': (2, '注销临时资源', '移除本批的云存储注册，检查资源清单和资产后端不再引用该绑定。'),
    'check': (3, '复查测试前缀', '重新初始化驱动并探测连接，核对本次运行使用的对象前缀为空。'),
}
PHOTOS = {
    'r2': '应用云端资产后端',
    'uploaded': '上传后列出文件',
    'opened': '打开预览并核对摘要',
    'confirm': '确认删除前的提示',
    'deleted': '删除后文件卡片消失',
}


def expected_cases():
    """Keep repeated cleanup checks and per-format operations separate."""
    check = 'driver ping prefix.clean'.split()
    driver = check + (
        'guard.absent guard.create guard.repeat guard.intact vfs.close vfs.stat vfs.content vfs.range '
        'vfs.unicode.write vfs.unicode.read vfs.empty.write vfs.empty.read vfs.spool.write vfs.spool.read '
        'tool.list tool.read tool.write tool.overwrite tool.put-guard tool.presign.GET url.GET.2xx '
        'tool.presign.PUT url.PUT.2xx url.PUT.content vfs.remove vfs.gone asset.seed asset.migration '
        'asset.migration.content asset.write asset.read asset.remove asset.cloud-gone'
    ).split() + ['cleanup.delete'] * 5 + ['cleanup.empty']
    cortex = 'mount save resolve prefix.clean cleanup.empty'.split()
    for kind in ('explicit', 'text', 'docx', 'xlsx', 'pptx', 'pdf'):
        ops = 'switch tool uri receipt cloud bytes link card foreign http download remove cloud.gone card.gone http.gone'.split()
        if kind == 'explicit':
            ops.extend(['lease.acquired', 'lease.blocked', 'lease.released'])
        ops.append('read' if kind in ('explicit', 'text') else 'format')
        if kind in ('docx', 'xlsx', 'pptx'):
            ops.append('preview')
        cortex.extend(kind + '.' + op for op in ops)
    vfs = ['switch', 'local']
    for mount in ('oss', 'asset'):
        vfs.extend(mount + '.' + op for op in
                   'target files asset-index lineage actual.read actual.raw actual.range remove gone'.split())
    archive = 'switch empty.upload binary.upload local suffix-after-switch range-invalid zip-after-switch remove.0 remove.1'.split()
    cases = {stage: ['r2.' + op for op in names] for stage, names in
             [('driver', driver), ('check', check), ('cortex', cortex), ('vfs', vfs), ('archive', archive)]}
    cases['prepare'] = 'founder.manage r2.register r2.probe r2.sealed r2.backup-list'.split()
    cases['clean'] = ['r2.unregister', 'cleanup']
    cases['browser'] = ['ui.r2.' + op for op in 'backend upload-cloud preview download delete removed restored'.split()]
    return cases


def verify_stage(stage, rows, expected, run_id):
    count = STAGES[stage][0]
    if len(expected) != count:
        raise ValueError('检查项定义与约定数量不符 ' + stage)
    passed = sum(row.get('ok') is True for row in rows)
    names = [re.sub(r'^(r2\.url\.(?:GET|PUT)\.)2\d\d$', r'\g<1>2xx', row['case']) for row in rows]
    problems = []
    if len(rows) != count or Counter(names) != Counter(expected):
        problems.append('检查项缺失、重复或名称不符')
    if passed != len(rows):
        problems.append('存在未通过项')
    if stage == 'browser':
        events = {r['case']: r for r in rows}
        backend = events.get('ui.r2.backend', {})
        if (backend.get('mode') != 'cloud' or backend.get('storage_uri') != 'vault://data/storage/' + run_id + '-r2'
                or events.get('ui.r2.preview', {}).get('evidence') != 'storage-' + run_id + '-opened.png'
                or events.get('ui.r2.download', {}).get('browser_download_exact_text') is not True
                or events.get('ui.r2.removed', {}).get('http') != 404):
            problems.append('资源绑定、截图引用、下载回执或删除状态与本轮不符')
    return dict(expected=count, recorded=len(rows), passed=passed, problems=problems)


def inventory(root):
    files = {}
    for folder in ('screenshots', 'traces'):
        directory = root / folder
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError(folder)
        for path in sorted(directory.rglob('*')):
            if path.is_symlink():
                raise ValueError('证据不能为符号链接')
            if path.is_file():
                files[path.relative_to(root).as_posix()] = path
    return files


def summarize(root):
    files = inventory(root)
    index = json.loads(files['traces/index.json'].read_text(encoding='utf-8'))
    runs = index['runs']
    if (len(runs) != 2 or {r['shell'] for r in runs} != set(SHELLS) or len({r['id'] for r in runs}) != 2
            or not all(re.fullmatch(r'kqqa-r2-[0-9a-f]{14}', r['id']) for r in runs)):
        raise ValueError('需要两个不同运行编号，分别对应 WebOS 和 Classic')
    if not all(isinstance(index[key], str) and index[key].strip() for key in ('build', 'base', 'tree')):
        raise ValueError('请核对构建、基线和源码树')
    groups = []
    cases = expected_cases()

    def add(title, status, detail, names, photos):
        if status not in {'PASS', 'CONTROL', 'OBSERVED', 'FAIL', 'PENDING', 'BLOCKED', 'SKIP', 'SKIPPED'}:
            raise ValueError('未知检查状态')
        if not isinstance(names, list) or not names or not all(isinstance(v, str) for v in (title, detail)):
            raise ValueError('需提供标题、说明与至少一份证据')
        evidence = ['traces/' + name for name in names]
        gallery = [dict(path='screenshots/' + name, caption=caption) for name, caption in photos]
        for path in evidence + [item['path'] for item in gallery]:
            if path not in files or files[path].stat().st_size == 0:
                raise ValueError('证据缺失或为空 ' + path)
        group = dict(title=title, status=status, detail=detail, evidence=evidence,
                     screenshot=gallery[0]['path'] if gallery else None, gallery=gallery)
        groups.append(group)
        return group

    for run in runs:
        prefix = 'storage-' + run['id'] + '-'
        if 'traces/' + prefix + 'stages.jsonl' in files:
            raise ValueError('官方执行器记录了阶段错误 ' + run['id'])
        for stage, (_, title, note) in STAGES.items():
            name = prefix + stage + '.jsonl'
            lines = files['traces/' + name].read_text(encoding='utf-8').splitlines()
            rows = [json.loads(line) for line in lines]
            result = verify_stage(stage, rows, cases[stage], run['id'])
            status = 'FAIL' if result['problems'] else 'PASS'
            detail = f"{result['passed']} / {result['expected']}　{note}"
            if result['problems']:
                detail += '实际记录 ' + str(len(rows)) + ' 项。' + '。'.join(result['problems']) + '。'
            photos = [(prefix + key + '.png', caption) for key, caption in PHOTOS.items()] if stage == 'browser' else []
            group = add(SHELLS[run['shell']] + ' · ' + title, status, detail, [name], photos)
            group.update(run=run['id'], stage=stage, **result)

    for extra in index['extra']:
        photos = [(extra['photo'], extra['title'])] if extra.get('photo') else []
        add(extra['title'], extra['status'], extra['detail'], extra['evidence'], photos)

    state = 'INCOMPLETE' if any(g['status'] in ('FAIL', 'PENDING', 'BLOCKED', 'SKIP', 'SKIPPED') for g in groups) else 'PASS'
    digests = [dict(path=name, sha256=hashlib.sha256(path.read_bytes()).hexdigest()) for name, path in files.items()]
    images = sum(name.startswith('screenshots/') for name in files)
    return dict(run_id=root.name, phase='Cloudflare R2 · 双界面与专项复测', status=state,
                build=index['build'], base=index['base'], tree=index['tree'], runs=runs, groups=groups,
                screenshots=images, traces=len(files) - images, files=digests)


CSS = """
*{box-sizing:border-box}
body{margin:0;background:#f5f6f7;color:#192735;font:16px/1.65 system-ui,sans-serif;overflow-wrap:anywhere}
main{margin:auto;max-width:1100px;padding:36px 5vw}
h1{font-size:clamp(26px,4vw,42px);margin:8px 0;letter-spacing:-.03em}
h2{font-size:19px;margin:0}small{letter-spacing:.09em}p{margin:8px 0 14px}
a{color:#145a9a}article{background:white;border:1px solid #dfe5e9;padding:20px;border-radius:12px;margin:14px 0}
img{display:block;width:100%;max-height:225px;object-fit:contain;object-position:center}
summary{cursor:pointer;color:#385770}
b{font-size:12px;border-radius:5px;padding:3px 7px;margin-right:6px;background:#edf2f7;color:#3a536a}
.PASS{background:#d7f4e5;color:#066548}.FAIL,.BLOCKED,.PENDING,.INCOMPLETE{background:#fee5d9;color:#992e08}
nav{margin:24px 0;padding:16px 18px;border:1px solid #dfe5e9;border-radius:12px;background:white}
nav strong{display:block;margin-bottom:4px}nav a{display:inline-block;margin-top:6px}
details a{display:block}footer{margin:26px 0;color:#496173}
.photos{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,255px),1fr));gap:16px;margin:16px 0}
.photos a{display:grid;align-content:end;gap:6px;text-align:center;font-size:14px;min-width:0}
@media(max-width:640px){main{padding:20px 4vw}article{padding:16px}}
"""


def link(path, label=None):
    return f'<a href="{quote(path)}">{escape(label or Path(path).name)}</a>'


def render(data):
    phase = escape(data['phase'])
    page = ['<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width,initial-scale=1">',
            f'<title>Kernuq · {phase}</title><style>{CSS}</style></head><body><main>',
            '<small>KERNUQ QA　/　DGX SPARK　/　2026-12-24</small><h1>云存储与 Cortex</h1>',
            f'<strong>{phase}</strong>',
            f'<p>基线 dev-film @ {escape(data["base"][:10])}　·　{data["screenshots"]} 张截图　·　'
            f'{data["traces"]} 份记录　·　{link("summary.json")}</p>',
            f'<p>部署版本 <code>{escape(data["build"])}</code><br>源码树 <code>{escape(data["tree"])}</code></p>',
            '<nav><strong><b class="' + data['status'] + '">' + data['status'] + '</b>'
            + ('本轮 R2 检查通过' if data['status'] == 'PASS' else '本轮仍有未完成项') + '</strong>']
    for run in data['runs']:
        stages = [g for g in data['groups'] if g.get('run') == run['id']]
        ok = all(g['status'] == 'PASS' for g in stages)
        message = '通过' if ok else '需核对'
        page.append(f'{SHELLS[run["shell"]]}　{sum(g["passed"] for g in stages)} / '
                    f'{sum(g["expected"] for g in stages)} 项　{message}　<code>{escape(run["id"])}</code><br>')
    page += ['每轮覆盖 8 个阶段。数字表示分层检查点，同一业务场景可能涉及多项检查。专项证据单独列出。<br>',
             link('../../cases/spark-storage/lifecycle.md', '生命周期用例') + '　',
             link('../spark-1223-retest/report.html', '前轮全套复测') + '　',
             link('traces/index.json', '本轮清单') + '</nav>']
    for group in data['groups']:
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
