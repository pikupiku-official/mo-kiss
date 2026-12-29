
const S=2
function layer(w,h){
  const cn=document.createElement('canvas')
  cn.width=w*S;cn.height=h*S
  const g=cn.getContext('2d');g.scale(S,S)
  g.imageSmoothingQuality='high'
  return g
}
async function load(path){const img=new Image();img.src=path;await img.decode();return img}
function path(g,xy){
  g.beginPath();g.moveTo(xy[0],xy[1])
  for(let i=2;i<xy.length;i+=2)g.lineTo(xy[i],xy[i+1])
  g.closePath()
}
function fill(g,xy,col){path(g,xy);g.fillStyle=col;g.fill()}
function patch(g,img,ref,xy,dx=0,dy=0){
  g.save();path(g,xy);g.clip();g.drawImage(img,dx,dy,ref,ref*.75);g.restore()
}
function photoCopy(g,img,ref,x,y,w,h,a,b,c=w,d=h) {
  const k=img.width/ref;g.drawImage(img,x*k,y*k,w*k,h*k,a,b,c,d)
}
// Traced from the camera original. Every group faces the same way as photographed.
const foreground=[
 [126,465,151,466,157,689,131,689],
 [236,472,259,479,261,674,241,676],
 [905,469,925,469,925,681,905,681],
 [1035,454,1170,454,1178,688,1042,688],
 [1565,464,1599,464,1598,688,1564,689],
 [50,682,46,626,55,615,44,606,46,593,42,578,53,577,49,565,54,559,65,557,71,561,73,573,86,577,87,596,80,618,81,643,87,672,74,683],
 [156,671,155,589,163,580,170,588,178,578,176,568,181,559,191,561,195,580,204,588,208,609,198,621,196,661,183,677],
 [239,675,242,618,252,602,253,586,262,578,265,568,278,564,285,574,291,575,302,561,316,563,329,572,334,599,341,583,343,567,354,562,365,571,371,623,366,648,371,668,351,675,339,671,326,682,296,679,288,664,268,678],
 [404,687,412,657,410,620,414,605,422,600,425,584,434,580,430,565,434,556,444,554,451,562,451,577,460,579,458,558,466,554,474,558,476,570,485,575,492,591,490,606,484,615,490,635,479,646,465,656,450,685],
 [455,661,459,630,483,630,488,613,497,609,499,598,509,595,517,602,517,609,524,614,525,630,615,632,621,614,627,611,628,600,640,597,646,609,654,616,656,661],
 [637,682,646,642,655,622,658,586,665,579,669,568,679,564,685,573,683,580,694,578,696,559,704,557,716,564,713,576,718,583,723,599,732,594,730,608,725,615,729,627,739,601,740,590,738,579,743,573,752,573,756,582,754,590,762,596,763,579,774,573,770,558,777,550,786,551,790,563,793,572,800,562,809,560,814,565,812,578,822,583,826,600,832,595,831,581,841,575,850,581,854,598,864,619,854,634,860,668,838,681,815,678,796,683,767,676,738,676,721,686,697,686,675,676],
 [959,659,962,640,974,634,974,594,978,581,989,573,986,565,990,557,1001,555,1010,562,1006,573,1018,591,1012,603,1010,636,1006,679,991,687,970,676],
 [1023,666,1033,630,1028,608,1039,601,1049,610,1049,678,1036,680],
 [1164,688,1167,565,1186,566,1194,572,1194,582,1206,588,1211,604,1204,626,1200,657,1196,688],
 [1413,680,1418,636,1410,611,1413,581,1428,576,1421,563,1432,557,1443,564,1450,556,1464,556,1470,563,1466,576,1475,590,1485,577,1478,565,1490,561,1504,564,1506,578,1516,586,1518,604,1527,580,1520,566,1526,558,1540,559,1546,577,1555,595,1558,615,1549,624,1551,681,1532,688,1518,661,1510,682,1482,686,1472,673,1453,688,1432,682]
]
// Reassemble four doors per 20 m car. The generation had an extra door bay.
// The cab and its JR insignia are beyond the right edge of this view.
function series201(img){
  const p=layer(1640,206)
  p.save()
  const scale=.835
  p.translate(1127,202-468*scale)
  p.scale(scale,scale)
  // Coordinate origin is the centre of the inter-car connection.
  const part=(sx,sy,w,h,x)=>p.drawImage(img,sx,sy,w,h,x,sy,w,h)
  part(0,259,1365,209,-1465)
  p.save();p.scale(-1,1);part(0,259,100,209,0);p.restore()
  part(0,259,690,209,0)
  part(1713,259,43,209,-21)
  // The blind sits above the car-end window on the motor car.
  // The other end has a solid painted panel.
  part(1410,286,75,27,29)
  p.save();p.translate(-70,305)
  p.font='bold 12px Meiryo';p.textAlign='center';p.fillStyle='#292e2e'
  p.fillText('東 京',0,0,36);p.restore()
  p.font='10px Meiryo';p.fillStyle='#542f24';p.textAlign='center'
  p.fillText('モハ200-21',-737,450)
  // Use the continuous roof strip and the generated rooftop equipment.
  function equipment(x,y,w,h,dest){
    p.save();p.beginPath();p.roundRect(dest,y,w,h,7);p.clip()
    part(x,y,w,h,dest);p.restore()
  }
  equipment(484,220,354,46,-909)
  for(const x of [-1339,-1187,-1030,-492,-330,-175,130,294,458])
    equipment(987,240,56,23,x)
  p.restore()
  return p.canvas
}
function station(g,src,plate,model){
  const W=1640
  // The new roof is lower than the E233 cooler at the two edges.
  photoCopy(g,src,W,653,488,175,26,359,488,282,27)
  photoCopy(g,src,W,1480,480,72,40,1594,480,46,40)
  const train=layer(W,206)
  train.drawImage(model,0,0,W,206)
  train.globalCompositeOperation='source-atop'
  const shade=train.createLinearGradient(0,38,0,202)
  for(const [v,c] of [[0,'#12111c00'],[.12,'#06122542'],[.45,'#12162313'],[.81,'#241a1b2b'],[1,'#16151e85']])shade.addColorStop(v,c)
  train.fillStyle=shade;train.fillRect(0,0,W,206)
  const stripe=train.createLinearGradient(0,0,W,0)
  for(const [v,c] of [[0,'#13172a33'],[.22,'#44342809'],[.57,'#34323805'],[.76,'#13192700'],[.8,'#11112570'],[1,'#1111255a']])stripe.addColorStop(v,c)
  train.fillStyle=stripe;train.fillRect(0,0,W,206)
  g.save();g.filter='blur(1.05px)';g.drawImage(train.canvas,0,472,W,206);g.restore()
  // Preserve the original passengers in front of the new platform fittings.
  photoCopy(g,plate,1448,13,492,88,124,0,543,116,135)
  photoCopy(g,plate,1448,13,493,26,120,0,544,45,132)
  for(const p of foreground)patch(g,src,W,p)
  // Recover empty space below the connected seats.
  for(const [x,w] of [[462,35],[529,29],[561,28],[592,33]])photoCopy(g,src,W,x,665,w,5,x,662,w,10)
  // Use the actual pillar, retain the kana and line swatch; clone blank enamel.
  photoCopy(g,src,W,1068,979,62,81,1065,862,67,102)
  const enamel=g.createLinearGradient(0,861,0,967)
  enamel.addColorStop(0,'#dfdcd2');enamel.addColorStop(1,'#dad8ce')
  fill(g,[1064,859,1131,859,1134,965,1064,965],enamel)
  photoCopy(g,src,W,909,621,13,31,908,591,14,20)
  // Replace the STOP assemblies with paint samples from the same columns.
  photoCopy(g,plate,1448,919,249,80,260,1040,279,90,301)
  photoCopy(g,plate,1448,1002,249,28,260,1140,279,31,301)
  photoCopy(g,plate,1448,115,433,10,36,128,513,18,58)
  // Continue the original conduit past the removed button.
  photoCopy(g,src,W,1134,603,37,134,1134,292,37,156)
  photoCopy(g,src,W,1134,603,37,134,1134,448,37,133)
  // Tile grid directly below today's eleven-car boarding marker.
  photoCopy(g,src,W,416,967,337,17,417,945,337,17)
  photoCopy(g,src,W,1598,994,42,17,1598,970,42,17)
  // Small hand props, deliberately confined to the original hand positions.
  for(const [x,y,w,h,rot] of [[46,581,10,7,.5],[170,595,14,9,.3],[431,591,16,10,-.25],[723,599,11,6,-.44],[1182,607,16,7,.2]]){
    g.save();g.translate(x,y);g.rotate(rot)
    g.fillStyle='#bcb4a2';g.fillRect(-w/2,-h/2,w,h)
    g.fillStyle='#645e56';g.fillRect(0,-h/2,.85,h);g.fillRect(-w/2,-h/2,w,1.1)
    g.restore()
  }
  // The person on the far right has a glowing screen pointing at the camera.
  fill(g,[1487,637,1493,631,1499,635,1492,643],'#858275')
}
// Only the pavement is taken from the lighting study. Match the exposure of
// adjacent unshadowed asphalt and keep the tree, kerbs and tactile tiles.
function sidewalkShadow(g,study,W) {
  const m=layer(W,W*.75)
  m.filter='blur(7px)'
  fill(m,[-18,1072,83,1043,98,1007,228,993,523,935,620,923,775,908,
    805,904,818,920,787,962,637,1013,352,1104,-18,1104],'white')
  m.globalCompositeOperation='source-in'
  m.filter='brightness(.69)'
  m.drawImage(study,0,0,W,W*.75)
  g.drawImage(m.canvas,0,0,W,W*.75)
  // The original rail's shadow crosses the old timetable. Carry it across
  // the recovered pavement, leaving the new sign shadow dark at intersections.
  g.save()
  g.filter='blur(2.1px)'
  g.globalCompositeOperation='darken'
  g.fillStyle='rgba(6,7,14,.83)'
  g.fill(new Path2D(`M457 918 L478 916 L539 1022 L826 939 L826 949
    L529 1036 Z M604 893 L614 892 L677 984 L665 988 Z
    M509 995 L779 925 L797 950 L785 952 L773 932 L512 1001 Z`))
  g.restore()
}
function road(g,src,plate,model,signals,shadows) {
  const W=1448
  // The plate supplies only the area of removed signage, sapling tag and parked cars.
  const matte=layer(W,W*.75)
  for(const xy of [
    [804,140,890,140,906,205,904,257,897,281,898,502,920,531,919,582,890,595,889,679,877,694,877,799,858,816,856,927,787,910,775,772,780,739,791,315],
    [647,589,688,589,688,663,647,663],
    [461,506,537,506,537,559,461,559],
    [973,457,1120,463,1120,533,1081,534,1017,534,968,534],
    [1410,463,1448,463,1448,535,1410,535],
    [180,535,249,532,243,564,180,563]
  ])fill(matte,xy,'white')
  const clean=layer(W,W*.75)
  clean.filter='blur(6px)';clean.drawImage(matte.canvas,0,0,W,W*.75)
  clean.filter='none';clean.globalCompositeOperation='source-in'
  clean.drawImage(plate,0,0,W,W*.75)
  g.drawImage(clean.canvas,0,0,W,W*.75)
  // Only the three lamp assemblies from the reference-guided generation.
  // Each crop follows its own original mounting arm.
  function lamp(outline,x,y,k,anchorX,anchorY){
    g.save()
    g.translate(x,y);g.scale(k,k);g.translate(-anchorX,-anchorY)
    g.clip(new Path2D(outline))
    g.drawImage(signals,0,0)
    g.restore()
  }
  // The lens hoods and housing are cut along their silhouettes. The sky,
  // messenger wires and mounting tubes outside the old heads remain original.
  lamp('M225 356 L229 332 Q235 312 254 313 L379 318 Q423 316 402 346 L396 352 L394 375 Q391 386 373 385 L238 382 Q222 381 225 356Z',420,292,.503,225,313)
  lamp('M1236 323 L1244 312 Q1244 284 1282 288 L1408 298 Q1445 306 1414 334 L1408 337 L1408 351 Q1403 362 1391 361 L1250 354 Q1235 352 1236 323Z',894,276,.546,1236,287)
  // Clean the modern push-button notice behind the wider pedestrian housing.
  patch(g,src,W,[1026,401,1040,401,1040,445,1026,445],-11,0)
  lamp('M1437 539 Q1440 533 1459 534 L1459 529 L1471 529 L1471 534 L1486 535 L1495 540 L1497 618 L1490 621 L1487 632 L1439 634Z',1010,401,.488,1437,534)
  // Continue the wall through the parking space; retain the signal post.
  // Reuse foliage above the empty driveway to avoid importing a second car.
  // Feather the narrow joins against the shaded street and hedge.
  function blend(img,xy,dx,dy,r){
    const m=layer(W,W*.75)
    m.filter='blur('+r+'px)';fill(m,xy,'#fff')
    m.filter='none';m.globalCompositeOperation='source-in'
    m.drawImage(img,dx,dy,W,W*.75)
    g.drawImage(m.canvas,0,0,W,W*.75)
  }
  blend(plate,[955,518,985,510,1011,516,1069,510,1119,516,1123,547,969,551],19,33,10)
  patch(g,src,W,[1059,454,1072,453,1074,575,1060,575])
  patch(g,src,W,[879,691,901,692,904,909,878,902])
  patch(g,plate,W,[857,357,893,356,892,578,859,579])
  patch(g,plate,W,[855,573,907,572,915,596,895,601,897,658,868,750,855,731])
  // Match the elevation of the zebra crossing beyond the original sign.
  blend(src,[851,608,918,594,928,659,851,678],-76,10,18)
  patch(g,plate,W,[820,602,838,600,835,687,817,691])
  // The generated stop bar was lower than the photographed one. Continue
  // the shaded paint behind the former timetable along the original slope.
  patch(g,src,W,[748,639,786,636,786,661,748,654])
  g.save()
  const paint=new Path2D('M783 636 L817 633 L817 663 L783 662 Z M833 632 L885 628 L885 657 L833 662 Z')
  g.clip(paint)
  // Sample shadowed asphalt below the line, avoiding the fence in the source.
  blend(src,[781,647,877,637,877,650,781,660],-107,4,5)
  for(let i=1;i<=4;i++){
    const x=756+27*i, y=646-2.57*i
    patch(g,src,W,[x-.5,y-8,x+27.5,y-11,x+27.5,y+9,x-.5,y+9],27*i,-2.57*i)
  }
  g.restore()
  patch(g,src,W,[885,622,951,620,951,650,885,650])
  sidewalkShadow(g,shadows,W)
  // Draw the car behind the existing bus stop and pedestrian guardrail.
  // Preserve the photographed perspective by scaling both axes together.
  g.save()
  const occlusion=new Path2D(`M0 0 H1448 V1086 H0 Z
    M805 522 L845 522 L843 609 L833 613 L832.5 676
    L883 689 L885 687 L901 688 L903 691 L902 815
    L870 815 L870 698 L832 687 L832 814 L816 814 L816 683
    L710 652 L710 643 L816.5 672 L817 613 L804 610 Z`)
  g.clip(occlusion,'evenodd')
  // Trace the projected body from the same lighting study. Shade the actual
  // road grain, preserving the photographed pole and rail in the foreground.
  g.filter='blur(2px)'
  g.fillStyle='rgba(5,8,19,.77)'
  g.fill(new Path2D(`M858 687 Q761 696 752 704 Q746 710 803 727
    L785 732 L807 732 L962 765 L978 765 Q1076 793 1110 789
    Q1164 786 1309 760 Q1344 752 1297 746 L1304 737 L1283 721
    L1046 681 Z`))
  g.translate(845,544)
  g.scale(.54,.54)
  g.translate(-305,-377)
  // Ambient occlusion tightens at the floorpan and tire contact patches.
  g.filter='blur(12px)'
  fill(g,[330,676,433,640,1155,662,1154,733,824,781,406,705],'rgba(2,3,8,.72)')
  g.filter='blur(2px)'
  for(const [x,y,w] of [[398,692,60],[772,768,72],[1113,738,57]]){
    g.fillStyle='#050609';g.beginPath();g.ellipse(x,y,w,9,.04,0,Math.PI*2);g.fill()
  }
  g.filter='blur(.85px) brightness(.94)'
  g.drawImage(model,0,0,1447,1087)
  g.restore()
}
function gx81(img){
  const c=layer(1447,1087)
  // Generated at the camera angle of this road, not a transformed reference photo.
  const outline=new Path2D(`M305 577 L306 563 Q308 557 321 553 L325 522 Q330 500 371 497
    L466 484 Q462 461 479 461 L496 461 L569 401 Q587 382 630 382
    Q772 370 967 385 Q992 386 1012 403 L1119 487 L1251 511 Q1266 512 1272 535
    L1285 564 Q1291 589 1282 609 L1297 619 Q1305 638 1289 654
    Q1255 695 1166 710 Q1152 745 1089 739 Q1063 737 1053 720 L861 728
    Q849 771 805 771 L753 767 Q714 765 698 709 L447 671 Q438 705 382 692
    Q351 688 340 632 L319 627 Q302 595 305 577Z`)
  c.save();c.clip(outline);c.drawImage(img,0,0)
  // The actual filler flap is on the other side. Remove it using adjacent
  // reflections on the generated rear quarter, retaining the original contour.
  c.save();c.beginPath();c.roundRect(813,533,55,55,8);c.clip()
  c.drawImage(img,864,534,55,55,813,533,55,55);c.restore()
  c.save();c.translate(1098,575);c.transform(1,-.063,-.04,1,0,0)
  c.fillStyle='#d5d0c4';c.fillRect(0,0,61,15)
  c.fillStyle='#2e382d';c.font='bold 12px Meiryo';c.fillText('多摩 55',9,12)
  c.restore();c.restore()
  return c.canvas
}
export async function compose(id){
  const rail=id==='station'
  const [src,plate,insert,signals,shadows]=await Promise.all([load('/'+id+'.jpg'),load('/'+id+'-plate.png'),
    load(rail?'/series201-study.png':'/gx81-study.png'),rail?null:load('/signals-study.png'),
    rail?null:load('/shadows-study.png')])
  const width=rail?1640:1448
  const g=layer(width,width*.75)
  g.drawImage(src,0,0,width,width*.75)
  const model=rail?series201(insert):gx81(insert)
  if(rail)station(g,src,plate,model)
  else road(g,src,plate,model,signals,shadows)
  return {master:g.canvas.toDataURL(),detail:model.toDataURL()}
}
