const trip = {
 version:1,tripId:"bj-two-days",revision:1,city:"北京",date:"2026.05.16 — 05.17",
 title:"北京，慢一点", wish:"下次，想去北海划船。",
 assets:["wall","light","hill","girls","door","street","shop","roof","cups","memo","ticket"],
 episodes:[
  ["palace","故宫","wall","09:10",true,"沿着红墙慢慢走，留意树影。"],
  ["park","北海","ticket","12:00",false,"","skipped"],
  ["cafe","什刹海","light","14:30",false,""],
  ["view","景山","hill","17:40",true,"傍晚登高看屋顶。"],
  ["lane","国子监街","street","次日 09:30",true,"树荫下适合散步。"],
  ["market","五道营","shop","次日 11:20",false,""],
  ["note","返程","memo","次日 16:00",false,""]
 ].map(([episodeId,place,assetId,time,share,tip,status="visited"])=>({episodeId,place,assetId,time,share,tip,status})),
 quote:{episodeId:"cafe",source:"语音转写 01",text:"什么也没做，就坐在窗边聊天。"},
 media:[
  ["wall","palace","红墙树影","建筑",98],["light","cafe","窗边的光","日常",96],
  ["hill","view","落日下的故宫","远景",93],["girls","palace","红墙下的我们","人物",97],
  ["door","palace","铜钉","细节",90],["street","lane","树下单车","街景",94],
  ["shop","market","午后小店","街景",91],["roof","palace","檐角","建筑",89],
  ["cups","cafe","两杯咖啡","日常",88]
 ].map(([id,episodeId,label,tag,quality],tile)=>({id,episodeId,label,tag,quality,tile,kind:"photo",available:true}))
}
trip.media[0].series=trip.media[7].series="palace-eaves"
if(typeof module!=="undefined")module.exports=trip
