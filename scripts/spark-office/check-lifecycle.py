"""Verify artifact endpoints again after a restart. Only named QA files are in scope."""
from pathlib import Path
import re,sys,json,os,urllib.request as client,urllib.parse as url
base=os.environ['KQ_URL'].rstrip('/')
assert url.urlsplit(base).hostname=='127.0.0.1'
def post(method,params,token=''):
    req=client.Request(base+'/rpc',json.dumps(dict(jsonrpc='2.0',id=1,method=method,params=params)).encode(),headers={'Cookie':'kernuq_session='+token,'Content-Type':'application/json','Origin':base})
    return json.load(client.urlopen(req,timeout=45))
session=post('iam.login',dict(username='founder',password=os.environ['KQ_PASSWORD']))['result']['token']
for record in json.load(sys.stdin):
    name=record['title']
    draft=record['seq'] in (31,33) and name=='Kernuq系统使用教程.docx' and record['sha256_hash'] in {
        '947a13d94daf50870006d5e0e9be993f0ebd6792b5002bf6508184a331a8c2e7',
        'e5af6a75b2f362b18028e3684c905d364dc5ba0d86fb60b9913cbf0dd2d8e481'}
    if not draft and (not name or record['seq'] not in (18,19,21,27) or not re.fullmatch('KQ1223-(简报[.]docx|库存(-v2|-final)?[.]xlsx)|抽检[.]pdf',name)):continue
    aid=record['asset_id']
    assert re.fullmatch('[a-f0-9-]{36}',aid)
    uri=record['storage_uri']
    assert url.unquote(uri)=='vfs://local/uploads/'+aid+'/'+name
    req=client.Request(base+'/chat/artifacts/cortex/vfs-'+aid,headers={'Origin':base,'Cookie':'kernuq_session='+session})
    def check():
        try:
            with client.urlopen(req,timeout=60) as r:
                import hashlib
                return 200 if hashlib.sha256(r.read()).hexdigest()==record['sha256_hash'] else 409
        except client.HTTPError as exc:return exc.code
    before=check()
    verified=dict(seq=record['seq'],case=record['key'],before=before)
    if os.environ.get('KQ_CLEAN_DRAFTS')=='yes' and before==200:
        result=post('console.catalog.remove',dict(uri=uri),session)
        verified.update(removed='result' in result,after=check())
        verified['ok']=verified['removed'] and verified['after']==404
    print(json.dumps(verified),flush=True)
