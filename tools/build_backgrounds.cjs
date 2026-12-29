// Run with Node, Playwright and Chrome for consistent canvas and JPEG output.
const fs = require('node:fs')
const path = require('node:path')
const root = path.resolve(__dirname, '..')
const images = path.join(root, 'images')
const output = path.join(root, 'outputs', 'backgrounds-480')
const masters = path.join(images, 'BG_1999')
const published = path.join(images, 'BG_1999_480p')

// Playwright runs this function in Chrome, where canvas APIs are available.
async function processBackground(request) {
  // Playwright serializes this whole function. The comparison page uses the
  // same pipeline with explicit overrides, and menu doors keep their old profile.
  const { url, options = { width: 400, method: 'cubic', shadow: 50, grain: 26 / 3 } } =
    typeof request === 'string' ? { url: request } : request
  const frameWidth = 640
  const frameHeight = 480
  const clamp = value => Math.max(0, Math.min(255, value))

  function createSurface(width = frameWidth, height = frameHeight) {
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    return canvas.getContext('2d', { willReadFrequently: true })
  }

  function applyColorProfile(context) {
    const { width, height } = context.canvas
    const warmth = -30
    const tint = 10
    const saturation = 70
    const skyBlue = 20
    const foliage = 35
    const sharpness = 80
    const shadowNoise = 8
    const vignette = 30
    const frame = context.getImageData(0, 0, width, height)
    const pixels = frame.data
    const luma = new Float32Array(width * height)
    const blueChroma = new Float32Array(luma.length)
    const redChroma = new Float32Array(luma.length)
    let seed = 13483

    function noise() {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
      return seed / 4294967296 - 0.5
    }

    for (let i = 0; i < luma.length; i++) {
      const offset = 4 * i
      const red = pixels[offset]
      const green = pixels[offset + 1]
      const blue = pixels[offset + 2]
      const light = 0.299 * red + 0.587 * green + 0.114 * blue
      const sky = Math.min(1, Math.max(0, (blue - red) / 75), Math.max(0, (blue - green) / 45))
      const leaf = Math.min(1, Math.max(0, (green - red) / 38), Math.max(0, (green - blue) / 45))
      const tone = clamp(light)
      const t = tone / 255
      const temperature = warmth * t * (2.1 * t - 0.48)
      const cast = tint * t * (2 - t)
      const chroma = 1 + saturation / 100
      const r = (red - light) * chroma + temperature - sky * skyBlue * 0.28 + foliage * leaf * 0.7
      const g = (green - light) * chroma + cast - sky * skyBlue * 0.52
      const b = (blue - light) * chroma - temperature - sky * skyBlue * 0.1 - foliage * leaf * 0.55
      const adjustment = 0.299 * r + 0.587 * g + 0.114 * b
      const protection = 1 - Math.min(0.7, Math.max(0, (Math.abs(t - 0.5) - 0.43) * 10)) * 0.75
      luma[i] = tone + adjustment - sky * skyBlue * 0.53
      blueChroma[i] = (b - adjustment) * protection
      redChroma[i] = (r - adjustment) * protection
    }

    for (let y = 0, i = 0; y < height; y++) {
      for (let x = 0; x < width; x++, i++) {
        const value = luma[i]
        const edge = x > 0 && x < width - 1 && y > 0 && y < height - 1
          ? value - (luma[i - 1] + luma[i + 1] + luma[i - width] + luma[i + width]) * 0.25
          : 0
        const boost = Math.sign(edge) * Math.min(32, Math.max(0, Math.abs(edge) - 3) * sharpness * 0.011)
        const distance = (2 * x / width - 1) ** 2 + (2 * y / height - 1) ** 2
        const mask = 1 - vignette * 0.0025 * distance * distance
        const strength = shadowNoise * (1.2 - clamp(value) / 255)
        const light = (value + boost) * mask + (noise() + noise()) * strength
        const u = blueChroma[i] * mask + noise() * strength * 1.6
        const v = redChroma[i] * mask + noise() * strength * 1.25
        const offset = 4 * i
        pixels[offset] = light + v
        pixels[offset + 1] = light - (0.299 * v + 0.114 * u) / 0.587
        pixels[offset + 2] = light + u
      }
    }
    context.putImageData(frame, 0, 0)
  }

  function buildPalette(pixels) {
    const histogram = new Map()
    for (let i = 0; i < pixels.length; i += 4) {
      const key = (pixels[i] >> 3) * 1024 + (pixels[i + 1] >> 3) * 32 + (pixels[i + 2] >> 3)
      if (!histogram.has(key)) {
        histogram.set(key, [pixels[i], pixels[i + 1], pixels[i + 2], 0])
      }
      histogram.get(key)[3]++
    }

    function colorBox(samples) {
      const weight = samples.reduce((sum, color) => sum + color[3], 0)
      const average = [0, 1, 2].map(channel =>
        samples.reduce((sum, color) => sum + color[channel] * color[3], 0) / weight)
      const variance = average.map((mean, channel) =>
        samples.reduce((sum, color) => sum + color[3] * (color[channel] - mean) ** 2, 0))
      const score = samples.length > 1 ? Math.max(...variance) : -1
      return { samples, weight, average, score, axis: variance.indexOf(score) }
    }

    const boxes = [colorBox([...histogram.values()])]
    while (boxes.length < 256) {
      boxes.sort((a, b) => a.score - b.score)
      if (boxes[boxes.length - 1].score <= 0) break

      const { samples, axis, weight } = boxes.pop()
      samples.sort((a, b) => a[axis] - b[axis])
      let cut = 0
      let leftWeight = 0
      while (leftWeight < weight / 2 && cut < samples.length - 1) {
        leftWeight += samples[cut++][3]
      }
      boxes.push(colorBox(samples.slice(0, cut)), colorBox(samples.slice(cut)))
    }
    return boxes.map(box => box.average.map(value => Math.round(value)))
  }

  function reduceColor(context) {
    const { width, height } = context.canvas
    const frame = context.getImageData(0, 0, width, height)
    const pixels = frame.data
    const colors = buildPalette(pixels)
    const paletteIndices = new Int16Array(32768).fill(-1)
    const stride = (width + 2) * 3
    const errors = new Float32Array(stride * 2)
    const rgb = [0, 0, 0]

    for (let y = 0, i = 0; y < height; y++) {
      for (let x = 0; x < width; x++, i += 4) {
        const errorOffset = (x + 1) * 3
        for (let channel = 0; channel < 3; channel++) {
          rgb[channel] = clamp(pixels[i + channel] + errors[errorOffset + channel])
        }
        const key = (rgb[0] >> 3) * 1024 + (rgb[1] >> 3) * 32 + (rgb[2] >> 3)
        if (paletteIndices[key] < 0) {
          let nearest = Infinity
          for (let index = 0; index < colors.length; index++) {
            const color = colors[index]
            const distance = (rgb[0] - color[0]) ** 2 + 1.3 * (rgb[1] - color[1]) ** 2 + (rgb[2] - color[2]) ** 2
            if (distance < nearest) {
              nearest = distance
              paletteIndices[key] = index
            }
          }
        }
        const chosen = colors[paletteIndices[key]]
        for (let channel = 0; channel < 3; channel++) {
          const position = errorOffset + channel
          pixels[i + channel] = chosen[channel]
          const error = (rgb[channel] - chosen[channel]) / 16
          errors[position + 3] += 7 * error
          errors[position + stride - 3] += 3 * error
          errors[position + stride] += 5 * error
          errors[position + stride + 3] += error
        }
      }
      errors.copyWithin(0, stride)
      errors.fill(0, stride)
    }
    context.putImageData(frame, 0, 0)
  }

  // Separable resampling. Expand the kernel when reducing to suppress aliasing.
  function weights(src, dst, cubic) {
    const scale = src / dst
    const span = Math.max(1, scale)
    return Array.from({length:dst}, (_, j) => {
      const center = (j + .5) * scale - .5
      const taps = []
      let sum = 0
      for (let i = Math.floor(center - 2 * span); i <= center + 2 * span; i++) {
        const d = Math.abs(i - center)
        const t = d / span
        let w
        if (cubic) {
          w = t < 1 ? 1 + t*t*(1.5*t - 2.5) : t < 2 ? -.5*(t-1)*(t-2)**2 : 0
        } else if (scale > 1) {
          w = Math.min(i + .5, center + scale/2) - Math.max(i - .5, center - scale/2)
          if (w <= 0) continue
        } else w = Math.max(0, 1 - d)
        if (!w) continue
        taps.push([Math.max(0, Math.min(src-1, i)), w])
        sum += w
      }
      return taps.map(([i,w]) => [i, w/sum])
    })
  }

  function resize(data, sw, sh, dw, dh, cubic) {
    const temp = new Float32Array(dw*sh*4)
    const out = new Uint8ClampedArray(dw*dh*4)
    const xs = weights(sw, dw, cubic), ys = weights(sh, dh, cubic)
    for (let y=0; y<sh; y++) for (let x=0; x<dw; x++) {
      const p = (y*dw+x)*4
      for (const [i,w] of xs[x]) {
        const q = (y*sw+i)*4
        for (let c=0; c<3; c++) temp[p+c] += data[q+c]*w
      }
    }
    for (let y=0; y<dh; y++) for (let x=0; x<dw; x++) {
      const p = (y*dw+x)*4
      for (let c=0; c<3; c++) {
        let value = 0
        for (const [i,w] of ys[y]) value += temp[(i*dw+x)*4+c]*w
        out[p+c] = value
      }
      out[p+3] = 255
    }
    return out
  }

  function filter(ctx, {width, method, shadow, grain}) {
    const height = width * .75
    if (width !== 640 && method === 'legacy') {
      const small = document.createElement('canvas')
      small.width = width
      small.height = height
      const down = small.getContext('2d')
      down.imageSmoothingQuality = 'high'
      down.drawImage(ctx.canvas, 0, 0, width, height)
      ctx.drawImage(small, 0, 0, 640, 480)
    }
    const frame = ctx.getImageData(0, 0, 640, 480)
    const p = frame.data
    if (width !== 640 && method !== 'legacy') {
      const cubic = method === 'cubic'
      const small = resize(p, 640, 480, width, height, cubic)
      p.set(resize(small, width, height, 640, 480, cubic))
    }
    let seed = 713
    function random() {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
      return seed / 4294967296
    }
    for (let i=0; i<p.length; i+=4) {
      const y = .299*p[i] + .587*p[i+1] + .114*p[i+2]
      let delta = -Math.max(0, 95-y) * .42 * shadow/100
      if (grain) delta += (random()+random()-1) * grain
      for (let c=0; c<3; c++) p[i+c] += delta
    }
    ctx.putImageData(frame, 0, 0)
  }

  const photo = new Image()
  photo.src = url
  await photo.decode()
  const scale = Math.min(frameWidth / photo.width, frameHeight / photo.height)
  const width = Math.max(1, Math.round(photo.width * scale))
  const height = Math.max(1, Math.round(photo.height * scale))
  const x = Math.floor((frameWidth - width) / 2)
  const y = Math.floor((frameHeight - height) / 2)
  const input = createSurface()
  if (options && options.method !== 'legacy') input.imageSmoothingQuality = 'high'
  input.drawImage(photo, x, y, width, height)
  const pixels = input.getImageData(x, y, width, height).data
  for (let i = 3; i < pixels.length; i += 4) {
    if (pixels[i] !== 255) return null
  }

  // Pad during processing so the vignette is centered on the 4:3 frame.
  input.globalCompositeOperation = 'destination-over'
  input.fillStyle = 'black'
  input.fillRect(0, 0, frameWidth, frameHeight)
  const layer = createSurface()
  layer.drawImage(input.canvas, 0, 0)
  applyColorProfile(layer)
  if (options) filter(layer, options)
  const jpeg = await new Promise(resolve => layer.canvas.toBlob(resolve, 'image/jpeg', 0.85))
  const compressed = await createImageBitmap(jpeg)
  layer.drawImage(compressed, 0, 0)
  compressed.close()
  reduceColor(layer)

  const crop = createSurface(width, height)
  crop.drawImage(layer.canvas, -x, -y)
  return crop.canvas.toDataURL().split(',')[1]
}

