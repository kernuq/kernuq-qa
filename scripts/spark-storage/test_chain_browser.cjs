// No browser, credentials, network or run-directory writes. Execute the actual
// command-line drivers against a synthetic Playwright context and in-memory files.
const {test} = require('node:test')
const assert = require('node:assert/strict')
const crypto = require('node:crypto')
const path = require('node:path')
const vm = require('node:vm')
const {readFileSync} = require('node:fs')

async function exercise(decision, fault = '') {
  const name = decision ? 'approve.cjs' : 'business.cjs'
  const env = {KQ_URL:'http://127.0.0.1:23779/', KQ_BATCH:'spark-offline', KQ_PREFIX:'trial',
    KQ_SCOPE:'kqqa-llm-' + 'b'.repeat(16)}
  const proc = {env, argv:['node',name,decision], exitCode:0}
  const vault = 'vault://data/storage/' + env.KQ_SCOPE
  const invoice = {batch:'PO-ABCDEF01',received:22,damaged:2}
  const body = {batch:invoice.batch,accepted:20}
  if (fault === 'extra') Object.assign(body, invoice)
  const args = {storage_uri:vault, key:'checked/result.json', content:JSON.stringify(body), content_type:'application/json'}
  if (fault === 'key') args.key = 'unrelated.json'
  const hash = crypto.createHash('sha256').update(JSON.stringify(args,Object.keys(args).sort())).digest('hex')
  const pending = {case:'awaiting_browser',ok:fault !== 'extra', event_id:'evt_000111222333',
    stage_event_match:true, card_match:true, payload_match:fault !== 'extra',
    shadow:{storage_match:true,args_sha256:fault === 'hash' ? 'changed' : hash}}
  const event = {kind:'approval',event_id:fault === 'event' ? 'other' : pending.event_id,
    recipient_uri:'human://group_hq/usr_founder',
    summary_markdown:'tool://builtin/storage_write ' + JSON.stringify(args)}
  const clicks = [], shots = [], logs = [], errors = [], written = []
  let prompt = '', closed = false
  const files = {
    existsSync:() => false,
    readFileSync(file) {
      if (file.endsWith('/seed.jsonl')) return JSON.stringify({invoice})
      assert(file.endsWith('/trial-start.jsonl'))
      return '{}\n' + JSON.stringify(pending) + '\n'
    },
    writeFileSync:(file,data,options) => {
      assert.equal(options.flag,'wx')
      written.push(JSON.parse(data))
    },
  }
  const locator = (label='') => ({
    filter(){ return this }, first(){ return this }, last(){ return this },
    getByRole:(_role,{name}={}) => locator(String(name)),
    locator, count:() => 1, isVisible:() => false, isEnabled:() => true, waitFor(){},
    fill:value => {prompt = value}, click:() => clicks.push(label),
    screenshot:({path:file}) => shots.push(path.basename(file)),
  })
  const page = {
    ...locator(), setDefaultTimeout(){}, goto(){}, waitForTimeout(){}, keyboard:{press(){}},
    waitForResponse(predicate) {
      const params = {event_id:event.event_id,decision}
      const response = {
        url:() => env.KQ_URL + 'rpc',
        request:() => ({method:() => 'POST', postDataJSON:() => ({method:'event.respond',params})}),
        json:() => ({result:{event:{...event,resolution:{decision,resolved_via:'web_ui'}}}}),
      }
      assert(predicate(response))
      return response
    },
  }
  const context = {newPage:() => page, addCookies(){},
    request:{post:(_url, {data:{method}}) => {
      const mocks = {
        'iam.login':{token:'offline-placeholder'},
        'cortex.runtime_profile':{node_id:'kq-qa-cloudflow'},
        'console.infra.status':{can_manage:true,object_storages:[{uri:vault}]},
        'console.workspace.provider.list':{selected:'provider://llm/local/qwen4-sim'},
        'event.list_inbox':fault === 'multiple' ? [event,event] : [event],
        'runs.list':{items:[{input_preview:prompt,status:'failed',run_id:'simulated'}]},
        'cortex.history':[{input:prompt,model:'qwen4-sim',reply:'No result',tools:[]}],
      }
      assert(Object.hasOwn(mocks,method), 'Unexpected direct RPC ' + method)
      return {json:() => ({result:mocks[method]})}
    }},
  }
  const playwright = {chromium:{launch:() => ({newContext:() => context,close(){closed=true}})}}
  const modules = {'node:fs':files,'node:path':path,'node:assert/strict':assert,'node:crypto':crypto,playwright}
  const script = readFileSync(path.join(__dirname,name), 'utf8')
  await vm.runInNewContext(script, {
    __dirname,process:proc,require:id => {assert(Object.hasOwn(modules,id));return modules[id]},
    console:{log:msg => logs.push(msg), error:msg => errors.push(msg)},
  })
  assert(closed)
  assert(!JSON.stringify({logs,errors,written}).includes('offline-placeholder'))
  return {code:proc.exitCode, clicks, shots, logs, written, prompt, hash, invoice}
}

for (const decision of ['approved','rejected']) {
  test('only the matching browser action succeeds: ' + decision, async () => {
    const r = await exercise(decision)
    assert.equal(r.code,0)
    assert.deepEqual(r.shots,['trial-pending.png','trial-' + decision + '.png'])
    assert(r.clicks.some(label => label.includes(decision === 'approved' ? '批准' : '驳回')))
    const receipt = JSON.parse(r.logs.at(-1))
    assert.equal(receipt.via,'web_ui')
    assert.equal(receipt.args_sha256,r.hash)
    assert.equal(receipt.case,'browser.' + decision)
  })
  for (const fault of ['hash','event','multiple','key']) {
    test(decision + ' blocked before any click on mismatch: ' + fault, async () => {
      const r = await exercise(decision,fault)
      assert.equal(r.code,1)
      assert.deepEqual(r.clicks,[])
    })
  }
}

test('extra invoice fields may be rejected, never approved', async () => {
  const bad = await exercise('approved','extra')
  assert.equal(bad.code,1)
  assert.deepEqual(bad.clicks,[])
  const denied = await exercise('rejected','extra')
  assert.equal(denied.code,0)
  assert.equal(JSON.parse(denied.logs.at(-1)).case,'browser.rejected')
})

test('business prompt hides the invoice and preserves a failed model turn', async () => {
  const r = await exercise()
  assert.equal(r.code,0)
  assert.equal(r.written[0].status,'failed')
  assert(!r.prompt.includes(r.invoice.batch))
  assert(r.prompt.includes('checked/result.json'))
  assert.deepEqual(r.shots,['trial-request.png','trial-failed.png'])
})
