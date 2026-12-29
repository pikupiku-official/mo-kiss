// Rebuild only the 960p master. The common production build owns the grade.
const fs = require('node:fs')
const path = require('node:path')
const root = path.resolve(__dirname, '../../..')
const {chromium} = require(require.resolve('playwright', {
  paths: [__dirname, path.join(root, 'outputs/bg1999')]
}))
const image = name => 'data:image/png;base64,' + fs.readFileSync(path.resolve(__dirname,name)).toString('base64')

async function compose(urls) {
  const [photo, street, car, plate] = await Promise.all(urls.map(async url => {
    const img = new Image()
    img.src = url
    await img.decode()
    return img
  }))
  const canvas = document.createElement('canvas')
  canvas.width = 1280
  canvas.height = 960
  const g = canvas.getContext('2d')
  g.drawImage(street,0,0)

  // Restore the photographed utility cabinet, including both door edges.
  g.drawImage(photo,312,442,146,128,312,442,146,128)

  // Use only the passing nose, front wheel and their shadow. Keep the
  // motion-blurred edges from the generation without repainting the street.
  const mask = document.createElement('canvas')
  mask.width = canvas.width
  mask.height = canvas.height
  const m = mask.getContext('2d')
  m.scale(1280/1448,960/1086)
  m.filter = 'blur(3px)'
  m.fill(new Path2D(`M1460 611 L1363 675 Q1291 687 1193 734
    Q1144 751 1137 768 L1106 829 Q1091 884 1123 929
    L1187 962 L1221 982 L1281 1027 L1460 1029 Z`))
  m.filter = 'blur(12px)'
  m.fill(new Path2D('M842 980 Q905 957 1218 959 L1460 949 V1058 L894 1030 Z'))
  m.globalCompositeOperation = 'source-in'
  m.filter = 'none'
  m.imageSmoothingQuality = 'high'
  m.drawImage(car,0,0,1448,1086)
  g.drawImage(mask,0,0)

  // Only the offset plate on the black bumper. The repair used a 640 × 480
  // crop beginning at (808,606) on the 1448 × 1086 car study.
  const repair = document.createElement('canvas')
  repair.width = 640
  repair.height = 480
  const r = repair.getContext('2d')
  // On the red G reference the plate is ~31% of the tire diameter.
  // Feather the bumper, keeping the original lamp and lower indicator.
  r.translate(0,224)
  r.scale(1,1.095)
  r.translate(0,-224)
  r.filter = 'blur(3px)'
  r.fill(new Path2D('M297 219 L349 232 L346 294 L296 283 Z'))
  r.globalCompositeOperation = 'source-in'
  r.filter = 'none'
  r.imageSmoothingQuality = 'high'
  r.drawImage(plate,0,0,640,480)
  g.scale(1280/1448,960/1086)
  g.drawImage(repair,808,606)
  return canvas.toDataURL()
}

async function main() {
  const browser = await chromium.launch({channel:'chrome',headless:true})
  try {
    const tab = await browser.newPage()
    const result = await tab.evaluate(compose,[
      image('../resolution/in-960.png'),
      image('../resolution/960-960-master.png'),
      image('today-motion.png'),
      image('today-plate.png')
    ])
    const file = path.join(root,'images/BG_1999/通学路①.png')
    fs.writeFileSync(file+'.tmp', Buffer.from(result.split(',')[1],'base64'))
    fs.renameSync(file+'.tmp',file)
    console.log(file)
  } finally {
    await browser.close()
  }
}
main().catch(err=>{console.error(err);process.exitCode=1})
