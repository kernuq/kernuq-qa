"""Run with oss2 from a DGX node. Read a single OSS spec over stdin."""
import json,sys,secrets
import oss2
cfg=json.load(sys.stdin)
prefix="kernuq-qa/oss-control-"+secrets.token_hex(10)+"/"
key=prefix+"check.txt"
payload=b"Kernuq DGX OSS control\n"
def run(label,fn):
    try:
        ans=fn()
        print(json.dumps(dict(case=label,ok=bool(ans))))
        return ans
    except oss2.exceptions.ServerError as e:
        print(json.dumps(dict(case=label,ok=False,http=e.status,code=e.code,ec=e.details.get('EC'),request_id=e.request_id)))
    except Exception as e:
        print(json.dumps(dict(case=label,ok=False,error=type(e).__name__)))
for v,auth in [('v4',oss2.AuthV4),('v1',oss2.Auth)]:
    b=oss2.Bucket(auth(cfg['access_key_id'],cfg['secret_access_key']),'https://'+cfg['endpoint'],cfg['bucket'],region=cfg['region'],connect_timeout=12)
    run(v+'.list',lambda:len(b.list_objects_v2(prefix=prefix,max_keys=1).object_list)==0)
    if run(v+'.put',lambda:b.put_object(key,payload,headers={'x-oss-forbid-overwrite':'true'}).status==200):
        try:
            run(v+'.get',lambda:b.get_object(key).read()==payload)
        finally:
            run(v+'.delete',lambda:b.delete_object(key).status==204)
