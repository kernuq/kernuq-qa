// Run with a dedicated Chromium context. No cookies or raw model logs on disk.
const {chromium} = require('playwright')
const fs = require('node:fs')
const path = require('node:path')
const crypto = require('node:crypto')
const cases = require('../../cases/spark-office/prompts.json')
const out = path.resolve(__dirname,'../../runs',process.env.KQ_BATCH||'spark-1223-retest')
const url = new URL(process.env.KQ_URL)
if (url.hostname !== '127.0.0.1') throw Error('Use a dedicated SSH loopback forward')
const pause = ms => new Promise(r=>setTimeout(r,ms))
async function run(){
 const b=await chromium.launch({channel:'chrome'})
 try {
  const c=await b.newContext({locale:'zh-CN',viewport:{width:1480,height:990}})
  const p=await c.newPage()
  const panel=p.locator('.omni-panel')
  const send=panel.getByRole('button',{name:'发送需求',exact:true})
  const pd=p.getByRole('button',{name:/选择本轮驱动/})
  const name=process.env.KQ_PREFIX||'office'
  const shot=async k=>panel.screenshot({path:path.join(out,'screenshots',name+'-'+k+'.png')})
  async function open() {
   await p.getByRole('navigation',{name:'程序坞'}).waitFor({timeout:120000})
   if(!await panel.isVisible()) await p.keyboard.press('Control+k')
   await panel.waitFor()
   await send.waitFor({timeout:90000})
   if(!/qwen4/i.test(await pd.innerText())) {
    await pd.click()
    await p.getByRole('option',{name:/qwen4/i}).first().click()
    await pd.filter({hasText:/qwen4/i}).waitFor()
   }
  }
  if(process.env.KQ_PASSWORD){
   const login=await c.request.post(new URL('/rpc',url).href,{data:{jsonrpc:'2.0',id:1,method:'iam.login',params:{username:'founder',password:process.env.KQ_PASSWORD}}})
   const token=(await login.json()).result?.token
   if (!token) throw Error('Login failed')
   await c.addCookies([{name:'kernuq_session',value:token,url:url.origin}])
  }
  await p.goto(url.href,{waitUntil:'commit',timeout:90000})
  await open()
  for(const key of process.argv.slice(2)){
   console.log("starting",key,new Date().toISOString())
   if(key==='table'){
    const entry=panel.getByRole('button',{name:'预览 Kernuq系统使用教程.docx'}).last()
    await entry.click({timeout:30000})
    const dialog=p.locator('dialog.chat-dialog')
    const viewer=dialog.locator('[data-office-viewer="docx"]')
    await viewer.locator('table').first().waitFor({state:'attached',timeout:60000})
    for(const width of [1480,390]){
     await p.setViewportSize({width,height:width===390?820:990})
     await pause(550)
     const measure=await viewer.locator('table').evaluateAll(tables=>tables.map(el=>({
      rows:el.rows.length,height:el.offsetHeight,viewport:el.parentElement.clientHeight,
      width:el.parentElement.clientWidth,scroll:el.parentElement.scrollWidth
     })))
     const fit=await dialog.evaluate(el=>el.clientWidth>=el.scrollWidth-1 && el.getBoundingClientRect().right<=innerWidth+1)
     const record={width,measure,fit,ok:fit&&measure.length===3&&measure.every((m,i)=>m.rows===[4,7,8][i]&&m.viewport>=m.rows*20)}
     await viewer.locator('table').first().scrollIntoViewIfNeeded()
     await dialog.screenshot({path:path.join(out,'screenshots',name+'-table-'+width+'.png')})
     fs.appendFileSync(path.join(out,'traces',name+'-table.jsonl'),JSON.stringify(record)+'\n',{flag:'a'})
     console.log(JSON.stringify(record))
     if(!record.ok)process.exitCode=1
    }
    await p.keyboard.press('Escape')
    await p.setViewportSize({width:1480,height:990})
    continue
   }
   if(key==='preview'||key==='cloud-preview'){
    const checks=[]
    const examples=[
     ['word','KQ1223-简报.docx',['库存','抽检']],
     ['slides','KQ1223-仓储.pptx',['到货','抽检']],
     ['excel','KQ1223-库存.xlsx',['苹果','梨','合计']],
     ['tutorial','Kernuq系统使用教程.docx',['Kernuq','使用教程','快速上手']]
    ]
    if(key==='cloud-preview'){
     examples.pop()
     const expected=[...examples.map(([,file])=>file),'KQ1223-V1.txt','KQ1223-抽检.pdf']
     for(const file of expected){
      const preview=panel.getByRole('button',{name:'预览 '+file,exact:true})
      await preview.first().waitFor({timeout:30000})
      const count=await preview.count()
      checks.push({id:'card',file,count,ok:count===1})
     }
     await shot('cards')
    }
    for(const [id,file,words] of examples) {
     const entry=panel.getByRole('button',{name:'预览 '+file}).last()
     const record={id,file,ok:false}
     try{
      await entry.click({timeout:12000})
      const dialog=p.locator('dialog.chat-dialog')
      await dialog.locator('.chat-preview .panel').waitFor({timeout:35000})
      const content=await dialog.innerText()
      record.ok=words.every(word=>content.includes(word))
      await dialog.screenshot({path:path.join(out,'screenshots',name+'-preview-'+id+'.png')})
     }catch(e){record.error=e.name}
     finally{if(await p.locator('dialog.chat-dialog').isVisible()) await p.keyboard.press('Escape')}
     checks.push(record)
     console.log(id,record.ok)
    }
    fs.writeFileSync(path.join(out,'traces',name+'-'+key+'.jsonl'),checks.map(x=>JSON.stringify(x)+'\n').join(''),{flag:'wx'})
    if(checks.some(x=>!x.ok))process.exitCode=1
    continue
   }
   if(!cases[key]) throw Error('Unknown case')
   const record={key,at:new Date().toISOString()}
   const msg=panel.locator('.msg.cortex').last()
   await panel.getByRole('textbox').last().fill(cases[key])
   await send.click()
   await panel.locator('.msg.user').last().filter({hasText:cases[key].slice(0,11)}).waitFor({timeout:15000})
   await pause(1200)
   const end=Date.now()+440000
   const network=key==="download"||key==="direct"
   while(Date.now()<end){
    if(await send.isVisible() && !await panel.getByRole('region',{name:'进行中的任务'}).count() && (!network || (await msg.innerText()).includes("714d11bfcbc001f98cd8a"))) break
    if(await panel.getByRole('button',{name:'仅批准这一次'}).isVisible()){
     await shot(key+'-confirm')
     console.log(key,'requires review')
     return
    }
    await pause(2000)
   }
   await pause(1500)
   await shot(key)
   const reply=await msg.innerText()
   record.model=/via qwen4/i.test(reply)?'qwen4':'check-trace'
   record.ready=await send.isVisible() && (!network || reply.includes("714d11bfcbc001f98cd8a"))
   record.attachments=(await msg.getByRole('button',{name:/预览 .*(KQ1223|Kernuq系统使用教程)/i}).allTextContents()).map(s=>s.slice(0,100))
   record.errors=reply.match(/ERR_[A-Z_]+/g)||[]
   record.digest=crypto.createHash('sha256').update(reply).digest('hex')
   console.log(key,record.ready,record.attachments,record.errors)
   fs.writeFileSync(path.join(out,'traces',name+'-'+key+'.json'),JSON.stringify(record,null,2),{flag:'wx'})
   if(!record.ready) throw Error('check pending turn')
  }
  await p.reload({waitUntil:'commit',timeout:90000})
  await open()
  await pause(3000)
  await shot('reload')
  console.log('restored cards',await panel.getByRole('button',{name:/预览 .*(KQ1223|Kernuq系统使用教程)/i}).count())
 } finally { await b.close() }
}
run().catch(e=>{console.error(e.message.split('\n')[0]);process.exitCode=1})
