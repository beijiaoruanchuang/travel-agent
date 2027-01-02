const {chromium}=require("playwright"),fs=require("fs"),assert=require("node:assert"),path=require('path')
;(async()=>{
const b=await chromium.launch({channel:"chrome",args:["--disable-gpu"]})
try{
const scratch=fs.mkdtempSync(path.join(require('os').tmpdir(),'zine-'))
console.log(scratch)
const seed=await b.newPage()
const pics=[]
for(const color of ['#ccc','#532']){
 await seed.setContent('<body style="background:'+color+'">')
 pics.push(await seed.screenshot())
}
await seed.close()
const studio=path.resolve(__dirname,'..')
for(const kind of ['linked','empty','grid','emptyGrid','guide','broken','local']){
 const p=await b.newPage({viewport:{width:390,height:844},hasTouch:true})
 p.setDefaultTimeout(16000)
 p.on('pageerror',e=>console.error(e))
 const click=s=>p.locator(s).first().click()
 const shot=n=>p.screenshot({path:path.join(scratch,n+'.png')})
 if(kind==='local')await p.goto(require("url").pathToFileURL(path.resolve(studio,'index.html')).href)
 else{
 await p.addInitScript(()=>window.ZineHost={begin(){window.data=''},append(s){window.data+=s;return true},save(pdf){window.saved=pdf?'pdf':'png'},back(){window.done=true}})
 await p.route('https://zine.invalid/**',r=>{
  const n=new URL(r.request().url()).pathname.slice(1)
  if(n==='snapshot'&&kind==='broken')return r.fulfill({status:503})
  if(n==='snapshot')return r.fulfill({json:{city:'杭州',trip:'trip45',
    guide:[{status:'visited',share:true,place:'花港',tip:'清晨',privateNote:'不公开'},
      {status:'visited',share:false,place:'私宅'}],
    rows:['empty','guide','emptyGrid'].includes(kind)?[]:[['a','湖边','photo/1'],['b','茶室','photo/2']]}})
  if(n.startsWith('photo/'))return r.fulfill({body:pics[n.endsWith('1')?0:1],contentType:'image/png'})
  return r.fulfill({path:path.resolve(studio,n)})
 })
 await p.addInitScript(()=>window.addEventListener('DOMContentLoaded',()=>{
  window.ZineHost.shareText=value=>window.shared=value
 }))
 await p.goto("https://zine.invalid/index.html"+(kind==='emptyGrid'?'#grid':['grid','guide'].includes(kind)?'#'+kind:''))
 }
 if(kind==='broken'){
  await p.waitForFunction(()=>$("status").textContent.includes("读取失败"))
  assert(!await p.locator("main").isVisible())
  await p.close();continue
 }
 if(kind==='emptyGrid'){
  await p.waitForSelector('dialog[open]')
  assert(!await p.locator('.jacket').count())
  await p.setInputFiles('#files',[{name:'photo.png',mimeType:'image/png',buffer:pics[0]}])
  await p.waitForSelector('.squares canvas')
  assert(await p.evaluate(()=>t!==trip&&w.moments.slots.length===1))
  await p.close();continue
 }
 if(kind==='guide'){
  await p.waitForSelector('.itinerary')
  await click('#exportBtn');await click('button:has-text("打开系统分享")')
  const text=await p.evaluate(()=>window.shared)
  assert(text.includes('花港')&&text.includes('清晨')&&!/私宅|不公开|北京|故宫/.test(text))
  console.log('text-only share passed');await p.close();continue
 }
 if(kind==='grid'){await p.waitForSelector('.squares canvas');console.log('grid',await p.innerText('#info'));await p.close();continue}
 if(kind==='empty'){await click('button:has-text("看北京样册")')}
 await p.waitForSelector('dialog.reading .jacket')
 await shot(kind)
 if(kind==='local'){
 const touch=await p.context().newCDPSession(p)
 for(const [type,x] of [['touchStart',240],['touchMove',145],['touchEnd',0]])await touch.send('Input.dispatchTouchEvent',{type,touchPoints:x?[{x,y:455}]:[]})
 assert(!await p.locator('dialog').isVisible())
}else await click('.jacket')
await p.waitForTimeout(650)
 await shot(kind+'-open')
 if(kind==='linked'){
 assert(await p.evaluate(()=>t.linked&&w.pages[1].title===t.media.find(m=>m.id===w.pages[1].photos[0].assetId).label&&t.media.length===2))
 await click('#exportBtn');await click('button:has-text("完整跨页 PNG")')
 await p.waitForFunction(()=>window.saved==='png')
 assert(await p.evaluate(()=>window.data.startsWith('iVBOR')))
 await click('header strong');assert(await p.evaluate(()=>window.done))
 }
 if(kind==='local'){
 await click('#next');await p.waitForTimeout(500);assert(await p.evaluate(()=>current===2))
 await click('#shelf');await click('.volume');await p.waitForSelector('dialog.reading .jacket')
 await click('.jacket');await p.setInputFiles('#files',pics.map((buffer,i)=>({name:i+'.png',mimeType:'image/png',buffer})))
 await p.waitForFunction(()=>t!==trip&&document.querySelector('dialog.reading .jacket'))
 await click('.jacket');await click('#shelf');await p.waitForSelector('.volume')
 const rect=await p.locator('.volume').first().boundingBox()
 const d=await p.context().newCDPSession(p)
 await d.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:rect.x+30,y:rect.y+50}]})
 await p.waitForTimeout(660)
 await d.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]})
 await shot('sort')
 await click('button:has-text("移到末尾")')
assert(await p.evaluate(()=>JSON.parse(localStorage.zineShelf)[1]===trip.tripId))
 }
 console.log(kind,"passed")
 await p.close()
}
}finally{await b.close()}
})()
