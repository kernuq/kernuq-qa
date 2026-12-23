// Run only against a disposable founder session with a registered QA storage backend.
// No browser trace, network dump, source path or frame is persisted.
'use strict'
const {chromium} = require('playwright')
const fs = require('node:fs')
const path = require('node:path')
const os = require('node:os')
const {createHash, randomBytes} = require('node:crypto')
const assert = require('node:assert/strict')
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms))
const wait = 15 * 60_000
const launch = () => chromium.launch({channel:'chrome', headless:true, args:['--mute-audio']})
async function digest(file, start, end) {
  const hash = createHash('sha256')
  for await (const chunk of fs.createReadStream(file,{start,end})) hash.update(chunk)
  return hash.digest('hex')
}
const traceID = res => {
  const x = res.headers()['x-kernuq-trace-id']
  return /^[a-zA-Z0-9_-]{1,100}$/.test(x || '') ? x : undefined
}
function missing(p) {
  try { fs.lstatSync(p); return false } catch (e) { if (e.code === 'ENOENT') return true; throw e }
}

async function run() {
  if (process.argv[2] === '--preflight') return (await launch()).close()
  const { KQ_QA_URL:base, KQ_DISPOSABLE_URL:sandbox, KQ_TEST_ID:identity, KQ_SESSION_FILE:cookie,
    KQ_OUT:out, KQ_BROWSER_STORE:store='r2', KQ_BROWSER_PREFIX:prefix, KQ_VIDEO_FILE:file, KQ_VIDEO_GATE:gate, KQ_SHELL:shell='webos' } = process.env
  assert.match(base,/^http:\/\/127\.0\.0\.1:\d+$/)
  assert.equal(base,sandbox)
  assert.ok(['r2','qns3','oss','cos'].includes(store))
  assert.match(identity,store==='r2' ? /^kqqa-[a-z0-9-]{6,36}$/ : new RegExp('^kqqa-'+store+'-[a-f0-9]{14}$'))
  assert.match(prefix,/^storage[a-z0-9-]*$/)
  assert.ok(['webos','classic'].includes(shell))
  if (gate) assert.ok(path.isAbsolute(gate) && missing(gate) && fs.statSync(path.dirname(gate)).isDirectory())
  assert.ok(fs.lstatSync(cookie).isFile() && !(fs.statSync(cookie).mode & 0o077))
  const token = fs.readFileSync(cookie,'utf8').trim()
  assert.ok(token)
  assert.ok(/\.mp4$/i.test(file) && fs.lstatSync(file).isFile())
  const bytes = fs.statSync(file).size
  assert.ok(bytes > 0)
  const title = 'QA ' + store.toUpperCase() + ' ' + identity
  const alias = 'KQ-' + store.toUpperCase() + '-' + randomBytes(7).toString('hex') + '.mp4'
  const expected = 'vault://data/storage/' + identity + '-' + store
  const registered = s => s.object_storages.some(x => x.uri === expected && x.title === title)
  const photos = path.resolve(out,'..','screenshots')
  fs.mkdirSync(photos,{recursive:true})
  const trace = fs.openSync(path.join(out,prefix+'-video.jsonl'),'wx',0o600)
  let phase = 'prepare', browser, dir
  const record = (label,ok,data={}) => {
    const row = JSON.stringify({case:'ui.'+store+'.video.'+label,ok:!!ok,at:new Date().toISOString(),shell,...data})
    assert.ok(!row.includes(token) && !/https?:|x-amz-|bearer |kernuq_session/i.test(row))
    fs.writeSync(trace,row+'\n')
    fs.fsyncSync(trace)
    console.log(label,!!ok)
  }
  const check = (label,ok,data) => { record(label,ok,data); assert.ok(ok,label) }
  try {
    // A path upload keeps Playwright's 50 MiB in-memory file limit out of the test.
    dir = fs.mkdtempSync(path.join(os.tmpdir(),'kq-video-'))
    const copy = path.join(dir,alias)
    fs.copyFileSync(file,copy,fs.constants.COPYFILE_FICLONE)
    const sha256 = await digest(copy)
    check('input',fs.statSync(copy).size===bytes,{alias,bytes,sha256})
    browser = await launch()
    const context = await browser.newContext({locale:'en-US',viewport:{width:1500,height:1050},acceptDownloads:true})
    await context.addCookies([{name:'kernuq_session',value:token,url:base}])
    const page = await context.newPage()
    page.setDefaultTimeout(120_000)
    await page.addInitScript(mode=>{
      localStorage.setItem('kernuq-console-ui', JSON.stringify({version:1,state:{
        shellMode:mode,theme:mode==='webos'?'dark':'light',onboardingCollapsed:true
      }}))
      document.addEventListener('loadstart',e=>{
        if (e.target instanceof HTMLVideoElement) {e.target.defaultMuted=true;e.target.muted=true}
      },true)
      document.addEventListener('play',e=>{
        if(e.target instanceof HTMLVideoElement && !e.target.muted) {
          e.target.muted=true;e.target.pause();e.target.dataset.unmuted='blocked'
        }
      },true)
    },shell)
    const rpc = async (method,params={}) => {
      const res=await context.request.post(base+'/rpc',{headers:{Origin:base},data:{jsonrpc:'2.0',id:900,method,params},timeout:120_000})
      const env=await res.json()
      assert.ok(res.ok() && !env.error)
      return [env.result,traceID(res)]
    }
    const click = (name,scope=page) => scope.getByRole('button',{name,exact:true}).last().click()
    const choose=async (i,name)=>{
      await page.getByRole('combobox').nth(i).click()
      await page.getByRole('option',{name}).first().click()
    }
    const hear=(method,target)=>page.waitForResponse(res=>{
      if(res.url()!==base+'/rpc' || res.request().method()!=='POST')return false
      const body=res.request().postDataJSON()
      return body?.method===method && (!target || body.params?.uri===target)
    })
    let uri, assetID, maySwitch=false, gateAttempted=false
    const rawURL=()=>base+'/vfs/raw?uri='+encodeURIComponent(uri)
    const isRaw=url=>{
      const u=new URL(url)
      return !!uri && u.origin===base && u.pathname==='/vfs/raw' && u.searchParams.get('uri')===uri && [...u.searchParams.keys()].length===1
    }
    const ranges=[]
    page.on('response',res=>{
      if (!isRaw(res.url()) || res.request().resourceType()!=='media') return
      const h=res.headers(), r=res.request().headers().range||''
      const cr=/^bytes (\d+)-(\d+)\/(\d+)$/.exec(h['content-range']||'')
      if(ranges.length<32) ranges.push({http:res.status(),trace_id:traceID(res),range:/^bytes=\d+-\d*$/.test(r)?r:undefined,
        start:cr?Number(cr[1]):null,end:cr?Number(cr[2]):null,total:cr?Number(cr[3]):null})
    })
    const waitGate=async()=>{
      if(!gate || gateAttempted || !uri)return
      gateAttempted=true
      record('gate-wait',true,{asset_id:assetID})
      const end=Date.now()+300000
      while(missing(gate) && Date.now()<end) await sleep(250)
      check('gate',!missing(gate) && fs.lstatSync(gate).isFile(),{asset_id:assetID})
    }
    const drawer=page.locator('aside.drawer[role=dialog]')
    const player=drawer.locator('.asset-stage[data-kind=video] video')
    const shot=async(name,scope)=>{
      const evidence=prefix+'-'+name+'.png'
      const dest=path.join(photos,evidence)
      // Capture only the relevant UI. Displace the replaced video plane outside
      // its box, preserving Chrome's native controls. Mask uploader identity.
      const pic=await scope.screenshot({animations:'disabled',mask:[
        drawer.locator('dl.kvs dd:nth-of-type(5)'),drawer.locator('.chip,.av:not(.drawer-h > .av)')
      ],style:'video { object-fit:none !important; object-position:-100000px -100000px !important; background:black !important }'})
      fs.writeFileSync(dest,pic,{flag:'wx',mode:0o600})
      return evidence
    }
    const uploadPath=(id,value)=>typeof id==='string' && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(id) &&
      value==='vfs://asset/uploads/'+id+'/'+alias
    const inputMatches=a=>a.title===alias && uploadPath(a.asset_id,a.storage_uri) &&
      a.byte_size===bytes && a.sha256_hash===sha256 && a.creator_aid?.endsWith('/usr_founder') &&
      a.asset_type==='video' && a.mime_type==='video/mp4'
    const assetMatches=a=>a.storage_uri===uri && a.asset_id===assetID && inputMatches(a)
    async function cleanup() {
      if (!uri)return
      const [rows]=await rpc('asset.query')
      const matches=(rows||[]).filter(x=>x.storage_uri===uri || x.asset_id===assetID)
      if(matches.length) {
        assert.ok(matches.length===1 && assetMatches(matches[0]))
        const [deleted,id]=await rpc('console.catalog.remove',{uri})
        check('cleanup',deleted?.ok,{trace_id:id})
      }
      const raw=await context.request.get(rawURL(),{headers:{Range:'bytes=0-0'},timeout:120000})
      check('cleanup-gone',raw.status()===404,{http:raw.status(),trace_id:traceID(raw)})
    }
    try {
      phase='precheck'
      const [before]=await rpc('console.infra.status')
      check('precheck',before.can_manage && before.asset_backend.mode==='local' && registered(before))
      await page.goto(base+'/#/settings?tab=infra',{waitUntil:'commit'})
      await page.getByText('Apply asset backend',{exact:true}).last().waitFor()
      await page.keyboard.press('Escape')
      phase='backend'
      await choose(1,/Cloud object/)
      await choose(2,new RegExp(title))
      maySwitch=true
      await Promise.all([hear('console.infra.asset_switch'),click('Apply asset backend')])
      const [state,statusID]=await rpc('console.infra.status')
      check('backend',state.asset_backend.mode==='cloud' && state.asset_backend.storage_uri===expected,
        {trace_id:statusID,storage_uri:expected})
      phase='upload'
      await click('Register databases / cloud storage in the resource center')
      await page.getByText(/File resources/).first().click()
      const [chooser]=await Promise.all([page.waitForEvent('filechooser'),click('Upload')])
      const [resp]=await Promise.all([
        page.waitForResponse(res=>{
          const u=new URL(res.url())
          return res.request().method()==='POST' && u.origin===base && u.pathname==='/vfs/upload' && u.searchParams.get('filename')===alias
        },{timeout:wait}),chooser.setFiles(copy,{timeout:wait})
      ])
      phase='upload-receipt'
      assert.ok(resp.ok() && resp.status()===200)
      let body,row,source='upload-response',lookupID
      try {
        body=await resp.body()
      } catch {
        // Chrome may evict an XHR body from the DevTools buffer. Never
        // reinterpret HTTP errors, invalid JSON or a negative upload result.
        source='asset.query'
        const [rows,id]=await rpc('asset.query')
        lookupID=id
        const matches=(rows||[]).filter(x=>x.title===alias)
        assert.ok(matches.length===1 && inputMatches(matches[0]))
        const a=matches[0]
        assert.equal(rows.filter(x=>x.asset_id===a.asset_id || x.storage_uri===a.storage_uri).length,1)
        row={asset_id:a.asset_id,vfs_uri:a.storage_uri,bytes:a.byte_size}
      }
      if(source==='upload-response'){
        row=JSON.parse(body.toString('utf8'))
        assert.ok(row.ok===true && !row.error)
      }
      assert.ok(uploadPath(row.asset_id,row.vfs_uri))
      assetID=row.asset_id
      uri=row.vfs_uri
      check('upload-cloud',row.bytes===bytes,{alias,asset_id:assetID,uri,bytes,sha256,http:resp.status(),
        trace_id:traceID(resp),source,asset_query_trace_id:lookupID})
      phase='asset-index'
      const [assets,aid]=await rpc('asset.query')
      const found=(assets||[]).filter(a=>a.title===alias || a.storage_uri===uri || a.asset_id===assetID)
      check('asset-index',found.length===1 && assetMatches(found[0]),
        {trace_id:aid,asset_id:assetID,bytes,sha256})
      const [list,lid]=await rpc('console.catalog.files')
      check('files',(list||[]).some(x=>x.uri===uri && x.name===alias && x.byte_size===bytes && x.sha256_hash===sha256),
        {trace_id:lid,asset_id:assetID})
      phase='drawer'
      const card=page.locator('.fbrowser .fcard:visible').filter({has:page.getByText(alias,{exact:true})})
      await card.waitFor()
      check('uploaded-card',await card.count()===1,{evidence:await shot('uploaded',card)})
      await card.locator('.fmeta b').click()
      await drawer.locator('.drawer-h .uri').filter({hasText:uri}).waitFor()
      assert.equal((await drawer.locator('.drawer-h .uri').innerText()).trim(),uri)
      await player.waitFor()
      phase='metadata'
      const info=await player.evaluate(async (v,timeout)=>{
        v.defaultMuted=true;v.muted=true
        if(v.error)throw new Error('media')
        if(!v.readyState)await new Promise((resolve,reject)=>{
          const id=setTimeout(reject,timeout)
          v.addEventListener('loadedmetadata',()=>{clearTimeout(id);resolve()},{once:true})
          v.addEventListener('error',()=>reject(),{once:true})
        })
        const url=new URL(v.currentSrc)
        return {duration:v.duration,width:v.videoWidth,height:v.videoHeight,muted:v.muted,controls:v.controls,
          native:url.origin===location.origin && url.pathname==='/vfs/raw' && [...url.searchParams.keys()].length===1,uri:url.searchParams.get('uri')}
      },wait)
      check('metadata',info.native && info.uri===uri && info.muted && info.controls && info.width>0 && info.height>0 &&
        Number.isFinite(info.duration) && info.duration>0,{duration:info.duration,width:info.width,height:info.height,muted:info.muted})
      const decode=async fraction=>player.evaluate(async(v,{fraction,timeout})=>{
        v.muted=true
        v.defaultMuted=true
        const target=fraction*v.duration
        return await new Promise((resolve,reject)=>{
          const timer=setTimeout(()=>{v.pause();reject()},timeout)
          v.addEventListener('error',()=>{clearTimeout(timer);reject()},{once:true})
          const frame=(_,m)=>{
            if (v.seeking || (fraction && m.mediaTime < v.duration*0.60)) return v.requestVideoFrameCallback(frame)
            v.pause()
            clearTimeout(timer)
            resolve({target,media_time:m.mediaTime,presented:m.presentedFrames,width:m.width,height:m.height,
              decoded:v.getVideoPlaybackQuality().totalVideoFrames,muted:v.muted && !v.dataset.unmuted})
          }
          if(fraction)v.currentTime=target
          v.requestVideoFrameCallback(frame)
          v.play().catch(()=>{clearTimeout(timer);reject()})
        })
      },{fraction,timeout:wait})
      phase='first-frame'
      const first=await decode(0)
      check('first-frame',first.muted && first.presented>0 && first.width>0 && first.height>0 && first.media_time<info.duration*0.5,first)
      phase='seek'
      const late=await decode(0.76)
      await player.hover()
      check('seek',late.muted && late.media_time>first.media_time && late.media_time>=info.duration*0.60 && late.presented>first.presented,
        {...late,evidence:await shot('seek',drawer)})
      phase='media-range'
      check('media-range',ranges.some(r=>r.http===206 && r.total===bytes && r.start>=0 && r.end>=r.start),{ranges})
      phase='tail-range'
      const start=Math.max(0,bytes-65536)
      const tail=await player.evaluate(async(v,start)=>{
        const res=await fetch(v.currentSrc,{headers:{Range:'bytes='+start+'-'},cache:'no-store',signal:AbortSignal.timeout(120000)})
        const body=await res.arrayBuffer()
        const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',body)),x=>x.toString(16).padStart(2,'0')).join('')
        return {http:res.status,range:res.headers.get('content-range'),length:body.byteLength,hash}
      },start)
      check('tail-range',tail.http===206 && tail.range==='bytes '+start+'-'+(bytes-1)+'/'+bytes && tail.length===bytes-start &&
        tail.hash===await digest(copy,start,bytes-1),{http:tail.http,start,end:bytes-1,bytes:tail.length,sha256:tail.hash})
      phase='download'
      assert.equal((await drawer.locator('.drawer-h .uri').innerText()).trim(),uri)
      const [raw,download]=await Promise.all([
        page.waitForResponse(r=>isRaw(r.url()) && r.request().resourceType()==='fetch' &&
          r.request().method()==='GET' && !r.request().headers().range,{timeout:wait}).then(r=>{
            assert.equal(r.status(),200)
            return r
          }),
        page.waitForEvent('download',{timeout:wait}),
        click('Download',drawer)
      ])
      const downloaded=await download.path()
      const got=await digest(downloaded)
      check('download',download.suggestedFilename()===alias && got===sha256 && fs.statSync(downloaded).size===bytes,
        {http:raw.status(),trace_id:traceID(raw),source:raw.request().resourceType(),sha256:got,bytes})
      await download.delete()
      phase='gate'
      await waitGate()
      phase='delete'
      assert.equal((await drawer.locator('.drawer-h .uri').innerText()).trim(),uri)
      await click('Delete',drawer)
      check('confirm',true,{evidence:await shot('confirm',drawer)})
      const [removed]=await Promise.all([hear('console.catalog.remove',uri),click('Confirm delete',drawer)])
      check('delete',(await removed.json()).result?.ok,{trace_id:traceID(removed)})
      await card.waitFor({state:'hidden'})
      await drawer.waitFor({state:'hidden'})
      const gone=await context.request.get(rawURL(),{headers:{Range:'bytes=0-0'},timeout:120000})
      const [remaining]=await rpc('asset.query')
      check('removed',gone.status()===404 && !(remaining||[]).some(x=>x.storage_uri===uri || x.asset_id===assetID),
        {trace_id:traceID(gone),http:gone.status(),asset_id:assetID})
      uri=null
    } catch(error) {
      record('failed',false,{phase,timeout:error?.name==='TimeoutError',ranges})
      throw error
    } finally {
      try {
        try {await waitGate()} finally {await cleanup()}
      } finally {
        if(maySwitch){
          const [status]=await rpc('console.infra.status')
          if(status.asset_backend?.storage_uri===expected && registered(status)) await rpc('console.infra.asset_switch',{mode:'local'})
          const [after,id]=await rpc('console.infra.status')
          check('restored',after.asset_backend?.mode==='local',{trace_id:id})
        }
      }
    }
  } finally {
    try { await browser?.close() } finally {
      fs.closeSync(trace)
      if(dir)fs.rmSync(dir,{recursive:true,force:true})
    }
  }
}

run().catch(err=>{
  const line=String(err?.stack||'').match(/video\.cjs:(\d+):/)
  console.error('Video check failed at script line',line?.[1]||'unknown')
  process.exitCode=1
})
