const visualTags="人物 合影 背影 建筑 街巷 自然 水面 天空 日落 夜景 光影 窗边 树影 咖啡 美食 细节 交通 室内 远景 花草 文字 票据".split(" ")
const visualKey=scope=>"creative.v7."+scope
function rulesFor(scope){
 try{return JSON.parse(localStorage.getItem(visualKey(scope)))||{}}catch{return {}}
}
function observation(m,source,work){
 return work.vision?.[m.id]??(source===trip?sampleVision[m.tile]:null)
}
function scoredPhoto(m,source,work,scope,rules=rulesFor(scope)){
 const observed=observation(m,source,work)
 const memory=scope==="zine"&&work.keepsakes?.[m.id]
 if(!observed)return memory?{...m,quality:m.quality+82,why:"你标为重要的瞬间"}:
  {...m,why:"尚未读图，按原有画质与构图选片"}
 const {tags,role,risk}=observed
 const matched=tags.filter(tag=>rules[tag])
 const delta=matched.reduce((n,tag)=>n+rules[tag],0)
 const penalty=role==="凭证"?65:scope==="grid"&&risk?38:0
 const bonus=scope==="zine"&&role==="瞬间"?1:0
 const why=matched.map(tag=>(rules[tag]>0?"优先":"少选")+tag)
 if(memory)why.unshift("你标为重要的瞬间")
 if(penalty)why.push("隐私或凭证降权")
 return {...m,tag:tags.includes("人物")?"人物":tags[0],
  quality:m.quality+Math.max(-58,Math.min(58,delta*36))+bonus-penalty+(memory?82:0),
  why:why.join(" · ")||"未命中偏好，保留画质与场景判断"}
}
function readSource(source,work,rules=rulesFor("zine")){
 return {...source,media:source.media.map(m=>scoredPhoto(m,source,work,"zine",rules))}
}
function gridWarnings(){
 return w.moments.slots.flatMap((l,i)=>observation(t.media.find(m=>m.id===l.id),t,w)?.risk?[i+1]:[])
}
const waiting=new Map()
window.studioReply=(id,result)=>waiting.get(id)?.(result)
async function studioApi(path,data={}){
 const body=JSON.stringify(data)
 let result
 if(host?.creativeRequest){
  result=await new Promise((resolve,reject)=>{
   const id=crypto.randomUUID()
   const timer=setTimeout(()=>{waiting.delete(id);reject(Error("连接超时"))},115000)
   waiting.set(id,value=>{clearTimeout(timer);waiting.delete(id);resolve(value)})
   host.creativeRequest(id,path,body)
  })
 }else{
  if(location.origin!=="http://127.0.0.1:8798")throw Error("离线模式")
  const response=await fetch("/api/"+path,{method:"POST",headers:{"Content-Type":"application/json"},body})
  result=await response.json()
 }
 if(result.error)throw Error(result.error)
 return result
}
function thumbnail(id,width){
 const img=images.get(id),k=Math.min(1,width/Math.max(img.width,img.height))
 const c=canvas(Math.max(1,Math.round(img.width*k)),Math.max(1,Math.round(img.height*k)))
 c.getContext("2d").drawImage(img,0,0,c.width,c.height)
 return c
}
function insightPanel(){
 const scope=mode==="grid"?"grid":"zine", work=w, pool=Studio.eligible(t)
 panel(scope==="grid"?"九宫格 · 选片":"小刊 · 选片")
 const root=item("div","");root.className="insights"
 const status=node(root,"small","正在检查本机服务…")
 let rules=rulesFor(scope),index=0,ready=false
 const strip=node(root,"div",null,"film")
 const detail=node(root,"div",null,"observed")
 const cloud=node(root,"div",null,"cloud")
 const feedback=node(root,"div")
 const preview=node(root,"div",null,"prediction")
 const message=node(root,"p","","notice")
 const buttons=pool.map((m,i)=>{
  const b=action(strip,"",()=>{index=i;show()})
  b.append(thumbnail(m.id,130));b.title=m.label
  return b
 })
 function show(){
  const m=pool[index],o=observation(m,t,w)
  buttons.forEach((b,i)=>b.classList.toggle("focus",index===i))
  detail.replaceChildren(thumbnail(m.id,360))
  const text=node(detail,"div")
  node(text,"small",o?(o.by||"北京样例 · 硅基流动实测缓存")+" / "+o.role:"仅保存在本机")
  node(text,"p",o?.caption||"尚未分析。可以手动标注或选择云端读图。")
  if(o?.risk)node(text,"small","可能涉及隐私 · 分享前请核对","notice")
  node(text,"div",o?.tags.join(" · ")||"","tags")
  action(text,"修正照片",()=>correct(m,o))
  if(scope==="zine"){
   const important=w.keepsakes?.[m.id]
   action(text,important?"已标重要 · 取消":"这张对我重要",()=>{
    w.keepsakes??={}
    if(important)delete w.keepsakes[m.id]
    else w.keepsakes[m.id]=true
    save();show()
    message.textContent="只影响本册推荐，不会推断你的长期喜好。"
   },important?"on":"")
   const e=t.episodes.find(v=>v.episodeId===m.episodeId)
   if(e&&e.episodeId===t.quote?.episodeId)node(text,"small","同段手记 · "+t.quote.text)
  }
  predict()
 }
 function correct(m,o){
  const tags=new Set(o?.tags||[])
  detail.replaceChildren()
  const form=node(detail,"div",null,"correction")
  const caption=node(form,"input");caption.value=o?.caption||"";caption.placeholder="这张照片拍了什么？";caption.maxLength=96
  const role=node(form,"select")
  for(const v of ["环境","瞬间","细节","凭证"])node(role,"option",v)
  role.value=o?.role||"环境"
  const label=node(form,"label"," 分享前提醒我 ")
  const risk=node(label,"input");risk.type="checkbox";risk.checked=o?.risk??false
  const list=node(form,"div")
  for(const tag of visualTags){
   const b=action(list,tag,()=>{
    if(tags.has(tag))tags.delete(tag);else tags.add(tag)
    b.classList.toggle("on",tags.has(tag))
   },tags.has(tag)?"on":"")
  }
  action(form,"保存修正",()=>{
   if(!tags.size||!caption.value.trim())return message.textContent="请填入描述并选择标签"
   ;(w.vision??={})[m.id]={caption:caption.value.trim(),role:role.value,tags:[...tags],
    risk:risk.checked||role.value==="凭证"||tags.has("票据"),by:"我已修正"}
   save();show();controls();message.textContent="只修正这张照片，没有更改偏好。"
  },"primary")
  action(form,"取消",show)
 }
 function predict(){
  const m=pool[index]
  preview.replaceChildren()
  node(preview,"p","当前照片 · "+scoredPhoto(m,t,w,scope,rules).why)
  const grid=scope==="grid",s=w.moments
  let slots,pages,lead
  if(grid){
   const candidates=metrics().filter(v=>!s.omitted?.includes(v.id)).map(v=>
    scoredPhoto({...pool.find(q=>q.id===v.id),stats:v.stats},t,w,scope,rules))
   slots=Curate.select(candidates,s.slots,0,Curate.profile(decisions("grid")),s.slots.length)
   lead=slots[slots.length===9?4:0].id
  }else{
   pages=Studio.create(readSource(t,w,rules)).pages
   lead=pages[0].photos[0].assetId
  }
  const best=pool.find(v=>v.id===lead)
  const row=node(preview,"div",null,"pick")
  row.append(thumbnail(lead,136))
  node(row,"span",(grid?"推荐主图":"推荐封面")+" · "+best.label+"\n"+scoredPhoto(best,t,w,scope,rules).why)
  const edited=!grid&&(JSON.stringify(w.pages)!==w.initialPages||w.pages.some(p=>p.locked||p.manualStyle||p.photos.some(l=>l.locked||l.manual)))
  if(edited)node(preview,"small","已有编辑，保留当前小刊。可从替图中手动采用推荐。")
  else action(preview,grid?"重选未锁定格":"按推荐重新编排",()=>change(()=>{
   if(grid)s.slots=slots
   else{w.pages=pages;w.initialPages=JSON.stringify(pages);current=0}
  }),"primary")
 }
 function controls(){
  feedback.replaceChildren()
  node(feedback,"p","选片偏好　·　点一次优先，再点少选，第三次取消")
  const chips=node(feedback,"div")
  const tags=[...new Set([...Object.keys(rules),...pool.flatMap(m=>observation(m,t,w)?.tags||[])])]
  for(const tag of tags){
   const sign=rules[tag]
   action(chips,(sign===1?"＋ ":sign===-1?"− ":"")+tag,()=>{
    if(sign===-1)delete rules[tag];else rules[tag]=sign===1?-1:1
    controls();predict();message.textContent="仅本次预览。确认记住后才影响下次。"
   },sign===1?"on":sign===-1?"less":"")
  }
  action(feedback,"记住这组偏好",async()=>{
   const snapshot={...rules}
   try{
    if(ready?.memory){
     const {enabled}=await studioApi("memory",{scope,rules:snapshot})
     if(Object.keys(enabled).length!==Object.keys(snapshot).length)throw Error()
     localStorage.setItem(visualKey(scope),JSON.stringify(enabled))
    }else localStorage.setItem(visualKey(scope),JSON.stringify(snapshot))
    message.textContent="已记在本机，仅用于"+(scope==="grid"?"九宫格":"小刊")+"。"+(ready?.memory?"已通过本地记忆接口确认。":"")
   }catch{message.textContent="未保存，请重试。"}
  },"on")
  action(feedback,"忘记这组偏好",()=>{
   localStorage.removeItem(visualKey(scope));rules={};controls();predict();message.textContent="已清除这类作品的选片偏好。"
  })
 }
 show();controls()
 studioApi("status").then(info=>{
  ready=info
  if(!info.model)throw Error()
  status.textContent="硅基流动 · "+info.model
  const more=node(cloud,"details")
  node(more,"summary","读照片 / 用一句话说偏好")
  node(more,"p","仅在点击发送后，将所选压缩图或输入的这句话发给硅基流动。请避开敏感信息。不会发送相册、位置元数据或历史偏好。")
  const progress=node(more,"p","","notice")
  async function scan(list){
   if(!list.length)return progress.textContent="没有未读照片"
   if(!confirm("将发送 "+list.length+" 张压缩图给硅基流动，可能产生 API 费用。继续吗？"))return
   const token=work.vision??={}
   let n=0
   try{
    for(let i=0;i<list.length;i+=3){
     if(w!==work||!root.isConnected||!dialog.open||work.vision!==token)return
     progress.textContent="已读 "+n+" / "+list.length+"，关闭面板可停止后续批次"
     const batch=list.slice(i,i+3)
     const {photos,model}=await studioApi("vision",{images:batch.map(m=>thumbnail(m.id,720).toDataURL("image/jpeg",.85).split(",")[1])})
     if(w!==work||work.vision!==token)return
     batch.forEach((m,j)=>{if(token[m.id]?.by!=="我已修正")token[m.id]={...photos[j],by:model}})
     n+=batch.length;await save()
     if(w===work&&root.isConnected){show();controls()}
    }
    progress.textContent="已读 "+n+" 张，请核对后应用推荐。"
   }catch(e){progress.textContent="已读 "+n+" 张。"+e.message}
  }
  let busy=false
  function run(list){
   if(busy)return
   busy=true;scan(list).finally(()=>busy=false)
  }
  action(more,"发送当前照片",()=>run([pool[index]]))
  action(more,"发送全部未读",()=>run(pool.filter(m=>!observation(m,t,w))))
  const input=node(more,"input");input.placeholder="例如，多放窗边的咖啡，少放建筑";input.maxLength=300
  action(more,"发送这句话",async()=>{
   if(!input.value.trim())return
   progress.textContent="正在理解…"
   try{
    const {prefer,avoid}=await studioApi("interpret",{note:input.value})
    if(!prefer.length&&!avoid.length)return progress.textContent="没有明确的视觉偏好，请直接点选。"
    for(const tag of prefer)rules[tag]=1
    for(const tag of avoid)rules[tag]=-1
    progress.textContent="已更新下方预览，请核对后再记住。"
    controls();predict()
   }catch(e){progress.textContent=e.message}
  })
 }).catch(()=>status.textContent="离线 · 可修正照片、设置偏好。启动本机服务后可读新图。")
}
