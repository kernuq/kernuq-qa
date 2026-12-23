// Run on a disposable Spark instance (loopback SSH forward), or on a local demo build.
// No user data, model secrets, authentication headers or full response bodies are recorded.
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const { chromium } = require('playwright')
const [mode, origin, batch, locale = 'zh-CN'] = process.argv.slice(2)
assert(['demo','live'].includes(mode) && ['en','zh-CN'].includes(locale))
assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(origin) && /^[a-z0-9-]+$/.test(batch))
const dir = path.join(process.env.CARDS_OUTPUT || path.resolve(__dirname, '../../runs'), batch)
const stamp = 'cards-' + mode + '-' + locale
for (const kind of ['traces','screenshots']) fs.mkdirSync(path.join(dir,kind),{recursive:true})
const dest = path.join(dir,'traces',stamp+'.json')
assert(!fs.existsSync(dest), 'Use a fresh run ID')
const report = {at: new Date().toISOString(), mode, locale, checks:[], consoleErrors:0, serverErrors:0, rpcErrors:0}
const examples = fs.readFileSync(path.join(__dirname,'../../cases/spark-cards/README.md'),'utf8').split('\n').filter(s=>s.startsWith('> ')).map(s=>s.slice(2))
assert.equal(examples.length,3)
const render = '.msg.cortex .chat-report'
async function open(page) {
  await page.locator('.omni-panel, .dock, .kq-dock, .kq-win, .searchbar').first().waitFor({state:'visible'})
  if (!await page.locator('.omni-panel').isVisible()) await page.keyboard.press('Control+k')
  await page.locator('.omni-panel .knq-cmp-editor').waitFor()
}
async function snapshot(page, name, card) {
  const m = await card.evaluate(el => ({
    widgets:[...el.querySelectorAll('[data-sdui-widget]')].map(e=>e.dataset.sduiWidget),
    theme:document.documentElement.dataset.theme,
    density:document.documentElement.dataset.density,
    motion:document.documentElement.dataset.motion,
    lang:document.documentElement.lang,
    shell:document.querySelector('.kq-win,.kq-dock') ? 'webos':'classic',
    width:window.innerWidth,
    cardWidth:el.clientWidth, overflow:el.scrollWidth - el.clientWidth,
    threadOverflow:el.closest('.thread')?.scrollWidth - el.closest('.thread')?.clientWidth,
  }))
  const file = stamp+'-'+name+'.png'
  const pathToShot = path.join(dir,'screenshots',file)
  assert(!fs.existsSync(pathToShot))
  await card.screenshot({path:pathToShot, animations:'disabled'})
  report.checks.push({name, ...m, screenshot:file})
  assert(m.overflow <= 1 && !(m.threadOverflow > 1) && m.widgets.length > 0, 'Check card width or SDUI nodes')
}
async function turn(page, text, id) {
  const panel = page.locator('.omni-panel')
  const count = await panel.locator('.msg.user').count()
  const editor = panel.locator('.knq-cmp-editor')
  await editor.click()
  await page.keyboard.insertText(text)
  const [response] = await Promise.all([
    mode === 'live' ? page.waitForResponse(r=>r.url()===origin+'/cortex/stream') : undefined,
    panel.getByRole('button',{name:/^(发送需求|Send prompt)$/}).click(),
  ])
  await panel.locator('.msg.user').nth(count).waitFor()
  if (response) {
    const r = response
    assert(r.ok(),'Stream error')
    const packets = (await r.text()).trim().split('\n').filter(Boolean).map(s=>JSON.parse(s))
    const payload = packets.findLast(p=>p.result)?.result?.data_payload
    const tools = [...new Set([...packets.map(p=>p.tool?.name),...(payload?.tools || []).map(t=>t.name)].filter(Boolean))]
    report.checks.push({name:id, model: payload?.model, trace:payload?.run?.trace_id, status:payload?.run?.status, tools})
    assert.equal(payload?.run?.status,'succeeded')
    assert.equal(tools.length,0,'Unexpected tool use')
  }
  await panel.locator('.omni-state:not(.busy)').waitFor()
  const msg = panel.locator('.msg.user').last().locator('xpath=following::div[contains(concat(" ", normalize-space(@class), " "), " cortex ")][1]')
  await msg.locator('.chat-markdown').waitFor()
  return msg
}
async function exercise(page) {
  if (mode === 'live') {
    assert(process.env.CARDS_QA_NODE, 'Set CARDS_QA_NODE to the isolated runtime ID')
    const probe = await page.request.post(origin+'/rpc',{headers:{Origin:origin}, data:{id:1,jsonrpc:'2.0',method:'cortex.runtime_profile',params:{}}})
    assert.equal((await probe.json()).result?.node_id, process.env.CARDS_QA_NODE)
    const promptList = await page.request.post(origin+'/rpc',{headers:{Origin:origin},data:{id:2,jsonrpc:'2.0',method:'prompt.list',params:{}}})
    const consolePrompt = (await promptList.json()).result.find(p=>p.frontmatter?.prompt_id==='cortex.console')
    assert(consolePrompt?.body?.includes('kernuq-report'), 'The server does not have the report contract')
    report.prompt = {version:consolePrompt.frontmatter.version,source:consolePrompt.source_tier,sha256:consolePrompt.sha256_hash}
    if(process.env.CARDS_EMBEDDED === '1') assert.equal(report.prompt.source, 'embedded_default')
  }
  await page.addInitScript(lang=>localStorage.setItem('knq_locale',lang),locale)
  await page.goto(origin+'/?mode='+mode,{waitUntil:'domcontentloaded'})
  await open(page)
  const input = mode === 'live' ? examples[0] : locale === 'en' ? 'Show an SDUI report card for this workspace.' : '请给出工作区 SDUI 汇报卡片。'
  const first = await turn(page,input,'CARD-01')
  const card = first.locator('.chat-report')
  await card.waitFor({timeout:25000})
  const original = await card.innerText()
  if(mode==='live') {
    for (const value of ['归档巡检','12','9','3','75','超时']) assert(original.includes(value),'Missing expected sample value')
  }
  await snapshot(page,'wide',card)
  await (mode==='demo' ? page.locator('.omni-panel') : first).screenshot({path:path.join(dir,'screenshots',stamp+'-context.png'),animations:'disabled'})
  if(mode==='live') {
    const next = await turn(page,examples[1],'CARD-02')
    const table = next.locator('.chat-report [data-sdui-widget="DataTable"]')
    await table.waitFor({timeout:25000})
    const rows = await table.locator('tbody tr').allTextContents()
    assert.equal(rows.length,3)
    for (const [index,label] of ['南','东','北'].entries()) {
      assert(rows[index].includes(label))
      assert(rows[index].includes(['115','57','25'][index]))
    }
    await snapshot(page,'table',next.locator('.chat-report'))
    await table.getByRole('textbox').fill('东')
    assert.equal(await table.locator('tbody tr').count(),1)
    assert((await table.locator('tbody tr').innerText()).includes('东'))
    await snapshot(page,'filtered',next.locator('.chat-report'))
    const plain = await turn(page,examples[2],'CARD-04')
    assert.equal(await plain.locator('.chat-report').count(),0)
    assert((await plain.locator('.chat-markdown').innerText()).includes('已收到'))
    const implicit = await turn(page,'请用最方便值班主管快速查看的形式，汇总今天三类数据导入任务的完成率和异常原因，最后给出一条处置建议。订单 120 条处理 120 条，客户 50 条处理 40 条，合同 10 条处理 2 条，剩余均因网关超时。给出整体完成百分比，按类别对比。只使用这些数据，不调用工具，不生成文件。','CARD-07')
    const chosen = implicit.locator('.chat-report')
    const automatic = await chosen.isVisible()
    report.checks.push({name:'automatic-selection', selected:automatic})
    if(automatic) {
      assert((await implicit.innerText()).includes('90'), 'Expected 162/180 = 90%')
      await snapshot(page,'automatic',chosen)
    }
  }
  await page.reload({waitUntil:'domcontentloaded'})
  await open(page)
  const restored = page.locator(render).filter({hasText:original.split('\n')[0]}).last()
  await restored.waitFor({timeout:35000})
  assert.equal(await restored.innerText(),original,'History did not restore the report')
  const toggle = page.getByRole('button',{name:/^(Toggle appearance|切换明暗)$/})
  if (await toggle.count() && await page.locator('html').getAttribute('data-theme')==='dark') {
    await page.keyboard.press('Control+k')
    await toggle.first().click()
    await open(page)
    await restored.waitFor()
  }
  await page.setViewportSize({width:1024,height:930})
  await snapshot(page,'history',restored)
  // Omnibar floats above windows, so exercise the same constrained width without changing app code.
  await page.locator('.omni-panel').evaluate(el=>el.style.maxWidth='480px')
  await page.locator('html').evaluate(el=>{el.dataset.density='compact'; el.dataset.motion='reduce'})
  await snapshot(page,'narrow',restored)
  await page.setViewportSize({width:390,height:920})
  await page.locator('.kq-win,.kq-dock').first().waitFor({state:'detached',timeout:15000})
  await snapshot(page,'phone',restored)
}
async function main() {
  const browser = await chromium.launch({channel:process.env.CARDS_BROWSER || 'chrome'})
  const page = await browser.newPage({locale,viewport:{width:1440,height:1180}})
  page.setDefaultTimeout(180000)
  page.on('pageerror',()=>report.consoleErrors++)
  page.on('console',msg=>{if(msg.type()==='error') report.consoleErrors++})
  page.on('response',async r=>{
    if(r.status()>=400) report.serverErrors++
    if(r.url()===origin+'/rpc') try{ if ((await r.json()).error) report.rpcErrors++ }catch{}
  })
  try {
    await exercise(page)
    assert.equal(report.consoleErrors+report.serverErrors+report.rpcErrors,0)
    report.status='PASS'
  } finally {
    report.status ??= 'FAIL'
    fs.writeFileSync(dest,JSON.stringify(report,null,2)+'\n',{flag:'wx'})
    console.log(stamp,report.status)
    await browser.close()
  }
}
main().catch(err=>{console.error(err.name, err.message.split('\n')[0].slice(0,160));process.exitCode=1})
