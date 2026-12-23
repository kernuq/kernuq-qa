const {rpc,isolated,sleep,browser,shot,write}=require('./common.cjs')
const slug='kqf-trigger-'+Date.now().toString(36)
async function run() {
  const provider=await isolated()
  const {b,page}=await browser()
  const jobs=[]
  try {
    const response=await rpc('runs.start',{client_request_id:slug,provider_uri:provider,text:'独立验收 '+slug+'，只读检查。使用 kernel_introspect 查询 architecture，分三点说清楚查询到的能力，合计不超过 120 字。'})
    const source=response.run_id
    if(!source)throw Error('No source run')
    const now=Date.now()
    const [watch,deadline]=await Promise.all([600000,5000].map(async delay=>{
      const job={scope:'user',title:(delay===5000?'限时检查 ':'完成后检查 ')+slug,once_at_ms:now+delay,input:'cortex://follow-up/'+source}
      const created=await rpc('schedule.create',{job})
      jobs.push(created.id)
      return created
    }))
    let notes=[], task={}
    const stop=Date.now()+180000
    while(Date.now()<stop){
      await sleep(2200)
      notes=(await rpc('cortex.history',{limit:12})).filter(t=>jobs.includes(t.outreach?.job_id))
      if(notes.length>=2) break
    }
    task=await rpc('runs.get',{run_id:source})
    const events=await Promise.all(jobs.map(id=>rpc('schedule.history',{id})))
    const pending=notes.find(t=>t.outreach.job_id===deadline.id)
    const final=notes.find(t=>t.outreach.job_id===watch.id)
    await sleep(2200)
    const displayed=await page.locator('.omni-panel .msg.cortex').filter({hasText:slug}).filter({hasText:'任务跟进'}).count()
    await shot(page,'28-watch')
    const ok=watch.next_at_ms===watch.once_at_ms && displayed===2 && notes.length===2 && events.every(e=>e.length===1 && e[0].state==='completed') && notes.every(n=>!n.input && !n.model && !n.tools?.length && n.outreach.source_run_id===source)
    const result={slug,source,initial:response.status,task:task.status,registered_while_active:watch.next_at_ms===watch.once_at_ms,displayed,events,notes:notes.map(n=>({at:n.at,text:n.reply,origin:n.outreach}))}
    write('28-watch',{status:ok && final?.at<watch.once_at_ms && final?.reply?.includes('已完成')?'PASS':'FAIL',...result})
    write('29-deadline',{status:ok && pending?.at<final?.at && pending?.reply?.includes('尚未结束')?'PASS':'FAIL',slug,source,deadline:deadline.once_at_ms,pending:pending?.at,final:final?.at})
  } finally{
    for(const id of jobs)await rpc('schedule.cancel',{id}).catch(e=>console.error(e.code))
    await b.close()
  }
}
run().catch(e=>{console.error(e.message.slice(0,320));process.exitCode=1})
