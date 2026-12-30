const assert=require("node:assert/strict"), S=require("./engine"), t=require("./sample")
assert.throws(()=>S.create({...t,media:[]}))
assert.throws(()=>S.create({...t,media:t.media.concat(t.media)}))
assert.throws(()=>S.create({...t,needsReview:true}))
for(let n=1;n<=30;n++){
 const media=Array.from({length:n},(_,i)=>({...t.media[i%9],series:null,id:"m"+i}))
 const w=S.create({...t,assets:t.assets.concat(media.map(m=>m.id)),media})
 assert(w.pages.length<=6)
 const ids=w.pages.flatMap(p=>p.photos.map(l=>l.assetId))
 assert.equal(new Set(ids).size,Math.min(10,n))
 w.pages[0].locked=true
 const before=JSON.stringify(w.pages[0])
 S.regenerate(w,media)
 assert.equal(JSON.stringify(w.pages[0]),before)
}
assert.equal(S.create(t).pages[0].photos[0].assetId,"wall")
assert(!S.create(t).pages.some(p=>p.photos.some(l=>l.assetId==="roof")))
assert.equal(S.create(t,"日常").pages[0].photos[0].assetId,"light")
assert(!S.eligible({...t,media:[{...t.media[0],episodeId:"park"}]}).length)
const book=S.create(t)
assert.deepEqual(book.pages.map(p=>p.spread),[0,0,1,1,2,2])
book.pages[1].photos[0].locked=true
book.pages[2].manualStyle=true
S.regenerate(book,S.eligible(t))
assert.deepEqual(book.pages.map(p=>p.spread),[0,0,1,1,3,3])
const solo=S.create({...t,media:t.media.slice(0,1)})
assert.equal(solo.pages[0].spread,undefined)
console.log("Studio rules passed")
