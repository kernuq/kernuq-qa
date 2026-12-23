"""Natural-language cloud attachments. Only for an otherwise empty, isolated node on Spark A."""
import os,sys,json,re,secrets,urllib.request as client,urllib.parse as url,hashlib,sqlite3
from collections import Counter
from pathlib import Path
if not __debug__: raise SystemExit('Run without Python optimization to keep isolation checks active')
os.umask(0o077)
port=os.environ.get('KQ_CLOUDFLOW_PORT','22772')
assert re.fullmatch(r'[1-9][0-9]{0,4}',port) and int(port)<=65535
base='http://127.0.0.1:'+port
for name in ('stores.json','token'):
    assert not Path(name).stat().st_mode & 0o077
session=Path('token').read_text().strip()
assert session and not re.search(r'[\s;]',session)
stores=json.loads(Path('stores.json').read_text())
assert isinstance(stores,dict) and len(stores)==1
provider=next(iter(stores))
services={
    'qns3':('qiniu','cn-south-1','s3.cn-south-1.qiniucs.com'),
    'cos':('tencent_cos','ap-guangzhou','cos.ap-guangzhou.myqcloud.com'),
}
assert provider in ('r2','oss',*services)
cfg=stores[provider]
if provider!='oss':
    assert isinstance(cfg,dict)
    assert all(isinstance(cfg.get(k),str) and cfg[k].strip()
               for k in ('endpoint','bucket','access_key_id','secret_access_key'))
    assert cfg.get('use_ssl') is True
    if provider=='r2':
        assert cfg.get('provider')=='cloudflare_r2' and cfg.get('region')=='auto'
        assert cfg.get('path_style') is True
        assert re.fullmatch(r'https://[a-f0-9]{32}(?:\.(?:eu|fedramp))?\.r2\.cloudflarestorage\.com/?',cfg['endpoint'])
        endpoint=cfg['endpoint'].rstrip('/')
        options=dict(s3={'addressing_style':'path'})
    else:
        kind,region,host=services[provider]
        assert cfg.get('provider')==kind and cfg.get('region')==region and cfg.get('path_style') is False
        assert cfg['endpoint'] in (host,'https://'+host,'https://'+host+'/')
        endpoint='https://'+host
        options=dict(s3={'addressing_style':'virtual'},request_checksum_calculation='when_required')
    import boto3
    from botocore.config import Config
    try:
        bucket=boto3.client('s3',region_name=cfg['region'],endpoint_url=endpoint,
            aws_access_key_id=cfg['access_key_id'],aws_secret_access_key=cfg['secret_access_key'],
            use_ssl=True,verify=True,config=Config(signature_version='s3v4',connect_timeout=20,read_timeout=60,**options))
    except Exception:
        raise SystemExit(provider.upper()+' client initialization failed') from None
else:
    import oss2
    assert cfg['provider']=='aliyun_oss' and cfg['endpoint']=='oss-cn-shenzhen.aliyuncs.com'
    bucket=oss2.Bucket(oss2.AuthV4(cfg['access_key_id'],cfg['secret_access_key']),'https://'+cfg['endpoint'],cfg['bucket'],region=cfg['region'],connect_timeout=20)

