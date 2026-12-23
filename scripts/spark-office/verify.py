"""Verify the bytes served to the logged-in founder. Input comes from links.sql."""
import hashlib, io, json, os, re, subprocess, sys, urllib.request as http, urllib.parse as url
import xml.etree.ElementTree as xml
import zipfile

root=os.environ['KQ_URL'].rstrip('/')
assert url.urlsplit(root).hostname=='127.0.0.1'
req=http.Request(root+'/rpc',json.dumps(dict(jsonrpc='2.0',id=1,method='iam.login',params=dict(username='founder',password=os.environ['KQ_PASSWORD']))).encode(),headers={'Content-Type':'application/json','Origin':root})
token=json.load(http.urlopen(req,timeout=50))['result']['token']
def fetch(s):
    assert s.startswith(('/chat/artifacts/cortex/vfs-', '/downloads/file?'))
    req=http.Request(root+s,headers={'Cookie':'kernuq_session='+token,'Origin':root})
    with http.urlopen(req,timeout=60) as res:
        assert res.status==200
        return res.read(10*1024*1024)
def read(s):
    for i in range(3):
        try:return fetch(s)
        except OSError:
            if i==2:raise
expected={'O0':'Kernuq系统使用教程.docx','O1':'KQ1223-A.docx','O2':'KQ1223-简报.docx','O3':'KQ1223-库存.xlsx','O4':'KQ1223-仓储.pptx','O5':'KQ1223-抽检.pdf','V1':'KQ1223-V1.txt'}
def compact(text):
    return ''.join(text.split())
def inspect(x,r):
    key=x['key']
    if key in ('N1','N2'):
        b=read(x['link'])
        digest=hashlib.sha256(b).hexdigest()
        r['content_matches']=len(b)==18504 and digest=='714d11bfcbc001f98cd8a92291a19e3f670c2236ad02771092e0eea826acd13a'
        r['receipt']=bool(x['receipt'])
        if key=='N1':r['first_nonblank_line']=bool(x['firstline'])
        return
    path='/chat/artifacts/cortex/vfs-'+url.quote(x['asset_id'],safe='')
    b=read(path)
    r['name']=x['title']==expected[key]
    r['bytes']=len(b)
    r['sha256']=hashlib.sha256(b).hexdigest()
    r['consistent']=len(b)==x['byte_size'] and r['sha256']==x['sha256_hash']
    if key=='V1':
        r['content']=b.decode()=='KQ1223-文件读回'
        return
    if key=='O5':
        text=compact(subprocess.run(['pdftotext','-','-'],input=b,stdout=subprocess.PIPE,check=True).stdout.decode())
        r['valid_pdf']=b.startswith(b'%PDF-') and b'%%EOF' in b and b'/Count 1' in b
        r['content']='KQ1223抽检3件' in text
        return
    preview=json.loads(read(path+'?preview=office'))
    r['preview']=preview.get('ok') and preview['office']['kind']==x['title'].split('.')[-1]
    z=zipfile.ZipFile(io.BytesIO(b))
    r['valid_zip']=z.testzip() is None and '[Content_Types].xml' in z.namelist()
    files={n:xml.fromstring(z.read(n)) for n in z.namelist() if n.endswith(('.rels','.xml'))}
    def content(part):return compact(''.join(files[part].itertext()))
    if key in ('O0','O1','O2'):
        txt=content('word/document.xml')
        if key=='O0':
            r['chars']=len(txt)
            r['content']='Kernuq' in txt and '教程' in txt and len(txt)>1200
        if key=='O1': r['content']='入库校验KQ1223' in txt
        if key=='O2':
            r['content']=all(t in txt for t in ('仓储简报','库存','KQ1223到货12件，抽检3件'))
            r['heading']=b'Heading1' in z.read('word/document.xml')
    elif key=='O3':
        data=files['xl/worksheets/sheet1.xml']
        r['numbers']=[v.text for v in data.findall('.//{*}v')][:2]==['12','3']
        r['formula']=any(f.text=='SUM(B2:B3)' for f in data.findall('.//{*}f'))
        r['content']='库存' in z.read('xl/workbook.xml').decode() and all(t in content('xl/worksheets/sheet1.xml') for t in ['苹果','梨'])
    elif key=='O4':
        slides=sorted(n for n in files if re.fullmatch(r'ppt/slides/slide\d+\.xml',n))
        r['slides']=len(slides)
        r['content']=len(slides)==2 and '到货12件' in content(slides[0]) and '抽检3件' in content(slides[1])

for item in json.load(sys.stdin):
    r=dict(case=item['key'],seq=item['seq'])
    try:
        inspect(item,r)
        r['ok']=all(v is not False and v is not None for v in r.values())
    except Exception as e:
        r.update(ok=False,error=type(e).__name__)
    print(json.dumps(r,ensure_ascii=False),flush=True)
