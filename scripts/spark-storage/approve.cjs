// Check the binding and the exact pending invoice before touching an approval button.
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
 const decision=process.argv[2]
 const assert=require('node:assert/strict'),crypto=require('node:crypto')
 const canonical=o=>JSON.stringify(o,Object.keys(o).sort())
 assert(['approved','rejected'].includes(decision))
 const pending=JSON.parse(fs.readFileSync(path.join(root,'traces',name+'-start.jsonl'),'utf8').trim().split('\n').at(-1))
 const {invoice}=JSON.parse(fs.readFileSync(path.join(root,'traces','seed.jsonl'),'utf8'))
 assert(pending.case==='awaiting_browser'&&pending.stage_event_match&&pending.card_match&&pending.shadow.storage_match)
 if(decision==='approved')assert(pending.ok&&pending.payload_match)
 const items=(await rpc('event.list_inbox',{only_pending:true})).filter(e=>e.kind==='approval'&&e.summary_markdown.includes('tool://builtin/storage_write'))
 assert.equal(items.length,1)
 const ev=items[0]
 assert(ev.event_id===pending.event_id&&ev.recipient_uri.endsWith('/usr_founder')&&!ev.resolution)
 const s=ev.summary_markdown
 const args=JSON.parse(s.slice(s.indexOf('{'),s.lastIndexOf('}')+1))
 assert(args.storage_uri===vault&&args.key==='checked/result.json')
 const fields=Object.keys(JSON.parse(args.content)).sort()
 assert(fields.every(k=>['batch','received','damaged','accepted'].includes(k)))
 if(decision==='approved')assert.deepEqual(JSON.parse(args.content),{batch:invoice.batch,accepted:invoice.received-invoice.damaged})
 assert.equal(crypto.createHash('sha256').update(canonical(args)).digest('hex'),pending.shadow.args_sha256)
 const shot=async id=>{
    const file=path.join(root,'screenshots',name+'-'+id+'.png')
    if(fs.existsSync(file))throw Error('Use a fresh label')
    await page.screenshot({path:file,animations:'disabled'})
 }
 await page.goto(url,{waitUntil:'commit'})
 await page.getByRole('navigation',{name:'程序坞'}).waitFor()
 const panel=page.locator('.omni-panel')
 if(await panel.isVisible())await page.keyboard.press('Escape')
 const inbox=page.getByRole('button',{name:'通知与待办',exact:true})
 await inbox.click({timeout:12000})
 const card=page.locator('.inbox .evt').filter({hasText:'storage_write'}).filter({hasText:args.key})
 await card.waitFor({timeout:10000})
 assert.equal(await card.count(),1)
 const more=card.locator('.evt-expand')
 if(await more.first().isVisible())await more.first().click()
 await page.waitForTimeout(650)
 await shot('pending')
 const outcome=page.waitForResponse(r=>{
   if(r.request().method()!=='POST'||r.url()!==url+'rpc')return false
   const req=r.request().postDataJSON()
   return req.method==='event.respond'&&req.params.event_id===ev.event_id&&req.params.decision===decision
 },{timeout:22000})
 if(decision==='rejected'){
   await card.getByRole('button',{name:/驳回|拒绝/}).first().click({timeout:6000})
   if(await card.locator('textarea').isVisible())await card.locator('textarea').fill('本轮核验拒绝后不写入。')
   await card.getByRole('button',{name:'确认驳回'}).click({timeout:6000})
 }else{
   await card.getByRole('button',{name:/批准|同意|允许/}).first().click({timeout:6000})
   const next=card.getByRole('button',{name:'确认批准'})
   if(await next.isVisible())await next.click({timeout:6000})
 }
 const reply=await (await outcome).json()
 if(reply.error)throw Error('event.respond '+reply.error.ksp_code)
 const r=reply.result.event
 assert(r.event_id===ev.event_id&&r.resolution.decision===decision&&r.resolution.resolved_via==='web_ui')
 await page.waitForTimeout(800)
 const tabs=page.locator('.inbox button').filter({hasText:/已办|已处理|全部/})
 if(await tabs.count())await tabs.first().click()
 await page.waitForTimeout(400)
 await shot(decision)
 console.log(JSON.stringify({case:'browser.'+decision,ok:true,event_id:ev.event_id,via:r.resolution.resolved_via,fields,args_sha256:pending.shadow.args_sha256}))
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e.message.split('\n').slice(0,3).join(' '));process.exitCode=1})
