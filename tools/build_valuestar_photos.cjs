// Use the same photo finish as the BX-800, before compositing text and RCA.
const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require('playwright')
const { processBackground } = require('./build_backgrounds.cjs')

async function build() {
  const source = path.resolve(__dirname, '../outputs/valuestar')
  const target = path.resolve(__dirname, '../images/UI/valuestar')
  fs.mkdirSync(target, { recursive: true })
  const browser = await chromium.launch({ channel: 'chrome', headless: true })
  try {
    const page = await browser.newPage()
    for (const name of ['pc', 'pc_fd',
                         'approach1', 'approach2', 'approach3', 'approach4',
                         'crt_off', 'crt', 'drive', 'drive_lit', 'access',
                         'insert1', 'insert2', 'insert3']) {
      const photo = fs.readFileSync(path.join(source, name + '.png'))
      const data = await page.evaluate(processBackground,
        { url: 'data:image/png;base64,' + photo.toString('base64'), options: null })
      fs.writeFileSync(path.join(target, name + '.png'), Buffer.from(data, 'base64'))
    }
  } finally {
    await browser.close()
  }
}

build().catch(error => { console.error(error); process.exitCode = 1 })
