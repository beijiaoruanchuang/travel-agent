// No DOM dependency. Public guide output never inherits the source object.
const Curate=(()=>{
 const tones=["原片","杏仁胶片","青瓷","银盐"]
 function project(events){
  return events.filter(e=>e?.status==="visited"&&e.share===true&&typeof e.place==="string"&&e.place.trim()&&
    (e.tip===undefined||typeof e.tip==="string")).map(e=>({place:e.place.trim(),tip:(e.tip||"").trim()}))
 }
 function measure(data,width){
  let light=0,warm=0,edge=0,clip=0
  const bins=[]
  for(let i=0;i<data.length;i+=4){
   const y=(data[i]+2*data[i+1]+data[i+2])/4
   light+=y;warm+=data[i]-data[i+2]
   if(y<9||y>247)clip++
   if(i/4%width)edge+=Math.abs(y-bins.at(-1))
   bins.push(y)
  }
  const n=bins.length
  return {light:light/n,warm:warm/n,detail:Math.min(30,edge/n),clip:clip/n,bins}
 }
 function select(pool,prior=[],seed=0,pref,requested=9){
  const limit=Math.min(requested,pool.length)
  const size=limit>=9?9:limit>=4?4:1
  const slots=Array.from({length:size},(_,i)=>prior[i]?.locked?prior[i]:null)
  const used=()=>slots.filter(Boolean).map(s=>pool.find(m=>m.id===s.id))
  const order=size===9?[4,0,8,2,6,1,7,3,5]:size===4?[0,3,1,2]:[0]
  for(const i of order){
   if(slots[i])continue
   const taken=used()
   const score=m=>{
    const f=m.stats
    const near=taken.some(v=>v.cluster&&v.cluster===m.cluster||
     f.bins.reduce((s,y,k)=>s+Math.abs(y-v.stats.bins[k]),0)/f.bins.length<13)
    const diverse=taken.every(v=>v.episodeId!==m.episodeId)
    const variety=taken.every(v=>v.tag!==m.tag)
    const match=pref?Math.max(0,24-(Math.abs(pref.light-f.light)+Math.abs(pref.warm-f.warm))*.25):0
    return m.quality*.55+f.detail*.42-f.clip*34-Math.abs(f.light-128)*.08+
      (diverse?12:0)+(variety?6:0)-(near?90:0)+match+
      (seed?Math.sin((pool.indexOf(m)+1)*seed*13+i)*12:0)
   }
   const top=pool.filter(m=>!taken.includes(m)).sort((a,b)=>score(b)-score(a))[0]
   if(top)slots[i]={id:top.id,locked:false}
  }
  return slots.filter(Boolean)
 }
 function grade(data,stats,target,tone,strength){
  if(!tone||!strength)return
  const gain=Math.max(-24,Math.min(24,(target.light-stats.light)*.46))
  const balance=Math.max(-13,Math.min(13,(target.warm-stats.warm)*.22))
  const [sat,contrast,lift,r,g,b]=[[1,1,0,0,0,0],[.84,.94,6,10,2,-9],[.78,1.02,3,-9,4,8],[0,1.1,0,0,0,0]][tone]
  for(let i=0;i<data.length;i+=4){
   const y=(data[i]+2*data[i+1]+data[i+2])/4
   for(let j=0;j<3;j++){
    const raw=data[i+j],cast=j===0?r+balance*sat:j===1?g:b-balance*sat
    const v=(y+(raw-y)*sat-128)*contrast+128+lift+gain+cast
    data[i+j]=raw+(v-raw)*strength/100
   }
  }
 }
 function profile(entries){
  if(!entries.length)return null
  const mean=k=>Math.round(entries.reduce((s,e)=>s+e[k],0)/entries.length)
  const votes=tones.map((_,i)=>entries.reduce((s,e,j)=>s+(e.tone===i?j+1:0),0))
  const tone=votes.indexOf(Math.max(...votes))
  return {tone,light:mean("light"),warm:mean("warm"),strength:mean("strength"),n:entries.length}
 }
 return {tones,project,measure,select,grade,profile}
})()
if(typeof module!=="undefined")module.exports=Curate
