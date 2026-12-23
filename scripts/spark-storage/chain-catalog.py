import json, pathlib, urllib.request as client
f=pathlib.Path('token')
assert not f.stat().st_mode & 0o077
base='http://127.0.0.1:22772'
def call(method,**params):
    req=client.Request(base+'/rpc',json.dumps(dict(jsonrpc='2.0',id=1,method=method,params=params)).encode(),headers={'Content-Type':'application/json','Origin':base,'Cookie':'kernuq_session='+f.read_text().strip()})
    d=json.load(client.urlopen(req,timeout=30))
    assert 'result' in d, (method,d.get('error',{}).get('ksp_code'))
    return d['result']
assert call('cortex.runtime_profile')['node_id']=='kq-qa-cloudflow'
entries=call('system.introspect',section='tools')['tools']['builtin_tools']
assert any(t['name']=='kernel_introspect' for t in entries)
for suffix in ['list','read','write','presign']:
    name='storage_'+suffix
    rows=[t for t in entries if t['name']==name and t['tool_uri']=='tool://builtin/'+name]
    print(json.dumps(dict(case='catalog.'+name,ok=len(rows)==1,found=len(rows),requires_approval=rows[0].get('require_hitl',False) if rows else None)))
