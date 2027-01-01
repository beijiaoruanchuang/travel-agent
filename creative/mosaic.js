function mosaic(work,images){
 const ids=[...new Set([...work.pages.flatMap(p=>p.photos.map(l=>l.assetId)),...images.keys()])]
 const n=ids.length>=9?3:ids.length>=4?2:1
 const c=canvas(600*n,600*n),g=c.getContext("2d")
 const palette=["#f5d851","#d95434","#a1b87a","#8a8ac4","#79c4b5","#cf6e8e","#419cc2","#d893b4","#edac40"]
 g.fillStyle="#fff";g.fillRect(0,0,c.width,c.height)
 ids.slice(0,n*n).forEach((id,i)=>{
  const img=images.get(id),color=palette[i]
  g.save();g.translate(i%n*600,Math.floor(i/n)*600)
  g.fillStyle=color;g.fillRect(6,6,588,588)
  g.shadowBlur=20;g.shadowColor="#2d180f63";g.shadowOffsetY=12
  g.fillStyle=stock;g.fillRect(63,91,474,418);g.shadowColor="transparent"
  g.save();g.globalAlpha=.48
  impression(g,img,63,91,237,418,"#b7b8ac",color);g.restore()
  if(i%2){
   photo(g,img,300,91,237,418,"cover")
   g.fillStyle=stock;g.fillRect(90,169,183,230)
   photo(g,img,100,181,163,163,"cover")
  }else{
   photo(g,img,300,91,237,259,"cover",1,i+4)
   g.fillStyle=color;g.fillRect(317,379,198,105)
   letter(g,"Nº  0"+(i+1),338,446,43,155,ink,"Georgia,serif")
  }
  g.fillStyle=stock;g.fillRect(77,107,180,44)
  letter(g,"F I E L D    /    0"+(i+1),89,136,17,157)
  g.fillStyle=stock;g.fillRect(78,429,209,57)
  letter(g,work.pages[0].title,89,466,26,184)
  const fold=g.createLinearGradient(281,0,320,0)
  fold.addColorStop(0,"#22130300");fold.addColorStop(.5,"#22130341");fold.addColorStop(1,"#22130300")
  g.fillStyle=fold;g.fillRect(281,91,39,418);g.restore()
 })
 return c
}
