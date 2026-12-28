// Run after bake_handset.py. Extend edge colors before JPEG and restore alpha.
const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require('playwright')
const { processBackground } = require('./build_backgrounds.cjs')
const dir = path.resolve(__dirname, '../outputs/handset')
async function build() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true })
  try {
    const tab = await browser.newPage()
    for (let i = 1; i <= 5; ++i) {
      const raw = fs.readFileSync(path.join(dir, 'raw' + i + '.png'))
      const padded = await tab.evaluate(async url => {
        const img = new Image()
        img.src = url
        await img.decode()
        const canvas = document.createElement('canvas')
        canvas.width = 640
        canvas.height = 480
        const ctx = canvas.getContext('2d')
        ctx.drawImage(img, 0, 0)
        const frame = ctx.getImageData(0, 0, 640, 480)
        const data = frame.data
        for (let pass = 0; pass < 6; pass++) {
          const prev = data.slice()
          for (let k = 0; k < data.length; k += 4) {
            if (prev[k+3] >= 200) continue
            for (const d of [4,-4,2560,-2560]) {
              if (prev[k+d+3] >= 200 && (Math.abs(d) > 4 || (k+d >> 2) % 640 !== (d > 0 ? 0 : 639))) {
                data.set(prev.subarray(k+d,k+d+4),k)
                break
              }
            }
          }
        }
        for (let k = 3; k < data.length; k += 4) data[k] = 255
        ctx.putImageData(frame,0,0)
        return canvas.toDataURL()
      }, 'data:image/png;base64,' + raw.toString('base64'))
      const graded = await tab.evaluate(processBackground, padded)
      const result = await tab.evaluate(async pair => {
        const canvas = document.createElement('canvas')
        canvas.width = 640
        canvas.height = 480
        const ctx = canvas.getContext('2d')
        for (const src of pair) {
          const img = new Image()
          img.src = 'data:image/png;base64,' + src
          await img.decode()
          ctx.drawImage(img,0,0)
          ctx.globalCompositeOperation = 'destination-in'
        }
        return canvas.toDataURL().split(',')[1]
      }, [graded,raw.toString('base64')])
      fs.writeFileSync(path.join(dir,'shot'+i+'.png'), Buffer.from(result,'base64'))
    }
  } finally { await browser.close() }
}
build().catch(error => { console.error(error); process.exitCode = 1 })
