// Original miniature landmark illustrations for the Beijing sample.
function landscape(n){
  const palette=[["#ffd59b","#ec9a6b","#a94b3c"],["#b1e0da","#83b9ca","#507762"],["#ffd9a0","#bfc78e","#ba5237"],["#ffd9b2","#e9a168","#b13f31"]][n];
  const [sky,ground,red]=palette;
  function roof(x,y,w,tiles){
    return '<g transform="translate('+x+' '+y+') scale('+w/80+')"><path fill="#673d30" d="M-40 0Q-12 1 0-16Q12 1 40 0L33 5H-33Z"/><path fill="'+tiles+'" d="M-42-4Q-13-2 0-17Q13-2 42-4L32 1H-32Z"/><path fill="none" stroke="#ffe2a1" stroke-width="2" d="M-41-4Q-12-2 0-17Q12-2 41-4"/></g>'
  }
  function hall(x,y,w,h){
    let lines="";
    for(let i=-2;i<=2;i++)lines+='<rect fill="#502e2a" x="'+(x+w*i/6-w/18)+'" y="'+(y+3)+'" width="'+w/9+'" height="'+(h-3)+'"/><path stroke="#edb475" d="M'+(x+w*i/6)+' '+(y+4)+'v'+(h-4)+'"/>';
    return '<rect fill="'+red+'" x="'+(x-w/2)+'" y="'+y+'" width="'+w+'" height="'+h+'"/>'+lines+roof(x,y,w*1.35,n===0?"#416962":"#dc8d28");
  }
  let art="";
  if(n===0)art='<path fill="#b85a42" d="M18 94L25 58H94L101 94Z"/><path fill="#693c30" d="M54 94V79a6 6 0 1 1 12 0V94"/>'+hall(60,44,68,17)+hall(60,29,55,15);
  if(n===1)art='<path fill="#478676" d="M0 81Q14 48 33 53T58 44T80 55T120 80Z"/><path d="M52 60V55H56V49Q42 47 48 34Q53 27 56 27V22H64V27Q69 27 72 34Q78 47 64 49V55H68V60Z" fill="#fffdf2"/><path stroke="#a77930" stroke-width="3" d="M60 6V24M56 14H64M54 19H66"/><path stroke="#fcf6e7" stroke-width="3" d="M10 83H42M47 89H69M85 85H115"/>';
  if(n===2)art='<path fill="#588875" d="M0 73Q58 18 120 73V100H0Z"/>'+hall(61,37,39,17)+roof(61,27,42,"#d28f31")+hall(14,61,25,13)+hall(106,62,23,13);
  if(n===3)art='<path fill="#fff2d9" d="M0 70H120V97H0Z"/><path stroke="#bda28b" stroke-width="3" d="M35 79H85M28 86H92M19 93H101"/>'+hall(60,46,86,24)+roof(60,32,94,"#ed9c2e");
  const svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 96"><path fill="'+sky+'" d="M0 0H120V96H0Z"/><circle cx="92" cy="23" r="14" fill="#fff3ce"/><path fill="'+ground+'" d="M0 63Q32 37 61 54T120 39V96H0Z"/><path stroke="#694e3d" fill="none" stroke-width="1.5" d="M14 21q3-2 6 2q3-6 7-5M25 13q3-1 5 2q2-4 5-4"/>'+art+'<g fill="#25594f"><circle cx="0" cy="77" r="18"/><circle cx="12" cy="92" r="15"/><circle cx="119" cy="82" r="21"/><circle cx="99" cy="96" r="11"/></g></svg>';
  return 'data:image/svg+xml,'+encodeURIComponent(svg);
}