// Only an approved master can create a published background. A missing
// master must never cause the original photo to overwrite that output.
function backgroundJobs(only1999) {
  const originals = new Map()
  for (const name of fs.readdirSync(path.join(images, 'BG'))) {
    if (!/\.(jpe?g|webp|png)$/i.test(name)) continue
    const stem = path.parse(name).name
    if (originals.has(stem)) throw Error('Duplicate background key: ' + stem)
    originals.set(stem, name)
  }
  const jobs = []
  for (const name of fs.readdirSync(masters)) {
    if (!/\.(jpe?g|webp|png)$/i.test(name)) continue
    if (!name.endsWith('.png')) throw Error('Use <storage>.png in BG_1999: ' + name)
    const stem = path.parse(name).name
    if (!originals.delete(stem)) throw Error('Missing original in images/BG for ' + name)
    jobs.push({ source: path.join(masters, name), file: path.join(published, name), master: true })
  }
  const expected = new Set(jobs.map(job => path.basename(job.file)))
  if (fs.existsSync(published)) {
    for (const name of fs.readdirSync(published)) {
      if (/\.png$/i.test(name) && !expected.has(name)) {
        throw Error('Published image has no matching BG_1999 master: ' + name)
      }
    }
  }
  if (!only1999) {
    const legacy = [...originals.values()].map(name => 'BG/' + name)
    for (let i = 0; i < 4; i++) legacy.push('UI/menu/door' + i + '.png')
    for (const name of legacy) {
      jobs.push({ source: path.join(images, name), file: path.join(output, name + '.png') })
    }
  }
  return jobs
}

