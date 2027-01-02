// Normalized pan and zoom are shared by screen and high resolution exports.
function framed(g,img,x,y,width,height,crop){
 const scale=Math.max(width/img.width,height/img.height)*(crop?.zoom??1)
 const dw=img.width*scale,dh=img.height*scale
 g.save();g.beginPath();g.rect(x,y,width,height);g.clip()
 g.drawImage(img,x+(width-dw)*(crop?.x??.5),y+(height-dh)*(crop?.y??.5),dw,dh)
 g.restore()
}
function cropDialog(img,initial,commit){
 panel("调整取景")
 const crop={x:.5,y:.5,zoom:1,...initial}
 const view=canvas(600,600)
 view.className="cropView";$("body").append(view)
 const paint=()=>framed(view.getContext("2d"),img,0,0,600,600,crop)
 item("p","拖动照片调整位置，放大后可以微调。原图保留。")
 const slider=guideField("放大倍数",crop.zoom)
 slider.type="range";slider.min=1;slider.max=3;slider.step=.01;slider.value=crop.zoom
 slider.oninput=()=>{crop.zoom=+slider.value;paint()}
 let start
 view.onpointerdown=e=>{
  view.setPointerCapture(e.pointerId)
  start={x:e.clientX,y:e.clientY,...{cx:crop.x,cy:crop.y}}
 }
 view.onpointermove=e=>{
  if(!start||!view.hasPointerCapture(e.pointerId))return
  const size=Math.min(view.clientWidth,view.clientHeight)
  const scale=size/Math.min(img.width,img.height)*crop.zoom
  const clamp=v=>Math.min(1,Math.max(0,v))
  if(img.width*scale>size+.1)crop.x=clamp(start.cx-(e.clientX-start.x)/(img.width*scale-size))
  if(img.height*scale>size+.1)crop.y=clamp(start.cy-(e.clientY-start.y)/(img.height*scale-size))
  paint()
 }
 button("恢复居中",()=>{Object.assign(crop,{x:.5,y:.5,zoom:1});slider.value=1;paint()})
 button("使用取景",()=>change(()=>commit(crop))).className="primary"
 paint()
}
function arrangeBook(){
 panel("编排全书")
 item("p","首跨页保留作封面。移动内页时照片与手记一起走，移出本册仍保留原图。")
 const pairs=[]
 for(let i=0;i<w.pages.length;i+=2)pairs.push(w.pages.slice(i,i+2))
 function protectedPair(pair){
  return pair.some(p=>p.locked||p.photos.some(l=>l.locked))
 }
 const set=()=>{
  change(()=>{w.pages=pairs.flat();current=0})
  arrangeBook()
 }
 pairs.forEach((pair,i)=>{
  const line=item("div","");line.className="sequence"
  pair.forEach((p,j)=>line.append(render(p,i*2+j,images,112)))
  node(line,"span",i===0?"封面":protectedPair(pair)?"已锁定":String(i+1))
  if(i===0||protectedPair(pair))return
  for(const delta of [-1,1]){
   const k=i+delta
   if(k<=0||!pairs[k]||pairs[k].length<2||pair.length<2||protectedPair(pairs[k]))continue
   action(line,delta<0?"↑":"↓",()=>{[pairs[i],pairs[k]]=[pairs[k],pair];set()})
  }
  if(!pairs.slice(i+1).some(protectedPair))action(line,"移出",()=>{pairs.splice(i,1);set()})
 })
 if(w.pages.length<=10)button("＋ 补入照片",()=>{
  panel("选择一到两张照片")
  const selected=new Set()
  const done=button("加入本册",()=>{
   if(!selected.size)return
   change(()=>{
    const index=w.pages.length
    const list=Array.from(selected)
    list.forEach((m,j)=>{
     const id="p"+(1+Math.max(...w.pages.map(p=>Number(p.id.slice(1)))))
     const place=t.episodes.find(e=>e.episodeId===m.episodeId)?.place
     w.pages.push(Studio.layout({id,art:false,style:0,title:place||"沿途",note:"",manualStyle:true,
      spread:index%2===0&&list.length===2?2:null,locked:false,
      photos:[{id:crypto.randomUUID(),assetId:m.id,fit:"cover",locked:false,manual:true}]}))
    })
    current=index
   })
  })
  done.disabled=true;done.className="primary"
  item("p","点选后按顺序加入，最多两张。")
  const used=new Set(w.pages.flatMap(p=>p.photos.map(l=>l.assetId)))
  for(const m of Studio.eligible(t)){
   const b=button(used.has(m.id)?"已使用":"未使用",()=>{
    if(selected.has(m))selected.delete(m)
    else if(selected.size<2)selected.add(m)
    b.classList.toggle("chosen",selected.has(m))
    done.disabled=!selected.size
   })
   b.className="tile"
   const c=square(m,120,{},null);c.style.width="100%";b.prepend(c)
  }
 })
 if(historyStack.length)button("撤销上一步",()=>{$("undo").onclick();arrangeBook()})
}
document.getElementById("order").onclick=arrangeBook

function applyBookTaste(work){
 const recipe=decisions("book").at(-1)
 if(!recipe)return
 for(let i=0;i<work.pages.length-1;i+=2){
  const entry=recipe.items[i/2]
  if(!entry)continue
  for(const p of work.pages.slice(i,i+2)){
   p.spread=entry.spread
   p.motif=entry.motif
  }
 }
 work.tasteDate=recipe.at
}
function bookTastePanel(){
 const recipe=decisions("book").at(-1)
 const eligible=[]
 for(let i=0;i<w.pages.length-1;i+=2){
  const {spread,motif}=w.pages[i]
  eligible.push({spread:spread??null,motif:motif??null})
 }
 const label=list=>list.map(r=>spreadNames[r.spread]||"单页").join(" → ")
 if(w.tasteDate)item("p","初稿沿用了 "+new Date(w.tasteDate).toLocaleDateString()+" 确认的排版顺序，随时可调整。")
 if(recipe){
  item("p","新小刊沿用 · "+label(recipe.items))
  button("忘记排版偏好",()=>{localStorage.removeItem("creative.v5.book");memoryPanel()})
 }
 if(eligible.length&&JSON.stringify(eligible)!==JSON.stringify(recipe?.items)){
  item("p","本册 · "+label(eligible)+"。仅记住构图顺序与插画选择，照片、题记和锁定状态不会带到下一册。")
  button("新小刊沿用这套排版",()=>{
   localStorage.setItem("creative.v5.book",JSON.stringify([{items:eligible,at:Date.now()}]))
   memoryPanel()
  })
 }
}
