const {rpc,write,isolated}=require('./common.cjs')
const slug=process.argv[2]
if(!/^kqf-status-[a-z0-9]+$/.test(slug))throw Error('Pass the test slug')
async function main() {
  await isolated()
  const job=(await rpc('schedule.list')).find(j=>j.title==='核查 '+slug+'-cancel'&&j.cancelled && j.scope==='user')
  if(!job)throw Error('No canceled test job')
  let code
  try{await rpc('schedule.run',{id:job.id})}catch(e){code=e.code||e.message.slice(0,120)}
  const history=await rpc('schedule.history',{id:job.id})
  const notes=(await rpc('cortex.history',{limit:50})).filter(t=>t.outreach?.job_id===job.id).length
  write('27-cancel-verify',{slug,status:code==='ERR_CONFLICT'&&history.length===0&&notes===0?'PASS':'FAIL',id:job.id,code,history,notes})
}
main().catch(e=>{console.error(e.message.slice(0,180));process.exitCode=1})
