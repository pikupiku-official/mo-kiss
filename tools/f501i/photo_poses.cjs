// Assemble the still photographs as separate foreground and rear grip layers.
// The 3D case is never transformed. The coordinates below refer to a 640x480 stage.
const { chromium } = require('playwright')
const { PNG } = require('pngjs')
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const lcd = path.resolve(__dirname, '../../outputs/f501i-study/lcd')
const root = path.join(lcd,'photo')
const file = name=>path.join(root,name+'.png')
const read = name=>fs.readFileSync(file(name))
const load = name=>PNG.sync.read(read(name))
const url = name=>'data:image/png;base64,'+read(name).toString('base64')
const keys = {up:[326,253],right:[359,274],down:[326,296],left:[294,275],ok:[326,274]}
// Match a landmark on the thumbnail to the switch. The second landmark is
// the outer palm at y=390, where the still meets the stationary wrist.
const touch = {
  up:        [334,263,326,253,496],
  'up-lift': [355,250,367,247,495],
  right:     [370,274,359,274,503],
  'right-lift':[381,277,387,257,503],
  down:      [329,303,326,296,490],
  'down-lift':[362,284,367,270,503],
  left:      [299,288,294,275,497],
  'left-lift':[325,259,345,255,493],
  ok:        [332,275,326,274,499],
  'ok-lift': [354,267,365,257,501]
}
const poses=['rise2','rise3','rise4',...Object.keys(touch)]

// Isolate connected areas of skin at the resolution of the generated PNG.
// Exclude the keypad, lettering and any stray fragments in the clear margin.
function skinMask(name) {
  const image=load('originals/'+name)
  const {width:w,height:h,data}=image
  assert.equal(w*3,h*4)
  const minX=name==='rise2'?500:name==='rise3'?280:name==='rise4'?190:279
  const minY=name==='rise2'?397:name==='rise3'?300:name==='rise4'?190:226
  const tags=new Uint8Array(w*h), queue=new Int32Array(w*h)
  for(let y=Math.floor(minY*h/480);y<h;y++) for(let x=Math.floor(minX*w/640);x<w;x++) {
    const p=y*w+x,i=4*p
    const r=data[i],g=data[i+1],b=data[i+2]
    if(data[i+3]>32 && r>50 && r-b>17 && r-g>5 && g>=b-8) tags[p]=1
  }
  let largest=0
  for(let p=0;p<tags.length;p++) {
    if(tags[p]!==1) continue
    let head=0,tail=1
    tags[p]=2
    queue[0]=p
    while(head<tail) {
      const q=queue[head++]
      for(const n of [q-1,q+1,q-w,q+w]) if(tags[n]===1) {
        tags[n]=2
        queue[tail++]=n
      }
    }
    if(tail>650) {
      largest=Math.max(largest,tail)
      for(let j=0;j<tail;j++) tags[queue[j]]=3
    }
  }
  assert(largest>4000,name+' skin not found')
  for(let y=0;y<h;y++) {
    let start=-100
    for(let x=0;x<w;x++) {
      const p=y*w+x
      if(tags[p]!==3)continue
      // Catch specular highlights on the nail, preserving the gap at the thumb.
      if(x-start<=12) for(let j=start+1;j<x;j++) tags[y*w+j]=3
      start=x
    }
  }
  for(let p=0;p<tags.length;p++) if(tags[p]!==3) data[p*4+3]=0
  return 'data:image/png;base64,'+PNG.sync.write(image).toString('base64')
}

async function place({src,name,align}) {
  const img=new Image()
  img.src=src
  await img.decode()
  const canvas=document.createElement('canvas')
  canvas.width=640
  canvas.height=480
  const ctx=canvas.getContext('2d')
  ctx.imageSmoothingQuality='high'
  // Some of the polished bevel picked up skin colour. Keep it out of the
  // foreground matte. These contours are in the 640 x 480 camera coordinates.
  const silhouettes={
    rise2:'M495 480 Q486 460 498 443 L512 435 H600 V480Z',
    rise3:'M280 305 H420 L447 345 Q452 341 471 350 L630 440 V480 H280Z',
    rise4:'M170 178 H610 V480 H170Z M371 241 L384 249 V340 H370Z',
    right:'M325 228 H355 L361 260 L377 261 L425 232 H550 V458 H325Z',
    'right-lift':'M342 246 L395 242 L415 238 L460 223 H558 V454 H342Z',
    'down-lift':'M333 262 L397 258 L414 249 H546 V460 H333Z',
    'left-lift':'M279 220 H356 L394 258 L419 272 H580 V435 H279Z',
    'ok-lift':'M290 230 H352 L380 247 L403 254 L440 253 H555 V440 H290Z',
    'up-lift':'M286 212 H357 L386 237 L405 243 L424 245 H550 V430 H286Z',
    up:'M290 230 H337 L409 266 H546 V420 H290Z',
    ok:'M280 248 H359 L388 272 Q394 265 410 272 L533 315 V442 H280Z',
    left:'M277 246 H363 L390 298 Q392 269 404 264 L530 315 V448 H277Z',
    down:'M276 270 H375 L392 285 Q394 269 404 267 L526 300 V440 H276Z'
  }
  if(silhouettes[name])ctx.clip(new Path2D(silhouettes[name]),'evenodd')
  function draw(x,y,width,height,dx,dy,scale=1) {
    const ratio=img.width/640
    ctx.drawImage(img,x*ratio,y*ratio,width*ratio,height*ratio,dx,dy,width*scale,height*scale)
  }
  if (name==='rise2') {
    // The near thumb passes over the broad right bevel as it clears the pocket.
    draw(500,397,140,83,467,420)
  } else if(name==='rise3') {
    draw(280,300,90,180,297,318)
    draw(375,300,265,180,374,317)
  } else if(name==='rise4') {
    draw(190,190,90,275,194,232,.95)
    draw(370,190,270,290,365,190)
    draw(270,450,103,30,264,452)
  } else {
    const [sx,sy,x,y,outer]=align
    const dx=outer-sx,dy=390-sy
    const angle=Math.atan2(390-y,506-x)-Math.atan2(dy,dx)
    const scale=Math.hypot(506-x,390-y)/Math.hypot(dx,dy)
    ctx.translate(x,y)
    ctx.rotate(angle)
    ctx.scale(scale,scale)
    ctx.translate(-sx,-sy)
    draw(279,225,361,255,279,225)
  }
  return canvas.toDataURL()
}

