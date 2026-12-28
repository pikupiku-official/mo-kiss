// Export one stationary frame through the same LCD program and RCA as the demo.
// Keep the model on a separate layer. All coordinates in the clipping paths
// refer to reference-grip.png. The generated handset is never used.
const fs = require('node:fs')
const path = require('node:path')
const {pathToFileURL} = require('node:url')
const {chromium} = require('playwright')
const {PNG} = require('pngjs')
const assert = require('node:assert/strict')
const root = path.resolve(__dirname, '../../outputs/f501i-study/lcd')
const dir = path.join(root, 'hand-test')

async function render() {
  const grade = process.argv.includes('--grade')
  const previous = process.argv.includes('--previous')
  if (previous && !grade) throw Error('Use --grade --previous to reproduce the 45% comparison.')
  const browser = await chromium.launch({channel:'chrome',headless:true})
  try {
    const page = await browser.newPage()
    await page.goto(pathToFileURL(path.join(root,'menu.html')).href+'?capture')
    await page.evaluate(()=>window.ready)
    const src = ['reference-grip','phone-mask','phone-only-plate','fingers-plate'].filter(
      name=>name!=='fingers-plate' || grade).map(
      name=>'data:image/png;base64,'+fs.readFileSync(path.join(dir,name+'.png')).toString('base64'))
    const result = await page.evaluate(async ({sources,previous})=>{
      const pictures=await Promise.all(sources.map(async url=>{
        const image=new Image()
        image.src=url
        await image.decode()
        return image
      }))
      const [grip,matte,body,graded]=pictures
      if(grip.width!==1448 || grip.height!==1086) throw Error('Check the grip coordinates for the new source.')
      function layer(w=640,h=480) {
        const c=document.createElement('canvas')
        c.width=w
        c.height=h
        return c.getContext('2d',{willReadFrequently:true})
      }
      function pixels(image) {
        const ctx=layer()
        ctx.drawImage(image,0,0)
        return ctx.getImageData(0,0,640,480)
      }
      // Trace the three visible skin regions in source space. Extend their
      // hidden edges under the casing to avoid seams at the metal trim.
      const hand=layer(grip.width,grip.height)
      const contours=[
        'M883 459 L930 441 L1360 484 L1430 1086 H639 L619 1066 Q729 1071 854 1059 Q894 1056 894 1016 L892 890 L886 768 L893 683 L925 681 L926 591 L891 565 Z',
        'M904 525 L1050 503 L1190 730 L947 765 L915 583 L889 568 L883 532 L884 466 Z',
        'M480 635 L589 640 C592 663 607 704 595 751 Q594 761 601 774 C609 796 634 838 600 869 C624 894 626 946 599 960 L605 989 L602 1031 Q603 1061 641 1065 L720 1070 L730 1086 H480 Z'
      ]
      const area=new Path2D()
      for(const path of contours) area.addPath(new Path2D(path))
      hand.clip(area)
      hand.drawImage(grip,0,0)
      const skin=layer()
      skin.imageSmoothingQuality='high'
      skin.drawImage(hand.canvas,0,0,640,480)
      if(!graded) return {fingers:skin.canvas.toDataURL()}
      const full=pixels(body), original=pixels(frames.idle), mask=pixels(matte)
      // Use the complete output of processBackground, including at the edges.
      // The first comparison frame was mixed at 45% over the ungraded skin.
      let handImage=graded
      if(previous) {
        const blend=layer()
        blend.drawImage(skin.canvas,0,0)
        blend.globalCompositeOperation='source-atop'
        blend.globalAlpha=.45
        blend.drawImage(graded,0,0)
        handImage=blend.canvas
      }
      for(let y=0;y<480;y++) for(let x=0;x<640;x++) {
        const i=(y*640+x)*4
        const a=full.data[i+3], m=mask.data[i+3]
        // Use the clean render at the grip, including the old contact shadows.
        // The face of the original phone retains its original graded pixels.
        const edge = y>228 && (x<278 || (x>375 && y<308))
        if (!edge && (m===255 || (m===a && m && original.data[i+3]===a))) {
          full.data.set(original.data.subarray(i,i+3),i)
        }
      }
      const phone=layer()
      phone.putImageData(full,0,0)
      const plate=layer()
      plate.drawImage(handImage,0,0)
      plate.drawImage(phone.canvas,0,0)
      // The three lower fingertips curl onto the near edge.
      plate.drawImage(handImage,262,280,16,185,262,280,16,185)
      // Use the actual demo at 1 s, with the same background and LCD content.
      capture.reset(false)
      capture.tick(1000)
      const before=stage.toDataURL()
      // The RCA chroma kernel reaches four pixels into the neighbouring
      // surface. Lock the physical button panel after filtering as well.
      const panel=screen2d.getImageData(278,242,97,207)
      frames.idle=plate.canvas
      lastShot=''
      capture.tick(1000)
      screen2d.putImageData(panel,278,242)
      return {before,held:stage.toDataURL(),
        model:phone.canvas.toDataURL(),plate:plate.canvas.toDataURL()}
    },{sources:src,previous})
    const read = name=>Buffer.from(result[name].split(',')[1],'base64')
    if(!grade) {
      fs.writeFileSync(path.join(dir,'fingers.png'),read('fingers'))
      return
    }
    const before=PNG.sync.read(read('before'))
    const held=PNG.sync.read(read('held'))
    const ref=PNG.sync.read(fs.readFileSync(path.join(root,'frames/motion7.png')))
    assert.deepEqual(ref.data,before.data)
    const stats = {}
    for (const [name,x1,y1,x2,y2] of [
      ['aerial',353,12,386,68],['lcd',277,138,370,227],['keys',278,242,375,449]
    ]) {
      let changes=0
      for(let y=y1;y<y2;y++) for(let x=x1;x<x2;x++) {
        const i=(640*y+x)*4
        if(before.data.readUInt32LE(i)!==held.data.readUInt32LE(i)) changes++
      }
      stats[name]={rectangle:[x1,y1,x2,y2],changes}
      assert.equal(changes,0,name)
    }
    const suffix=previous?'':'-bg'
    for(const name of Object.keys(result)) {
      const file=name+(['held','plate'].includes(name)?suffix:'')+'.png'
      fs.writeFileSync(path.join(dir,file),read(name))
    }
    fs.writeFileSync(path.join(dir,'check'+suffix+'.json'),JSON.stringify(stats,null,2))
    console.log(stats)
  } finally { await browser.close() }
}
render().catch(err=>{console.error(err);process.exitCode=1})
