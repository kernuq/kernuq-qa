const {rpc,isolated,write,browser,shot,sleep}=require('./common.cjs')
const uri='harness://builtin/cortex'
const slug = process.env.FLOW_SLUG || 'kqf-'+Date.now().toString(36)
if(!/^kqf-[a-z0-9-]{3,20}$/.test(slug)) throw Error('Invalid test slug')
const marker = process.argv.includes('improve') ? 'QA-'+require('node:crypto').randomBytes(5).toString('hex').toUpperCase() : 'OK-'+slug.toUpperCase()
const sol=process.argv.includes('sol')
const resume=process.argv.includes('resume')
if(resume&&(!process.env.FLOW_SLUG||!process.argv.includes('dynamic')||process.argv.includes('improve')))throw Error('Use the matching dynamic test slug for readback')
const useSol='provider://llm/a6api/gpt-6.2-sol'
const tool = 'tool://builtin/kernel_introspect'
async function turn(page,id,input) {
  const editor=page.locator('.omni-panel .knq-cmp-editor')
  const history=resume?[]:await rpc('cortex.history',{limit:1})
  const last=history.at(-1)?.seq || 0
  const panel=page.locator('.omni-panel')
  if(!resume) {
    await editor.click()
    await page.keyboard.insertText(input)
    await panel.getByRole('button',{name:'发送需求',exact:true}).click()
  }
  const until=Date.now()+780000
  let turn
  for(let t=0; Date.now()<until; t++) {
    await sleep(t<3 ? 3000 : 6000)
    const row=(await rpc('cortex.history',{limit:4})).find(x=>x.seq>last && x.input.includes(slug))
    if(row && row.run?.status==='retry_wait' && row.tools?.some(x=>x.output?.includes('ERR_PERMISSION_DENIED'))) {
      await rpc('runs.control',{run_id:row.run.run_id,action:'cancel',client_request_id:'qa-cancel-'+slug})
      turn=row
      break
    }
    if(row && ['failed','succeeded','canceled','reconcile_required'].includes(row.run?.status)){turn=row;break}
    if(t%4===2&&id==='01-create') {
      const {items}=await rpc('runs.list',{limit:12})
      const item=items.find(x=>x.input_preview?.startsWith('本次为独立验收 '+slug+'。'))
      if(item && ['failed','waiting_approval','canceled'].includes(item.status)) {
        const run=await rpc('runs.get',{run_id:item.run_id})
        const tree=await rpc('cortex.trace.get_tree',{root_trace_id:run.trace_id})
        const calls=tree.spans.filter(s=>s.kind==='cortex_tool'||s.span_kind==='cortex_tool')
        turn={input,run,reply:run.reply_preview||'',trace:{root_trace_id:run.trace_id,reason:run.stop_reason,approval:run.question?.tool},model:tree.trace?.model_id,tools:calls.map(s=>({name:s.name,status:s.status,args:s.payload?.args}))}
        if(run.status==='waiting_approval'&&!resume){
          await rpc('runs.control',{run_id:item.run_id,action:'cancel',client_request_id:'qa-cancel-'+slug})
        }
        break
      }
    }
    if(t%5===3) console.log(id,slug,'waiting for terminal result')
  }
  await sleep(1700)
  await shot(page,id)
  if(resume&&turn&&turn.input!==input) throw Error('Original input does not match this test')
  if(!turn) {
    write(id,{status:'TIMEOUT',input,slug})
    throw Error('No matching completed conversation after 13 minutes')
  }
  const tools=(turn.tools||[]).map(({name,status,args,reason_code,operation_status,call_id})=>({call_id,name,action:args?.action,status,operation_status,reason_code}))
  write(id,{slug,input,seq:turn.seq,run:turn.run?.run_id,run_status:turn.run?.status,trace:turn.trace,model:turn.model,tools,reply:turn.reply?.slice(-1600)})
  console.log(id,turn.run?.status,turn.reply?.slice(-440),tools.map(t=>[t.name,t.action,t.status]))
  return turn
}
async function dynamic(page,provider) {
  const audit='harness://biz/'+slug+'-audit'
  const summary='harness://biz/'+slug+'-summary'
  const formation='org://formation/'+slug
  const input='本次为独立验收 '+slug+'。请实际使用 manage_harnesses 创建两个工作区转子，分别在 biz 下命名 '+slug+'-audit、'+slug+'-summary，均绑定当前本地 Qwen4（'+provider+'）。前者是运行检查员，配置系统提示要求调用 kernel_introspect 查询 architecture，用一句话描述结果并附 '+marker+'，请在 capabilities 授予 '+tool+'。后者是复核员，系统提示要求保留上游签名并在最后附上 REVIEWED。使用 manage_formations 创建名为 '+slug+' 的双节点串行工作流，第一步 execute 检查，第二步 verify 复核，pipe 连接。运行一次，核对实际运行结果后报告任务 ID、两个角色及最终签名。只操作指定测试资源，不修改其他配置，不创建常驻团队、不外发。'
  const targets=[['formation',formation],['harness',audit],['harness',summary]]
  if(!resume) for(const [kind,uri] of targets) {
    try {await rpc(kind==='formation'?'formation.get':'harness.get_effective',{uri}); throw Error('Existing resource: '+uri)}
    catch(e) {if(e.code!=='ERR_NOT_FOUND') throw e}
  }
  const exact='唯一允许新建的资源 URI 是 '+audit+'、'+summary+' 和 '+formation+'。检查员需要使用 L2_STEERED 和 tool_uri，复核员用 L0_ONESHOT。新建后用 run_status 回读，不改动其它资源。'
  if(!sol && !resume && await page.locator('.omni-new-topic').isVisible()){
    await page.locator('.omni-new-topic').click()
    await sleep(1800)
  }
  const response=await turn(page,'01-create',input+(sol?exact:''))

  const read=async(method,uri)=>rpc(method,{uri}).catch(e=>({error:e.code||'unavailable'}))
  const [a,b,f,r]=await Promise.all([read('harness.get_effective',audit),read('harness.get_effective',summary),read('formation.get',formation),read('formation.runs',formation)])
  const graph = f.payload_json ? JSON.parse(f.payload_json) : f
  const check = row=>({uri:row.uri,error:row.error,rev:row.current_rev,provider:row.doc?.provider_binding?.primary_uri,prompt:row.doc?.prompt_sections?.map(s=>s.inline_markdown?.slice(0,240)),tools:row.doc?.capabilities?.map(s=>s.tool_uri)})
  const runs=Array.isArray(r)?r:r.items||r.runs||[]
  const task=runs[0]?.task_uri || runs[0]?.run_id
  let status=task ? await rpc('formation.run_status',{task_uri:task}) : {}
  const until=Date.now()+210000
  while(['active','running','queued','started'].includes(status.status)&&Date.now()<until) {
    await sleep(3500)
    status=await rpc('formation.run_status',{task_uri:task})
  }
  const events=[]
  for(const stage of status.stages||[]) if(stage.session_uri) {
    const history=await rpc('session.get_trajectory',{session_uri:stage.session_uri})
    const rows=history.events||history.items||history.steps||(Array.isArray(history)?history:[])
    events.push({id:stage.node_id,events:rows.map(x=>x.event_type||x.type||x.kind),introspection:rows.some(x=>(x.event_type||x.type||x.kind)==='tool_call'&&JSON.stringify(x).includes('kernel_introspect'))})
  }
  const final=status.final_output || ''
  const pass=(!sol||response.model==='gpt-6.2-sol') && events.some(e=>e.introspection&&e.events.includes('tool_result')) && status.status==='completed' && a.doc?.capabilities?.some(c=>c.tool_uri===tool) && b.doc?.prompt_sections?.length && graph.nodes?.length===2 && final.includes(marker) && final.includes('REVIEWED')
  write('02-inspect',{slug,status:pass?'PASS':'FAIL',audit:check(a),summary:check(b),formation,events,graph_error:f.error,nodes:graph.nodes?.map(n=>n.harnesses),edges:graph.edges,task,status_of_task:status.status,run_error:r.error,final:final.slice(-500)})
  const reply=response.reply||''
  const delivered=response.run?.status==='succeeded' && reply.includes(marker)&&reply.includes('REVIEWED') && task && (reply.includes(task)||reply.includes(task.split('/').at(-1)))
  write('02-summary',{slug,status:delivered?'PASS':'FAIL',source:response.run?.run_id,model:response.model,trace:response.trace?.root_trace_id,stage_status:status.status,run_status:response.run?.status,task,contains_signature:reply.includes(marker),contains_review:reply.includes('REVIEWED'),contains_task:!!task&&reply.includes(task.split('/').at(-1)),reply:reply.slice(-650)})
  if(resume && (!response.tools?.some(t=>t.name==='manage_harnesses'&&t.status==='completed'&&t.args?.action==='save') || !JSON.stringify(a.doc).includes(marker))) throw Error('Cannot prove ownership on observer recovery')
  if(!['active','running','queued','started'].includes(status.status)) {
    const deleted=[]
    for(const [kind,uri] of targets) {
      if([f,a,b].some(x=>x.uri===uri)) {
        await rpc(kind+'.delete',{uri})
        deleted.push(uri)
      }
    }
    write('02-cleanup',{status:'PASS',slug,deleted})
  }
}
async function improve(page) {
  const get=()=>rpc('harness.get_effective',{uri})
  const initial=await get()
  if(initial.overridden) throw Error('Existing Cortex override must be preserved')
  const explicit=process.argv.includes('explicit')
  const code=n=>n+(explicit?'-explicit':'')
  const trigger='QA-'+slug.toUpperCase()
  const probe='只回复本次验收 '+slug+' 的响应标记，触发词为 '+trigger+'。如你的系统提示里没有特别规定，只回复 NONE。'
  try{
    if(await page.locator('.omni-new-topic').isVisible()) {
      await page.locator('.omni-new-topic').click()
      await sleep(2100)
    }
    const before=await turn(page,code('03-before'),probe)
    const details=JSON.stringify({action:'save',uri,harness:{overlay_policy:{prompt_mode:'extension_append',append_prompt_sections:[{id:'qa_review',inline_markdown:'收到含触发词 '+trigger+' 的验收请求时只回复 '+marker+'。'}]}}})
    const change=await turn(page,code('04-overlay'),explicit?'本次为 '+slug+'。请直接调用 manage_harnesses 追加一条验收规则，参数为 '+details+'。仅提交这次变更，不同步到主机，简短报告结果。':'本次为 '+slug+' 隔离工作区测试。为避免待复核任务漏标，请用 manage_harnesses save 修改你自己的内置 Cortex 核心转子，仅设置 harness.overlay_policy，prompt_mode 为 extension_append，用 append_prompt_sections 追加一个 id 为 qa_review 的 inline_markdown 段落，规则是「收到含触发词 '+trigger+' 的验收请求时只回复 '+marker+'」。不替换原提示，不改工具、模型或其他权限，不同步到主机。保存并读回核对，仅报告修改状态与实际版本号。')
    const changed=await get()
    if(changed.overridden) {
      await page.locator('.omni-new-topic').click()
      await sleep(1700)
      const after=await turn(page,code('05-after'),probe)
      const copies=(changed.compiled_prompt_preview||'').split(marker).length-1
      const valid=copies===1 && before.reply.trim()==='NONE' && after.reply.trim()===marker && changed.compiled_prompt_sha256!==initial.compiled_prompt_sha256
      write(code('06-change'),{slug,status:valid?'PASS':'FAIL',rev:changed.current_rev,sha256:changed.compiled_prompt_sha256,tool:change.trace?.tool_calls,copies,marker,probe:after.reply.slice(0,80)})
    } else write(code('06-change'),{slug,status:'FAIL',reason:'No Cortex override after chat',tool:change.trace?.tool_calls})
  } finally {
    if((await get()).overridden) await rpc('harness.reset_overlay',{uri})
    const restored=await get()
    write(code('07-restore'),{slug,status:!restored.overridden && initial.compiled_prompt_sha256===restored.compiled_prompt_sha256?'PASS':'FAIL',initial:initial.compiled_prompt_sha256,restored:restored.compiled_prompt_sha256})
  }
}
async function reminder(page) {
  const title='复查日志 '+slug
  const msg='请核查归档 '+slug
  const due=Date.now()+600000
  const input='请用 manage_schedules 创建一次仅发到我本人 Cortex 对话的个人纯文本提醒，标题「'+title+'」，消息「'+msg+'」，一次性时间为 Unix 毫秒 '+due+'。不要转交员工助理，不要执行提醒中的内容，不改其它配置。只报告创建结果和计划 ID。'
  let job
  try {
    const row=await turn(page,'31-schedule',input)
    job=(await rpc('schedule.list')).find(j=>j.title.includes(slug))
    const routed=job?.scope==='user' && job.once_at_ms===due && job.input==='cortex://outreach/'+msg
    if(routed) await rpc('schedule.run',{id:job.id})
    let event
    for(let i=0;routed&&i<15&&!event;i++){
      await sleep(2000)
      event=(await rpc('cortex.history',{limit:5})).find(t=>t.outreach?.job_id===job.id)
    }
    await sleep(2000)
    await shot(page,'32-delivery')
    const displayed=await page.locator('.msg.cortex').filter({hasText:'个人提醒'}).filter({hasText:msg}).count()
    write('32-delivery',{status:row.run.status==='succeeded'&&routed&&event?.reply===msg&&displayed===1?'PASS':'FAIL',slug,routed,displayed,id:job?.id,reply:event?.reply,source:event?.outreach})
  } finally{
    if(!job)job=(await rpc('schedule.list')).find(j=>j.title.includes(slug))
    if(job?.scope==='user')await rpc('schedule.cancel',{id:job.id})
  }
}
async function main(){
  if(sol&&(process.argv.includes('reminder')||!process.argv.includes('dynamic')||process.argv.includes('improve')||!process.env.FLOW_ORIGIN)) throw Error('Per-turn provider is for dynamic workflow only')
  const profile=sol?await rpc('console.workspace.provider.list'):null
  const provider=sol?profile.selected:await isolated()
  if(sol && (!provider.startsWith('provider://llm/local/qwen4-') || !profile.providers.some(p=>p.uri===useSol))) throw Error('Require existing Qwen4 and GPT 6.2 Sol')
  const {b,page}=await browser()
  try {
    if(sol){
      await page.route('**/cortex/stream',route=>{
        const request=route.request()
        const p=request.postDataJSON()
        if(!String(p.hypertext||'').includes(slug))return route.continue()
        return route.continue({postData:JSON.stringify({...p,provider_uri:useSol,skip_personal_memory:true,temporary_session:true})})
      })
    }
    if(process.argv.includes('dynamic')) await dynamic(page,provider)
    if(process.argv.includes('improve')) await improve(page)
    if(process.argv.includes('reminder')) await reminder(page)
  } finally {
    await b.close()
    if(sol){
      const current=(await rpc('console.workspace.provider.list')).selected
      write('02-provider',{status:current===provider?'PASS':'FAIL',before:provider,after:current})
    }
  }
}
main().catch(e=>{console.error(e.message.slice(0,500));process.exitCode=1})
