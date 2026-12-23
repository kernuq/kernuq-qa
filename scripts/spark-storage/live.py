"""Spark storage QA via real JSON-RPC and authorized raw file downloads.

Use only a disposable node for switching asset storage. No secrets are logged.
"""
import hashlib
import io
import zipfile
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

if not __debug__:
    raise RuntimeError('Safety checks require Python without optimization')
base = os.environ["KQ_QA_URL"].rstrip("/")
assert re.fullmatch(r'http://127\.0\.0\.1:[0-9]+', base)
identity = os.environ["KQ_TEST_ID"]
assert re.fullmatch(r'kqqa-[a-z0-9-]{6,36}', identity)
credentials = Path(os.environ['KQ_STORES'])
assert not credentials.stat().st_mode & 0o077
stores = json.loads(credentials.read_text())
assert all(re.fullmatch(r'[a-z0-9-]{2,16}', name) for name in stores)
out = Path(os.environ['KQ_OUT'])
out.mkdir(exist_ok=True, parents=True)
test = sys.argv[1]
session = Path(os.environ['KQ_SESSION_FILE'])
assert not session.stat().st_mode & 0o077
token = session.read_text().strip()
assert token
step = 0
ref = ''

def record(case, passed, **details):
    row = dict(case=case, ok=bool(passed), trace_id=ref, **details)
    line = json.dumps(row, ensure_ascii=False)
    assert all(s not in line for s in [token] + [cfg[k] for cfg in stores.values() for k in ('access_key_id','secret_access_key')])
    print(line, file=trace, flush=True)
    print(case, row['ok'], details, flush=True)

def request(path, data=None, extra=None):
    global ref
    headers={'Origin':base, 'X-Kernuq-Locale':'en','Cookie':'kernuq_session='+token}
    headers.update(extra or {})
    req=urllib.request.Request(base+path,data,headers)
    try:
        res=urllib.request.urlopen(req,timeout=60)
    except urllib.error.HTTPError as exc:
        res=exc
    ref=res.headers.get('X-Kernuq-Trace-Id','')
    return res.status, res.read()

def rpc(method, **params):
    global step
    step+=1
    # Only known controls on an isolated test instance can switch the backend.
    if method=='console.infra.asset_switch':
        assert os.environ['KQ_DISPOSABLE_URL']==base
    data=json.dumps(dict(jsonrpc='2.0',id=step,method=method,params=params)).encode()
    status,raw=request('/rpc',data,{'Content-Type':'application/json'})
    assert status==200
    result=json.loads(raw)
    err=result.get('error') or {}
    err_code=err.get('ksp_code') or ('rpc-error' if err else None)
    err_type=re.search(r'(?:HTTP |status[: ]+)([0-9]{3})',str(err))
    if err_type:
        err_code = (err_code or '') + '-HTTP-' + err_type[1]
    return result.get('result'),err_code

def status():
    infra,err=rpc('console.infra.status')
    assert not err and infra['can_manage']
    return infra

def registered(infra, uri, title):
    entries=[s for s in infra['object_storages'] if s['uri']==uri]
    assert len(entries)<=1 and all(s['title']==title for s in entries)
    return bool(entries)

def restore(name, uri, title):
    # Check the current binding even after an interrupted or failed switch.
    current=status()
    backend=current['asset_backend']
    err=None
    if backend.get('storage_uri')==uri:
        assert registered(current,uri,title)
        backend,err=rpc('console.infra.asset_switch',mode='local')
    restored=not err and (backend or {}).get('mode')=='local'
    record(name+'.local',restored,error=err)
    return restored

def run_file(name, uri, body):
    row,err=rpc('vfs.upload', uri=uri, content_text=body)
    target=(row or {}).get('vfs_uri','')
    record(name+'.target',target==uri,error=err,authority=urllib.parse.urlsplit(target).netloc)
    if not target:
        return
    aid=row.get('asset_id','')
    assert target==uri or (re.fullmatch(r'[a-f0-9-]+',aid) and target.startswith(
        ('vfs://local/uploads/'+aid+'/', 'vfs://asset/uploads/'+aid+'/')))
    try:
        files,err=rpc('vfs.list')
        record(name+'.files',any(f.get('uri')==target for f in (files or [])), error=err)
        assets,err=rpc('asset.query')
        record(name+'.asset-index',any(a.get('storage_uri')==target and a.get('sha256_hash')==hashlib.sha256(body.encode()).hexdigest() for a in (assets or [])), error=err)
        lineage,err=rpc('asset.lineage',asset_id=row['asset_id'])
        record(name+'.lineage',err is None and bool(lineage),error=err)
        for which,path in [('actual',target),('requested',uri)]:
            item,err=rpc('vfs.read_text',uri=path)
            record(name+'.'+which+'.read', (item or {}).get('text')==body,error=err)
            raw='/vfs/raw?'+urllib.parse.urlencode({'uri':path})
            code,got=request(raw)
            record(name+'.'+which+'.raw',code==200 and got==body.encode(),http=code)
            code,got=request(raw,extra={'Range':'bytes=2-7'})
            record(name+'.'+which+'.range',code==206 and got==body.encode()[2:8],http=code)
            if target==uri:
                break
    finally:
        item,err=rpc('console.catalog.remove',uri=target)
        record(name+'.remove',(item or {}).get('ok'),error=err)
        code,_=request('/vfs/raw?'+urllib.parse.urlencode({'uri':target}))
        record(name+'.gone',code==404,http=code)

