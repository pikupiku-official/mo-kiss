// Export one game PNG per distinct exposure, independent of the video framerate.
const fs=require('node:fs')
const path=require('node:path')
const {pathToFileURL}=require('node:url')
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const {PNG}=require('pngjs')
const base=path.resolve(__dirname,'../../outputs/f501i-study/lcd')
const folder=path.join(base,'photo')
const dir=path.join(folder,'stills')
const read=file=>PNG.sync.read(fs.readFileSync(path.join(folder,file)))

async function exportStills() {
  fs.mkdirSync(dir,{recursive:true})
  const browser=await chromium.launch({channel:'chrome',headless:true})
  try {
    const page=await browser.newPage()
    await page.goto(pathToFileURL(path.join(folder,'menu.html')).href+'?capture')
    await page.evaluate(()=>window.ready)
    const times=await page.evaluate(()=>{
      const shots={}
      capture.reset(false)
      for(let t=0;t<capture.duration;t+=20){
        capture.tick(t)
        const name=lastShot.split(':')[0]
        if(name!=='room' && !(name in shots)) shots[name]=t
      }
      capture.reset(false)
      return shots
    })
    assert.equal(Object.keys(times).length,15)
    const idle=read('plates/idle.png')
    const approval=read('../hand-test/plate-bg.png')
    assert.deepEqual(idle.data,approval.data)
    const report={}
    for(const [name,t] of Object.entries(times)) {
      const src=await page.evaluate(at=>{
        capture.tick(at)
        return stage.toDataURL()
      },t)
      fs.writeFileSync(path.join(dir,name+'.png'),Buffer.from(src.split(',')[1],'base64'))
      if(name==='rise1')continue
      const image=read('plates/'+name+'.png')
      assert(image.width===640 && image.height===480)
      const entry=report[name]={ms:t}
      const raw=read('originals/'+name+'.png')
      assert(raw.width===1448 && raw.height===1086)
      assert(fs.existsSync(path.join(folder,'prompts',name+'.txt')))
      const opening=name.startsWith('rise')
      const casePixels=opening?read('body/'+name+'-plate.png'):idle
      if(opening||!name.endsWith('-lift')&&name!=='idle') {
        const quad=n=>JSON.parse(fs.readFileSync(path.join(folder,n+'.json'))).lcd
        assert.deepEqual(quad('body/'+name),quad('../'+name))
      }
      const layer=read(name==='idle'?'../hand-test/fingers-plate.png':'layers/'+name+'-plate.png')
      let overlap=0,changed=0,margin=640
      for(let y=0;y<480;y++)for(let x=0;x<640;x++){
        const i=4*(y*640+x)
        if(image.data[i+3]>128)margin=Math.min(margin,639-x)
        if(opening && x>375 && layer.data[i+3]>180 && casePixels.data[i+3]>250)overlap++
        if(!opening && (x<278 || y>=403 || (y<227 && x<378))) {
          if(image.data.readUInt32LE(i)!==idle.data.readUInt32LE(i))changed++
        }
      }
      entry.rightMargin=margin
      assert(margin>0)
      if(opening){
        entry.thumbOnNearSide=overlap
        assert(overlap>0,name)
      }else{
        entry.fixedPixelChanges=changed
        assert.equal(changed,0,name)
      }
      const key={ok:[326,274],up:[326,253],down:[326,296],left:[294,275],right:[359,274]}[name]
      if(key){
        const a=layer.data[(key[1]*640+key[0])*4+3]
        entry.padAlpha=a
        assert(a>=180,name)
      }
    }
    console.log(report)
    fs.writeFileSync(path.join(folder,'checks.json'),JSON.stringify(report,null,2))
    fs.copyFileSync(path.join(__dirname,'photos.html'),path.join(folder,'index.html'))
    await page.goto(pathToFileURL(path.join(folder,'index.html')).href)
    for(let i=0;i<15;i++) {
      await page.keyboard.press('ArrowRight')
      await page.locator('#shot').evaluate(async image=>{await image.decode();if(image.naturalWidth!==640)throw Error('Missing still')})
    }
    await page.setViewportSize({width:1000,height:810})
    await page.screenshot({path:path.join(folder,'review.png')})
  } finally {await browser.close()}
}
exportStills().catch(e=>{console.error(e);process.exitCode=1})
