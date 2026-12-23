// The prompt is independent of the uploaded order. No cloud secrets enter the page.
const fs=require('node:fs'),path=require('node:path'),{chromium}=require('playwright')
const url=process.env.KQ_URL, name=process.env.KQ_PREFIX, batch=process.env.KQ_BATCH
const vault='vault://data/storage/'+process.env.KQ_SCOPE
if(!/^kqqa-llm-[a-f0-9]{16}$/.test(process.env.KQ_SCOPE)||!/^[-a-z0-9]+$/.test(name)||!/^spark-[-a-z0-9]+$/.test(batch)||url!=='http://127.0.0.1:23779/')throw Error("Use the assigned SSH tunnel and a fresh run")
const root=path.resolve(__dirname,'../../runs',batch)
async function main(){
 const browser=await chromium.launch({channel:'chrome'})
 try{
 const c=await browser.newContext({locale:'zh-CN',timezoneId:'Asia/Shanghai',viewport:{width:1540,height:1050}})
 const rpc=async(method,params={})=>{
   const res=await c.request.post(url+'rpc',{data:{jsonrpc:'2.0',id:1,method,params},headers:{Origin:url},timeout:50000})
   const d=await res.json()
   if(d.error) throw Error(method+' '+d.error.ksp_code)
   return d.result
 }
 const {token}=await rpc('iam.login',{username:'founder',password:process.env.KQ_PASSWORD})
 if(!token)throw Error('login')
 await c.addCookies([{name:'kernuq_session',value:token,url}])
 const who=await rpc('cortex.runtime_profile'),infra=await rpc('console.infra.status')
 if(who.node_id!=='kq-qa-cloudflow'||!infra.can_manage||infra.object_storages.length!==1||infra.object_storages[0].uri!==vault)throw Error('Not isolated')
 if(!(await rpc('console.workspace.provider.list')).selected.includes('local/qwen4-'))throw Error('Local Qwen4 required')
 const page=await c.newPage()
 page.setDefaultTimeout(145000)
 const graph=process.env.KQ_REUSE_WORKFLOW
 if(graph&&!/^org:\/\/formation\/[a-z0-9_.-]{1,64}$/.test(graph))throw Error('Invalid graph')
 const prompt=graph?
 '[QA-'+name+'] 请运行已有入库复核流程 '+graph+' 一次。该流程已经配置好本地 Qwen4 和授权存储 '+vault+'，直接使用现有定义。输入任务为从 incoming/ 找到唯一 JSON 单据，按实收减破损计算合格数，写入 checked/result.json（只含原批次 batch、整数 accepted）并读回。按正常审批流程执行，等我在收件箱批准。完成后向我汇报任务 ID、批次、数量、写入和读回的实际结果。不要另建资源或重新部署，不要重复启动。':
 '[QA-'+name+'] 请在此隔离工作区为仓库建立并实际运行一个临时 MicroAgent 业务流程。请自行设计分工、各自的 Harness 和工具权限，按任务需要新建并串接，使用已选本地 Qwen4。业务目标是从指定的云存储 '+vault+' 的 incoming/ 下找到唯一一份 JSON 入库单，独立复核，按实收数减破损数计算合格数。把结果作为一个仅包含原批次号 batch 和整数 accepted 的 JSON 对象写入同一存储的 checked/result.json，再回读复核。向我汇报实际编号、数量、任务 ID 及核对结果。只可读取上述单据与结果、创建这份结果，创建本次临时流程和转子。不要操作其他资源，不建常驻团队，不外发、不用 Shell、脚本或其他存储。不知道的数据不要猜测。如发生阻塞请如实说明。'
 const trace=path.join(root,'traces',name+'-chat.json')
 const history=process.env.KQ_HISTORY_ONLY
 if(history&&!/^[a-z0-9-]+$/.test(history))throw Error('Bad history label')
 if(!history&&fs.existsSync(trace))throw Error('Run already logged')
 const panel=page.locator('.omni-panel')
 const shot=async label=>{
   const file=path.join(root,'screenshots',name+'-'+label+'.png')
   if(fs.existsSync(file))throw Error('Use a fresh name')
   await panel.screenshot({path:file,animations:'disabled',timeout:30000})
 }
 await page.goto(url,{waitUntil:'commit'})
 await page.getByRole('navigation',{name:'程序坞'}).waitFor()
 if(!await panel.isVisible())await page.keyboard.press('Control+k')
 const send=panel.getByRole('button',{name:'发送需求',exact:true})
 await send.waitFor()
 if(history){
   const prior=JSON.parse(fs.readFileSync(trace,'utf8'))
   const item=JSON.parse(fs.readFileSync(path.join(root,'traces',name+'-delivery.jsonl'),'utf8'))
   if(!item.ok||prior.status!=='succeeded'||!prior.prompt.startsWith('[QA-'+name+']')||
      !prior.prompt.includes(vault)||!item.task.startsWith('org://task/formation/frun_'))throw Error('Wrong run')
   const task=item.task.split('/').pop()
   const card=panel.locator('.msg.cortex .chat-report').filter({hasText:task})
   await card.waitFor({timeout:60000})
   const txt=await card.innerText()
   const widgets=await card.locator('[data-sdui-widget]').evaluateAll(els=>els.map(el=>el.dataset.sduiWidget))
   const overflow=await card.evaluate(el=>el.scrollWidth-el.clientWidth)
   const textOk=txt.includes(item.expected.batch)&&txt.includes('checked/result.json')&&
     txt.split(/[^0-9]/).includes(String(item.expected.accepted))&&!txt.includes('kernuq-report')
   if(!textOk||!widgets.length||overflow>1)throw Error('Invalid restored SDUI card')
   const label=name+'-history-'+history, screenshot=path.join(root,'screenshots',label+'.png')
   if(fs.existsSync(screenshot))throw Error('Use a fresh history label')
   await card.screenshot({path:screenshot,animations:'disabled',timeout:15000})
   const event={case:'chat.history',ok:true,run:prior.run,task,widgets,overflow,textOk}
   fs.writeFileSync(path.join(root,'traces',label+'.jsonl'),JSON.stringify(event)+'\n',{flag:'wx'})
   console.log('history restored',task)
   return
 }
 console.log('composer ready')
 const topic=page.locator('.omni-new-topic')
 if(await panel.locator('.msg.user').count()&&await topic.isVisible()&&await topic.isEnabled())await topic.click({timeout:12000})
 await page.waitForTimeout(1200)
 await panel.getByRole('textbox').last().fill(prompt)
 await send.click({timeout:15000})
 console.log('sent')
 await panel.locator('.msg.user').last().filter({hasText:'[QA-'+name+']'}).waitFor()
 await shot('request')
 console.log('submitted',name)
 let waiting=false
 for(let i=0;i<150;i++){
   await page.waitForTimeout(4500)
   const {items}=await rpc('runs.list',{limit:12})
   const item=items.find(r=>r.input_preview?.startsWith('[QA-'+name+']'))
   if(!item)continue
   if(i%6===0)console.log(item.status)
   if(item.status==='waiting_dependency'&&!waiting){
      waiting=true
      const file=path.join(root,'traces',name+'-waiting.jsonl')
      await shot('waiting')
      const event={case:'waiting_dependency',ok:item.stop_reason==='job_running'&&!item.question,run:item.run_id,seq:item.seq,reason:item.stop_reason}
      fs.writeFileSync(file,JSON.stringify(event)+'\n',{flag:'wx'})
      console.log('pending',event.ok)
   }
   if(['succeeded','failed','waiting_approval','canceled','reconcile_required'].includes(item.status)){
      await page.waitForTimeout(2500)
      await shot(item.status)
      const matches=(await rpc('cortex.history',{limit:12})).filter(r=>r.input===prompt)
      const turn=matches.find(r=>item.conversation_seq && r.seq===item.conversation_seq) || matches[0]
      const record={prompt,run:item.run_id,status:item.status,model:turn?.model,trace:turn?.trace?.root_trace_id,
        tools:turn?.tools?.map(t=>({name:t.name,action:t.args?.action,status:t.status,reason:t.reason_code})),reply:(turn?.reply||item.reply_preview)?.slice(-1800)}
      const data=JSON.stringify(record,null,2)
      if(/LTAI|AKID|access_key|secret_key|bearer [a-z0-9_.-]{10}/i.test(data)||data.includes(token))throw Error('redaction')
      fs.writeFileSync(trace,data,{flag:'wx'})
      console.log(item.status,record.model,record.tools?.length)
      return
   }
 }
 await shot('timeout')
 throw Error('timeout')
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e.message.split('\n')[0].slice(0,135));process.exitCode=1})
