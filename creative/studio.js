const $=id=>document.getElementById(id), dialog=document.querySelector("dialog")
let db,t,w,images,current=0,historyStack=[],timer,swipe,preference,mode="read"
const mobile=matchMedia("(max-width:760px)")
let linkedSource
if(host){
 const back=document.querySelector("header strong")
 back.textContent="‹ 作品"
 back.onclick=()=>host.back()
}
function announce(msg){
 $("toast").textContent=msg;clearTimeout(timer)
 timer=setTimeout(()=>$("toast").textContent="",3200)
}
function panel(name){
 $("heading").textContent=name;$("body").replaceChildren()
 if(!dialog.open)dialog.showModal()
}
function item(tag,label,action){
 const el=document.createElement(tag);el.textContent=label
 if(action)el.onclick=action
 $("body").append(el);return el
}
const button=(label,fn)=>item("button",label,fn)
$("closeBtn").onclick=()=>dialog.close()
function query(method,...args){
 return new Promise((resolve,reject)=>{
  const tx=db.transaction("projects",method==="getAll"?"readonly":"readwrite")
  const q=tx.objectStore("projects")[method](...args)
  tx.oncomplete=()=>resolve(q.result)
  tx.onabort=()=>reject(tx.error)
 })
}
async function save(fresh=false){
 $("status").textContent="保存中…"
 try{
  if(fresh)await query("put",t,"source:"+t.tripId)
  await query("put",w,w.workId)
  localStorage.setItem("lastZine",w.workId)
  $("status").textContent="已保存在本机"
 }catch{ $("status").textContent="未保存";announce("本机保存失败，请导出后再关闭") }
}
async function decode(src){
 const img=new Image();img.src=src;await img.decode();return img
}
function canvas(width,height){
 const c=document.createElement("canvas");c.width=width;c.height=height;return c
}
async function openWork(source,draft,showCover=true){
 $("closeBtn").onclick=()=>dialog.close()
 dialog.oncancel=null
 const media=Studio.eligible(source),map=new Map()
 const sheet=source===trip?await decode(sampleImage):null
 for(const m of media){
  if(sheet){
   const c=canvas(410,410)
   c.getContext("2d").drawImage(sheet,m.tile%3*418+4,Math.floor(m.tile/3)*418+4,410,410,0,0,410,410)
   map.set(m.id,c)
  }else map.set(m.id,await decode(m.src))
 }
 if(draft&&(draft.graphRevision!==source.revision||draft.pages.some(p=>p.photos.some(l=>!map.has(l.assetId)))))throw Error("来源已变化，请复核草稿")
 const next=draft||Studio.create(readSource(source,{}))
 if(!draft&&source!==trip)applyBookTaste(next)
 if(!draft||next.revision===1)next.initialPages??=JSON.stringify(next.pages)
 next.memoryKey??=crypto.randomUUID()
 nativeGuide=source.linked?guideRows:null
 t=source;w=next;images=map;historyStack=[];current=0;mode="read";single=false;dialog.close();draw();await save(!draft&&source!==trip&&!source.linked)
 if(!draft&&source!==trip&&preference&&!gridEntry&&!guideEntry)memoryPanel()
 else if(showCover)jacket()
}
const page=()=>w.pages[current]
let single=false
const pairStart=()=>current-current%2
const pairPages=()=>w.pages.slice(pairStart(),pairStart()+2)
const frozen=()=>pairPages().some(p=>p.locked||p.photos.some(l=>l.locked))
function turn(direction){
 if(single)return go(current+direction)
 const i=pairStart()+2*direction
 if(i<0||i>=w.pages.length)return
 const old=$("book").children[direction===1?1:0]?.querySelector("canvas")
 go(i)
 if(!old||matchMedia("(prefers-reduced-motion: reduce)").matches)return
 old.className="turning";old.style[direction===1?"right":"left"]="0"
 old.style.transformOrigin=direction===1?"left":"right"
 $("book").append(old)
 old.animate([{transform:"perspective(1200px) rotateY(0deg)"},{transform:"perspective(1200px) rotateY("+(-direction*92)+"deg)",filter:"brightness(.7)"}],{duration:330,easing:"ease-in"}).onfinish=()=>old.remove()
}
function binding(){
 const pair=pairPages()
 if(pair.length<2||frozen())return
 panel("跨页构图　/　插画")
 const select=(style,motif)=>change(()=>{
  for(const p of pair){p.spread=style;p.manualStyle=true;p.motif=motif}
  single=false
 })
 const style=page().spread
 spreadNames.forEach((name,i)=>{
  const b=button(name,()=>select(i,page().motif))
  b.className="layoutChoice"+(i===style?" chosen":"")
  b.prepend(spreadCanvas(w,pairStart(),images,154,i))
 })
 button("分开排版",()=>select(null,null))
 if(style==null)return
 item("p","本跨页插画 · "+(page().motif==null?"随主图变化，当前为"+motifs[motifFor(pair)]:"手动选择"))
 ;["自动","无插画",...motifs].forEach((name,i)=>{
  const key=i===0?null:i-2
  const b=button(name,()=>select(style,key))
  if((page().motif??null)===key)b.className="primary"
 })
}
$("binding").onclick=binding
$("zoom").onclick=()=>{single=!single;draw()}
function change(fn){
 historyStack.push({mode,current,work:structuredClone(w)})
 if(historyStack.length>40)historyStack.shift()
 fn();w.revision++;dialog.close();draw();save()
}
function go(i){
 current=Math.min(Math.max(0,i),w.pages.length-1);draw()
 $("book").animate([{opacity:.65,transform:"translateY(4px)"},{opacity:1,transform:"none"}],{duration:210})
}
function draw(){
 $("visionBtn").hidden=mode==="guide"
 $("tools").hidden=mode!=="read"
 for(const id of ["read","overview","poster","grid","guide"])$(id).classList.toggle("selected",mode===id)
 $("artview").hidden=mode==="read"
 document.querySelector("section").hidden=mode!=="read"
 document.querySelector("footer").hidden=mode!=="read"
 const socialMode=mode==="grid"||mode==="guide"
 $("social").hidden=!socialMode
 $("strip").hidden=mode==="overview"||socialMode
 $("exportBtn").textContent=socialMode?"预览分享":"导出 ↓"
 if(socialMode){
  $("artview").hidden=true
  $("social").replaceChildren()
  return mode==="grid"?gridView():guideView()
 }
 if(mode!=="read"){
  $("artview").replaceChildren(mode==="poster"?artPrint(page(),images):contactSheet(w,images))
  $("info").textContent=mode==="poster"?"3 × 5　·　选择下方页面的主图":"私人小刊　/　共 "+w.pages.length+" 页"
  if(mode==="overview")return
  Array.from($("strip").children).forEach((b,i)=>b.classList.toggle("active",i===current))
  return
 }
 const first=single?current:pairStart()
 $("zoom").textContent=single?"看完整跨页":"单页细看"
 $("book").classList.toggle("double",!single&&pairPages().length===2)
 $("binding").disabled=pairPages().length<2||frozen()
 $("book").replaceChildren();$("strip").replaceChildren()
 $("info").textContent=(t===trip?"北京样例 · AI 配图":t.linked?"已到访 · 关联照片":"我的照片")+"　/　私人小刊　·　"+(current+1)+" / "+w.pages.length
 w.pages.forEach((p,i)=>{
  const thumb=document.createElement("button")
  thumb.append(render(p,i,images,112));thumb.onclick=()=>go(i)
  thumb.setAttribute("aria-label","第 "+(i+1)+" 页")
  if(i===current)thumb.className="active"
  if(p.locked)thumb.append(Object.assign(document.createElement("b"),{textContent:"锁"}))
  $("strip").append(thumb)
  if(i<first||i>first+(single?0:1))return
  const div=document.createElement("div"),c=render(p,i,images,740)
  div.className="page"+(i===current?" active":"");div.append(c);$("book").append(div)
  c.onclick=e=>{
   const x=e.offsetX/c.clientWidth,y=e.offsetY/c.clientHeight
   if(c.hits){
    const px=(x+i%2)*740,py=y*1050
    const hit=c.hits.findLast(h=>px>=h.x&&px<h.x+h.w&&py>=h.y&&py<h.y+h.h)
    current=hit?.index??i;draw()
    if(page().locked)return announce("本页已锁定")
    return hit?replace(hit.j):editText()
   }
   current=i;draw()
   if(p.locked)return announce("本页已锁定")
   const j=p.photos.findLastIndex(({rect:[a,b,d,h]})=>x>=a&&x<=a+d&&y>=b&&y<=b+h)
   if(j>=0)replace(j)
   else editText()
  }
 })
 $("prev").disabled=!first;$("next").disabled=first+(single?1:2)>=w.pages.length
 $("lock").textContent=page().locked?"解锁":page().spread!=null?"锁跨页":"锁页"
 $("undo").disabled=!historyStack.length
 $("edit").disabled=$("swap").disabled=page().locked
 $("styleBtn").disabled=page().spread!=null?frozen():page().locked||page().photos.some(l=>l.locked)
}
function editText(){
 const p=page();panel("编辑文字")
 if(p.source)item("p","原始来源 · "+p.source)
 const title=item("input",""),note=item("textarea","")
 title.value=p.title;title.maxLength=20;title.placeholder="标题"
 note.value=p.note;note.maxLength=52;note.placeholder="写下一段回忆";note.rows=3
 button("完成",()=>change(()=>{p.title=title.value;p.note=note.value;p.edited=true})).className="primary"
}
function replace(j){
 const l=page().photos[j],media=Studio.eligible(t),old=media.find(m=>m.id===l.assetId)
 panel("照片 "+(j+1)+" · "+old.label)
 button(l.locked?"解锁照片":"锁定照片",()=>change(()=>l.locked=!l.locked))
 if(l.locked)return
 button(l.fit==="cover"?"完整显示":"铺满图框",()=>change(()=>{
  l.fit=l.fit==="cover"?"contain":"cover";l.manual=true
 }))
 if(page().photos.length===2)button("另一张",()=>replace(1-j))
 item("p","选择替换照片 · 其他页面保持不变")
 const candidates=media.filter(m=>m.id!==old.id)
 for(const m of candidates){
  const b=button(m.label,()=>change(()=>{
   w.feedback.push({scope:"private/zine",layer:l.id,from:old.id,to:m.id,tag:m.tag,feedbackId:crypto.randomUUID(),action:"replace",presentedIds:[old.id,m.id],at:Date.now()})
   l.assetId=m.id;l.manual=true;l.fit=m.tag==="人物"?"contain":"cover"
   announce("已替换，请核对本页文字")
  }))
  b.className="tile"
  const img=new Image();img.src=m.src||images.get(m.id).toDataURL();b.prepend(img)
 }
}
$("swap").onclick=()=>replace(0)
$("edit").onclick=editText
$("lock").onclick=()=>change(()=>{
 const locked=!page().locked
 for(const p of page().spread==null?[page()]:pairPages())p.locked=locked
})
$("styleBtn").onclick=()=>change(()=>{const p=page()
 if(p.spread!=null){
  for(const q of pairPages()){q.spread=(q.spread+1)%4;q.manualStyle=true}
  return
 }
 if(p.art){p.art=false;p.style=0}else if(p.style===0)p.style=1;else if(current<6&&Number(p.id.slice(1))<6)p.art=true;else p.style=0
 p.manualStyle=true;Studio.layout(p)})
