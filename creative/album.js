// Store already compressed JPEGs in a standard, ordered ZIP without extra metadata.
async function albumZip(files){
 const parts=[],directory=[]
 let offset=0
 const table=Array.from({length:256},(_,i)=>{
  let v=i
  for(let j=0;j<8;j++)v=(v>>>1)^((v&1)?0xedb88320:0)
  return v
 })
 const u16=n=>[n&255,n>>>8&255]
 const u32=n=>[...u16(n),...u16(n>>>16)]
 for(const file of files){
  const bytes=new Uint8Array(await file.arrayBuffer())
  const name=new TextEncoder().encode(file.name)
  let crc=0xffffffff
  for(const v of bytes)crc=(crc>>>8)^table[(crc^v)&255]
  const fields=[...u16(20),...u16(0),...u16(0),...u16(0),...u16(33),
   ...u32(~crc),...u32(bytes.length),...u32(bytes.length),...u16(name.length),...u16(0)]
  const header=Uint8Array.from([...u32(0x04034b50),...fields,...name])
  parts.push(header,bytes)
  directory.push(...u32(0x02014b50),...u16(20),...fields,...u16(0),...u16(0),...u16(0),
   ...u32(0),...u32(offset),...name)
  offset+=header.length+bytes.length
 }
 const end=[...u32(0x06054b50),...u32(0),...u16(files.length),...u16(files.length),
  ...u32(directory.length),...u32(offset),...u16(0)]
 return new Blob([...parts,Uint8Array.from(directory),Uint8Array.from(end)],{type:"application/zip"})
}
