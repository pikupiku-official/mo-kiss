const fs = require('node:fs')
const path = require('node:path')
const { execFileSync } = require('node:child_process')
const { processBackground } = require('../../../tools/build_backgrounds.cjs')
const root = path.resolve(__dirname, '../../..')
const output = path.join(root, 'outputs/bg1999/detail')
const { chromium } = require(require.resolve('playwright', { paths: [__dirname, output] }))

// Embed local inputs so the comparison can run directly from file://.
async function build() {
  fs.mkdirSync(output, { recursive: true })
  execFileSync('python', [path.join(__dirname, 'poses.py')], { cwd: root })
  const png = file => 'data:image/png;base64,' + fs.readFileSync(file).toString('base64')
  const poses = Object.fromEntries(['momoko','masuda'].map(id => [id, png(path.join(output, id + '.png'))]))
  const scenes = {}
  const browser = await chromium.launch({ channel: 'chrome', headless: true })
  try {
    const page = await browser.newPage()
    const names = ['混んでいる国分寺駅改札内','国分寺駅構内','通学路①','通学路②','通学路③','車窓⑥']
    for (const name of names) {
      const master = png(path.join(root, 'images/BG_1999', name + '.png'))
      const inputs = await page.evaluate(async url => {
        const img = new Image()
        img.src = url
        await img.decode()
        const canvas = document.createElement('canvas')
        canvas.width = 640
        canvas.height = 480
        const ctx = canvas.getContext('2d', {willReadFrequently:true})
        return ['low','high'].map(quality => {
          ctx.imageSmoothingQuality = quality
          ctx.drawImage(img, 0, 0, 640, 480)
          return canvas.toDataURL()
        })
      }, master)
      const published = png(path.join(root, 'images/BG_1999_480p', name + '.png'))
      if ('data:image/png;base64,' + await page.evaluate(processBackground, inputs[1]) !== published)
        throw Error('Current profile differs from published image: ' + name)
      const base = 'data:image/png;base64,' + await page.evaluate(processBackground, { url: inputs[0], options: null })
      scenes[name] = { inputs, base }
    }
  } finally { await browser.close() }
  fs.writeFileSync(path.join(output, 'assets.js'), processBackground.toString() +
    '\nconst assets = ' + JSON.stringify({scenes, poses}) + '\n')
}
build().catch(error => { console.error(error); process.exitCode = 1 })
