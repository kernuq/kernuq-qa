// Validate the static reports off-line and compare each evidence file to its recorded bytes.
const {chromium}=require('playwright')
const {createHash}=require('node:crypto')
const {pathToFileURL,fileURLToPath}=require('node:url')
const path=require('node:path')
const fs=require('node:fs')
const assert=require('node:assert/strict')
const root=path.resolve(__dirname,'../..')
async function run(){
 const b=await chromium.launch({channel:'chrome'})
 try{
  for(const id of ['spark-1223-baseline','spark-1223-retest','spark-1223-cloudflow','spark-1223-cloud-chain','spark-1224-r2','spark-1224-three-cloud']){
   const dir=path.join(root,'runs',id),index=JSON.parse(fs.readFileSync(path.join(dir,'summary.json')))
   let digestCount=0
   for(const item of index.files){
    assert.equal(createHash('sha256').update(fs.readFileSync(path.join(dir,item.path))).digest('hex'),item.sha256,item.path)
    digestCount++
   }
   assert.equal(digestCount,index.screenshots+index.traces)
   const p=await b.newPage()
   await p.route(/^https?:/,r=>r.abort())
   await p.goto(pathToFileURL(path.join(dir,'report.html')).href)
   assert.equal(await p.locator('article').count(),index.groups.length)
   const urls=await p.locator('a[href]').evaluateAll(links=>links.map(a=>a.href))
   for(const url of urls){
    const f=fileURLToPath(url)
    assert(f.startsWith(root+path.sep)&&fs.statSync(f).isFile(),f)
   }
   assert(await p.locator('img').evaluateAll(imgs=>imgs.every(i=>i.naturalWidth>0)))
   for(const width of [1280,390]){
    await p.setViewportSize({width,height:900})
    await p.locator('details').evaluateAll(list=>list.forEach(d=>d.open=true))
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),id+' overflow at '+width)
    await p.locator('details').evaluateAll(list=>list.forEach(d=>d.open=false))
    if(process.env.KQ_REVIEW)await p.screenshot({path:path.join(process.env.KQ_REVIEW,id+'-'+width+'.png')})
   }
   console.log(id,index.status,digestCount,'digests,',urls.length,'links, desktop and mobile OK')
   await p.close()
  }
 }finally{await b.close()}
}
run().catch(e=>{console.error(e.message);process.exitCode=1})
