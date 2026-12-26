// Run after bake_settings.py. Use the door photographs' exact colour pipeline.
const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require('playwright')
const { processBackground } = require('./build_backgrounds.cjs')
const raw = path.resolve(__dirname, '../outputs/bx800')
const dest = path.resolve(__dirname, '../images/UI/setting')
const centers = [[54,352],[41,338],[33,319],[35,292],[47,252]]
const url = file => 'data:image/png;base64,' + fs.readFileSync(path.join(raw, file + '.png')).toString('base64')

async function build() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true })
  try {
    const tab = await browser.newPage()
    // Stripe centers in the five transparent, perspective-matched Blender shots.
    const crops = [
      [[108,154,200,246,292],374], [[109,164,219,274,329],360],
      [[118,183,248,312,377],338], [[148,228,307,386,465],308],
      [[198,298,397,496,596],263]
    ]
    const masks = centers.map((_, i) => url('caps' + i))
    const caps = []
    const save = (name, data) => fs.writeFileSync(path.join(dest, name + '.png'), Buffer.from(data, 'base64'))
    const switches = []
    for (let i = 0; i < centers.length; i++) {
      const composite = await tab.evaluate(async images => {
        const canvas = document.createElement('canvas')
        canvas.width = 640
        canvas.height = 480
        for (const src of images) {
          const image = new Image()
          image.src = src
          await image.decode()
          canvas.getContext('2d').drawImage(image, 0, 0)
        }
        return canvas.toDataURL()
      }, [url('fader' + i), masks[i]])
      caps.push(await tab.evaluate(processBackground, composite))
      save('fader' + i, await tab.evaluate(processBackground, url('fader' + i)))
      switches.push(await tab.evaluate(processBackground, url('on' + i)))
    }
    const [strip, button] = await tab.evaluate(async ({ switches, centers, caps, masks, crops }) => {
      const canvas = document.createElement('canvas')
      const ctx = canvas.getContext('2d')
      const read = async data => {
        const img = new Image()
        img.src = 'data:image/png;base64,' + data
        await img.decode()
        return img
      }
      // Each switch patch remains in the original camera projection.
      canvas.width = 64
      canvas.height = centers.length * 84
      for (const [i, [x, y]] of centers.entries()) {
        ctx.drawImage(await read(switches[i]), x-32,y-42,64,84,0,i*84,64,84)
      }
      const strip = canvas.toDataURL()
      canvas.width = 5 * 64
      canvas.height = centers.length * 72
      const layer = document.createElement('canvas')
      layer.width = 640
      layer.height = 480
      const ink = layer.getContext('2d')
      for (const [i, [xs, y]] of crops.entries()) {
        ink.globalCompositeOperation = 'copy'
        ink.drawImage(await read(caps[i]), 0, 0)
        ink.globalCompositeOperation = 'destination-in'
        ink.drawImage(await read(masks[i].split(',')[1]), 0, 0)
        xs.forEach((x,j) => ctx.drawImage(layer,x-32,y-36,64,72,j*64,i*72,64,72))
      }
      return [strip, canvas.toDataURL()].map(data => data.split(',')[1])
    }, { switches, centers, caps, masks, crops })
    save('switch_on', strip)
    save('button', button)
  } finally {
    await browser.close()
  }
}

build().catch(error => {
  console.error(error)
  process.exitCode = 1
})
