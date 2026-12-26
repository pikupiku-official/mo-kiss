// Run with Node, Playwright and Chrome for consistent canvas and JPEG output.
const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require('playwright')
const root = path.resolve(__dirname, '..')
const output = path.join(root, 'outputs', 'backgrounds-480')

// Playwright runs this function in Chrome, where canvas APIs are available.
async function processBackground(url) {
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

  const photo = new Image()
  photo.src = url
  await photo.decode()
  const scale = Math.min(frameWidth / photo.width, frameHeight / photo.height)
  const width = Math.max(1, Math.round(photo.width * scale))
  const height = Math.max(1, Math.round(photo.height * scale))
  const x = Math.floor((frameWidth - width) / 2)
  const y = Math.floor((frameHeight - height) / 2)
  const input = createSurface()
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
  const jpeg = await new Promise(resolve => layer.canvas.toBlob(resolve, 'image/jpeg', 0.85))
  const compressed = await createImageBitmap(jpeg)
  layer.drawImage(compressed, 0, 0)
  compressed.close()
  reduceColor(layer)

  const crop = createSurface(width, height)
  crop.drawImage(layer.canvas, -x, -y)
  return crop.canvas.toDataURL().split(',')[1]
}

async function build() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true })
  try {
    const tab = await browser.newPage()
    const sources = fs.readdirSync(path.join(root, 'images', 'BG'))
      .filter(name => /\.(jpe?g|webp|png)$/i.test(name))
      .map(name => 'BG/' + name)
    for (let i = 0; i < 4; i++) sources.push('UI/menu/door' + i + '.png')
    const toolModified = fs.statSync(__filename).mtimeMs
    let count = 0
    for (const name of sources) {
      const source = path.join(root, 'images', name)
      const file = path.join(output, name + '.png')
      if (fs.existsSync(file) && fs.statSync(file).mtimeMs >= Math.max(
        toolModified, fs.statSync(source).mtimeMs)) continue
      const format = path.extname(name).slice(1).toLowerCase().replace(/^jpg$/, 'jpeg')
      const encoded = fs.readFileSync(source).toString('base64')
      const data = await tab.evaluate(processBackground, 'data:image/' + format + ';base64,' + encoded)
      if (!data) {
        console.log('Original with alpha:', name)
        continue
      }
      fs.mkdirSync(path.dirname(file), { recursive: true })
      fs.writeFileSync(file + '.tmp', Buffer.from(data, 'base64'))
      fs.renameSync(file + '.tmp', file)
      count++
    }
    console.log('Built', count, 'of', sources.length, 'backgrounds')
  } finally {
    await browser.close()
  }
}

module.exports = { processBackground }
if (require.main === module) build().catch(error => {
  console.error(error)
  process.exitCode = 1
})
