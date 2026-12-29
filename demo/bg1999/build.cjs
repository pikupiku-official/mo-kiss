// Run from the repository root. Dependencies live outside the game.
const fs = require('node:fs')
const path = require('node:path')
const deps = path.resolve(__dirname, '../../outputs/bg1999/node_modules')
process.env.NODE_PATH = deps + path.delimiter + (process.env.NODE_PATH || '')
require('node:module').Module._initPaths()
const {chromium} = require('playwright')
const {processBackground} = require('../../tools/build_backgrounds.cjs')
const save = (name, data) => fs.writeFileSync(path.join(__dirname, name), Buffer.from(data.split(',').pop(), 'base64'))
async function main() {
  const browser = await chromium.launch({channel:'chrome', headless:true, args:[]})
  try {
    const page = await browser.newPage()
    page.on('console', m => {if(m.type()!=='warning') console.log(m.text())})
    const files = {
      'station.jpg':path.resolve(__dirname,'../../images/BG/国分寺駅構内.jpg'),
      'road.jpg':path.resolve(__dirname,'../../images/BG/通学路③.JPG')
    }
    for (const file of ['composite.js','gx81-study.png','series201-study.png','signals-study.png','shadows-study.png','road-plate.png','station-plate.png']) files[file]=path.join(__dirname,file)
    await page.route('**/*',route=>{
      const key = new URL(route.request().url()).pathname.slice(1)
      if (!key) return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset=utf-8>'})
      return Object.hasOwn(files,key)? route.fulfill({path:files[key]}) : route.abort()
    })
    await page.goto('http://proof.local/')
    for (const id of ['station','road']) {
      if (process.argv[2] && process.argv[2]!==id) continue
      const {master,detail} = await page.evaluate(async id=>(await import('./composite.js')).compose(id),id)
      save(id+'-insert.png',detail)
      save(id+'-1999.png',master)
      for (const [suffix,url] of [['-480',master],['-original-480','/'+id+'.jpg']]) {
        const frame=await page.evaluate(processBackground,url)
        if (!frame) throw Error('unexpected transparency')
        save(id+suffix+'.png',frame)
      }
      console.log(id+' exported')
    }
  } finally {await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})


