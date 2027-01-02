let lastSpread
function render(page,index,images,width=1184,work=w){
 if(page.spread!=null){
  const start=index-index%2
  const key=JSON.stringify([width,start,work.pages.slice(start,start+2)])
  if(lastSpread?.key!==key||lastSpread.images!==images)
   lastSpread={key,images,full:spreadCanvas(work,start,images,width)}
  const full=lastSpread.full
  const half=canvas(width,full.height)
  half.getContext("2d").drawImage(full,-width*(index%2),0)
  half.hits=full.hits
  return half
 }
 if(page.art)return paperPage(page,index,images,width)
 const c=document.createElement("canvas")
 c.width=width;c.height=Math.round(width*210/148)
 const g=c.getContext("2d")
 g.scale(width/740,width/740)
 g.fillStyle="#fcf9f0";g.fillRect(0,0,740,1050)
 function text(str,x,y,size,max=640,font='Georgia, "STSong", SimSun, serif',color="#292e26"){
  g.fillStyle=color;g.font=size+"px "+font;g.fillText(str,x,y,max)
 }
 for(const l of page.photos){
  const img=images.get(l.assetId)
  if(!img)throw Error("素材缺失，请补图")
  const [a,b,d,e]=l.rect,x=a*740,y=b*1050,w=d*740,h=e*1050
  const s=(l.fit==="contain"?Math.min:Math.max)(w/img.width,h/img.height)
  g.save();g.beginPath();g.rect(x,y,w,h);g.clip()
  g.drawImage(img,x+(w-img.width*s)/2,y+(h-img.height*s)/2,img.width*s,img.height*s)
  g.restore()
 }
 if(!page.style){
  text("T R A V E L    J O U R N A L",50,56,15)
  text("Nº   "+String(index+1).padStart(2,"0"),622,56,18)
 }
 const base=page.photos.length===2?882:856
 text(page.title,48,base,index?48:68,636)
 const chars=Array.from(page.note)
 for(let i=0;i<2;i++)text(chars.slice(i*26,i*26+26).join(""),51,base+49+32*i,23,635)
 g.fillStyle="#b2afa1";g.fillRect(50,989,640,1)
 text(index?"T U S H I J I     /     私 人 手 记":"A   S L O W   J O U R N E Y",50,1023,15)
 text("0"+(index+1),653,1024,20)
 return c
}

// Embed only the rendered pages, with no source metadata or project JSON.
function booklet(canvases){
 const chunks=[],offset=[0]
 let length=0
 function put(s){chunks.push(s);length+=s.length}
 function obj(i,s){offset[i]=length;put(i+" 0 obj\n"+s+"\nendobj\n")}
 put("%PDF-1.4\n")
 obj(1,"<< /Type /Catalog /Pages 2 0 R >>")
 obj(2,"<< /Type /Pages /Count "+canvases.length+" /Kids ["+canvases.map((_,i)=>(3+i*3)+" 0 R").join(" ")+"] >>")
 canvases.forEach((c,i)=>{
  const id=3+i*3,cmd="q 419.528 0 0 595.276 0 0 cm /Im Do Q"
  obj(id,"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 419.528 595.276] /Resources << /XObject << /Im "+(id+2)+" 0 R >> >> /Contents "+(id+1)+" 0 R >>")
  obj(id+1,"<< /Length "+cmd.length+" >>\nstream\n"+cmd+"\nendstream")
  const data=Uint8Array.from(atob(c.toDataURL("image/jpeg",.94).split(",")[1]),v=>v.charCodeAt(0))
  offset[id+2]=length
  put((id+2)+" 0 obj\n<< /Type /XObject /Subtype /Image /Width "+c.width+" /Height "+c.height+" /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length "+data.length+" >>\nstream\n")
  put(data);put("\nendstream\nendobj\n")
 })
 const start=length
 put("xref\n0 "+offset.length+"\n0000000000 65535 f \n")
 offset.slice(1).forEach(n=>put(String(n).padStart(10,"0")+" 00000 n \n"))
 put("trailer\n<< /Size "+offset.length+" /Root 1 0 R >>\nstartxref\n"+start+"\n%%EOF")
 return new Blob(chunks,{type:"application/pdf"})
}
