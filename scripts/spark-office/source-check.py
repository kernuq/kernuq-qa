"""Compare an authorized DOCX download against a private, local source. Output has no text."""
import os, re, sys, json, zipfile, hashlib, io, runpy
from pathlib import Path
from xml.etree.ElementTree import fromstring
source=Path(os.environ['KQ_SOURCE']).read_text()
def normalized(s):
    return re.sub(r'[\s\u200b\W_]+','',s)
def pieces(text):
    return [normalized(x) for x in text.splitlines() if len(normalized(x))>=3]
rows=json.load(sys.stdin)
sys.stdin=io.StringIO('[]')
auth=runpy.run_path(str(Path(__file__).with_name('verify.py')))
for row in rows:
    if row['key']!='O0' or not row.get('asset_id'): continue
    data=auth['read']('/chat/artifacts/cortex/vfs-'+row['asset_id'])
    assert hashlib.sha256(data).hexdigest()==row['sha256_hash']
    tree=fromstring(zipfile.ZipFile(io.BytesIO(data)).read('word/document.xml'))
    text=normalized(''.join(tree.itertext()))
    lines=pieces(source)
    headings=pieces('\n'.join(l for l in source.splitlines() if l.startswith('## ')))
    match=sum(l in text for l in lines)
    styles=sum('Heading' in str(x.attrib) for x in tree.findall('.//{*}pStyle'))
    sections=sum(l in text for l in headings)
    ok=bool(headings) and sections==len(headings) and styles>=len(headings) and match==len(lines)
    if os.environ.get('KQ_LAYOUT'):
        source_title=next(x[2:].strip() for x in source.splitlines() if x.startswith('# '))
        expected_tables=sum(bool(re.fullmatch(r'\|[ :|-]+\|',x.strip())) for x in source.splitlines())
        actual_tables=tree.findall('.//{*}tbl')
        printed=''.join(tree.itertext())
        rows=[len(t.findall('./{*}tr')) for t in actual_tables]
        layout=dict(seq=row['seq'],raw_emphasis=printed.count('**'),titles=text.count(normalized(source_title)),expected_tables=expected_tables,tables=len(rows),table_rows=rows)
        layout['ok']=bool(rows) and len(rows)==expected_tables and min(rows)>1 and layout['titles']==1 and layout['raw_emphasis']==0 and ok
        with open(os.environ['KQ_LAYOUT'],'x') as f:print(json.dumps(layout),file=f)
        ok=ok and layout['ok']
    print(json.dumps(dict(seq=row['seq'],lines=len(lines),matches=match,chapters=len(headings),chapter_matches=sections,heading_styles=styles,ok=ok)))
    if ok and os.getenv('KQ_DOCX'):
        target=Path(os.environ['KQ_DOCX'])
        with target.open('xb') as file: file.write(data)
        target.chmod(0o600)
