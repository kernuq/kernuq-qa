const {rpc,sleep,shot,browser,write,isolated}=require('./common.cjs')
const slug='kqf-status-'+Date.now().toString(36)
async function wait(read,ok,timeout=120000) {
  const until=Date.now()+timeout
  for (;;) {
    const result=await read()
    if(ok(result)) return result
    if(Date.now()>until) throw Error('Timeout waiting for result '+slug)
    await sleep(2200)
  }
}
async function main() {
  await isolated()
  const jobs=[]
  const {b,page}=await browser()
  try{
    const panel=page.locator('.omni-panel')
    const submit=async(text)=>{
      await panel.locator('.knq-cmp-editor').click()
      await page.keyboard.insertText(text)
      await panel.getByRole('button',{name:'发送需求',exact:true}).click()
    }
    const read=()=>rpc('cortex.history',{limit:10})
    const tag='任务跟进'
    const msg='独立运行 '+slug+'。只读，使用 kernel_introspect 查询 architecture 并用两句简短中文描述执行结果。'
    await submit(msg)
    const [source]=await wait(async()=>(await read()).filter(t=>t.input===msg),s=>!!s[0]?.run)
    const runID=source.run.run_id
    const title='核查 '+slug
    const job={scope:'user',title,once_at_ms:Date.now()+600000,input:'cortex://follow-up/'+runID}
    const denied=[]
    for(const [method,payload] of [['schedule.create',{...job,scope:'global'}],['portal.schedule.create',job],['schedule.create',{...job,input:'cortex://follow-up/unavailable'}],['schedule.create',{...job,cron:'* * * * *',once_at_ms:0}]]) {
      try {
        const result=await rpc(method,{job:payload})
        jobs.push(result.id);denied.push('UNEXPECTED')
      } catch(e){denied.push(e.code||e.message.slice(0,70))}
    }
    write('24-boundary',{slug,status:denied.every(d=>/^ERR_/.test(d))?'PASS':'FAIL',denied})
    const cancel=await rpc('schedule.create',{job:{...job,title:title+'-cancel',input:'cortex://outreach/撤销测试 '+slug}})
    jobs.push(cancel.id)
    await rpc('schedule.cancel',{id:cancel.id})
    let canceledRun
    try { await rpc('schedule.run',{id:cancel.id}) } catch(e) { canceledRun=e.code||e.message.slice(0,130) }
    const before=await rpc('runs.get',{run_id:runID})
    const created=await rpc('schedule.create',{job})
    jobs.push(created.id)
    const [note]=await wait(async()=>(await read()).filter(t=>t.outreach?.job_id===created.id),s=>s.length>0,260000)
    await sleep(2400)
    const seen=await panel.locator('.msg.cortex').filter({hasText:tag}).filter({hasText:slug}).count()
    const history=await rpc('schedule.history',{id:created.id})
    const current=(await read()).find(t=>t.run?.run_id===runID)
    await shot(page,'25-follow-up')
    const beforeStatus=before.run?.status||before.status
    const early=Date.now()+30000<job.once_at_ms
    const accepted=seen===1 && early && current?.run?.status==='succeeded' && note.outreach?.source_run_id===runID && !note.input && !note.model && !note.tools?.length && history.length===1 && history[0].state==='completed'
    write('25-follow-up',{slug,status:accepted?'PASS':'FAIL',trigger_state:beforeStatus,active_at_registration:created.next_at_ms===job.once_at_ms,source:runID,trace:current?.trace?.root_trace_id,state:current?.run?.status,received:note.reply,origin:note.outreach,seen,early,history})
    const answer='已核查 '+slug+'，请只回复 CONFIRMED，无需调用工具。'
    await submit(answer)
    const [reply]=await wait(async()=>(await read()).filter(t=>t.input===answer),s=>s[0]?.run?.status==='succeeded')
    await sleep(1800)
    await shot(page,'26-reply')
    write('26-reply',{status:reply.reply.trim()==='CONFIRMED' && !reply.tools?.length?'PASS':'FAIL',slug,reply:reply.reply.slice(-90),trace:reply.trace?.root_trace_id})
    const canceledHistory=await rpc('schedule.history',{id:cancel.id})
    const all=(await read()).filter(t=>t.outreach && jobs.includes(t.outreach.job_id))
    write('27-cancel',{status:canceledRun==='ERR_CONFLICT' && canceledHistory.length===0 && all.length===1?'PASS':'FAIL',slug,canceledRun,canceledHistory,turns:all.length})
  } finally{
    for(const id of jobs) if(id) await rpc('schedule.cancel',{id}).catch(e=>console.warn(e.code))
    await b.close()
  }
}
main().catch(e=>{console.error(e.message.slice(0,280));process.exitCode=1})
