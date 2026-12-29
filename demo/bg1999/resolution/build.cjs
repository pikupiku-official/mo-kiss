// Build all four combinations from the two saved independent generations.
const fs = require('node:fs')
const path = require('node:path')
const {chromium} = require(require.resolve('playwright', {
  paths: [__dirname, path.resolve(__dirname, '../../../outputs/bg1999')]
}))
const {processBackground} = require('../../../tools/build_backgrounds.cjs')
const data = name => 'data:image/png;base64,' + fs.readFileSync(path.join(__dirname,name)).toString('base64')
function save(name, encoded) {
  if (!encoded) throw Error('Missing or transparent image: ' + name)
  fs.writeFileSync(path.join(__dirname, name+'.png'), Buffer.from(encoded.split(',').pop(),'base64'))
}

async function compose({input, generated, h}) {
  const read = async url => {
    const image = new Image()
    image.src = url
    await image.decode()
    return image
  }
  const [original, edit] = await Promise.all([read(input),read(generated)])
  const canvas = document.createElement('canvas')
  canvas.width = h*4/3
  canvas.height = h
  if (original.width !== canvas.width || original.height !== h) throw Error('Work size mismatch')
  const ctx = canvas.getContext('2d')
  ctx.drawImage(original,0,0)
  // Bicubic preparation sampled beyond the JPEG boundary. Keep the decoded
  // RGB values on the border, but restore the source photo's opaque alpha.
  const pixels = ctx.getImageData(0,0,canvas.width,h)
  for (let i=3;i<pixels.data.length;i+=4) pixels.data[i]=255
  ctx.putImageData(pixels,0,0)
  ctx.imageSmoothingQuality = 'high'
  ctx.scale(h/960,h/960)
  // Identical mattes for both generations. Keep original writing, road and wires.
  const matte = new Path2D([
    'M517 62 L655 61 L655 116 L517 116 Z',
    'M946 123 L990 123 L990 224 L969 231 L946 231 Z',
    'M1168 329 L1244 329 L1244 450 L1168 450 Z',
    'M376 458 L430 458 L430 537 L376 537 Z'
  ].join(' '))
  ctx.clip(matte)
  ctx.drawImage(edit,0,0,1280,960)
  return canvas.toDataURL()
}

async function build() {
  const browser = await chromium.launch({channel:'chrome', headless:true})
  try {
    const tab = await browser.newPage()
    for (const resolution of [480,960]) {
      for (const h of [480,960]) {
        const label = resolution+'-'+h
        const master = await tab.evaluate(compose, {
          input:data('in-'+h+'.png'), generated:data('gen-'+resolution+'.png'),h
        })
        save(label+'-master',master)
        save(label+'-480',await tab.evaluate(processBackground,master))
        console.log(label)
      }
    }
    const original = fs.readFileSync(path.resolve(__dirname,'../../../images/BG/通学路①.JPG'))
    save('original-480',await tab.evaluate(processBackground,'data:image/jpeg;base64,'+original.toString('base64')))
  } finally {
    await browser.close()
  }
}
build().catch(err=>{console.error(err);process.exitCode=1})
