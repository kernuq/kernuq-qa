const {isolated,write,rpc,browser,shot,sleep}=require('./common.cjs')
const slug='kqf-remind-'+Date.now().toString(36)
async function main(){
  await isolated()
  const {b,page}=await browser()
  const panel=page.locator('.omni-panel')
  let id
  try {
    for(let n=0;n<60;n++) { const r=await rpc('runs.list',{limit:5}); if(!r.items.some(x=>['running','retry_wait','queued'].includes(x.status)))break; await sleep(4000) }
    const pre=(await rpc('cortex.history',{limit:1})).at(-1)?.seq || 0
    const text='在 Cortex 中提醒我复查本次测试文件 '+slug+'。'
    const job={scope:'user',title:slug,timezone:'Asia/Shanghai',once_at_ms:Date.now()+60000,input:'cortex://outreach/'+text}
    await panel.locator('.knq-cmp-editor').click()
    await page.keyboard.insertText('/schedule-create '+JSON.stringify(job))
    await panel.getByRole('button',{name:'发送需求',exact:true}).click()
    for(let i=0;i<10&&!id;i++){
      await sleep(1800)
      id=(await rpc('schedule.list')).find(j=>j.title===slug)?.id
    }
    await shot(page,'21-create')
    if(!id) { write('21-create',{status:'FAIL',reason:'No schedule after browser command',slug});return }
    write('21-create',{status:'PASS',slug,job,id})
    let runs=[]
    const until=job.once_at_ms+180000
    while(Date.now()<until){
      await sleep(4500)
      runs=await rpc('schedule.history',{id})
      if(runs.length&&runs[0].state!=='running') break
    }
    await sleep(6500)
    const live=await panel.innerText()
    const turns=await rpc('cortex.history',{limit:10})
    const notes=turns.filter(t=>t.seq>pre && !t.input.includes('/schedule-create') && t.reply.includes(slug))
    const displayed=await panel.locator('.msg.cortex').filter({hasText:slug}).count()
    await shot(page,'22-live')
    const matches=notes.map(({seq,model,reply})=>({seq,model,reply:reply.slice(-140)}))
    const found=live.includes(text)&&displayed>0
    write('22-live',{status:runs.length===1 && runs[0]?.state==='completed' && matches.length===1 && found?'PASS':'FAIL',slug,id,runs,matches,displayed})
    if(matches.length) {
      await page.reload({waitUntil:'domcontentloaded'})
      await page.waitForTimeout(4200)
      if(!await panel.isVisible()) await page.keyboard.press('Control+k')
      await panel.locator('.knq-cmp-editor').waitFor()
      await sleep(3500)
      const kept=(await panel.innerText()).includes(text)
      await shot(page,'23-refresh')
      write('23-refresh',{status:kept?'PASS':'FAIL',slug,id})
    }
  }finally{
    if(id)await rpc('schedule.cancel',{id}).catch(e=>console.warn(e.code))
    await b.close()
  }
}
main().catch(e=>{console.error(e.message.slice(0,320));process.exitCode=1})
