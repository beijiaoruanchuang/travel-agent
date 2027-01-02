const host=window.ZineHost
const gridEntry=location.hash==="#grid"
const guideEntry=location.hash==="#guide"
let guideRows=null
function jacket(){
 if((gridEntry||guideEntry)&&host){mode=gridEntry?"grid":"guide";draw();return}
 const p=w.pages[0]
 panel("私人小册")
 dialog.classList.add("reading")
 $("closeBtn").textContent="打开 ›"
 const cover=button("",()=>dialog.close())
 cover.className="jacket"
 cover.setAttribute("aria-label","翻开 "+p.title)
 const c=canvas(500,710),g=c.getContext("2d")
 g.fillStyle=["#ffef99","#dde3c1","#bdcfe0","#f6b09c"][p.spread??0]
 g.fillRect(0,0,500,710)
 photo(g,images.get(p.photos[0].assetId),132,133,252,299,"cover")
 letter(g,"T U S H I J I     /     0 1",50,68,15,375)
 letter(g,p.title,50,535,42,405)
 letter(g,"P R I V A T E     E D I T I O N",52,657,13,396)
 cover.append(c)
 const caption=item("p",(t===trip?"北京样册 · AI 配图":"私人草稿")+"　/　"+w.pages.length+" 页　·　轻触或左滑翻开")
 let x
 cover.ontouchstart=e=>x=e.touches[0].clientX
 cover.ontouchend=e=>{if(x-e.changedTouches[0].clientX>32){e.preventDefault();dialog.close()}}
 const opened=()=>{
  if(dialog.open)return
  dialog.removeEventListener("close",opened)
  dialog.classList.remove("reading")
  $("closeBtn").textContent="关闭 ×"
  if(matchMedia("(prefers-reduced-motion: reduce)").matches)return
  $("book").animate([{opacity:0,transform:"scale(.78)"},{opacity:1,transform:"scale(1)"}],{duration:460})
  const leaf=c.cloneNode()
  leaf.getContext("2d").drawImage(c,0,0)
  leaf.className="turning";leaf.style.right="0";leaf.style.transformOrigin="left"
  $("book").append(leaf)
  leaf.animate([{transform:"perspective(1100px) rotateY(0)"},{transform:"perspective(1100px) rotateY(-98deg)"}],{duration:480}).onfinish=()=>leaf.remove()
 }
 dialog.addEventListener("close",opened)
}
async function nativeStart(all){
 const res=await fetch("/snapshot",{cache:"no-store"})
 if(!res.ok)throw Error("未能读取旅程")
 const info=await res.json()
 guideRows=info.guide||[]
 const files=[]
 for(const [id,place,path] of info.rows){
  try{
   const response=await fetch("/"+path,{cache:"no-store"})
   if(!response.ok)continue
   const blob=await response.blob()
   files.push({id,place,path,blob})
  }catch{}
 }
 if(files.length){
  try{await importPhotos(files,info,all);return}catch{}
 }
 if(guideEntry){
  // A text-only trip gets its own work ID. Never use sample content as a share source.
  const id="guide-only-"+info.trip
  t={tripId:id,episodes:[],linked:true}
  w=all.find(v=>v.workId===id)??{workId:id,tripId:id,memoryKey:crypto.randomUUID(),feedback:[],revision:1}
  nativeGuide=guideRows;mode="guide"
  for(const id of ["read","overview","poster","grid","add","shelf"])$(id).hidden=true
  $("closeBtn").disabled=false
  dialog.close();draw();return
 }
 if(gridEntry){
  panel("创作九宫格")
  item("p","还没有关联照片。选取照片开始，或返回作品页关联旅程素材。")
  button("从相册选照片",()=>$("files").click()).className="primary"
  button("返回作品",()=>host.back())
  $("closeBtn").onclick=()=>host.back()
  dialog.oncancel=e=>{e.preventDefault();host.back()}
  return
 }
 await openWork(trip,all.find(v=>v.workId===trip.tripId+"-zine"),false)
 panel("做一本旅行小册")
 item("p","当前旅程没有可用的关联照片。选好照片就能直接翻阅，也可以先看北京样册。")
 button("从相册选照片",()=>$("files").click()).className="primary"
 button("看北京样册",()=>{dialog.close();jacket()})
 button("我的书架",()=>$("shelf").click())
}
function saveNative(blob){
 const reader=new FileReader()
 reader.onload=()=>{
  const data=reader.result.split(",")[1]
  host.begin()
  for(let i=0;i<data.length;i+=131072)
   if(!host.append(data.slice(i,i+131072)))return announce("作品过大，请分跨页保存")
  if(blob.type==="text/html")host.saveGuide()
  else if(blob.type==="application/zip")host.saveAlbum()
  else host.save(blob.type==="application/pdf")
  dialog.close()
 }
 reader.readAsDataURL(blob)
}