with (out / f'storage-{identity}-{test}.jsonl').open('x') as trace:
    if test=='prepare':
        infra=status()
        assert not any(identity in s['uri'] for s in infra['object_storages'])
        record('founder.manage',True)
    for name,cfg in stores.items():
        ident=identity+'-'+name
        uri='vault://data/storage/'+ident
        title='QA '+name.upper()+' '+identity
        cfg.update(use_ssl=True,key_prefix='kernuq-qa/'+ident+'/')
        if test=='prepare':
            saved,err=rpc('console.catalog.save',identifier=ident,title=title,kind='object_storage',spec=cfg)
            record(name+'.register',(saved or {}).get('uri')==uri,error=err)
            if not saved:
                continue
            probed,err=rpc('console.catalog.probe',uri=uri)
            record(name+'.probe',(probed or {}).get('reachable'),latency_ms=(probed or {}).get('latency_ms'),error=err)
            inv,err=rpc('resource.tree')
            scoped=[r for r in inv or [] if r.get('uri')==uri]
            record(name+'.sealed',bool(scoped) and cfg['secret_access_key'] not in str(scoped) and 'VAULT_SEALED' in str(scoped),error=err)
            backups,err=rpc('console.infra.backup_list',storage_uri=uri)
            record(name+'.backup-list',not err and isinstance(backups,dict),error=err)
        elif test=='vfs':
            assert os.environ['KQ_DISPOSABLE_URL']==base
            infra=status()
            assert infra['asset_backend']['mode']=='local'
            assert registered(infra,uri,title)
            try:
                sw,err=rpc('console.infra.asset_switch',mode='cloud',storage_uri=uri,migrate_existing=False)
                record(name+'.switch',(sw or {}).get('storage_uri')==uri,error=err)
                run_file(name+'.oss', 'vfs://oss/'+ident+'/report.txt', 'qa-2026 检查 '+ident)
                if (sw or {}).get('storage_uri')==uri:
                    run_file(name+'.asset','vfs://asset/uploads/'+ident+'/report.txt','qa-2026 资产 '+ident)
            finally:
                restore(name,uri,title)
        elif test=='archive':
            assert os.environ['KQ_DISPOSABLE_URL']==base
            infra=status()
            assert infra['asset_backend']['mode']=='local'
            assert registered(infra,uri,title)
            files=[]
            restored=False
            try:
                sw,err=rpc('console.infra.asset_switch',mode='cloud',storage_uri=uri,migrate_existing=False)
                record(name+'.switch',(sw or {}).get('storage_uri')==uri,error=err)
                if (sw or {}).get('storage_uri')!=uri:
                    continue
                for label,body in [('empty',b''),('binary',bytes(range(256))*32769)]:
                    q=urllib.parse.urlencode({'filename':'云归档 '+label+'.dat','folder':'uploads'})
                    code,response=request('/vfs/upload?'+q,body,{'X-Kernuq-File':'1','Content-Type':'application/octet-stream'})
                    row=json.loads(response) if code==200 else {}
                    actual=row.get('vfs_uri','')
                    record(name+'.'+label+'.upload',code==200 and actual.startswith('vfs://asset/uploads/'),http=code)
                    if not actual:
                        continue
                    assert actual.startswith('vfs://asset/uploads/'+row['asset_id']+'/')
                    files.append((row['asset_id'],actual,body))
                restored=restore(name,uri,title)
                if restored and len(files)==2:
                    raw='/vfs/raw?'+urllib.parse.urlencode({'uri':files[1][1]})
                    code,got=request(raw,extra={'Range':'bytes=-100'})
                    record(name+'.suffix-after-switch',code==206 and got==files[1][2][-100:],http=code)
                    code,_=request(raw,extra={'Range':'bytes=10000000-'})
                    record(name+'.range-invalid',code==416,http=code)
                    code,got=request('/vfs/archive',json.dumps({'ids':[item[0] for item in files]}).encode(),{'X-Kernuq-File':'1','Content-Type':'application/json'})
                    passed=False
                    if code==200 and zipfile.is_zipfile(io.BytesIO(got)):
                        with zipfile.ZipFile(io.BytesIO(got)) as z:
                            passed=len(z.namelist())==2 and all(z.read(n)==item[2] for n,item in zip(z.namelist(),files))
                    record(name+'.zip-after-switch',passed,http=code)
            finally:
                try:
                    if not restored:
                        restore(name,uri,title)
                finally:
                    for i,item in enumerate(files):
                        try:
                            gone,err=rpc('console.catalog.remove',uri=item[1])
                        except (OSError, ValueError, AssertionError) as exc:
                            gone,err=None,type(exc).__name__
                        record(name+'.remove.'+str(i),(gone or {}).get('ok'),error=err)
        elif test=='clean':
            infra=status()
            if registered(infra,uri,title):
                if infra['asset_backend'].get('storage_uri')==uri:
                    if not restore(name,uri,title):
                        continue
                    infra=status()
                    assert registered(infra,uri,title) and infra['asset_backend']['mode']=='local'
                deleted,err=rpc('resource.delete',uri=uri)
                record(name+'.unregister',(deleted or {}).get('deleted'),error=err)
        else:
            raise ValueError('unknown stage')
    if test=='clean':
        inventory=status()
        record('cleanup',not any(identity in s['uri'] for s in inventory['object_storages'])
               and identity not in (inventory['asset_backend'].get('storage_uri') or ''))
