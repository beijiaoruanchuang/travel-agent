const Studio=(()=>{
 function eligible(t){
  if(t.version!==1||t.blocked||t.needsReview)throw Error("请先复核旅程")
  const assets=new Set(t.assets), events=new Map(), ids=new Set()
  for(const e of t.episodes){
   if(!e.episodeId||events.has(e.episodeId)||e.assetId&&!assets.has(e.assetId))throw Error("经历或证据异常")
   events.set(e.episodeId,e)
  }
  return t.media.filter(m=>{
   if(!m.id||ids.has(m.id))throw Error("素材编号重复")
   ids.add(m.id)
   return m.available&&m.kind==="photo"&&assets.has(m.id)&&events.get(m.episodeId)?.status==="visited"
  })
 }
 function layout(p){
  if(p.art){
   const i=Number(p.id.slice(1))%6
   const boxes=[
    [[0,.31,1,.56]],[[.10,.08,.61,.43],[.55,.44,.38,.29]],
    [[0,0,1,.58],[.64,.45,.30,.22]],[[0,.22,1,.78]],
    [[0,0,1,1]],[[.15,.20,.70,.49]]
   ][i]
   p.photos.forEach((l,j)=>l.rect=boxes[j]||[.57,.54,.35,.25])
   return p
  }
  const wide=p.style===1, pair=p.photos.length===2
  const boxes=pair?(wide?[[.07,.09,.86,.33],[.07,.435,.86,.33]]:
   [[.06,.09,.43,.66],[.51,.17,.43,.58]]):
   [wide?[0,0,1,.73]:[.07,.09,.86,.64]]
  p.photos.forEach((l,i)=>l.rect=boxes[i])
  return p
 }
 function create(t,preference){
  const media=eligible(t), seen=new Set()
  const score=m=>m.quality+(preference===m.tag?25:0)
  const ranked=media.slice().sort((a,b)=>score(b)-score(a)).filter(m=>{
   const key=m.cluster||m.id
   if(seen.has(key))return false
   seen.add(key);return true
  })
  if(!ranked.length)throw Error("没有可用照片，请重新选择")
  const cover=ranked.shift()
  const order=m=>t.episodes.findIndex(e=>e.episodeId===m.episodeId)
  const rest=ranked.filter(m=>!cover.series||m.series!==cover.series).slice(0,9).sort((a,b)=>order(a)-order(b))
  const groups=[[cover]]
  while(rest.length){
   let m=rest.shift(), group=[m]
   if(rest.length&&(rest.length>5-groups.length||rest.length>1&&rest[0].episodeId===m.episodeId))group.push(rest.shift())
   groups.push(group)
  }
  const pages=groups.map((group,i)=>{
   const e=t.episodes[order(group[0])]
   const quote=i&&e.episodeId===t.quote?.episodeId?t.quote:null
   return layout({id:"p"+i,art:true,style:i%2?0:1,locked:false,
    title:i?(quote?"计划之外的下午":e.place||"旅途片段"):t.title,
    note:i?(quote?.text||e.time||""):t.date||"",source:quote?.source,
    photos:group.map((m,j)=>({id:i+"-"+j,assetId:m.id,fit:m.tag==="人物"?"contain":"cover",locked:false}))})
  })
  for(let i=0;i+1<pages.length;i+=2){
   pages[i].spread=pages[i+1].spread=i/2
  }
  return {schema:2,workId:t.tripId+"-zine",tripId:t.tripId,graphRevision:t.revision,
   revision:1,templateVersion:3,audience:"private",format:"zine",pageMm:[148,210],pages,feedback:[]}
 }
 function regenerate(w,media){
  const used=new Set(w.pages.flatMap(p=>p.photos.map(l=>l.assetId)))
  const spare=media.filter(m=>!used.has(m.id)).sort((a,b)=>b.quality-a.quality)
  for(let i=0;i<w.pages.length;i+=2){
   const pair=w.pages.slice(i,i+2)
   if(pair[0].spread!=null&&!pair.some(p=>p.manualStyle||p.locked||p.photos.some(l=>l.locked))){
    for(const p of pair)p.spread=(p.spread+1)%4
   }
  }
  for(const p of w.pages){
   if(p.locked)continue
   if(p.spread==null&&!p.manualStyle&&!p.photos.some(l=>l.locked)){
    if(p.art)p.art=false
    else p.style=1-p.style
   }
   for(const l of p.photos){
    if(l.locked||l.manual)continue
    const old=media.find(m=>m.id===l.assetId)
    const i=spare.findIndex(m=>m.episodeId===old.episodeId)
    if(i>=0)l.assetId=spare.splice(i,1)[0].id
   }
   layout(p)
  }
 }
 return {create,eligible,layout,regenerate}
})()
if(typeof module!=="undefined")module.exports=Studio
