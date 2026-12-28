// Capture the exact same clock, key queue and framebuffer used in the interactive demo.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { pathToFileURL } = require('node:url')
const { chromium } = require('playwright')
const root = path.resolve(__dirname, '../../outputs/f501i-study/lcd',process.argv.includes('--photo')?'photo':'.')
const frames = path.join(root,'frames')
const url = pathToFileURL(path.join(root, 'menu.html')).href

async function record(page, motion=false) {
  await page.goto(url+'?capture')
  await page.evaluate(()=>window.ready)
  const {duration, width, height} = await page.evaluate(motion=>{
    capture.reset(motion)
    return {duration:motion?capture.motionDuration:capture.duration, width:stage.width, height:stage.height}
  },motion)
  assert.deepEqual([width,height],[640,480])
  fs.mkdirSync(frames, {recursive:true})
  const section = page.locator('section')
  const rect = await section.boundingBox()
  const poses = new Set(), pages = new Set(), steps = new Set(), changes=[]
  for (let t=0;t<duration;t+=20) {
    const item=await page.evaluate(t=>{
      if (!capture.tick(t)) return null
      return {img:stage.toDataURL(), pose:lastShot.split(':')[0], step, page:app.state.page}
    }, t)
    if (!item) continue
    poses.add(item.pose); steps.add(item.step); pages.add(item.page)
    const index = changes.length
    const name=(motion?'motion':'game')+index+'.png'
    fs.writeFileSync(path.join(frames,name),Buffer.from(item.img.split(',')[1],'base64'))
    if(!motion) await page.screenshot({clip:rect,path:path.join(frames,'review'+index+'.png')})
    changes.push(t)
  }
  assert.deepEqual([...steps],[0,1,2,3,4,5])
  if(!motion) {
    assert.deepEqual([...pages],['home','clock','agenda','slots','transfer','notice'])
    for (const key of ['up','down','left','right','ok']) {
      assert(poses.has(key) && poses.has(key+'-lift'))
    }
    assert(await page.evaluate(()=>!!app.slots[1]))
  }
  assert.equal(changes[0],0)
  for (const prefix of motion ? ['motion'] : ['game','review']) {
    let manifest='ffconcat version 1.0\n'
    for (const [i,t] of changes.entries()) {
      const end=changes[i+1] ?? duration-20
      manifest+="file '"+prefix+i+".png'\noption framerate 50\nduration "+((end-t)/1000).toFixed(3)+"\n"
    }
    manifest+="file '"+prefix+(changes.length-1)+".png'\noption framerate 50\n"
    fs.writeFileSync(path.join(frames,prefix+'.ffconcat'),manifest)
  }
  console.log(changes.length,'distinct paints in',duration,'ms',rect)
}

async function test(page) {
  await page.goto(url)
  await page.evaluate(()=>window.ready)
  const until = condition=>page.waitForFunction(condition,null,{timeout:3000})
  await until(()=>step===5)
  await page.keyboard.press('ArrowRight')
  await until(()=>!auto && app.state.item===1)
  await page.keyboard.press('Enter')
  await until(()=>app.state.page==='slots')
  await page.locator('[data-key=down]').click()
  await until(()=>app.state.row===1)
  await page.keyboard.press('Space')
  await until(()=>app.state.page==='notice' && !app.slots[1])
  await page.keyboard.press('Escape')
  await until(()=>app.state.page==='home')
  await page.locator('#stage').click({position:{x:294,y:275}})
  await until(()=>app.state.item===0)
  await page.locator('#stage').click({position:{x:326,y:274}})
  await until(()=>app.state.page==='slots')
  await page.keyboard.press('ArrowUp')
  await page.keyboard.press('Enter')
  await until(()=>app.state.page==='transfer' && app.state.row===2)
  await until(()=>app.state.page==='notice' && !!app.slots[2])
  await page.locator('#stage').click({button:'right'})
  await until(()=>app.state.page==='home')
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('Enter')
  await page.keyboard.press('ArrowUp')
  await page.keyboard.press('Enter')
  await until(()=>app.state.item===1 && app.state.page==='transfer' && app.state.row===2)
  await until(()=>app.state.page==='notice')
  await page.locator('#replay').click()
  await until(()=>auto && step===5 && app.state.item===0 && !app.slots[2])
  console.log('OK: manual takeover, keyboard, pad, handset, empty slot, save, load, back and replay')
}

async function main() {
  const browser=await chromium.launch({channel:'chrome',headless:true})
  try {
    const page=await browser.newPage({viewport:{width:1000,height:650}})
    const errors=[]
    page.on('pageerror',e=>errors.push(e))
    await test(page)
    if (!process.argv.includes('--test')) {
      await record(page,true)
      await record(page)
    }
    assert.deepEqual(errors,[])
  } finally {
    await browser.close()
  }
}
main().catch(err=>{console.error(err);process.exitCode=1})
