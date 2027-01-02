"use strict";
const $ = id => document.getElementById(id);
const map = $("map"), pins = $("pins"), base = $("base");
const sample = [
  ["鼓楼",116.3896361,39.9401889],["北海公园",116.38306,39.92444],
  ["景山公园",116.39056,39.92361],["故宫",116.39083,39.91583]
].map(([place,x,y],i)=>({place,stopId:"demo"+i,point:[x,y]}));
const details=["钟鼓楼街区 · 古建","琼岛白塔 · 皇家园林","万春亭 · 城市眺望","宫殿建筑 · 博物院"];
let street=false,canUndo=false;
let stops = sample.slice(), pick = null, scope, revision = 0, historyStack = [];
let selected = stops[1].stopId, busy = false, center, zoom, timer, generation=0;
const point = s => {
  if(typeof s!=="string") return null;
  const p=s.split(",").map(Number);
  return p.length===2 && Math.abs(p[0])<=180 && Math.abs(p[1])<85 ? p:null;
};
const project = ([x,y])=>[(x+180)/360,(1-Math.asinh(Math.tan(y*Math.PI/180))/Math.PI)/2];
const world=()=>256*2**zoom;
const rail=()=>map.clientWidth>760?390:0;
let covered=0; // 嵌入应用时，地图下方被面板挡住的像素
function projectHere(p){
  const [x,y]=project(p);
  return [(x-center[0])*world()+map.clientWidth/2,(y-center[1])*world()+map.clientHeight/2];
}
function node(tag,cls,label){
  const el=document.createElement(tag);
  el.className=cls;
  if(label!==undefined) el.textContent=label;
  return el;
}
function status(s,error=false){
  $("status").textContent=s;
  $("status").className=error?"error":"";
}
function fit(){
  const positions=stops.filter(s=>s.point).map(s=>project(s.point));
  if(!positions.length) positions.push(project([116.39,39.92]));
  const xs=positions.map(p=>p[0]),ys=positions.map(p=>p[1]);
  const spread=a=>Math.max(...a)-Math.min(...a);
  const mid=a=>(Math.max(...a)+Math.min(...a))/2;
  center=[mid(xs),mid(ys)];
  const ideal=Math.log2(Math.min(
    Math.max(100,map.clientWidth-rail()-174)/Math.max(1e-8,spread(xs)),
    Math.max(100,map.clientHeight-covered-140)/Math.max(1e-8,spread(ys)))/256);
  zoom=Math.min(17,Math.max(7,pick?Math.floor(ideal):ideal));
  center[0]-=rail()/2/world();
  center[1]+=covered/2/world();
  draw();
}
function magnify(delta,x=(map.clientWidth+rail())/2,y=(map.clientHeight-covered)/2){
  const prior=world();
  zoom=Math.max(7,Math.min(17,zoom+delta));
  center[0]+=(x-map.clientWidth/2)*(1/prior-1/world());
  center[1]+=(y-map.clientHeight/2)*(1/prior-1/world());
  draw();
}
function basemap(){
  const seq=++generation;
  const width=map.clientWidth,height=map.clientHeight;
  const left=center[0]*world()-width/2, top=center[1]*world()-height/2;
  const tiles=[];
  if(pick){
    const w=Math.min(width,1024),h=Math.min(height,1024);
    const x=center[0]*360-180,y=Math.atan(Math.sinh((1-2*center[1])*Math.PI))*180/Math.PI;
    tiles.push(["/api/route/basemap?"+new URLSearchParams({x,y,z:zoom,w,h}),(width-w)/2,(height-h)/2,w,h]);
  }else{
    const z=Math.min(18,Math.round(zoom));
    const size=world()/2**z;
    for(let i=Math.floor(left/size);i<(left+width)/size;i++)
      for(let j=Math.floor(top/size);j<(top+height)/size;j++)
        tiles.push(["https://tile.openstreetmap.org/"+z+"/"+i+"/"+j+".png",i*size-left,j*size-top,size+.45,size+.45]);
  }
  const viewId=()=>JSON.stringify([center[0],center[1],zoom,map.clientWidth,map.clientHeight]);
  const view=viewId();
  if(view===base.dataset.view&&base.dataset.complete==="yes")return;
  const ready=[], initial=!base.children.length;
  let pending=tiles.length, failed=false;
  $("mode").textContent="加载底图…";
  function settled(img){
    if(seq!==generation||view!==viewId())return;
    if(img){
      ready.push(img);
      if(initial)base.append(img);
    }else failed=true;
    if(--pending)return;
    if(ready.length){
      base.replaceChildren(...ready);
      base.style.transform="";
      base.dataset.view=view;
      base.dataset.complete=failed?"no":"yes";
    }
    $("mode").textContent=adding?"轻点地图选位置":failed?"底图未完整加载":pick?"高德 · 路线预览":"虚线为游览顺序";
  }
  if(initial)base.dataset.view=view;
  for(const [url,x,y,w,h] of tiles){
    const img=node("img","");
    img.alt="";
    Object.assign(img.style,{left:x+"px",top:y+"px",width:w+"px",height:h+"px"});
    img.onerror=()=>settled(null);
    img.onload=()=>settled(img);
    img.src=url;
  }
}
function draw(){
  const old=JSON.parse(base.dataset.view||"null");
  if(old){
    const dx=(old[0]-center[0])*world(),dy=(old[1]-center[1])*world();
    base.style.transform="translate("+dx+"px,"+dy+"px) scale("+2**(zoom-old[2])+")";
  }
  clearTimeout(timer);timer=setTimeout(basemap,pick?350:130);
  $("paths").replaceChildren();
  function line(points,dotted){
    if(points.length<2 || points.some(p=>!p)) return;
    const coords=points.map(projectHere).map(p=>p.join(",")).join(" ");
    for(const [color,size] of [["#fffdf8cc",9],["#b4533a",4]]){
      const path=document.createElementNS("http://www.w3.org/2000/svg","polyline");
      for(const [k,v] of Object.entries({points:coords,fill:"none",stroke:color,"stroke-width":size,"stroke-linejoin":"round"}))path.setAttribute(k,v);
      if(dotted&&size<6){path.setAttribute("stroke-dasharray","4 9");path.setAttribute("stroke-linecap","round")}
      $("paths").append(path);
    }
  }
  if(pick){
    for(const leg of pick.map.legs) for(const path of leg.polylines||[])line(path.split(";").map(point),false);
  }else line(stops.map(s=>s.point),true);
  for(const pin of pins.children){
    const [x,y]=projectHere(stops[+pin.dataset.index].point);
    pin.style.left=x+"px";pin.style.top=y+"px";
    pin.classList.toggle("left",x<(map.clientWidth+rail())/2);
  }
}
const middle=i=>i>0&&i<stops.length-1;
const badge=i=>i===0?"起":i===stops.length-1?"终":String(i);
function focusStop(i,fromMap){
  selected=stops[i].stopId;
  for(const el of document.querySelectorAll(".row,.pin"))el.classList.toggle("selected",+el.dataset.index===i);
  if(fromMap) document.querySelector('.row[data-index="'+i+'"]').scrollIntoView({block:"nearest",behavior:"smooth"});
  else if(stops[i].point){center=project(stops[i].point);center[0]-=rail()/2/world();center[1]+=covered/2/world();draw()}
}
function render(reset=false){
  pins.replaceChildren();$("list").replaceChildren();
  const custom=stops.some(s=>!sample.includes(s));
  $("title").textContent=pick?"明日行程":custom?"我的路线草稿":"京城中轴漫步";
  $("summary").textContent=pick?"预计 "+pick.arrival.slice(11,16)+" 抵达 · 步行 "+pick.walkMeters+" 米 · 余量 "+pick.route.slack+" 分钟":
    (custom?"地图草稿":"示例行程")+"　·　"+stops.length+" 个地点　·　未查询路程";
  $("add").hidden=!!pick;
  $("layers").hidden=!!pick;
  base.classList.toggle("soft",!pick&&!street);
  $("edit").hidden=!pick;
  $("undo").disabled=busy||!(pick?canUndo:historyStack.length);
  $("credit").replaceChildren();
  if(!pick){
    const link=node("a","","© OpenStreetMap contributors");link.href="https://www.openstreetmap.org/copyright";link.target="_blank";
    $("credit").append(link);
  }else $("credit").textContent="高德地图 · GCJ-02";
  stops.forEach((s,i)=>{
    const active=selected===s.stopId?" selected":"";
    if(s.point){
      const pin=node("button","pin"+active,badge(i));
      pin.dataset.index=i;
      const label=node("span","",s.place);
      if(sample.includes(s)){
        const thumb=node("img","");thumb.alt="";thumb.src=landscape(sample.indexOf(s));label.prepend(thumb);
      }
      pin.append(label);
      pin.onclick=()=>focusStop(i,true);
      pins.append(pin);
    }
    const leg=pick?.map.legs[i-1];
    if(i){
      const info=node("div","leg",!leg?"":(leg.mode==="walk"?"步行":"交通")+" · "+(leg.minutes??"未知")+" 分钟"+(!leg.polylines?.length?" · 无轨迹":""));
      if(leg?.navigationUri?.startsWith("https://uri.amap.com/")){
        const a=node("a","","导航 ↗");a.href=leg.navigationUri;a.target="_blank";info.append(a);
      }
      $("list").append(info);
    }
    const row=node("div","row"+active);row.dataset.index=i;
    const name=node("button","name",s.place);
    const time=pick?.route.timeline[i-1];
    const meta=[time?.arrival?.slice(11,16),time?.stay?("停留 "+time.stay+" 分钟"):"",s.locked?"必去或预约":"",!s.point?"坐标待核实":""].filter(Boolean);
    if(meta.length)name.append(node("small","",meta.join(" · ")));
    name.onclick=()=>focusStop(i,false);
    row.append(node("div","badge",badge(i)));
    if(sample.includes(s)){
      const thumb=node("img","thumb");thumb.alt="";thumb.src=landscape(sample.indexOf(s));
      name.append(node("small","",details[sample.indexOf(s)]));row.append(thumb);
    }
    row.append(name);
    if(!pick&&!sample.includes(s)){
      const remove=node("button","remove","×");
      remove.setAttribute("aria-label","移除"+s.place);
      remove.onclick=()=>{
        historyStack.push(stops);stops=stops.filter(x=>x!==s);
        selected=stops[1].stopId;render(true);status("已移除 "+s.place);
      };
      row.append(remove);
    }
    if(middle(i)&&stops.length>3){
      for(const [label,d] of [["↑",-1],["↓",1]]){
        const b=node("button","arrow",label);b.disabled=busy||!middle(i+d);
        b.setAttribute("aria-label",s.place+(d<0?"上移":"下移"));b.onclick=()=>move(i,i+d);row.append(b);
      }
      const handle=node("button","handle","⠿");handle.setAttribute("aria-label","拖动"+s.place);row.append(handle);
    }
    $("list").append(row);
  });
  if(reset){base.replaceChildren();base.style.transform="";delete base.dataset.view;delete base.dataset.complete;fit()}else draw();
}
const hint="拖动地图标记或列表手柄，调整游览顺序";
const token=()=>crypto.randomUUID?.()||Date.now()+"-"+Math.random().toString(36).slice(2);
async function send(payload,create=false){
  if(busy)return;
  busy=true;$("plan").disabled=$("undo").disabled=true;
  status("正在核对路线，请稍候…");
  const next=create?{owner:"web-preview",tripId:token()}:scope;
  try{
    const resp=await fetch("/api/route/"+(create?"preview":"edit"),{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({...next,...payload,...(create?{}:{revision,operationId:token()})})});
    const r=await resp.json();
    if(!r.ok)throw Error(r.error);
    const p=r.data.suggestion;
    if(!p?.map || p.map.crs!=="GCJ-02")throw Error("当前条件下没有可显示的路线，请调整时间或地点。");
    stops=p.map.markers.map(m=>({...m,point:point(m.position)}));
    scope=next;revision=r.data.revision;pick=p;canUndo=r.data.canUndo;
    busy=false;
    if(!stops.some(s=>s.stopId===selected))selected=stops[1].stopId;
    render(true);
    const d=r.data.impact;
    status(d?"已调整预览 · 步行变化 "+d.walkMeters+" 米 · 到达时间变化 "+d.arrivalMinutes+" 分钟":hint);
    $("request").value="";
  }catch(e){
    const errors={MISSING_AMAP_WEB_KEY:"服务端尚未配置高德 Web 服务密钥。",SESSION_NOT_FOUND:"会话已结束，请重新规划。",REVISION_CONFLICT:"行程已更新，请重新规划。",INVALID_ORDER:"站序不明确，请核对地点。"};
    status((errors[e.message]||e.message)+" 保留上次显示。",true);
  }finally{busy=false;$("plan").disabled=false;$("undo").disabled=!(pick?canUndo:historyStack.length)}
}
function move(i,j){
  if(busy||i===j||!middle(i)||!middle(j))return;
  const next=stops.slice();next.splice(j,0,next.splice(i,1)[0]);selected=stops[i].stopId;
  if(pick)return send({order:next.slice(1,-1).map(s=>s.stopId)});
  historyStack.push(stops);stops=next;render();status("示例已调整 · "+stops.map(s=>s.place).join(" → "));
}
let drag=null,pan=null,pinch=null,adding=false,locationDraft;
const touches=new Map();
function start(e){
  if(e.button!==0||e.target.closest("#tools,#credit,#layers"))return;
  const el=e.target.closest(".pin,.handle");
  if(el){
    if(busy||drag||touches.size)return;
    const item=el.closest("[data-index]"),i=+item.dataset.index;
    if(!middle(i)||stops.length<=3)return;
    el.setPointerCapture(e.pointerId);
    drag={el,item,i,j:i,id:e.pointerId,x:e.clientX,y:e.clientY};
  }else if(e.currentTarget===map&&!drag){
    map.setPointerCapture(e.pointerId);
    touches.set(e.pointerId,[e.clientX,e.clientY]);
    pan={x:e.clientX,y:e.clientY,c:center.slice(),single:touches.size===1};
    if(touches.size===2)pinch=distance();
  }
}
function distance(){
  const [a,b]=touches.values();return Math.hypot(a[0]-b[0],a[1]-b[1]);
}
function update(e){
  if(drag?.id===e.pointerId){
    const d=drag,dx=e.clientX-d.x,dy=e.clientY-d.y;
    if(!d.moved&&Math.hypot(dx,dy)<6)return;
    d.moved=true;d.item.classList.add("dragging");
    d.item.style.translate=dx+"px "+dy+"px";
    let best=62;d.j=d.i;
    for(const node of document.querySelectorAll(".pin,.row")){
      node.classList.remove("target");
      if(!middle(+node.dataset.index)||+node.dataset.index===d.i)continue;
      const r=node.getBoundingClientRect();
      const gap=Math.hypot(node.classList.contains("row")&&e.clientX>=r.left&&e.clientX<=r.right?0:e.clientX-r.left-r.width/2,e.clientY-r.top-r.height/2);
      if(gap<best){best=gap;d.j=+node.dataset.index;}
    }
    if(d.j!==d.i)document.querySelectorAll('[data-index="'+d.j+'"]').forEach(n=>n.classList.add("target"));
  }else if(touches.has(e.pointerId)){
    touches.set(e.pointerId,[e.clientX,e.clientY]);
    if(touches.size===2){
      const ratio=distance()/pinch;
      if(ratio>1.45||ratio<0.69){magnify(ratio>1?1:-1);pinch=distance()}
    }else if(touches.size===1){
      center=[pan.c[0]-(e.clientX-pan.x)/world(),pan.c[1]-(e.clientY-pan.y)/world()];draw();
    }
  }
}
function end(e){
  if(adding&&pan?.single&&touches.has(e.pointerId)&&e.type==="pointerup"&&
      Math.hypot(e.clientX-pan.x,e.clientY-pan.y)<6){
    const r=map.getBoundingClientRect();
    const xx=center[0]+(e.clientX-r.left-r.width/2)/world();
    const yy=center[1]+(e.clientY-r.top-r.height/2)/world();
    locationDraft=[xx*360-180,Math.atan(Math.sinh((1-2*yy)*Math.PI))*180/Math.PI];
    toggleAdd(false);
    $("pinName").value="";
    $("pinDialog").showModal();
  }
  if(drag?.id===e.pointerId){
    const d=drag;drag=null;
    d.item.style.translate="";d.item.classList.remove("dragging");
    document.querySelectorAll(".target").forEach(n=>n.classList.remove("target"));
    if(e.type==="pointerup"&&d.moved)move(d.i,d.j);
  }
  touches.delete(e.pointerId);
  if(touches.size===1){const [x,y]=touches.values().next().value;pan={x,y,c:center.slice()}}
}
map.onpointerdown=start;$("list").onpointerdown=start;
window.onpointermove=update;window.onpointerup=window.onpointercancel=end;
map.addEventListener("wheel",e=>{
  e.preventDefault();const r=map.getBoundingClientRect();magnify(e.deltaY<0?1:-1,e.clientX-r.left,e.clientY-r.top)
},{passive:false});
$("plus").onclick=()=>magnify(1);$("minus").onclick=()=>magnify(-1);$("fit").onclick=fit;
$("undo").onclick=()=>{
  if(pick)return send({text:"撤销"});
  if(historyStack.length){stops=historyStack.pop();selected=stops[1].stopId;render(true);status(hint)}
};
$("edit").onsubmit=e=>{e.preventDefault();send({text:$("request").value.trim()})};
$("plan").onclick=()=>{toggleAdd(false);$("dialog").showModal()};
function toggleAdd(on){
  adding=on;
  map.classList.toggle("adding",on);
  $("add").textContent=on?"取消选点":"＋ 在图上加一站";
  $("mode").textContent=on?"轻点地图选位置":pick?"高德 · 路线预览":"虚线为游览顺序";
}
$("add").onclick=()=>toggleAdd(!adding);
$("cancelPin").onclick=()=>$("pinDialog").close();
$("pinForm").onsubmit=e=>{
  e.preventDefault();
  const place=$("pinName").value.trim();
  if(!place||!locationDraft||pick)return;
  historyStack.push(stops);
  selected=token();
  stops=[...stops.slice(0,-1),{place,stopId:selected,point:locationDraft},stops.at(-1)];
  $("pinDialog").close();render(true);status("已添加 "+place+" · 仅当前页面可见");
};
$("close").onclick=()=>$("dialog").close();
for(const field of ["first","second"]){
  const menu=$("query").elements[field];
  for(const [k,v] of Object.entries({museum:"博物馆",gallery:"美术馆",park:"公园",bookstore:"书店",cafe:"咖啡馆",tea:"茶馆"}))
    menu.add(new Option(v,k));
  menu.selectedIndex=field==="first"?0:1;
}
$("query").onsubmit=e=>{
  e.preventDefault();
  const {origin,destination,start,deadline,first,second}=Object.fromEntries(new FormData(e.target));
  if(deadline<=start||first===second){alert("请检查起止时间，并选择两个不同类别。");return}
  $("dialog").close();
  send({origin,destination,start,deadline,[first]:"must",[second]:"wish",day:"明天",prefer:"none"},true);
};
$("layers").onclick=()=>{street=!street;$("layers").textContent=street?"◇　简洁图":"◇　街区图";base.classList.toggle("soft",!street)};
const query=new URLSearchParams(location.search), embed=query.has("embed");
document.body.classList.toggle("embed",embed);
document.body.dataset.theme=query.get("theme")||"paper";
// 嵌入应用时面板跟手拖动，松手按速度吸附到高、中、低三档（面板顶部占屏高的比例）。
const detents=[0.08,0.58,0.82], panel=document.querySelector("aside");
let level=1,grip=null;
// 让缩放按钮和版权信息停在面板上沿。
function follow(top){
  document.querySelector("main").style.setProperty("--cover",Math.max(0,panel.clientHeight-top)+"px");
}
function settle(i){
  const changed=i!==level;
  const main=document.querySelector("main");
  main.classList.remove("dragging");main.classList.toggle("full",i===0);
  follow(detents[i]*panel.clientHeight);
  // 全展开时地图几乎看不见，保持上一次的取景。
  if(i!==0){
    covered=map.clientHeight*(1-detents[i]);
    if(changed||!settle.done){settle.done=true;fit()}
  }
  level=i;panel.style.transition="";panel.style.transform="translateY("+detents[i]*100+"%)";
  $("list").style.paddingBottom=detents[i]*100+"%";
  $("sheet").setAttribute("aria-expanded",String(i===0));
}
function gripDown(e){
  if(!embed||e.target.closest("#undo"))return;
  e.currentTarget.setPointerCapture(e.pointerId);
  grip={y:e.clientY,base:detents[level]*panel.clientHeight,last:e.clientY,t:e.timeStamp,v:0,moved:false};
}
function gripMove(e){
  if(!grip)return;
  const low=detents[0]*panel.clientHeight,high=detents[2]*panel.clientHeight;
  let top=grip.base+e.clientY-grip.y;
  if(top<low)top=low-(low-top)*.25;
  if(top>high)top=high+(top-high)*.25;
  grip.v=(e.clientY-grip.last)/Math.max(1,e.timeStamp-grip.t);grip.last=e.clientY;grip.t=e.timeStamp;
  grip.moved=grip.moved||Math.abs(e.clientY-grip.y)>6;
  panel.style.transition="none";panel.style.transform="translateY("+top+"px)";
  const main=document.querySelector("main");
  main.classList.add("dragging");main.classList.remove("full");follow(top);
}
function gripUp(e){
  if(!grip)return;
  const g=grip;grip=null;
  if(!g.moved){settle(e.currentTarget===$("sheet")?(level===0?1:0):level);return}
  const aim=(g.base+e.clientY-g.y+g.v*180)/panel.clientHeight;
  settle(detents.reduce((best,d,i)=>Math.abs(d-aim)<Math.abs(detents[best]-aim)?i:best,0));
}
if(embed){
  for(const el of [$("sheet"),panel.querySelector(".title"),$("summary")]){
    el.onpointerdown=gripDown;el.onpointermove=gripMove;el.onpointerup=el.onpointercancel=gripUp;
  }
  settle(1);
}else $("sheet").onclick=()=>{const open=document.querySelector("main").classList.toggle("expanded");$("sheet").setAttribute("aria-expanded",String(open))};
$("plan-float").onclick=()=>$("plan").onclick();
new ResizeObserver(()=>{
  if(embed){
    follow(detents[level]*panel.clientHeight);
    if(level)covered=map.clientHeight*(1-detents[level]);
  }
  fit();
}).observe(map);
if(location.protocol==="file:"||query.has("offline")){
  $("plan-float").textContent="＋ 地图选点";
  $("plan").textContent="＋ 地图选点";
  $("plan").onclick=()=>toggleAdd(!adding);
}
render(true);status(hint);
