const fs = require('node:fs')
const path = require('node:path')
const origin = process.env.FLOW_ORIGIN || 'http://127.0.0.1:23789'
const batch = process.env.FLOW_RUN || 'flow-' + Date.now()
if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(origin) || !/^[\w-]+$/.test(batch)) throw Error('Use a loopback SSH tunnel and a run slug')
const out = path.resolve(__dirname, '../../runs', batch)
for (const kind of ['traces', 'screenshots']) fs.mkdirSync(path.join(out, kind), {recursive:true})
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms))
const suffix=process.env.FLOW_VARIANT || ''
if(!/^[-a-z0-9_]{0,24}$/.test(suffix)) throw Error('Invalid variant')
const file = (kind, id, ext) => path.join(out, kind, 'flow-' + id + (suffix ? '-'+suffix:'') + '.' + ext)
function write(id, record) {
  const data = JSON.stringify({at: new Date().toISOString(), ...record}, null, 2)
  if (/bearer\s+[\w.-]{12}|AKID\w{10}|sk-[\w-]{24}|LTAI\w{10}|api_key|access_key_secret|authorization\s*:/i.test(data)) throw Error('Check redaction before archiving')
  fs.writeFileSync(file('traces', id, 'json'), data + '\n', {flag:'wx'})
  console.log(id, record.status || 'recorded', record.reason || '')
}
async function rpc(method,params={}) {
  for(let attempt=0;;attempt++){
    try { return await once(method, params) }
    catch(e) {
      if(e.message!=='fetch failed' || attempt>=3 || !/\.(history|list|get|get_effective|run_status|runtime_profile)$/.test(method)) throw e
      await sleep(1500)
    }
  }
}
async function once(method, params) {
  const response = await fetch(origin+'/rpc', {
    method:'POST', signal: AbortSignal.timeout(180000),
    headers: {'Content-Type':'application/json',Origin:origin,'X-Kernuq-Locale':'zh-CN'},
    body: JSON.stringify({jsonrpc:'2.0',id:Date.now(),method,params})
  })
  if(!response.ok) throw Error(method+' HTTP '+response.status)
  const {error,result}=await response.json()
  if(error) throw Object.assign(Error(method+' '+(error.detail || error.message)),{code:error.ksp_code})
  return result
}
async function isolated() {
  const profile=await rpc('cortex.runtime_profile')
  if(profile.node_id!=='kq-flow-test' || profile.execution?.arch!=='arm64') throw Error('Refusing to modify any node except the isolated Spark instance')
  const {selected}=await rpc('console.workspace.provider.list')
  if(!selected?.startsWith('provider://llm/local/qwen4-')) throw Error('Select the local Qwen4 provider on the isolated node')
  return selected
}
async function browser() {
  const b=await require('playwright').chromium.launch({channel:process.env.FLOW_BROWSER || 'chrome'})
  const page=await b.newPage({locale:'zh-CN',timezoneId:'Asia/Shanghai',viewport:{width:1536,height:1000}})
  page.setDefaultTimeout(120000)
  try {
    await page.goto(origin+'/', {waitUntil:'domcontentloaded'})
    await page.locator('button:visible').first().waitFor()
    await page.waitForTimeout(4500)
    if (!await page.locator('.omni-panel').isVisible()) await page.keyboard.press('Control+k')
    await page.locator('.omni-panel [contenteditable=true],.omni-panel textarea').first().waitFor()
    return {b,page}
  } catch(e) { await b.close(); throw e }
}
async function shot(page,id) {
  const dst=file('screenshots',id,'png')
  if(fs.existsSync(dst)) throw Error('Use a fresh run name for screenshots')
  await page.locator('.omni-panel').screenshot({path:dst,animations:'disabled',timeout:30000})
}
module.exports={rpc,isolated,write,file,out,sleep,browser,shot}
