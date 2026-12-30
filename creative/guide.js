// Public projection is rebuilt for every preview and export. Keys stay in the editor.
const samplePlan={
 "故宫":{day:1,stay:150,tip:"想拍空一点的红墙，先看光落在哪一侧。让同行的人走在前面，等影子进画再按快门。",backup:"时间紧就挑一条轴线，别为拍全每个院子来回折返。",focus:true,art:"wall"},
 "景山":{day:1,stay:60,tip:"登高时别急着拍全景。先找一片被阳光照亮的屋顶，再把视线往远处放。",backup:"不想爬坡就沿山脚散步。想看落日，先核对当天日落与入园时间。",art:"hill"},
 "国子监街":{day:2,stay:75,tip:"沿着树荫慢慢走，试试把单车、门环和树影拍成一组三张。",backup:"如果下雨，缩短街巷段，留一段室内休息时间。",focus:true,art:"street"}
}
const demoGuide=()=>t===trip&&!nativeGuide
const mins=n=>n<60?n+" 分钟":Math.floor(n/60)+" 小时"+(n%60?" "+n%60+" 分":"")
function draftStops(){
 const f=w.friend
 return publicStops().map((e,i)=>{
  const base=demoGuide()?samplePlan[e.place]:null
  const edit=f.edits?.[e.key]
  return {day:1,stay:null,focus:false,backup:"",...e,...base,...edit,rank:f.order?.indexOf(e.key)>=0?f.order.indexOf(e.key):10000+i}
 }).sort((a,b)=>a.day-b.day||a.rank-b.rank)
}
function guideData(){
 const f=w.friend,brief=f.brief,sample=demoGuide()
 const all=draftStops(),rows=selectedStops(all)
 const title=brief?"散步清单":f.title||(sample?"北京，沿着屋脊走":"给你的散步路线")
 const days=[]
 for(const row of rows){
  if(days.at(-1)?.day!==row.day)days.push({day:row.day,stops:[]})
  const stop={place:row.place}
  if(!brief)Object.assign(stop,{tip:row.tip,backup:row.backup,stay:row.stay,focus:row.focus,art:row.art||""})
  days.at(-1).stops.push(stop)
 }
 return {title,sample,brief,days,count:rows.length,
  intro:brief?"":f.intro??(sample&&days.length===2&&days[0].day===1&&days[1].day===2&&days[0].stops.length===2&&days[1].stops[0].art==="street"?"第一天看红墙和屋顶，第二天留给胡同。时间紧就优先去标星的地方。":""),
  prep:brief?"":f.prep??(sample?"先核对预约、入园时段和开放安排。带双好走的鞋，给排队和换乘留出时间。":"")}
}
function daySummary(d){
 const n=d.stops.reduce((sum,r)=>sum+(r.stay||0),0)
 return d.stops.length+" 站"+(n?"　·　"+(d.stops.some(r=>!r.stay)?"已填 ":"停留 ")+mins(n):"")
}
function selectedStops(all){
 const f=w.friend
 return all.filter(r=>!f.hidden.includes(r.key)&&(!f.only||r.focus)&&(!f.shortlist||f.shortlist.includes(r.key)))
}
function planVisit(){
 panel("按可用时间挑几站")
 const rows=draftStops().filter(r=>!w.friend.hidden.includes(r.key))
 const field=guideField("留给游览的时间（分钟，不含路程）",180)
 field.type="number";field.min=1;field.max=1440;field.required=true
 item("p","从同一天挑选，优先星标，再尽量多留几站。未填时长的地点不参加估算。")
 const results=item("div","");results.style.width="100%"
 function refresh(){
  results.replaceChildren()
  if(!field.checkValidity())return
  for(const day of new Set(rows.map(r=>r.day))){
   const options=rows.filter(r=>r.day===day)
   const budget=+field.value
   const plan=fitDay(options,budget)
   const picked=plan.map(r=>r.place).join(" → ")
   node(results,"p","第 "+day+" 天　"+(picked||"没有可估算且能放下的站点"))
   const missed=options.filter(r=>!plan.includes(r))
   if(missed.length)node(results,"p","未选　"+missed.map(r=>r.place+(!r.stay?"（缺时长）":"")).join("、"))
   if(plan.length)action(results,"采用 · "+mins(plan.reduce((s,r)=>s+r.stay,0)),()=>change(()=>{
    w.friend.only=false;w.friend.shortlist=plan.map(r=>r.key)
   }),"primary")
  }
 }
 field.oninput=refresh;refresh()
}
function fitDay(rows,budget){
 const dp=new Map([[0,{score:0,path:[]}]])
 for(const r of rows){
  if(!r.stay)continue
  for(const [used,state] of [...dp]){
   const sum=used+r.stay,score=state.score+1+(r.focus?rows.length+1:0)
   if(sum<=budget&&score>(dp.get(sum)?.score??0))dp.set(sum,{score,path:[...state.path,r]})
  }
 }
 return [...dp].sort(([a,x],[b,y])=>y.score-x.score||a-b)[0][1].path
}
function guideText(data=guideData()){
 if(!data.count)return ""
 const lines=[data.title]
 if(data.sample)lines.push("北京示例 · 模拟行程")
 if(data.intro)lines.push(data.intro)
 for(const d of data.days){
  lines.push("","第 "+d.day+" 天　"+daySummary(d))
  d.stops.forEach((r,i)=>{
   lines.push((i+1)+". "+r.place+(r.focus?" ★":"")+(r.stay?"　"+mins(r.stay):""))
   if(r.tip)lines.push(r.tip)
   if(r.backup)lines.push("备选 · "+r.backup)
  })
 }
 if(data.prep)lines.push("","出发前　"+data.prep)
 if(!data.brief)lines.push("停留时间不含交通和排队。")
 return lines.join("\n")
}
function guideField(label,value,max=100,multi=false){
 const root=item("label",label);root.className="editorField"
 const el=node(root,multi?"textarea":"input")
 el.maxLength=max;el.value=value??""
 if(multi)el.rows=3
 return el
}
function editGuide(){
 panel("写给朋友")
 const d=guideData()
 const title=guideField("攻略标题",d.title,26),intro=guideField("这趟怎么玩",d.intro,180,true)
 const prep=guideField("出发前提醒",d.prep,180,true)
 item("p","这里填写的文字会分享给朋友，别填住址、订单号等私人信息。")
 button("完成",()=>change(()=>Object.assign(w.friend,{title:title.value.trim(),intro:intro.value.trim(),prep:prep.value.trim()}))).className="primary"
}
function editStop(row){
 const f=w.friend
 panel(row?.place||"添加我去过的地点")
 const name=row?null:guideField("地点","",36)
 const tip=guideField("推荐理由和走法",row?.tip,240,true)
 const backup=guideField("赶时间或下雨时",row?.backup,150,true)
 const day=guideField("第几天",row?.day??1),stay=guideField("建议停留（分钟，可不填）",row?.stay)
 for(const [el,max] of [[day,99],[stay,1440]]){el.type="number";el.min=1;el.max=max}
 day.required=true
 const star=item("label","");star.className="editorField"
 const check=node(star,"input");check.type="checkbox";check.checked=!!row?.focus
 star.append(" 标为必去")
 const warn=item("p","以上文字将用于公开攻略，不改变原始记忆。")
 button(row?"保存这一站":"我已到访并同意分享",()=>{
  if(!day.reportValidity()||!stay.reportValidity())return
  if(name&&(!name.value.trim()||publicStops().some(r=>r.place===name.value.trim()))){warn.textContent="请填写不重复的地点";return}
  const value={day:+day.value,stay:+stay.value||null,tip:tip.value.trim(),backup:backup.value.trim(),focus:check.checked}
  change(()=>{
   const key=row?.key??name.value.trim()
   if(!row)f.custom.push({place:key,tip:""})
   f.edits={...f.edits,[key]:value}
   f.only=false;f.brief=false;delete f.shortlist
  })
 }).className="primary"
}
function guideView(){
 if(!w.friend){
  const pref=decisions("guide").at(-1)
  w.friend={brief:pref?.brief??false,hidden:[],custom:[]}
  save()
 }
 const f=w.friend,root=$("social"),rows=draftStops(),data=guideData()
 const manual=!nativeGuide&&t!==trip&&!t.linked
 $("info").textContent=(data.sample?"北京样例 · 模拟行程":"公开草稿")+"　/　不含私人手记与个人照片"
 const bar=node(root,"div",null,"options")
 for(const [i,label] of ["附带提示","只列地点"].entries())
  action(bar,label,()=>change(()=>{
   logChoice("friends/guide","detail",f.brief,!!i,["tips","places"])
   f.brief=!!i
  }),f.brief===!!i?"selected":"")
 const focus=action(bar,"只看必去",()=>change(()=>{delete f.shortlist;f.only=!f.only}),f.only?"selected":"")
 focus.disabled=!f.only&&!rows.some(r=>r.focus&&!f.hidden.includes(r.key))
 if(f.shortlist)action(bar,"恢复全程",()=>change(()=>delete f.shortlist),"selected")
 else if(rows.some(r=>r.stay))action(bar,"时间有限",planVisit)
 if(manual)action(bar,"＋ 公开地点",()=>editStop())
 const layout=node(root,"div",null,"guideLayout")
 const left=node(layout,"div",null,"guideLeft")
 const paper=node(left,"article",null,"itinerary")
 if(data.sample&&!data.brief&&data.count){
  const cover=data.days[0].stops[0].art
  if(cover)paper.append(guideImage(cover,810,396))
 }
 const head=node(paper,"div",null,"guideHead")
 node(head,"small","TUSHIJI     /     FIELD GUIDE")
 node(head,"h2",data.title)
 if(data.intro)node(head,"p",data.intro)
 node(head,"b",data.days.length+" 天　·　"+data.count+" 站"+(data.brief?"":"　·　停留不含交通与排队"))
 if(!data.brief)action(head,"编辑标题和提醒",editGuide)
 if(!data.brief&&!data.sample&&!data.intro&&data.count)node(head,"p","点各站「编辑」补充天数、建议时长和备选安排。未填时长不计入合计。")
 if(data.prep)node(head,"p","出发前　"+data.prep,"prep")
 const right=node(layout,"div",null,"guideRight")
 const visible=selectedStops(rows)
 let day
 for(const [index,r] of visible.entries()){
  if(r.day!==day){
   day=r.day
   const heading=node(right,"div",null,"guideDay")
   node(heading,"b","DAY  "+String(day).padStart(2,"0"))
   node(heading,"span",daySummary(data.days.find(d=>d.day===day)))
  }
  const line=node(right,"article",null,"placeCard")
  const h=node(line,"div",null,"placeHeading")
  node(h,"i",String(visible.slice(0,index+1).filter(v=>v.day===day).length).padStart(2,"0"))
  node(h,"strong",r.place+(r.focus?" ★":""))
  if(!f.brief&&r.stay)node(h,"span",mins(r.stay))
  if(!f.brief){
   if(r.art)line.append(guideImage(r.art,192,218))
   if(r.tip)node(line,"p",r.tip)
   if(r.backup)node(line,"p","备选　"+r.backup,"alt")
  }
  const ops=node(line,"div",null,"placeOps")
  action(ops,"编辑",()=>editStop(r))
  for(const delta of [-1,1]){
   const other=visible[index+delta]
   if(other?.day!==day)continue
   action(ops,delta<0?"↑ 上移":"↓ 下移",()=>change(()=>{
    const order=rows.map(v=>v.key),a=order.indexOf(r.key),b=order.indexOf(other.key)
    ;[order[a],order[b]]=[order[b],order[a]]
    f.order=order
   }))
  }
  action(ops,"移除",()=>change(()=>f.hidden.push(r.key)))
 }
 if(!visible.length)node(right,"p",!rows.length?(manual?"照片里没有已确认的地点。添加愿意公开的一站来开始。":"暂无可公开的到访记录。请先在旅程确认地点和分享权限。"):"请恢复地点或关闭「只看必去」。","emptyGuide")
 for(const r of rows.filter(r=>f.hidden.includes(r.key)))
  action(right,"恢复 · "+r.place,()=>change(()=>f.hidden=f.hidden.filter(k=>k!==r.key)))
 controls(root)
}
function guideImage(id,width,height){
 const c=canvas(width,height)
 photo(c.getContext("2d"),images.get(id),0,0,width,height,"cover")
 return c
}
function pocket(data){
 const esc=s=>String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;")
 const para=(s,c="")=>s?'<p class="'+c+'">'+esc(s)+'</p>':""
 const image=id=>id?'<img alt="" src="'+guideImage(id,840,360).toDataURL("image/jpeg",.87)+'">':""
 let html='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(data.title)+'</title><style>'+
 'body{margin:0 auto;padding:24px 5% 60px;max-width:620px;font:16px/1.7 system-ui;color:#213f32;background:#f6f2e9;overflow-wrap:anywhere}h1,h2{font-family:Georgia,SimSun,serif;line-height:1.32}h1{font-size:clamp(32px,6vw,46px)}small,h3,.alt{color:#984225}img{width:100%;display:block;margin:16px 0}nav{background:#f6f2e9;position:sticky;top:0;padding:12px 0;border-bottom:1px solid #b6b2a2}a,button{color:#24594c;background:none;font:inherit;text-decoration:underline;border:none;cursor:pointer}section{scroll-margin-top:80px}article{background:#fffdf6;padding:6px 7% 20px;margin:15px 0;box-shadow:0 4px 14px #3028100b}input{accent-color:#20684e;width:21px;height:21px;vertical-align:middle}article:has(:checked) h2{text-decoration:line-through;color:#738575}label{cursor:pointer}label+a{float:right}p{white-space:pre-line}.prep{border-left:3px solid #a24e31;padding-left:15px}button{float:right}@media print{nav,a{display:none}article{break-inside:avoid}}'+
 '</style><body><small>T U S H I J I　 /　 '+(data.sample?"北京示例 · 模拟行程 · AI 配图":"FOR FRIENDS")+'</small><h1>'+esc(data.title)+'</h1>'+para(data.intro)+para(data.prep,"prep")+
 '<nav><button onclick="print()">打印</button><output></output>　'+data.days.map(d=>'<a href="#d'+d.day+'">D'+d.day+'</a>').join("　")+'</nav>'
 for(const d of data.days){
  html+='<section id="d'+d.day+'"><h3>DAY '+d.day+'　'+daySummary(d)+'</h3>'
  d.stops.forEach((r,i)=>{
   html+='<article><h2>'+String(i+1).padStart(2,"0")+'　'+esc(r.place)+(r.focus?" ★":"")+'</h2>'+image(r.art)+
    (r.stay?'<small>建议停留 '+mins(r.stay)+'</small>':"")+para(r.tip)+para(r.backup?"备选 · "+r.backup:"","alt")+
    '<label><input type="checkbox"> 走过了</label><a target="_blank" rel="noopener noreferrer" href="https://www.google.com/maps/search/?api=1&amp;query='+encodeURIComponent((data.sample?"北京 ":"")+r.place)+'">地图搜索 ↗</a></article>'
  })
  html+="</section>"
 }
 return html+'<small>停留不含交通和排队。地图搜索需联网，请核对目的地。勾选进度仅本次打开有效。</small><script>function progress(){document.querySelector("output").textContent="已走 "+document.querySelectorAll(":checked").length+" / "+document.querySelectorAll("input").length+" 站"}document.addEventListener("change",progress);progress()<\/script></body></html>'
}
function guidePoster(data){
 // Measure before painting, breaking on glyph width instead of truncating notes.
 const probe=canvas(2,2).getContext("2d"),ops=[]
 const green="#173f36",red="#994729",dim="#51584e"
 let y=0
 const rect=(x,width,h,c)=>{const top=y;ops.push(g=>{g.fillStyle=c;g.fillRect(x,top,width,h)})}
 function write(s,size,color,x=72,max=936,face="Georgia,SimSun,serif"){
  if(!s)return
  const font=size+"px "+face
  probe.font=font
  const add=line=>{
   const baseline=y+size
   ops.push(g=>{g.font=font;g.fillStyle=color;g.fillText(line,x,baseline)})
   y+=Math.ceil(size*1.48)
  }
  for(const part of s.split("\n")){
   let line=""
   for(const ch of part){
    if(probe.measureText(line+ch).width>max){
     const glyphs=Array.from(line)
     let tail=""
     if(glyphs.length>1&&(/[，。、！；？：）“”》」]/u.test(ch)||/[（《「“]$/u.test(line)))tail=glyphs.pop()
     add(glyphs.join(""));line=tail
    }
    line+=ch
   }
   add(line)
  }
 }
 const cover=data.days[0].stops[0].art
 if(cover){
  ops.push(g=>photo(g,images.get(cover),0,0,1080,408,"cover"))
  y+=408
 }
 y+=54;write("T U S H I J I    /    "+(data.sample?"北京示例 · 模拟行程"+(cover?" · AI 配图":""):"FOR FRIENDS"),24,red)
 y+=22;write(data.title,74,green);write(data.intro,34,dim)
 for(const d of data.days){
  y+=48;rect(72,936,2,red);y+=21
  write("DAY   "+String(d.day).padStart(2,"0")+"          "+daySummary(d),30,red)
  d.stops.forEach((r,i)=>{
   y+=40
   const top=y
   write(String(i+1).padStart(2,"0"),54,red)
   y=top
   if(r.art){
    ops.push(g=>photo(g,images.get(r.art),784,top,224,244,"cover"))
   }
   const width=r.art?572:802
   write(r.place+(r.focus?" ★":""),46,green,188,width)
   if(r.stay)write("停留 "+mins(r.stay),28,red,188,width)
   write(r.tip,32,dim,188,width)
   if(r.backup){y+=12;write("备选　"+r.backup,29,red,188,width)}
   if(r.art)y=Math.max(y,top+244)
  })
 }
 y+=48;rect(72,936,1,"#b5a993");y+=30
 if(data.prep)write("出发前　"+data.prep,32,green)
 if(!data.brief)write("停留时间不含交通和排队。",26,dim)
 if(y>15800)return null
 const c=canvas(1080,y+70),g=c.getContext("2d")
 g.fillStyle="#faf6ec";g.fillRect(0,0,c.width,c.height)
 ops.forEach(op=>op(g))
 return c
}
function previewGuide(){
 const data=guideData(),text=guideText(data)
 if(!text)return announce("没有可分享的地点")
 const shown=new Set(data.days.flatMap(d=>d.stops.map(r=>r.place)))
 const excluded=draftStops().map(r=>r.place).concat(Object.keys(w.friend.edits||{}).map(k=>{
  try{return JSON.parse(k)[0]}catch{return k}
 }))
 if(excluded.some(place=>place&&!shown.has(place)&&text.includes(place))){
  panel("请复核公开文字")
  item("p","文案里仍有已排除的地点，请先调整标题、提醒或各站的说明。")
  return
 }
 panel("朋友会看到")
 item("p",data.count+" 站 · "+(data.sample&&!data.brief?"图文版含示例配图":"无照片")+" · 不含私人手记")
 const area=item("textarea","");area.readOnly=true;area.rows=10;area.value=text
 const valid=()=>{
  if(JSON.stringify(data)===JSON.stringify(guideData()))return true
  dialog.close();draw();announce("内容已更新，请重新确认");return false
 }
 button("复制攻略",async()=>{
  if(!valid())return
  try{await navigator.clipboard.writeText(text);announce("已复制")}
  catch{area.select();announce(document.execCommand("copy")?"已复制":"请长按复制")}
 })
 if(host?.shareText||navigator.share)
  button("打开系统分享",()=>{
   if(!valid())return
   if(host?.shareText)host.shareText(text)
   else navigator.share({text}).catch(shareError)
  }).className="primary"
 button("保存攻略图",()=>{
  if(!valid())return
  const c=guidePoster(data)
  if(!c){item("p","长图过长，请下载随身版");return}
  c.toBlob(blob=>{if(valid())saveOutput(blob,"朋友攻略.png")})
 })
 button("下载随身版",()=>{
  if(valid())saveOutput(new Blob([pocket(data)],{type:"text/html"}),"朋友攻略.html")
 }).className="primary"
 item("p","随身版用浏览器打开，可离线勾选、跳转天数和打印。点击地图搜索时才会把该地点发给地图服务。")
}
