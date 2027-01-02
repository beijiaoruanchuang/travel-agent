const spreadNames=["檐下长卷","雾色叠印","街角手札","剪影日历"]
const motifs=["飞檐","玉兰","咖啡","单车"]
let inkSheet
function motifFor(pages){
 const lead=pages[0]
 if(lead.motif!=null)return lead.motif
 const photoId=lead.photos[0].assetId
 const tags=typeof w!=="undefined"&&w?.pages.includes(lead)?w.vision?.[photoId]?.tags||[]:[]
 if(tags.includes("咖啡"))return 2
 if(tags.includes("交通"))return 3
 if(tags.includes("花草"))return 1
 if(tags.includes("建筑"))return 0
 return ({wall:0,door:0,roof:0,light:2,cups:2,street:3,shop:3})[photoId]??1
}
// One coordinate space for print, pointer hit testing and screen previews.
function spreadCanvas(work,start,images,width,style=work.pages[start].spread,motif){
 const pair=work.pages.slice(start,start+2),[a,b]=pair
 const c=canvas(width*2,Math.round(width*1050/740)),g=c.getContext("2d")
 g.scale(width/740,c.height/1050)
 const frames=pair.flatMap((p,i)=>p.photos.map((layer,j)=>({layer,index:start+i,j})))
 c.hits=[]
 const box=(x,y,w,h,color)=>{g.fillStyle=color;g.fillRect(x,y,w,h)}
 const type=(...args)=>letter(g,...args)
 const serif='SimSun, STSong, serif'
 const red="#a33821",green="#204d3c",blue="#264859"
 function imageAt(n,x,y,w,h,rim=0){
  const f=frames[n]
  if(!f)return
  if(rim){
   g.save();g.shadowColor="#1d201730";g.shadowBlur=width*.016;g.shadowOffsetY=width*.006
   box(x-rim,y-rim,w+2*rim,h+rim*2.8,"#fffdf5");g.restore()
  }
  photo(g,images.get(f.layer.assetId),x,y,w,h,f.layer.fit)
  c.hits.push({...f,x,y,w,h})
 }
 function sketch(x,y,size,alpha=1){
  const k=motif??motifFor(pair)
  if(k<0)return
  const d=inkSheet.width/2
  g.save();g.globalAlpha=alpha;g.globalCompositeOperation="multiply"
  g.drawImage(inkSheet,k%2*d+6,Math.floor(k/2)*d+6,d-12,d-12,x,y,size,size);g.restore()
 }
 function notes(p,x,y,max,color=ink){
  const chars=Array.from(p.note)
  for(let i=0;i<2;i++)type(chars.slice(i*26,i*26+26).join(""),x,y+i*33,25,max,color,serif)
 }
 function journal(p,x,y,max,size,color){
  type(p.title,x,y,size,max,color,serif);notes(p,x+3,y+54,max,color)
 }
 function running(x,y,color){
  type("T U S H I J I     /     F I E L D   N O T E S",x,y,17,404,color)
  type("0"+(start+1)+"   —   0"+(start+2),1332,y,18,100,color)
 }
 function script(s,x,y,size,color){
  g.font="italic "+size+"px Georgia, serif";g.fillStyle=color;g.fillText(s,x,y,615)
 }
 const last=frames.length-1
 if(style===0){
  box(0,0,1480,1050,"#f5f0e3")
  running(55,58,red)
  box(56,84,1366,1,red)
  type(a.title,46,245,94,555,ink,serif)
  notes(a,55,317,580,red)
  imageAt(0,0,416,951,634)
  sketch(639,113,329,.73)
  imageAt(1,1005,144,342,342,10)
  if(last>=2)imageAt(2,1223,425,207,207,9)
  if(last===3)imageAt(3,1002,523,174,174,7)
  script("I.",999,800,92,red)
  journal(b,1002,890,435,57,ink)
 }else if(style===1){
  box(0,0,1480,1050,"#e2eeeb")
  imageAt(0,0,0,1480,1050)
  const fog=g.createLinearGradient(0,960,570,0)
  fog.addColorStop(0,"#ddedf000");fog.addColorStop(.58,"#e9f2f0ca");fog.addColorStop(1,"#eef3f0fc")
  box(0,0,1480,1050,fog)
  running(55,56,blue)
  script(a.source&&!a.edited?"Voice notes":"Interlude",48,192,113,blue)
  journal(a,58,286,608,58,blue)
  sketch(473,398,309,.75)
  imageAt(last,933,158,460,391,16)
  if(last>1)imageAt(1,792,420,251,251,10)
  if(last===3)imageAt(2,1132,605,223,197,9)
  box(927,846,553,204,"#e7efebef")
  journal(b,968,920,458,45,blue)
 }else if(style===2){
  box(0,0,1480,1050,"#edf0df")
  imageAt(0,0,0,1100,598)
  box(1100,0,380,1050,green)
  imageAt(last,956,354,456,456,14)
  if(last>1)imageAt(1,1138,57,238,238,7)
  if(last===3)imageAt(2,689,429,192,192,8)
  sketch(535,609,438)
  journal(a,52,766,478,72,green)
  script("On foot",53,996,83,green)
  journal(b,1131,901,321,43,stock)
 }else{
  box(0,0,1480,1050,"#fff8ed")
  imageAt(0,489,0,991,689)
  box(740,648,740,402,"#f46a42")
  g.fillStyle="#f46a42"
  for(let i=0;i<4;i++){g.beginPath();g.arc(832.5+i*185,657,93,Math.PI,Math.PI*2);g.fill()}
  type(String(start/2+1).padStart(2,"0"),46,242,242,406,red)
  journal(a,52,342,393,44,ink)
  sketch(20,541,364)
  imageAt(1,387,548,301,301,13)
  if(last>1)imageAt(2,62,791,171,171,9)
  if(last===3)imageAt(3,221,725,131,131,6)
  journal(b,793,794,624,72,"#2b241c")
  running(48,1012,ink)
 }
 if(width>220)grain(g)
 return c
}