$("regen").onclick=()=>{
 const copy=structuredClone(w);Studio.regenerate(copy,Studio.eligible(readSource(t,w)))
 if(JSON.stringify(copy)===JSON.stringify(w))return announce("已保留所有编辑，无可变更内容")
 change(()=>w=copy);announce("已重排，保留手动修改和锁定项")
}
$("undo").onclick=()=>{
 if(!historyStack.length)return
 const revision=w.revision,last=historyStack.pop()
 last.work.vision=w.vision
 last.work.keepsakes=w.keepsakes
 w=last.work;w.revision=revision+1
 current=last.current
 if(mode!==last.mode){
  mode=last.mode
  $("artview").className=mode
  announce("已撤销上一步，返回"+$(mode).textContent)
 }
 if(w.pages)current=Math.min(current,w.pages.length-1)
 if(preference?.workId===w.workId&&!w.feedback.some(f=>f.feedbackId===preference.id))forgetRule()
 draw();save()
}
$("prev").onclick=()=>turn(-1);$("next").onclick=()=>turn(1)
mobile.onchange=()=>w&&draw()
document.onkeydown=e=>{
 if(!dialog.open&&w&&mode==="read"&&["ArrowLeft","ArrowRight"].includes(e.key))turn(e.key==="ArrowLeft"?-1:1)
}
$("book").ontouchstart=e=>swipe=e.touches[0].clientX
$("book").ontouchend=e=>{
 const dx=e.changedTouches[0].clientX-swipe
 if(Math.abs(dx)>45){e.preventDefault();turn(-Math.sign(dx))}
}
$("add").onclick=()=>$("files").click()
$("files").onchange=async e=>{
 const files=Array.from(e.target.files);e.target.value=""
 try{await importPhotos(files)}catch(err){dialog.close();announce(err.message)}
}
async function importPhotos(files,info,all){
 if(!files.length)return
 if(files.length>30)return announce("一次最多选择 30 张照片")
 panel("正在整理照片");$("closeBtn").disabled=true
 const source={version:1,tripId:crypto.randomUUID(),title:"沿途拾光",revision:1,assets:[],episodes:[],media:[]}
 if(info){source.linked=true;source.title=info.city+"手记"}
 try{
  for(const file of files){
   const url=URL.createObjectURL(info?file.blob:file)
   try{
    const img=await decode(url),s=Math.min(1,1600/Math.max(img.width,img.height))
    const c=canvas(Math.round(img.width*s),Math.round(img.height*s))
    c.getContext("2d").drawImage(img,0,0,c.width,c.height)
    const tiny=canvas(8,8),ctx=tiny.getContext("2d");ctx.drawImage(c,0,0,8,8)
    const values=Array.from(ctx.getImageData(0,0,8,8).data).filter((_,i)=>i%4!==3)
    const mean=values.reduce((a,b)=>a+b)/values.length
    const cluster=values.map(v=>Math.round(v/24)).join(",")
    if(source.media.some(m=>m.cluster===cluster))continue
    const id=info?file.path:"pic"+(source.assets.length+1)
    const tag=c.width>c.height?"横幅":"竖幅"
    const episodeId=info?file.id:id
    source.assets.push(id)
    if(!source.episodes.some(e=>e.episodeId===episodeId))
     source.episodes.push({episodeId,assetId:id,status:"visited",share:false,place:info?file.place:""})
    source.media.push({id,episodeId,label:info?file.place:"照片 "+source.assets.length,kind:"photo",available:true,tag,cluster,
     quality:80-Math.abs(mean-128)/5+Math.min(c.width,c.height)/100,src:c.toDataURL("image/jpeg",.9)})
   }catch{}finally{URL.revokeObjectURL(url)}
  }
  if(info){
   source.tripId="linked-"+JSON.stringify([info.trip,source.media.map(m=>[m.id,m.episodeId,m.label])])
   await openWork(source,all.find(v=>v.workId===source.tripId+"-zine"))
   linkedSource=source
  }else await openWork(source)
  announce("已导入 "+source.assets.length+" 张 · 跳过重复或无法读取的文件 "+(files.length-source.assets.length)+" 张")
 }finally{$("closeBtn").disabled=false}
}
$("shelf").onclick=async()=>{
 panel("我的书架")
 const all=db?await query("getAll"):[]
 const order=JSON.parse(localStorage.getItem("zineShelf")||"[]")
 const books=[...(linkedSource?[linkedSource]:[]),trip,...all.filter(v=>v.media)]
 const rank=s=>order.includes(s.tripId)?order.indexOf(s.tripId):order.length
 books.sort((a,b)=>rank(a)-rank(b))
 const selected=new Set()
 let sorting=false,held=false
 const toggle=button("整理书架",()=>{sorting=!sorting;selected.clear();paint()})
 const hint=item("p","")
 const rack=item("div","");rack.className="rack"
 const sheet=await decode(sampleImage)
 function move(target){
  if(selected.has(target))return
  const group=books.filter(s=>selected.has(s)),rest=books.filter(s=>!selected.has(s))
  rest.splice(target?rest.indexOf(target):rest.length,0,...group)
  books.splice(0,books.length,...rest)
  localStorage.setItem("zineShelf",JSON.stringify(books.map(s=>s.tripId)))
  selected.clear();paint()
 }
 const end=button("移到末尾",()=>move())
 function paint(){
  rack.replaceChildren();toggle.textContent=sorting?"完成整理":"整理书架"
  hint.textContent=sorting?"点选多本，拖到目标书前，或点目标书下方的移入。":"共 "+books.length+" 本　·　点封面打开"
  end.hidden=!sorting||!selected.size
  for(const source of books){
   const draft=all.find(v=>v.workId===source.tripId+"-zine")
   const cover=draft?.pages[0]||Studio.create(source).pages[0]
   const m=source.media.find(v=>v.id===cover.photos[0].assetId)
   const slot=document.createElement("div"),book=document.createElement("button")
   rack.append(slot);slot.append(book)
   book.className="volume"+(selected.has(source)?" chosen":"")
   book.style.backgroundColor=["#fff1a3","#b3cac2","#e49578","#dbbbd0","#b5cee8"][source.title.length%5]
   const thumb=canvas(160,192)
   book.append(thumb,document.createTextNode(cover.title||"无题"))
   const ctx=thumb.getContext("2d")
   if(m?.src)decode(m.src).then(img=>photo(ctx,img,0,0,160,192))
   else if(m)ctx.drawImage(sheet,m.tile%3*418+39,Math.floor(m.tile/3)*418+4,340,410,0,0,160,192)
   book.draggable=true
   book.ondragstart=e=>{
    e.dataTransfer.setData("text/plain",source.tripId)
    if(!selected.has(source)){selected.clear();selected.add(source)}
   }
   book.ondragover=e=>e.preventDefault()
   book.ondrop=e=>{e.preventDefault();if(books.some(s=>s.tripId===e.dataTransfer.getData("text/plain")))move(source)}
   let hold
   book.onpointerdown=e=>{
    held=false
    if(e.pointerType==="mouse")return
    hold=setTimeout(()=>{
     held=true;sorting=true;selected.add(source)
     book.classList.add("chosen")
     toggle.textContent="完成整理"
    },480)
   }
   book.onpointercancel=book.onpointerleave=()=>clearTimeout(hold)
   book.onpointerup=()=>{clearTimeout(hold);if(held)paint()}
   book.addEventListener("touchend",e=>{
    if(held){e.preventDefault();paint()}
   },{passive:false})
   book.oncontextmenu=e=>e.preventDefault()
   book.onclick=e=>{
    if(held&&e.detail)return
    if(!sorting)return openWork(source,draft).catch(e=>announce(e.message))
    if(selected.has(source))selected.delete(source);else selected.add(source)
    paint()
   }
   if(sorting&&selected.size&&!selected.has(source)){
    const insert=document.createElement("button");insert.textContent="移入";insert.onclick=()=>move(source);slot.append(insert)
   }
  }
 }
 paint()
 item("p","照片与作品只保存在当前浏览器。清除站点数据会删除草稿。")
 button("查看创作记忆",memoryPanel)
}
{
 function download(blob,name){
  if(host)return saveNative(blob)
  panel("保存作品")
  const link=item("a","保存 "+name)
  link.href=URL.createObjectURL(blob);link.download=name
  dialog.addEventListener("close",()=>setTimeout(()=>URL.revokeObjectURL(link.href),30000),{once:true})
  if(blob.type.startsWith("image/")){
   item("p","如果没有开始下载，可以右键或长按下方图片另存。")
   const preview=item("img","");preview.src=link.href;preview.alt=name;preview.style.width="100%"
  }else if(blob.type==="application/pdf"){
   const preview=item("a","在新标签中打开 PDF")
   preview.href=link.href;preview.target="_blank";preview.rel="noopener"
  }
  link.click()
 }
 window.saveOutput=download
}
$("exportBtn").onclick=()=>{
 if(mode==="grid")return previewGrid()
 if(mode==="guide")return previewGuide()
 const download=window.saveOutput
 panel("导出私人小刊")
 item("p","共 "+w.pages.length+" 页 · 包含私人文字及照片，请确认后保存。")
 button("整本 A5 PDF",()=>download(booklet(w.pages.map((p,i)=>render(p,i,images))),"旅行小刊.pdf")).className="primary"
 button("整册长图",()=>contactSheet(w,images).toBlob(b=>download(b,"整册一览.png")))
 if(page().spread!=null)button("完整跨页 PNG",()=>spreadCanvas(w,pairStart(),images,1184).toBlob(b=>download(b,"跨页-"+(pairStart()+1)+".png")))
 button("撕纸海报",()=>artPrint(page(),images).toBlob(b=>download(b,"拾景海报.png")))
 button("保存私人拼贴",()=>mosaic(w,images).toBlob(b=>download(b,"私人拼贴.png")))
 button("本页 PNG",()=>render(page(),current,images).toBlob(b=>download(b,"小刊-"+(current+1)+".png")))
}
async function init(){
 inkSheet=await decode(inkSource)
 try{
  db=await new Promise((resolve,reject)=>{
   const r=indexedDB.open("tushiji-studio",1)
   r.onupgradeneeded=()=>r.result.createObjectStore("projects")
   r.onsuccess=()=>resolve(r.result);r.onerror=reject
  })
  preference=JSON.parse(localStorage.getItem("privateZineRule")||"null")
  const all=await query("getAll"),draft=all.find(v=>v.workId&&v.workId===localStorage.getItem("lastZine"))
  if(host)return await nativeStart(all)
  if(draft)return await openWork(all.find(v=>v.media&&v.tripId===draft.tripId)||trip,draft)
 }catch(err){
  if(host){
   document.querySelector("main").hidden=true
   for(const id of ["add","exportBtn"])$(id).hidden=true
   $("status").textContent="旅程读取失败，请返回作品页重试"
   return
  }
  announce(err.message)
 }
 await openWork(trip)
}
for(const id of ["read","overview","poster","grid","guide"])$(id).onclick=()=>{
 mode=id;$("artview").className=id;draw()
}
function features(m){
 const img=images.get(m.id),ctx=canvas(16,16).getContext("2d")
 ctx.drawImage(img,0,0,16,16)
 const pixels=ctx.getImageData(0,0,16,16).data
 let light=0,warm=0
 for(let i=0;i<pixels.length;i+=4){
  light+=(pixels[i]+2*pixels[i+1]+pixels[i+2])/1024
  warm+=(pixels[i]-pixels[i+2])/256
 }
 return {light,warm,ratio:img.width/img.height}
}
function describe(f){
 return (f.light<105?"低明度":f.light>156?"明亮":"中等明度")+"、"+(f.warm>15?"暖色":f.warm<-15?"冷色":"中性色")+
  (f.ratio===1?"方图":f.ratio>1?"横图":"竖图")
}
function forgetRule(){
 preference=null;localStorage.removeItem("privateZineRule")
}
function memoryPanel(){
 if(mode==="grid"||mode==="guide")return socialMemory()
 panel("这本小刊，为什么这样排")
 button("读照片与选片偏好",()=>insightPanel()).className="primary"
 button("九宫格与攻略偏好",socialMemory)
 bookTastePanel()
 const media=Studio.eligible(t),byId=id=>media.find(m=>m.id===id)
 const cover=w.pages[0],slot=cover.photos[0],now=byId(slot.assetId)
 const last=w.feedback.filter(f=>f.layer==="0-0"&&f.to===now.id).at(-1)
 const moment=t.quote&&t.episodes.find(e=>e.episodeId===t.quote.episodeId&&e.status==="visited")
 const say=s=>item("p",s)
 const show=m=>{const im=item("img","");im.src=m.src||images.get(m.id).toDataURL();im.className="comparison";im.alt=m.label}
 const blocked=cover.locked||slot.locked
 const entry=page()
 if(current>0&&entry.note.trim()&&(entry.edited||entry.source)){
  say("本页手记 · "+entry.note)
  if(!entry.locked)button(entry.important?"取消标记这段回忆":"这段回忆对我很重要",()=>{
   change(()=>{entry.important=!entry.important
    w.feedback.push({scope:"private/zine",feedbackId:crypto.randomUUID(),action:entry.important?"highlight":"unhighlight",pageId:entry.id,at:Date.now()})
   });memoryPanel()
  })
 }
 for(const entry of w.pages.filter(p=>p.important)){
  say("你标记的回忆 · "+entry.title+"「"+entry.note+"」")
  if(!blocked&&cover.note!==entry.note)button("用这句话作封面题记",()=>{
   change(()=>{cover.note=entry.note;cover.edited=true})
   current=0;mode="read";draw()
  })
 }
 say("封面 · "+now.label+"　"+(last?"你在本册选了这张。":slot.manual?"保留你的手动修改。":"根据本册可用照片的选片分数排在首位。"))
 function choose(m,reason){
  if(blocked)return
  change(()=>{
   w.feedback.push({scope:"private/zine",feedbackId:crypto.randomUUID(),layer:slot.id,action:"replace",
    from:now.id,to:m.id,presentedIds:[now.id,m.id],reason,at:Date.now()})
   slot.assetId=m.id;slot.manual=true;slot.fit="cover"
  })
  current=0;mode="read";draw();memoryPanel()
 }
 if(blocked)say("封面已锁定，解锁后才能替换。")
 if(moment){
  const m=byId(moment.assetId)
  say("「"+t.quote.text+"」　"+moment.place+" · "+t.quote.source+"（样例）")
  if(m&&!blocked&&m!==now){
   show(now);show(m)
   button("用这段回忆做封面",()=>choose(m,"来自本次语音手记"))
  }
 }
 if(last&&last.feedbackId&&preference?.id!==last.feedbackId){
  const f=features(now)
  say("你把「"+byId(last.from).label+"」换成了「"+now.label+"」。可能只适合这次，也可能你偏爱"+describe(f)+"。")
  button("仅本次使用",()=>dialog.close())
  button("以后私册也推荐类似光色",()=>{
   preference={id:last.feedbackId,workId:w.workId,source:now.label,scope:"private/zine",features:f}
   localStorage.setItem("privateZineRule",JSON.stringify(preference));memoryPanel()
  }).className="primary"
 }
 if(preference){
  const f=preference.features
  say("已记住 · "+describe(f)+"。依据是你确认的「"+preference.source+"」封面选择。")
  if(preference.workId!==w.workId&&!blocked){
   function distance(m){
    const v=features(m)
    return Math.abs(v.light-f.light)+Math.abs(v.warm-f.warm)+20*Math.abs(Math.log(v.ratio/f.ratio))
   }
   const best=media.slice().sort((a,b)=>distance(a)-distance(b))[0]
   if(distance(best)>68)say("这次没有足够相似的照片，保留原稿。")
   else if(best===now)say("当前封面已经是光色和比例最接近的照片。")
   else{
    say("左边是当前封面，右边更接近你记住的光色与比例。")
    show(now);show(best)
    button("这本用右图",()=>choose(best,"本次确认应用创作偏好"))
    button("保留原稿",()=>dialog.close())
   }
  }
  button("忘记这条偏好",()=>{forgetRule();memoryPanel()})
 }
 say("只用于私人小刊，不改变行程偏好。换封面后，原内页会保留。")
}
$("insight").onclick=memoryPanel
const readPhotos=document.createElement("button")
readPhotos.id="visionBtn";readPhotos.textContent="读照片";readPhotos.onclick=insightPanel
$("insight").before(readPhotos)
init()