async function compose({urls,name,key}) {
  function layer() {
    const canvas=document.createElement('canvas')
    canvas.width=640
    canvas.height=480
    return canvas.getContext('2d',{willReadFrequently:true})
  }
  const [hand,body,stationary,pressed]=await Promise.all(urls.map(async src=>{
    if(!src)return null
    const im=new Image()
    im.src=src
    await im.decode()
    return im
  }))
  const out=layer(), front=layer(), phone=layer()
  phone.drawImage(body,0,0)
  function shadow(ctx,focus) {
    ctx.save()
    ctx.globalCompositeOperation='source-atop'
    ctx.shadowColor=focus?'rgba(25,10,0,.56)':'rgba(25,10,0,.32)'
    ctx.shadowOffsetX=-642
    ctx.shadowOffsetY=focus?2:4
    ctx.shadowBlur=focus?4:7
    // Draw the shadow only so the antialiased grip edge is composited once.
    ctx.drawImage(front.canvas,640,0)
    ctx.restore()
  }
  if(!stationary) {
    // Fingers pass around the far edge, thumb lies above the right side.
    const cut={rise2:460,rise3:374,rise4:365}[name]
    out.drawImage(hand,0,0,cut,480,0,0,cut,480)
    front.drawImage(hand,cut,0,640-cut,480,cut,0,640-cut,480)
    if(name==='rise4') {
      out.drawImage(hand,365,249,45,231,365,249,45,231)
      front.clearRect(365,249,19,231)
    }
    shadow(phone,true)
    out.drawImage(phone.canvas,0,0)
    out.drawImage(front.canvas,0,0)
  } else {
    if(pressed) {
      const [cx,cy]=key
      phone.drawImage(pressed,cx-15,cy-8,30,16,cx-15,cy-8,30,16)
    }
    // The thenar pad turns behind the rail. A curved boundary avoids cutting
    // the finger off across a row of keys.
    front.save()
    const bottom=name==='right'||name==='right-lift'||name==='down-lift'
      ? 'L346 292 Q374 304 393 314'
      : 'L355 337 Q382 351 394 374'
    front.clip(new Path2D('M276 222 L276 336 '+bottom+' L395 439 H560 V222Z'))
    front.drawImage(hand,0,0)
    front.restore()
    shadow(phone,!!pressed)
    out.drawImage(phone.canvas,0,0)
    out.drawImage(front.canvas,0,0)
    const frame=out.getImageData(0,0,640,480)
    const locked=layer()
    locked.drawImage(stationary,0,0)
    const idle=locked.getImageData(0,0,640,480)
    const last=(data,y)=>{
      let x=639
      while(x>390 && data[(640*y+x)*4+3]<125)x--
      return x
    }
    for(let y=0;y<480;y++) {
      const t=Math.max(0,Math.min(1,(y-319)/84))
      const end=Math.round((1-t)*last(frame.data,y)+t*last(idle.data,y))
      for(let x=0;x<640;x++){
        const i=(y*640+x)*4
        if (x<278 || (x<378 && y<228) || (x<376 && y>350) || y>=403) {
          frame.data.set(idle.data.subarray(i,i+4),i)
        } else if(y>=319 && x>=392) {
          const a=frame.data[i+3]*(1-t),b=idle.data[i+3]*t
          for(let c=0;c<3;c++)frame.data[i+c]=(frame.data[i+c]*a+idle.data[i+c]*b)/Math.max(1,a+b)
          frame.data[i+3]=x<=end?Math.max(frame.data[i+3],idle.data[i+3]):0
        }
      }
    }
    out.putImageData(frame,0,0)
  }
  return out.canvas.toDataURL()
}

async function main() {
  const browser=await chromium.launch({channel:'chrome',headless:true})
  try {
    const page=await browser.newPage()
    const assemble=process.argv.includes('--compose')
    const save=(name,src)=>fs.writeFileSync(file(name),Buffer.from(src.split(',')[1],'base64'))
    if(assemble)fs.copyFileSync(file('../hand-test/plate-bg'),file('plates/idle'))
    for(const name of poses) {
      if (!assemble) {
        const src=skinMask(name)
        save('layers/'+name,await page.evaluate(place,{src,name,align:touch[name]}))
        continue
      }
      const rise=name.startsWith('rise')
      const hand='layers/'+name
      const raw=load(hand),grade=load(hand+'-plate')
      const colors=new Set()
      for(let i=0;i<grade.data.length;i+=4){
        assert.equal(raw.data[i+3],grade.data[i+3])
        if(grade.data[i+3]) colors.add(grade.data.readUInt32BE(i)>>>8)
      }
      assert(colors.size<=256)
      const urls=[url(hand+'-plate'),url(rise?'body/'+name+'-plate':'../hand-test/model'),
        rise?null:url('plates/idle'),keys[name]?url('body/'+name+'-plate'):null]
      save('plates/'+name,await page.evaluate(compose,{urls,name,key:keys[name]}))
      console.log(name,colors.size)
    }
  } finally {await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
