const {rpc,isolated,write,browser,shot,sleep}=require('./common.cjs')
const slug=process.env.FLOW_SLUG
if(!/^kqf-[a-z0-9-]{3,20}$/.test(slug))throw Error('Use the matching workflow run slug')
async function main(){
  await isolated()
  const {b,page}=await browser()
  const marker='OK-'+slug.toUpperCase()
  try {
    const t=(await rpc('cortex.history',{limit:15})).find(t=>t.reply?.includes(marker)&&t.reply.includes('kernuq-report'))
    if(!t)throw Error('No SDUI workflow report')
    const panel=page.locator('.omni-panel')
    const reply=panel.locator('.msg.cortex').filter({hasText:marker}).last()
    const filter=reply.locator('input').first()
    await filter.waitFor()
    await filter.evaluate(el=>el.scrollIntoView({block:'center'}))
    await sleep(900)
    const before=await reply.locator('tbody tr').count()
    await shot(page,'33-report')
    await filter.fill('签名')
    await sleep(750)
    const rows=await reply.locator('tbody tr').allInnerTexts()
    await shot(page,'34-filter')
    const matched=rows.length===2&&rows.some(x=>x.includes(marker))&&rows.some(x=>x.includes('REVIEWED'))
    write('34-filter',{slug,trace:t.trace?.root_trace_id,status:before>2&&matched?'PASS':'FAIL',before,rows})
  } finally{await b.close()}
}
main().catch(e=>{console.error(e.message.slice(0,230));process.exitCode=1})
