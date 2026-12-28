// Grade the rendered plate through the same canvas and JPEG codec as the BX-800.
const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require('playwright')
const { PNG } = require('pngjs')
const { processBackground } = require('../build_backgrounds.cjs')
const root = path.resolve(__dirname, '../../outputs/f501i-study')
const names = process.argv.slice(2)

async function develop() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true })
  try {
    const page = await browser.newPage()
    for (const name of names.length ? names : ['hero']) {
      const src = 'data:image/png;base64,' + fs.readFileSync(path.join(root, name+'.png')).toString('base64')
      const filled = await page.evaluate(async src => {
        const image = new Image()
        image.src = src
        await image.decode()
        if (image.width !== 640 || image.height !== 480) throw Error('Expected a 640x480 capture')
        const canvas = document.createElement('canvas')
        const w = canvas.width = image.width
        const h = canvas.height = image.height
        const ctx = canvas.getContext('2d')
        ctx.drawImage(image, 0, 0)
        const frame = ctx.getImageData(0, 0, w, h)
        const pixels = new Uint32Array(frame.data.buffer)
        // Pad to either side of every contour before sharpening and JPEG.
        const queue = new Uint32Array(w*h)
        let first = 0, last = 0
        for (let i=0; i<w*h; i++) {
          if (frame.data[i*4+3]) {
            queue[last++] = i
            frame.data[i*4+3] = 255
          }
        }
        if (!last) throw Error('Empty plate')
        const copy = (i,j) => {
          if (!frame.data[j*4+3]) {
            pixels[j] = pixels[i]
            queue[last++] = j
          }
        }
        while (first<last) {
          const i = queue[first++]
          if (i%w) copy(i,i-1)
          if (i%w!==w-1) copy(i,i+1)
          if (i>=w) copy(i,i-w)
          if (i<w*(h-1)) copy(i,i+w)
        }
        ctx.putImageData(frame, 0, 0)
        return canvas.toDataURL()
      },src)
      const graded = await page.evaluate(processBackground,filled)
      // Avoid the canvas premultiplied alpha round trip on subpixel contours.
      const plate = PNG.sync.read(Buffer.from(graded,'base64'))
      const original = PNG.sync.read(Buffer.from(src.split(',')[1],'base64'))
      for (let i=3; i<plate.data.length; i+=4) plate.data[i] = original.data[i]
      fs.writeFileSync(path.join(root,name+'-plate.png'), PNG.sync.write(plate))
    }
  } finally {
    await browser.close()
  }
}
develop().catch(e => {console.error(e); process.exitCode=1})
