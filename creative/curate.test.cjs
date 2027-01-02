const assert=require("node:assert/strict")
const C=require("./curate")
const row={place:"a",tip:"b",status:"visited",share:true,privateNote:"x"}
assert.deepEqual(C.project([row]),[{place:"a",tip:"b"}])
for(const change of [{share:1},{share:"true"},{share:false},{status:"skipped"},{place:{}},{tip:["x"]}]){
 assert.deepEqual(C.project([{...row,...change}]),[])
}
const pool=Array.from({length:30},(_,i)=>({id:i,episodeId:i,quality:80,
 stats:{bins:[i*18,i*15],light:78+4*i,warm:4*i,detail:20,clip:0}}))
for(let n=1;n<=30;n++){
 const slots=C.select(pool.slice(0,n))
 assert.equal(new Set(slots.map(v=>v.id)).size,n>=9?9:n>=4?4:1)
 slots[0].locked=true
 const regen=C.select(pool.slice(0,n),slots,1)
 assert.equal(regen[0].id,slots[0].id)
}
const pref=C.profile([{tone:1,strength:25,light:78,warm:0},{tone:2,strength:75,light:78,warm:0}])
assert.equal(pref.tone,2)
assert.equal(pref.strength,50)
assert.notEqual(C.select(pool)[4].id,C.select(pool,[],0,pref)[4].id)
assert.equal(C.profile([]),null)
const pixels=new Uint8ClampedArray([120,80,50,255])
const stats=C.measure(pixels,1)
C.grade(pixels,stats,stats,1,0)
assert.deepEqual([...pixels],[120,80,50,255])
C.grade(pixels,stats,stats,3,100)
assert.equal(pixels[0],pixels[2])
assert.equal(pixels[3],255)
console.log("Curation, color, memory and public projection passed")
