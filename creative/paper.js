const stock="#f6f2e7",ink="#252e29"
function pigment(seed){
 let n=seed
 return ()=>((n=Math.imul(n,1664525)+1013904223>>>0)/4294967296)
}
function grain(g){
 const d=g.getImageData(0,0,g.canvas.width,g.canvas.height),a=d.data,r=pigment(710)
 for(let k=0;k<a.length;k+=4){
  const v=(r()-.5)*15
  for(let j=k;j<k+3;j++)a[j]+=v
 }
 g.putImageData(d,0,0)
}
function letter(g,str,x,y,size,max,color=ink,font='Georgia, STSong, SimSun, serif'){
 g.fillStyle=color;g.font=size+"px "+font;g.fillText(str,x,y,max)
}
function tear(g,x,y,w,h,side,seed){
 const random=pigment(seed),path=new Path2D()
 const at=i=>y+h*side+Math.sin(i/48)*9+Math.cos(i/19)*4+random()*7+random()*3
 path.moveTo(x,y+h*(1-side))
 for(let i=0;i<=w;i++)path.lineTo(x+i,at(i))
 path.lineTo(x+w,y+h*(1-side));path.closePath()
 g.strokeStyle="#fffdf4";g.lineWidth=11;g.stroke(path)
 g.lineWidth=.85;g.strokeStyle="#e2d9be"
 for(let i=0;i<w;i+=2){
  const yy=at(i);g.beginPath();g.moveTo(x+i,yy);g.lineTo(x+i+random()*5,yy+(side?1:-1)*random()*11);g.stroke()
 }
 g.clip(path)
}
function photo(g,img,x,y,w,h,fit,edge,seed=2){
 const s=(fit==="contain"?Math.min:Math.max)(w/img.width,h/img.height)
 g.save()
 if(edge!=null&&fit!=="contain")tear(g,x,y,w,h,edge,seed)
 else{g.beginPath();g.rect(x,y,w,h);g.clip()}
 g.drawImage(img,x+(w-img.width*s)/2,y+(h-img.height*s)/2,img.width*s,img.height*s)
 g.restore()
}
// Low-pass luminance bands keep the same geometry as the photo at the seam.
function impression(g,img,x,y,w,h,base,accent){
 const c=canvas(64,Math.max(16,Math.round(64*h/w))),q=c.getContext("2d")
 photo(q,img,0,0,c.width,c.height)
 const data=q.getImageData(0,0,c.width,c.height).data
 const lum=[]
 for(let i=0;i<data.length;i+=4)lum.push(.3*data[i]+.59*data[i+1]+.11*data[i+2])
 const sorted=lum.slice().sort((a,b)=>a-b)
 const cut=f=>sorted[Math.floor(f*sorted.length)]
 const low=cut(.18),mid=cut(.46),high=cut(.68)
 const small=canvas(w,h),sg=small.getContext("2d")
 sg.imageSmoothingQuality="high"
 sg.filter="blur("+Math.max(2,w/80)+"px)"
 sg.drawImage(c,-w*.02,-h*.02,w*1.04,h*1.04)
 const layer=sg.getImageData(0,0,w,h),rgba=layer.data
 const palette=[accent,base,"#d4ceb9",stock].map(hex=>hex.slice(1).match(/../g).map(v=>parseInt(v,16)))
 for(let i=0;i<rgba.length;i+=4){
  const v=.3*rgba[i]+.59*rgba[i+1]+.11*rgba[i+2]
  const band=palette[v<low?0:v<mid?1:v<high?2:3]
  rgba[i]=band[0];rgba[i+1]=band[1];rgba[i+2]=band[2];rgba[i+3]=255
 }
 sg.putImageData(layer,0,0)
 g.drawImage(small,x,y,w,h)
}
function paperPage(p,i,images,width){
 const c=canvas(width,Math.round(width*1050/740)),g=c.getContext("2d")
 g.scale(width/740,width/740)
 const accent=["#bc4427","#ad4023","#b85026","#f7e9ce","#fff8df","#275445"][i]
 const bg=[stock,"#ece6d6",stock,"#263d33","#e1e7dd","#e1e7dd"][i]
 g.fillStyle=bg;g.fillRect(0,0,740,1050)
 const label=(...args)=>letter(g,...args)
 const img=images.get(p.photos[0].assetId)
 if(i===0){
  label("F I E L D   N O T E S     /     0 1",49,69,19,480)
  label("私 人 小 刊",559,69,18,145)
  label(p.title,45,199,86,650)
  label(p.note.slice(0,26),51,259,23,632)
  label(p.note.slice(26),51,290,23,632)
 }
 if(i===3){
  label("Interlude",40,110,90,615,accent,"Georgia, serif")
  label(p.title,47,180,42,630,accent)
 }
 if(i===5){
  g.globalAlpha=.19;impression(g,img,0,0,740,1050,"#adc5ae","#37604b");g.globalAlpha=1
  label("A   W A L K    /    0 6",112,145,18,400)
 }
 p.photos.forEach((l,j)=>{
  const [a,b,d,e]=l.rect,x=a*740,y=b*1050,w=d*740,h=e*1050
  if(j||i===1||i===5){g.fillStyle="#fffdf5";g.fillRect(x-11,y-11,w+22,h+34)}
  photo(g,images.get(l.assetId),x,y,w,h,l.fit,j?null:({0:1,2:1,3:0})[i],i+17)
 })
 if(i===0)label("A slow journey",49,1003,44,555,accent,"Georgia, serif")
 if(i===4){
  const gradient=g.createLinearGradient(0,650,0,1050);gradient.addColorStop(0,"#17241700");gradient.addColorStop(1,"#14271ed9")
  g.fillStyle=gradient;g.fillRect(0,650,740,400)
 }
 if(i===3){g.fillStyle="#22271fab";g.fillRect(0,877,740,173)}
 if(i!==0){
  if(i===1)label("I.",62,698,148,175,accent,"Georgia, serif")
  if(i===2)label("“",40,828,178,155,accent)
  if(i!==3)label(p.title,51,858,52,630,accent)
  Array.from([0,1],(_,k)=>label(Array.from(p.note).slice(k*26,k*26+26).join(""),54,912+k*33,24,630,i===3||i===4?accent:ink))
  label("T U S H I J I    /    "+(p.source&&!p.edited?"语音手记":"T R A V E L   D I A R Y"),54,1010,15,500,accent)
 }
 label("0"+(i+1),651,1010,20,55,accent)
 if(width>200)grain(g)
 return c
}
function artPrint(p,images){
 const c=canvas(1200,2000),g=c.getContext("2d"),img=images.get(p.photos[0].assetId)
 g.fillStyle=stock;g.fillRect(0,0,1200,2000)
 impression(g,img,0,345,1200,1390,"#9caa99","#ee5329")
 g.save();tear(g,0,966,1200,769,0,97)
 photo(g,img,0,345,1200,1390,"cover");g.restore()
 letter(g,p.title,82,164,52,1030)
 letter(g,"G A T H E R E D    S C E N E S     /     0 1",86,228,20,990)
 letter(g,p.note.slice(0,26),82,1868,34,1030)
 letter(g,p.note.slice(26),82,1920,34,1030)
 grain(g);return c
}
function contactSheet(work,images){
 const rows=Math.ceil(work.pages.length/2),c=canvas(1440,440+rows*891),g=c.getContext("2d")
 g.fillStyle="#e4e1d6";g.fillRect(0,0,c.width,c.height)
 letter(g,work.pages[0].title,162,163,68,1040)
 letter(g,"T R A V E L    Z I N E    /    V O L .    0 1",165,230,21,900)
 for(let i=0;i<work.pages.length;i+=2){
  const pair=work.pages.slice(i,i+2),x=(1440-pair.length*560)/2,y=312+i/2*891
  g.save();g.shadowColor="#312a1a45";g.shadowBlur=32;g.shadowOffsetY=18
  g.fillStyle=stock;g.fillRect(x,y,560*pair.length,795);g.restore()
  pair.forEach((p,j)=>g.drawImage(render(p,i+j,images,560,work),x+j*560,y,560,795))
  if(pair.length===2){
   const fold=g.createLinearGradient(674,0,766,0)
   ;["#473a2000","#fff9ec22","#35281445","#fff9ec33","#473a2000"].forEach((v,j)=>fold.addColorStop(j/4,v))
   g.fillStyle=fold;g.fillRect(674,y,92,795)
  }
 }
 return c
}
