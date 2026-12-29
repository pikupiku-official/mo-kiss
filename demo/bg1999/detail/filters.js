// Match core/runtime/composite.py's fixed-point YCrCb and horizontal kernels.
function composite(ctx, level) {
  if (!level) return
  const frame = ctx.getImageData(0,0,640,480)
  const p = frame.data
  const luma = level === 3 ? [1,3,8,3,1] : [1,4,6,4,1]
  const chroma = level === 3 ? [2,3,4,3,2,1,1,0,0] : [4,3,3,2,1,1,1,1,0]
  const planes = [0,1,2].map(() => new Uint8ClampedArray(648))
  const row = new Uint8ClampedArray(640*3)
  for (let y=0; y<480; y++) {
    for (let x=0; x<640; x++) {
      const i = (y*640+x)*4
      const v = (4899*p[i]+9617*p[i+1]+1868*p[i+2]+8192)>>14
      planes[0][x+4] = v
      planes[1][x+4] = 128+(((p[i]-v)*11682+8192)>>14)
      planes[2][x+4] = 128+(((p[i+2]-v)*9241+8192)>>14)
    }
    for (let c=0; c<3; c++) {
      const a = planes[c], k = c ? chroma : luma
      a.fill(a[4],0,4)
      a.fill(a[643],644)
      for (let x=0; x<640; x++) {
        let sum = 0
        for (let j=0; j<k.length; j++) sum += a[x+(c ? 0 : 2)+j]*k[j]
        row[c*640+x] = sum/16
      }
    }
    for (let x=0; x<640; x++) {
      const i = (y*640+x)*4
      const v = row[x], cr = row[640+x]-128, cb = row[1280+x]-128
      p[i] = v+((22987*cr+8192)>>14)
      p[i+1] = v+((-11698*cr-5636*cb+8192)>>14)
      p[i+2] = v+((29049*cb+8192)>>14)
    }
  }
  ctx.putImageData(frame,0,0)
}