/* Logical screen only. The camera, plates and display filter live in lcd.html. */
function menuProgram({width: W, height: H, glyphs}) {
  const pixels = new Uint8Array(W*H);
  const labels = ["セーブ", "ロード", "予定", "時計"];
  const agenda = [["16:30","図書室"], ["17:20","買い物"], ["19:00","？？？"]];
  const slots = ["6/06 08:00", "", ""];
  const state = {page:"home", item:0, row:0, since:0, message:""};
  let slide=null;
  const pad = n => String(n).padStart(2,"0");
  const clock = t => {
    const s = Math.floor(t/1000) + 16*3600 + 27*60 + 53;
    return [Math.floor(s/3600)%24, Math.floor(s/60)%60, s%60];
  };
  const time = t => clock(t).slice(0,2).map(pad).join(":");

  function open(page, t) {
    state.page = page;
    state.since = t;
    state.row = 0;
  }
  function update(t) {
    if (state.page === "transfer" && t-state.since >= 960) {
      if (state.item === 0) slots[state.row] = "6/06 " + time(state.since);
      state.message = state.item === 0 ? "保存完了" : "読込完了";
      open("notice", state.since+960);
    }
    if (state.page === "notice" && t-state.since >= 1120) open("home",state.since+1120);
  }
  function press(key, t) {
    update(t);
    if (state.page === "transfer") return;
    const before=state.page;
    const previous=key==="ok" || key==="back" ? draw(t).slice() : null;
    if (key === "back" || state.page === "notice") {
      open("home",t);
    } else if (state.page === "home") {
      if (key === "ok") open(["slots","slots","agenda","clock"][state.item],t);
      else {
        state.item ^= (key === "up" || key === "down") ? 2 : 1;
        state.since = t;
      }
    } else if (state.page === "clock") {
      if (key === "ok") open("home",t);
    } else if (key === "ok") {
      if (state.page === "agenda") open("home",t);
      else if (state.item === 1 && !slots[state.row]) {
        state.message = "空きです";
        open("notice",t);
      } else {
        state.since = t;
        state.page = "transfer";
      }
    } else {
      state.row = (state.row + (key === "up" || key === "left" ? 2 : 1))%3;
      state.since = t;
    }
    if (previous && before!==state.page && (before==="home" || state.page==="home")) {
      slide={previous,start:t,forward:before==="home"};
    }
  }

  function box(x,y,w,h,c=1) {
    for (let j=y; j<y+h; ++j) pixels.fill(c, j*W+x, j*W+x+w);
  }
  function frame(x,y,w,h,c=1) {
    box(x,y,w,1,c); box(x,y+h-1,w,1,c);
    box(x,y,1,h,c); box(x+w-1,y,1,h,c);
  }
  function line(x,y,u,v,c=1) {
    const n = Math.max(1,Math.abs(u-x),Math.abs(v-y));
    for (let i=0;i<=n;i++) {
      pixels[Math.round(y+(v-y)*i/n)*W+Math.round(x+(u-x)*i/n)] = c;
    }
  }
  function text(x,y,str,c=1) {
    for (const ch of str) {
      const glyph=glyphs[ch], w=glyph[0];
      for (let j=0;j<12;j++) {
        for (let i=0;i<w;i++) if (glyph[j+1] & (1<<i)) pixels[(y+j)*W+x+i]=c;
      }
      x+=w;
    }
  }
  function centered(cx,y,str,c=1) {
    const width = Array.from(str).reduce((n,ch)=>n+glyphs[ch][0],0);
    text(cx-width/2,y,str,c);
  }
  function status(t) {
    line(3,3,6,6); line(9,3,6,6); box(3,3,7,1); box(6,5,1,5);
    for (let i=0;i<3;i++) {
      box(9+i*3,8-2*i,2,2+i*2);
      box(69+i*4,5,3,4);
    }
    frame(67,3,15,8); box(82,5,2,4);
    centered(43,0, t%1000<660 ? time(t) : time(t).replace(":"," "));
    box(2,12,83,1);
  }

  function dial(cx,cy,r,h,m,s,c=1) {
    const polar=(tick,rad)=>{
      const a=tick*Math.PI/30;
      return [Math.round(cx+rad*Math.sin(a)),Math.round(cy-rad*Math.cos(a))];
    };
    for (let i=0;i<8*r;i++) {
      const [x,y]=polar(i*60/(8*r),r);
      pixels[y*W+x]=c;
    }
    if (r>10) {
      for (let i=0;i<60;i+=5) line(...polar(i,r-2),...polar(i,r-(i%15?3:5)),c);
      line(cx,cy,...polar(s,r-3),c);
      line(cx+1,cy,...polar(h*5+m/12,Math.round(r*.52)),c);
      box(cx-1,cy-1,3,3,c);
    }
    line(cx,cy,...polar(h*5+m/12,Math.round(r*.52)),c);
    line(cx,cy,...polar(m,r-4+(r<10?2:0)),c);
  }

  function icon(item,x,y,c,active) {
    if (item===0) {
      box(x,y,16,15,c); box(x+16,y+2,1,13,c);
      box(x+3,y,10,6,1-c); box(x+10,y+1,2,4,c);
      box(x+3,y+8,11,6,1-c);
      box(x+5,y+10,7,1,c); box(x+5,y+12,5,1,c);
    } else if (item===1) {
      frame(x,y+3,16,11,c); frame(x+1,y+1,7,3,c);
      box(x+2,y+3,5,1,1-c);
      for(let i=0;i<8;i++) box(x+3-Math.floor(i/3),y+6+i,16,1,c);
    } else if (item===2) {
      frame(x,y+2,17,13,c); box(x,y+3,17,2,c);
      for(const a of [3,12]) box(x+a,y,2,4,c);
      for(let i=0;i<3;i++) for(let j=0;j<2;j++) box(x+3+i*4,y+7+j*4,3,2,c);
      if(active) box(x+7,y+6,3,4,c);
    } else {
      dial(x+8,y+7,7,10,active?15:5,0,c);
    }
  }

  function draw(t) {
    update(t);
    const {page,item,row,since,message}=state;
    const elapsed=t-since;
    pixels.fill(0);
    status(t);
    if (page==="home") {
      for (let i=0;i<4;i++) {
        const x=22+43*(i%2), y=14+35*(i>>1);
        const selected=i===item, ink=selected?0:1;
        if (selected) {
          box(x-20,y+1,41,31);
          box(x-19,y,39,33);
        }
        const bounce=selected && elapsed%1600<240;
        icon(i,x-8,y+(bounce?1:3),ink,bounce);
        centered(x,y+19,labels[i],ink);
      }
    } else if (page==="clock") {
      const [h,m,s]=clock(t);
      dial(43,41,25,h,m,s);
      centered(43,69,[h,m,s].map(pad).join(":"));
    } else if (page==="agenda" || page==="slots") {
      centered(43,15,page==="slots"?labels[item]:"本日の予定");
      for (let j=0;j<3;j++) {
        const y=31+j*17, ink=j===row?0:1;
        if (ink===0) box(2,y-1,83,15);
        if (page==="agenda") {
          const [when,what]=agenda[j];
          text(6,y,when,ink); text(43,y,what,ink);
        } else {
          text(5,y,String(j+1),ink);
          box(14,y,1,12,ink);
          text(20,y,slots[j] || "空き",ink);
        }
      }
    } else if (page==="transfer") {
      centered(43,29,item===0?"保存中":"読込中");
      frame(9,49,69,12);
      for (let j=0;j<Math.ceil(elapsed/80);j++) box(14+5*j,52,4,6);
    } else if (page==="notice") {
      if (message==="空きです") centered(43,40,message);
      else {
        for(let i=0;i<3;i++) {
          line(33,33+i,40,40+i);
          line(40,40+i,54,26+i);
        }
        centered(43,52,message);
      }
    }
    // Move the app area in four discrete steps. The radio, time and battery stay fixed.
    if (slide) {
      const d=[22,51,74,83][Math.floor((t-slide.start)/40)];
      if (d===undefined) slide=null;
      else {
        for (let j=14;j<H;j++) {
          const k=j*W+2;
          if (slide.forward) {
            pixels.copyWithin(k+83-d,k,k+d);
            pixels.set(slide.previous.subarray(k+d,k+83),k);
          } else {
            pixels.copyWithin(k,k+83-d,k+83);
            pixels.set(slide.previous.subarray(k,k+83-d),k+d);
          }
        }
      }
    }
    return pixels;
  }
  return {state, press, draw, slots};
}