class NoRedirect(client.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

http_client=client.build_opener(client.ProxyHandler({}),NoRedirect())
def request(path,data=None):
    try:
        with http_client.open(client.Request(base+path,data,headers={'Origin':base,'Content-Type':'application/json','Cookie':'kernuq_session='+session}),timeout=45) as resp:
            return resp.status,resp.read()
    except client.HTTPError as exc:return exc.code,b''
def rpc(method,**params):
    code,body=request('/rpc',json.dumps(dict(jsonrpc='2.0',id=1,method=method,params=params)).encode())
    if code!=200: raise SystemExit((method,code))
    data=json.loads(body)
    if 'error' in data:raise SystemExit((method,data['error'].get('ksp_code')))
    return data['result']
def record(case,ok,**details):
    line=json.dumps(dict(case=case,ok=bool(ok),**details),ensure_ascii=False)
    assert all(v not in line for v in (session,cfg['access_key_id'],cfg['secret_access_key']))
    print(line,flush=True)
    if not ok and action=='start':raise SystemExit(1)
def keys():
    if provider!='oss':
        try:
            listing=bucket.list_objects_v2(Bucket=cfg['bucket'],Prefix=prefix,MaxKeys=40)
            found=[item['Key'] for item in listing.get('Contents',[])]
            assert listing['IsTruncated'] is False and not listing.get('CommonPrefixes')
            assert listing.get('KeyCount',len(found))==len(found)==len(set(found))
            assert all(k.startswith(prefix) for k in found)
            return found
        except Exception:
            raise RuntimeError(provider.upper()+' inventory unavailable or incomplete') from None
    obj=bucket.list_objects_v2(prefix=prefix,max_keys=40)
    assert not obj.is_truncated
    return [o.key for o in obj.object_list]

def cloud_bytes(key):
    if provider=='oss':return bucket.get_object(key).read()
    assert key.startswith(prefix)
    try:
        obj=dict(Bucket=cfg['bucket'],Key=key)
        head=bucket.head_object(**obj)
        response=bucket.get_object(**obj)
        stream=response['Body']
        try:
            assert head['ContentLength']==response['ContentLength']
            assert head['ETag']==response['ETag']
            data=stream.read()
            assert len(data)==head['ContentLength']
            return data
        finally:
            stream.close()
    except Exception:
        raise RuntimeError(provider.upper()+' read failed or object changed') from None

def object_exists(key):
    if provider=='oss':return bucket.object_exists(key)
    assert key.startswith(prefix)
    try:
        bucket.head_object(Bucket=cfg['bucket'],Key=key)
        return True
    except Exception as exc:
        response=getattr(exc,'response',{})
        if (response.get('ResponseMetadata',{}).get('HTTPStatusCode')==404
                and response.get('Error',{}).get('Code') in ('404','NotFound','NoSuchKey')):
            return False
        raise RuntimeError(provider.upper()+' existence check failed') from None

names={'V1':'KQ1223-V1.txt','O2':'KQ1223-简报.docx','O3':'KQ1223-库存.xlsx',
       'O4':'KQ1223-仓储.pptx','O5':'KQ1223-抽检.pdf'}
text='KQ1223-文件读回'

def object_json(raw):
    if isinstance(raw,str):
        try: raw=json.loads(raw)
        except ValueError: return {}
    return raw if isinstance(raw,dict) else {}

def read_rpc(method,**params):
    try: return rpc(method,**params)
    except (SystemExit,KeyError,ValueError,TypeError,OSError): return None

def trace_evidence(seq,label,aid,uri):
    # A paused slice can have seq=0. Only join it to a delivered file by the
    # tool receipt or the exact read URI, never by filename or prompt alone.
    traces=db.execute("""SELECT t.root_trace_id,t.seq,t.status,t.model_id,t.error_count,t.dry_run
        FROM cortex_turn_traces t JOIN console_conversations c
        ON c.seq=? AND t.human_uri=c.human_uri AND t.owner_unit_uri=c.owner_unit_uri
        WHERE t.seq=c.seq OR (t.seq=0 AND t.status='paused') ORDER BY t.created_at_ms""",(seq,)).fetchall()
    delivered=[t for t in traces if t['seq']==seq and t['status']=='completed']
    final=delivered[-1] if delivered else {}
    calls,created,read,related=[],[],[],[]
    for t in traces:
        trace=t['root_trace_id']
        local=[]
        for span in db.execute("""SELECT title,status,payload_redacted_json,is_mocked,is_inherited
                FROM cortex_trace_spans WHERE root_trace_id=? AND span_kind='cortex_tool' ORDER BY seq_order""",(trace,)):
            payload=object_json(span['payload_redacted_json'])
            args=object_json(payload.get('args'))
            result=object_json(payload.get('output'))
            tool=span['title']
            op=args.get('action')
            local.append((tool,span['status'],op if isinstance(op,str) and re.fullmatch('[a-z_]{1,48}',op) else None))
            if span['status']!='completed' or span['is_mocked'] or span['is_inherited'] or t['dry_run']:
                continue
            write=(tool=='office_generate' and label!='V1') or (
                tool=='manage_vfs_and_assets' and label=='V1' and op in ('write_text','write','upload','save'))
            if write and result.get('ok') is True and result.get('asset_id')==aid and result.get('vfs_uri')==uri:
                created.append(trace)
            if (tool=='manage_vfs_and_assets' and op in ('read_text','read','get')
                    and (args.get('uri') or args.get('vfs_uri') or args.get('target_uri') or args.get('path'))==uri
                    and result.get('text')==text and result.get('truncated') is False):
                read.append(trace)
        if t['seq']==seq or trace in created or trace in read:
            calls.extend(local)
            related.append(dict(t))
    model=final['model_id'] if final else ''
    valid=bool(final and created and all((t['model_id'] or '').startswith('qwen4-')
               and not t['dry_run'] and not t['error_count'] and t['status'] in ('paused','completed')
               for t in related))
    record(label+'.model',valid,seq=seq,asset_id=aid,trace=final['root_trace_id'] if final else None,
           model=model,calls=calls,errors=final['error_count'] if final else None,
           create_traces=created,slices=related)
    if label=='V1':
        record(label+'.readback',bool(read),seq=seq,asset_id=aid,read_traces=read)

def catalog_matches(row,bound):
    # The upload's assets.trace_id is the asset id. Its root turn trace is
    # established independently from cortex_chat_outputs and the tool receipt.
    asset=db.execute("""SELECT a.asset_id,a.title,a.storage_uri,a.sha256_hash,a.byte_size,
          a.creator_aid,a.owner_unit_uri,a.trace_id,a.meta_json FROM assets a
          JOIN console_conversations c ON c.seq=? AND c.human_uri=a.creator_aid
          AND c.owner_unit_uri=a.owner_unit_uri WHERE a.asset_id=?""",(row['seq'],row['asset_id'])).fetchone()
    if not asset: return False
    meta=object_json(asset['meta_json'])
    return (meta.get('source')=='console_upload' and meta.get('cloud_binding')==vault
            and bool(meta.get('cloud_location')) and all(bound.get(k)==asset[k] for k in asset.keys() if k!='meta_json'))

action=sys.argv[1]
assert rpc('cortex.runtime_profile')['node_id']=='kq-qa-cloudflow'
status=rpc('console.infra.status')
assert status['can_manage']
if action=='start':
    assert not status['object_storages'] and status['asset_backend']['mode']=='local'
    with Path('scope').open('x') as f: f.write('kqqa-llm-'+secrets.token_hex(8))
scope=Path('scope').read_text()
assert re.fullmatch('kqqa-llm-[a-f0-9]{16}',scope)
prefix='kernuq-qa/'+scope+'/'
vault='vault://data/storage/'+scope
def switch(mode):
    params=dict(mode=mode,migrate_existing=False)
    if mode=='cloud':params['storage_uri']=vault
    result=rpc('console.infra.asset_switch',**params)
    record('switch.'+mode,result['mode']==mode and (mode=='local' or result.get('storage_uri')==vault))
if action=='start':
    record('qwen4',rpc('console.workspace.provider.list')['selected'].startswith('provider://llm/local/qwen4-'))
    record(provider+'.empty.start',not keys())
    saved=rpc('console.catalog.save',identifier=scope,title=scope,kind='object_storage',spec=dict(cfg,key_prefix=prefix))
    record(provider+'.register',saved.get('uri')==vault)
    record(provider+'.probe',rpc('console.catalog.probe',uri=vault).get('reachable'))
    switch('cloud')
elif action in ('promote','remove-promotion'):
    assert len(status['object_storages'])==1 and status['object_storages'][0]['uri']==vault
    assert status['asset_backend']['storage_uri']==vault
    db=sqlite3.connect('file:data/kernuq.db?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    rows=[dict(r) for r in db.execute("""SELECT c.seq,a.asset_id,a.title,a.storage_uri,a.byte_size,a.sha256_hash,t.root_trace_id,t.model_id,t.error_count
         FROM console_conversations c JOIN cortex_chat_outputs o ON o.seq=c.seq AND o.kind='file'
         JOIN assets a ON a.asset_id=o.target JOIN cortex_turn_traces t ON t.seq=c.seq
         WHERE substr(c.input,1,11)='[KQ1223-R1]' AND t.status='completed' AND t.dry_run=0""")]
    record('promotion.card',len(rows)==1,count=len(rows))
    assert len(rows)==1
    r=rows[0]
    aid=r['asset_id']
    assert re.fullmatch(r'[a-f0-9-]{36}',aid) and r['title']=='KQ1223-R1.txt'
    rel='uploads/'+aid+'/'+r['title']
    uri='vfs://asset/'+rel
    key=prefix+'asset/'+rel
    assert r['storage_uri']==uri and r['byte_size']==len(text.encode()) and hashlib.sha256(text.encode()).hexdigest()==r['sha256_hash']
    catalog=[a for a in rpc('asset.query') if a.get('title')==r['title']]
    assert len(catalog)==1 and catalog_matches(r,catalog[0])
    before=set(keys())
    assert [k for k in before if k.endswith('/'+r['title'])]==[key] and cloud_bytes(key)==text.encode()
    path='/chat/artifacts/cortex/vfs-'+aid
    record('promotion.object',request(path)==(200,text.encode()) and request('/vfs/raw?'+url.urlencode({'uri':uri}))==(200,text.encode()),asset=aid,bytes=len(text.encode()))
    ops=[]
    for op in db.execute("""SELECT status,payload_redacted_json FROM cortex_trace_spans WHERE root_trace_id=?
         AND title='manage_vfs_and_assets' AND span_kind='cortex_tool' AND is_mocked=0 AND is_inherited=0 ORDER BY seq_order""",(r['root_trace_id'],)):
        payload=object_json(op['payload_redacted_json'])
        args=object_json(payload['args'])
        result=object_json(payload['output'])
        if args['action'] not in ('write_text','read_text'): continue
        ops.append((args,result,op['status']))
    ok=len(ops)==3 and all(s=='completed' for a,b,s in ops)
    if ok:
        (a,first,_),(read,body,_),(z,last,_)=ops
        ok=(a.get('deliver') is False and a.get('action')=='write_text' and z==dict(a,deliver=True)
            and first.get('attached') is False and last.get('attached') is True and last.get('already_recorded') is True
            and first.get('asset_id')==last.get('asset_id')==aid and first.get('vfs_uri')==last.get('vfs_uri')==uri
            and read.get('action')=='read_text' and read.get('uri')==uri and body.get('text')==text)
    record('promotion.tools',ok and r['model_id'].startswith('qwen4-') and r['error_count']==0,
           trace=r['root_trace_id'],model=r['model_id'],errors=r['error_count'],
           calls=[dict(action=a['action'],deliver=a.get('deliver'),asset=b.get('asset_id'),attached=b.get('attached'),recorded=b.get('already_recorded')) for a,b,_ in ops])
    if action=='remove-promotion':
        assert rpc('console.catalog.remove',uri=uri)['ok']
        record('promotion.remove',request(path)[0]==404 and set(keys())==before-{key})
elif action in ('compare','fallback','delete','cleanup'):
    assert all(s['uri']==vault and s['title']==scope for s in status['object_storages'])
    if action=='compare':
        assert status['asset_backend']['storage_uri']==vault
    if action in ('fallback','cleanup') and status['asset_backend']['mode']=='cloud':
        assert status['asset_backend']['storage_uri']==vault
        switch('local')
    if action=='cleanup':
        record(provider+'.empty.end',not keys())
        if not keys() and status['object_storages']:
            record(provider+'.unregister',rpc('resource.delete',uri=vault).get('deleted'))
        end=rpc('console.infra.status')
        record('restored',end['asset_backend']['mode']=='local' and not end['object_storages'])
        sys.exit(0)
    db=sqlite3.connect('file:data/kernuq.db?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    rows=[dict(x) for x in db.execute("""select c.seq,substr(c.input,9,2) as key,a.asset_id,a.title,a.storage_uri,a.byte_size,a.sha256_hash
      from console_conversations c left join cortex_chat_outputs o on c.seq=o.seq and o.kind='file' left join assets a on a.asset_id=o.target
      where c.input glob '[[]KQ1223-[OV][0-9]]*' order by c.seq""")]
    actual=keys()
    if action!='delete':
        catalog=read_rpc('asset.query')
        assets={r['asset_id']:r for r in (catalog if isinstance(catalog,list) else [])
                if isinstance(r,dict) and isinstance(r.get('asset_id'),str) and r['asset_id']}
        record('asset.query',isinstance(catalog,list) and len(assets)==len(catalog) and bool(assets),assets=len(assets))
        linked=[r for r in rows if r['asset_id'] and r['storage_uri']]
        counts=Counter(r['key'] for r in linked)
        duplicate={label:n for label,n in counts.items() if n>1}
        absent=sorted(set(names)-set(counts))
        unique=len({r['asset_id'] for r in linked})
        record('attachment.count',len(rows)==unique==len(names) and counts==Counter(names.keys())
               and len(actual)==len(names),files=len(linked),objects=len(actual),counts=dict(counts),
               duplicates=duplicate,missing=absent,distinct_assets=unique)
        for label in absent: record(label+'.missing',False)
    expected=set()
    for row in rows:
        seq,label,aid,uri=row['seq'],row['key'],row['asset_id'],row['storage_uri']
        if not aid or not uri:
            if action=='delete' or label not in absent: record(label+'.missing',False,seq=seq)
            continue
        title=row['title'] or ''
        relative='uploads/'+aid+'/'+title
        if not (re.fullmatch(r'[a-f0-9-]{36}',aid) and title.startswith('KQ1223-')
                and '/' not in title and '\\' not in title and uri=='vfs://asset/'+url.quote(relative)):
            record(label+'.binding',False,seq=seq)
            continue
        obj=prefix+'asset/'+relative
        expected.add(obj)
        path='/chat/artifacts/cortex/vfs-'+aid
        if action=='delete':
            assert uri.startswith('vfs://asset/uploads/') and obj in actual
            success=rpc('console.catalog.remove',uri=uri)['ok']
            code,_=request(path)
            record(label+'.delete',success and code==404 and not object_exists(obj),http=code)
            continue
        trace_evidence(seq,label,aid,uri)
        record(label+'.catalog',title==names.get(label) and catalog_matches(row,assets.get(aid,{})),seq=seq,asset_id=aid)
        if obj not in actual:
            record(label+'.'+provider,False,seq=seq,asset_id=aid)
            continue
        try:
            blob=cloud_bytes(obj)
            digest=hashlib.sha256(blob).hexdigest()
            http,data=request(path)
            raw,vfs=request('/vfs/raw?'+url.urlencode({'uri':uri}))
        except Exception as exc:
            record(label+'.'+provider,False,seq=seq,asset_id=aid,error=type(exc).__name__)
            continue
        if label=='V1':
            read=object_json(read_rpc('vfs.read_text',uri=uri))
            record(label+'.vfs',read.get('text')==text and read.get('truncated') is False
                   and read.get('bytes')==len(blob)==19 and blob==text.encode(),seq=seq,asset_id=aid)
        record(label+'.'+provider,blob==data==vfs and http==raw==200 and len(blob)==row['byte_size']
               and digest==row['sha256_hash'],seq=seq,asset_id=aid,size=len(blob),sha256=digest,http=http,raw=raw)
    if action!='delete':
        record(provider+'.no-extras',expected==set(actual) and len(actual)==len(expected),
               linked_keys=len(expected),objects=len(actual),extra=len(set(actual)-expected),missing=len(expected-set(actual)))
        Path('links').write_text(json.dumps(rows))
    else:
        record(provider+'.empty.after-delete',not keys())
else:
    raise SystemExit('unknown action')
