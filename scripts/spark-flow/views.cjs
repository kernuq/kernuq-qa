const {isolated,write,file,sleep}=require('./common.cjs')
const fs=require('node:fs')
const origin=process.env.FLOW_ORIGIN||'http://127.0.0.1:23789'
async function main(){
  await isolated()
  const browser=await require('playwright').chromium.launch({channel:process.env.FLOW_BROWSER||'chrome'})
  try {
    const page=await browser.newPage({locale:'zh-CN',timezoneId:'Asia/Shanghai',viewport:{width:1536,height:960},reducedMotion:'reduce'})
    page.setDefaultTimeout(90000)
    for(const [shell,width] of [['webos',1536],['classic',1060],['classic',680]]){
      const id='30-'+shell+'-'+width
      await page.setViewportSize({width,height:900})
      await page.goto(origin+'/?shell='+shell,{waitUntil:'domcontentloaded'})
      await page.locator('button:visible').first().waitFor()
      await sleep(4500)
      const panel=page.locator('.omni-panel')
      if(shell==='classic' && await page.locator('.kq-mb-logo').isVisible()) {
        if(await panel.isVisible())await page.keyboard.press('Escape')
        await page.locator('.kq-mb-logo').click()
        await page.getByText('切换到经典布局',{exact:true}).click()
        await page.locator('.kq-mb-logo').waitFor({state:'hidden'})
      }
      if(!await panel.isVisible())await page.keyboard.press('Control+k')
      await panel.locator('.knq-cmp-editor').waitFor()
      const note=panel.locator('.msg.cortex').filter({hasText:'任务跟进'}).last()
      await note.scrollIntoViewIfNeeded()
      const actual=await page.locator('html').getAttribute('data-shell')
      const overflow=await note.locator('.bubble').evaluate(el=>el.scrollWidth-el.clientWidth)
      const attrs=await note.locator('.tag').last().getAttribute('title')
      const box=await panel.boundingBox()
      const dst=file('screenshots',id,'png')
      if(fs.existsSync(dst))throw Error('Evidence exists')
      await page.screenshot({path:dst,animations:'disabled'})
      write(id,{status:(!actual||actual===shell)&&box.x>=-1&&box.x+box.width<=width+1&&overflow<=1&&attrs?.includes('定时任务')?'PASS':'FAIL',shell,actual,width,box,overflow,attrs})
    }
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e.message.slice(0,330));process.exitCode=1})