async function build() {
  const args = process.argv.slice(2)
  if (args.some(arg => !['--1999', '--check'].includes(arg))) {
    throw Error('Usage: node tools/build_backgrounds.cjs [--1999] [--check]')
  }
  const check = args.includes('--check')
  const jobs = backgroundJobs(check || args.includes('--1999'))
  const { chromium } = require(require.resolve('playwright', {
    paths: [__dirname, path.join(root, 'outputs', 'bg1999')]
  }))
  const browser = await chromium.launch({ channel: 'chrome', headless: true })
  try {
    const tab = await browser.newPage()
    const toolModified = fs.statSync(__filename).mtimeMs
    let count = 0
    for (const { source, file, master } of jobs) {
      if (!master && fs.existsSync(file) && fs.statSync(file).mtimeMs >= Math.max(
        toolModified, fs.statSync(source).mtimeMs)) continue
      const format = path.extname(source).slice(1).toLowerCase().replace(/^jpg$/, 'jpeg')
      const encoded = fs.readFileSync(source).toString('base64')
      const url = 'data:image/' + format + ';base64,' + encoded
      const menu = path.dirname(source) === path.join(images, 'UI', 'menu')
      const data = await tab.evaluate(processBackground, menu ? { url, options: null } : url)
      if (!data) {
        if (master) throw Error('Flatten transparent master before publishing: ' + source)
        console.log('Original with alpha:', source)
        continue
      }
      const png = Buffer.from(data, 'base64')
      if (master && fs.existsSync(file) && fs.readFileSync(file).equals(png)) continue
      if (check) throw Error('Missing or outdated 480p background: ' + file)
      fs.mkdirSync(path.dirname(file), { recursive: true })
      fs.writeFileSync(file + '.tmp', png)
      fs.renameSync(file + '.tmp', file)
      count++
    }
    if (check) console.log('Verified', jobs.length, 'published backgrounds')
    else console.log('Built', count, 'of', jobs.length, 'backgrounds')
  } finally {
    await browser.close()
  }
}

module.exports = { processBackground }
if (require.main === module) build().catch(error => {
  console.error(error)
  process.exitCode = 1
})
