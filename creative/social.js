let nativeGuide=null
const metricCache=new WeakMap()
function node(parent,tag,text,css,click){
 const el=document.createElement(tag)
 if(text!=null)el.textContent=text
 if(css)el.className=css
 if(click)el.onclick=click
 parent.append(el);return el
}
const action=(root,text,click,css)=>node(root,"button",text,css,click)
function metrics(){
 return Studio.eligible(t).map(m=>{
  const img=images.get(m.id)
  if(!metricCache.has(img)){
   const ctx=canvas(24,24).getContext("2d")
   photo(ctx,img,0,0,24,24,"cover")
   metricCache.set(img,Curate.measure(ctx.getImageData(0,0,24,24).data,24))
  }
  return {...scoredPhoto(m,t,w,"grid"),stats:metricCache.get(img)}
 })
}
function decisions(type){
 try{return JSON.parse(localStorage.getItem("creative.v5."+type)||"[]")}catch{return []}
}
function remember(type,values){
 const list=decisions(type).filter(x=>x.key!==w.memoryKey)
 w.memoryKey??=crypto.randomUUID()
 list.push({...values,key:w.memoryKey,at:Date.now()})
 localStorage.setItem("creative.v5."+type,JSON.stringify(list.slice(-12)))
 save();draw();socialMemory()
}
function socialMemory(){
 panel("我记住的创作习惯")
 if(mode==="grid")button("读照片与选片偏好",()=>insightPanel()).className="primary"
 const entries=decisions("grid"),pref=Curate.profile(entries),guide=decisions("guide").at(-1)
 item("p","仅在这台设备上，用你确认过的选择生成下一份初稿。相同作品重复确认只计一次。不会修改历史作品、行程或分享权限。")
 if(pref){
  item("p","九宫格 · "+pref.n+" 份作品　"+Curate.tones[pref.tone]+" "+pref.strength+"%　偏好"+describe({...pref,ratio:1}).replace("方图",""))
  for(const entry of entries.slice().reverse()){
   button(new Date(entry.at).toLocaleDateString()+" · "+Curate.tones[entry.tone]+"　忘记",()=>{
    localStorage.setItem("creative.v5.grid",JSON.stringify(entries.filter(e=>e.key!==entry.key)))
    draw();socialMemory()
   })
  }
 }else item("p","还没有记住九宫格偏好。")
 if(mode==="grid"){
  const {slots,tone,strength}=w.moments,locked=slots.filter(l=>l.locked)
  const pool=metrics()
  item("p","本组使用"+Curate.tones[tone]+(tone?" "+strength+"%":"")+"。可记住原片明暗、冷暖和调色设置，下次选片优先考虑相似光色。")
  button("记住这组光色",()=>remember("grid",{...average(pool,slots),tone,strength})).className="primary"
  if(locked.length&&locked.length<slots.length){
   item("p","如果你只喜欢锁定的 "+locked.length+" 张，下次可以优先挑像它们的照片。")
   button("只参考锁定照片",()=>remember("grid",{...average(pool,locked),tone,strength}))
  }
  if(pref&&(pref.tone!==tone||pref.strength!==strength))button("试用已记住的调色",()=>change(()=>{
   w.moments.tone=pref.tone;w.moments.strength=pref.strength
  }))
 }
 if(guide){
  item("p","朋友攻略 · "+(guide.brief?"只列地点":"附带公开提示"))
  button("忘记攻略偏好",()=>{localStorage.removeItem("creative.v5.guide");socialMemory()})
 }
 if(mode==="guide")button("记住这次攻略详略",()=>remember("guide",{brief:w.friend.brief}))
}
function logChoice(scope,action,before,after,presentedIds){
 w.feedback.push({feedbackId:crypto.randomUUID(),owner:"local",operationId:crypto.randomUUID(),
  targetType:"work",targetId:w.workId,action,reason:"手动调整",before,after,presentedIds,
  scope,revision:w.revision+1,undone:false,at:Date.now()})
}
function average(pool,slots){
 const mean=k=>Math.round(slots.reduce((s,l)=>s+pool.find(m=>m.id===l.id).stats[k],0)/slots.length)
 return {light:mean("light"),warm:mean("warm")}
}
function square(m,size,settings,target){
 const c=canvas(size,size),ctx=c.getContext("2d")
 framed(ctx,images.get(m.id),0,0,size,size,settings.crops?.[m.id])
 if(settings.tone&&settings.strength){
  const d=ctx.getImageData(0,0,size,size)
  Curate.grade(d.data,m.stats,target,settings.tone,settings.strength)
  ctx.putImageData(d,0,0)
 }
 return c
}
function gridRender(size,original=false){
 const pool=metrics(),s=w.moments,n=Math.sqrt(s.slots.length),gap=Math.ceil(size/80)
 const target=average(pool,s.slots),width=size*n+(n-1)*gap
 const c=canvas(width,width),g=c.getContext("2d")
 g.fillStyle="#fff";g.fillRect(0,0,width,width)
 s.slots.forEach((slot,i)=>{
  const m=pool.find(m=>m.id===slot.id)
  const x=i%n*(size+gap),y=Math.floor(i/n)*(size+gap)
  g.drawImage(square(m,size,original?{crops:s.crops}:s,target),x,y)
 })
 return c
}
function chooseCell(i){
 const s=w.moments,l=s.slots[i],pool=metrics(),m=pool.find(m=>m.id===l.id)
 panel("第 "+(i+1)+" 格 · "+m.label)
 button(l.locked?"解锁这格":"锁定这格",()=>change(()=>l.locked=!l.locked))
 if(l.locked)return
 button("调整取景",()=>cropDialog(images.get(l.id),s.crops?.[l.id],crop=>{
  s.crops={...s.crops,[l.id]:crop}
 }))
 if(pool.length>s.slots.length){
  button("本组不用这张",()=>change(()=>{
   const omitted=[...(s.omitted||[]),l.id]
   const candidates=pool.filter(m=>!omitted.includes(m.id))
   if(candidates.length<s.slots.length)return announce("已无候选照片")
   s.omitted=omitted
   const used=new Set(s.slots.map(slot=>slot.id))
   l.id=candidates.filter(m=>!used.has(m.id)).sort((a,b)=>b.quality-a.quality)[0].id
  }))
 }
 item("p","点已入选照片交换位置，选其他照片替换。锁定的格子保持原位。")
 const choices=pool.filter(v=>v.id!==l.id&&!s.omitted?.includes(v.id)&&!s.slots.some(q=>q.locked&&q.id===v.id))
 for(const v of choices){
  const j=s.slots.findIndex(q=>q.id===v.id)
  const b=button(j<0?"替换":"与第 "+(j+1)+" 格交换",()=>change(()=>{
   logChoice("private/grid",j<0?"replace":"swap",l.id,v.id,choices.map(m=>m.id))
   if(j>=0)s.slots[j].id=l.id
   l.id=v.id
  }))
  b.className="tile"
  const thumb=square(v,112,{},null);thumb.style.width="100%";b.prepend(thumb)
 }
}
function controls(root){
 const bar=node(root,"div",null,"options")
 action(bar,"记住偏好",socialMemory)
 const undo=action(bar,"撤销",()=>$("undo").onclick())
 undo.disabled=!historyStack.length
 action(bar,"预览分享",()=>$("exportBtn").click(),"primary")
 return bar
}
function gridView(){
 const pool=metrics(),pref=Curate.profile(decisions("grid"))
 if(!w.moments){
  w.moments={slots:Curate.select(pool,[],0,pref),tone:pref?.tone??1,strength:pref?.strength??65,seed:0}
  save()
 }
 const s=w.moments
 const root=$("social")
 const candidates=pool.filter(m=>!s.omitted?.includes(m.id))
 const sizes=node(root,"div",null,"options")
 for(const size of [1,4,9]){
  if(pool.length<size)continue
  const b=action(sizes,size+" 格",()=>change(()=>{
   s.slots=Curate.select(candidates,s.slots,s.seed,pref,size)
  }),size===s.slots.length?"selected":"")
  b.disabled=size>candidates.length||s.slots.slice(size).some(q=>q.locked)
 }
 if(s.omitted?.length)action(sizes,"恢复 "+s.omitted.length+" 张候选",()=>change(()=>s.omitted=[]))
 $("info").textContent=(t===trip?"北京样例 · ":"")+pool.length+" 张中选出 "+s.slots.length+" 张　/　点照片替换或锁定"
 const stage=node(root,"div",null,"squares")
 const paint=(raw=false)=>{
  const c=gridRender(320,raw)
  stage.replaceChildren(c)
  const n=Math.sqrt(s.slots.length)
  s.slots.forEach((l,i)=>{
   const hit=action(stage,l.locked?"锁":"",()=>chooseCell(i))
   hit.setAttribute("aria-label","第 "+(i+1)+" 格")
   Object.assign(hit.style,{left:i%n*100/n+"%",top:Math.floor(i/n)*100/n+"%",width:100/n+"%",height:100/n+"%"})
  })
 }
 paint()
 const tools=node(root,"div",null,"options")
 Curate.tones.forEach((name,i)=>action(tools,name,()=>change(()=>{
  logChoice("private/grid","tone",s.tone,i,Curate.tones)
  s.tone=i
 }),s.tone===i?"selected":""))
 const line=node(root,"div",null,"options")
 const label=node(line,"span",s.strength+"%")
 const range=node(line,"input")
 range.type="range";range.min=0;range.max=100;range.value=s.strength;range.disabled=!s.tone
 range.setAttribute("aria-label","统一调色强度")
 range.oninput=()=>{label.textContent=range.value+"%";stage.firstChild.replaceWith(gridRenderAt(+range.value))}
 function gridRenderAt(value){
  const old=s.strength
  try{s.strength=value;return gridRender(210)}finally{s.strength=old}
 }
 range.onchange=()=>change(()=>s.strength=+range.value)
 const compare=action(line,"按住原片",()=>{})
 compare.onpointerdown=e=>{compare.setPointerCapture(e.pointerId);paint(true)}
 compare.onlostpointercapture=()=>paint()
 const bar=controls(root)
 bar.prepend(action(bar,"重新选片",()=>change(()=>{s.slots=Curate.select(candidates,s.slots,++s.seed,pref,s.slots.length)})))
 const explain=node(root,"details")
 node(explain,"summary","为什么这样选？")
 const hero=pool.find(m=>m.id===s.slots[s.slots.length===9?4:0].id)
 const count=new Set(pool.filter(m=>s.slots.some(l=>l.id===m.id)).map(m=>m.episodeId)).size
 node(explain,"p",(s.slots.length===9?"中心照片":"首张照片")+"「"+hero.label+"」 · "+describe({...hero.stats,ratio:images.get(hero.id).width/images.get(hero.id).height})+
  (t===trip||t.linked?"。共覆盖 "+count+" 段经历。":"。"))
 node(explain,"p","优先曝光适中、细节丰富的照片，减少相似画面，兼顾不同经历。"+(s.slots.length===9?"先选中心主图。":"不足九张时，使用四格或单图。")+
  (pref?"重新选片会参考 "+pref.n+" 份已确认作品的光色。":"可在记忆中确认自己的光色偏好。"))
}
async function previewGrid(){
 panel("确认朋友圈照片")
 const warnings=gridWarnings()
 if(warnings.length)item("p","请重点核对第 "+warnings.join("、")+" 格，可能含人脸或私人信息。").style.color="#9b4126"
 const preview=gridRender(230);preview.className="proof";$("body").append(preview)
 item("p","逐张核对画面中的人脸、票据和地址。只导出当前照片，不附带手记和原文件定位。")
 button("保存合图",()=>gridRender(720).toBlob(b=>saveOutput(b,"朋友圈.png"))).className="primary"
 const pool=metrics(),s=w.moments,target=average(pool,s.slots)
 function single(i){
  return square(pool.find(v=>v.id===s.slots[i].id),1080,s,target)
 }
 button("分张保存",()=>{
  panel("按编号保存 · 从左到右")
  s.slots.forEach((l,i)=>{
   const name=String(i+1).padStart(2,"0")
   const b=button(name,()=>single(i).toBlob(blob=>saveOutput(blob,name+".png")))
   b.className="tile"
   const thumb=square(pool.find(v=>v.id===l.id),120,s,target);thumb.style.width="100%";b.prepend(thumb)
  })
 })
 {
  const files=[]
  for(let i=0;i<s.slots.length;i++){
   if(!dialog.open||!preview.isConnected)return
   const blob=await new Promise(ok=>single(i).toBlob(ok,"image/jpeg",.94))
   files.push(new File([blob],"0"+(i+1)+".jpg",{type:blob.type}))
  }
  if(!dialog.open||!preview.isConnected)return
  button("按顺序打包 ZIP",async()=>saveOutput(await albumZip(files),"朋友圈照片.zip"))
  if(!host&&navigator.canShare?.({files}))
   button("分享这组照片",()=>navigator.share({files}).catch(shareError))
 }
}
function shareError(e){if(e.name!=="AbortError")announce("当前环境不支持分享，请先保存")}

function publicStops(){
 const source=nativeGuide??t.episodes
 const safe=Curate.project(source)
 const rows=safe.map(e=>({...e,key:JSON.stringify([e.place,e.tip])}))
 if(!nativeGuide&&t!==trip&&!t.linked)
  for(const stop of w.friend.custom)rows.push({...stop,key:stop.place})
 return rows
}
