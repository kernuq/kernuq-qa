// Playwright browser test for a disposable founder session. The session cookie
// is read from a private file. Do not enable HTTP or Playwright trace dumps.
const { chromium } = require('playwright')
const fs = require('node:fs')
const path = require('node:path')
const { createHash } = require('node:crypto')
const assert = require('node:assert/strict')

const launch = () => chromium.launch({ channel:'chrome', headless:true })
if (process.argv[2] === '--preflight') {
  // Only check that the local dependency and browser work, without loading a session.
  launch().then(browser => browser.close()).catch(() => { process.exitCode = 1 })
} else {
  run().catch(err => {
    console.error(err.name, err.stack?.split('\n').find(x => x.includes('browser.cjs:')))
    process.exitCode = 1
  })
}

async function run() {
  const { KQ_QA_URL: base, KQ_DISPOSABLE_URL: sandbox, KQ_TEST_ID: identity, KQ_SESSION_FILE: cookie, KQ_OUT: out } = process.env
  const store = process.env.KQ_BROWSER_STORE || 'cos'
  const prefix = process.env.KQ_BROWSER_PREFIX || 'storage'
  const shell = process.env.KQ_SHELL || 'webos'
  assert.match(base, /^http:\/\/127\.0\.0\.1:\d+$/)
  assert.equal(base, sandbox)
  assert.match(identity, /^kqqa-[a-z0-9-]{6,36}$/)
  assert.match(store, /^[a-z0-9-]{2,16}$/)
  assert.match(prefix, /^storage[a-z0-9-]*$/)
  assert.ok(['classic', 'webos'].includes(shell))
  assert.equal(fs.statSync(cookie).mode & 0o077, 0)
  const token = fs.readFileSync(cookie, 'utf8').trim()
  assert.ok(token)
  const expected = 'vault://data/storage/' + identity + '-' + store
  const registered = state => state.object_storages.some(x => x.uri === expected && x.title === 'QA ' + store.toUpperCase() + ' ' + identity)
  const filename = 'Cloud-QA-1223-文件.txt'
  const contents = 'Spark B QA 1223.\n云存储核验 — 仅供本次测试。\n'
  const trace = fs.openSync(path.join(out, prefix + '-browser.jsonl'), 'wx')
  const traceID = res => res.headers()['x-kernuq-trace-id']
  const record = (label, ok, details) => {
    const entry = JSON.stringify({ case: 'ui.' + store + '.' + label, ok: !!ok, ...details })
    assert.ok(!entry.includes(token))
    fs.writeSync(trace, entry + '\n')
    console.log(label, !!ok)
    assert.ok(ok, label)
  }

  const browser = await launch()
  try {
    await exercise(browser)
  } finally {
    await browser.close()
    fs.closeSync(trace)
  }

  async function exercise(browser) {
    const context = await browser.newContext({ locale: 'en-US', viewport: { width: 1500, height: 1050 } })
    await context.addCookies([{ name: 'kernuq_session', value: token, url: base }])
    const page = await context.newPage()
    page.setDefaultTimeout(45000)
    await page.addInitScript(mode => {
      localStorage.setItem('kernuq-console-ui', JSON.stringify({ version: 1, state: {
        shellMode: mode, theme: mode === 'webos' ? 'dark' : 'light', onboardingCollapsed: true
      } }))
    }, shell)
    const click = name => page.getByRole('button', {name, exact:true}).last().click()
    const choose = async (idx, name) => {
      await page.getByRole('combobox').nth(idx).click()
      await page.getByRole('option', {name}).first().click()
    }
    const shot = async name => {
      await page.waitForTimeout(420)
      await page.screenshot({ path: path.join(out, '..', 'screenshots', prefix + '-' + name + '.png') })
    }
    const hear = method => page.waitForResponse(r => r.url().endsWith('/rpc') && (r.request().postData() || '').includes(method))
    const rpc = async (method, params = {}) => {
      const res = await context.request.post(base + '/rpc', {
        data: {jsonrpc:'2.0',method,id:900,params}, headers: {Origin:base}
      })
      return [(await res.json()).result, traceID(res)]
    }
    let uri, maySwitch = false
    try {
      const [before] = await rpc('console.infra.status')
      assert.ok(before.can_manage && before.asset_backend.mode === 'local')
      assert.ok(registered(before))
      await page.goto(base + '/#/settings?tab=infra', {waitUntil:'commit',timeout:120000})
      await page.getByText('Apply asset backend', {exact:true}).last().waitFor({timeout:120000})
      await page.keyboard.press('Escape')
      await choose(1, /Cloud object/)
      await choose(2, new RegExp('QA ' + store.toUpperCase() + ' ' + identity))
      maySwitch = true
      await Promise.all([hear('console.infra.asset_switch'), click('Apply asset backend')])
      const [state, statusID] = await rpc('console.infra.status')
      record('backend', state.asset_backend.mode === 'cloud' && state.asset_backend.storage_uri === expected,
        {trace_id:statusID,mode:state.asset_backend.mode,storage_uri:state.asset_backend.storage_uri})
      await shot(store)
      await click('Register databases / cloud storage in the resource center')
      await page.getByText(/File resources/).first().click()
      const [chooser] = await Promise.all([page.waitForEvent('filechooser'), click('Upload')])
      const [resp] = await Promise.all([
        page.waitForResponse(r => new URL(r.url()).pathname === '/vfs/upload'),
        chooser.setFiles({ name:filename, mimeType:'text/plain', buffer:Buffer.from(contents) })
      ])
      const row = await resp.json()
      assert.match(row.vfs_uri, /^vfs:\/\/(local|asset)\/uploads\/[a-f0-9-]+\//)
      assert.equal(row.vfs_uri.split('/')[4], row.asset_id)
      uri = row.vfs_uri
      record('upload-cloud', resp.ok() && uri.startsWith('vfs://asset/uploads/' + row.asset_id + '/'),
        {trace_id:traceID(resp),http:resp.status(),actual:uri})
      const card = page.getByText(filename, {exact:true}).first()
      await card.waitFor()
      await shot('uploaded')
      await card.click()
      await page.getByText(/云存储核验/).first().waitFor()
      const details = await page.locator('body').innerText()
      record('preview', details.includes('usr_founder') && details.includes(createHash('sha256').update(contents).digest('hex')),
        {evidence:prefix+'-opened.png'})
      await shot('opened')
      const [dl, raw] = await Promise.all([
        page.waitForEvent('download'), page.waitForResponse(r => new URL(r.url()).pathname === '/vfs/raw'), click('Download')
      ])
      const exact = fs.readFileSync(await dl.path(), 'utf8') === contents
      record('download', raw.ok() && exact,
        {trace_id:traceID(raw),http:raw.status(),browser_download_exact_text:exact})
      await click('Delete')
      await shot('confirm')
      const [removed] = await Promise.all([hear('console.catalog.remove'), click('Confirm delete')])
      record('delete', (await removed.json()).result?.ok, {trace_id:traceID(removed)})
      await card.waitFor({state:'hidden'})
      await shot('deleted')
      const gone = await context.request.get(base + '/vfs/raw?uri=' + encodeURIComponent(uri))
      record('removed', gone.status() === 404, {trace_id:traceID(gone),http:gone.status()})
      uri = null
    } finally {
      try {
        if (uri) {
          const [removed, id] = await rpc('console.catalog.remove', {uri})
          record('cleanup', removed?.ok, {trace_id:id})
        }
      } finally {
        if (maySwitch) {
          const [status, ref] = await rpc('console.infra.status')
          const [restore, id] = status.asset_backend?.storage_uri === expected && registered(status)
            ? await rpc('console.infra.asset_switch', {mode:'local'})
            : [status.asset_backend, ref]
          record('restored', restore?.mode === 'local', {trace_id:id})
        }
      }
    }
  }
}
