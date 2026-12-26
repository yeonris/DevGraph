"use strict";
const KO={about:"프로젝트 설정",name:"이름",place:"위치",objectives:"목표",rules:"규칙",rulesHint:"모든 작업 지시에 들어갑니다.",documents:"참고 문서",documentsHint:"모든 작업에서 먼저 읽습니다.",changed:"설정 변경 이력",howto:"설정 바꾸기",howtoHint:"CLI나 데스크톱 대화에서 AI에게 바꿔 달라고 하거나, 아래 명령을 직접 실행하세요. 진행 중인 작업이 없을 때만 바꿀 수 있습니다.",addProject:"다른 프로젝트는 그 폴더에서 dev-task init 또는 dev-task view를 한 번 실행하면 여기에 추가됩니다.",switchProject:"프로젝트 바꾸기",
graph:"그래프",flow:"순서도",step:n=>`${n}단계`,find:"빠른 전환 (Ctrl+O)",theme:"밝기 전환",left:"왼쪽 패널",right:"오른쪽 패널",fit:"전체 보기",zoomIn:"확대",zoomOut:"축소",settings:"그래프 설정",
filters:"필터",search:"작업 검색…",tree:"계층 연결",requires:"선행 조건 연결",local:"로컬 그래프 (선택 주변만)",depth:"깊이",groups:"그룹",display:"표시",arrows:"화살표",fade:"글자가 나타나는 배율",size:"노드 크기",width:"선 굵기",
forces:"힘",center:"중심으로 모으기",repel:"밀어내기",pull:"연결 당기기",distance:"연결 거리",reset:"기본값으로 되돌리기",
open:"대기",in_progress:"진행 중",verified:"완료",implemented:"구현됨 (미검증)",failed:"실패",blocked:"막힘",
connected:"실시간 연결됨",lost:"연결 끊김 · 다시 연결 중",updated:"갱신",done:"완료",next:"다음",live:"진행 중",projects:"프로젝트",none:"없음",
status:"상태",objective:"목표",parent:"상위",needs:"선행 작업",waiting:"기다리는 중",neededBy:"뒤따르는 작업",summary:"요약",goal:"할 일",acceptance:"완료 기준",files:"수정 가능한 파일",steps:"순서",exclude:"하지 않을 일",evidence:"증거",history:"이력",
mission:"목적",progress:"진행률",working:"지금 진행 중",changes:"이번 작업에서 바뀐 파일",noChanges:"아직 바뀐 파일이 없습니다.",outside:"허용 범위 밖",supervised:"자동 실행 중",branch:"브랜치",focus:"집중 작업",nextTask:"다음 작업",noNext:"시작할 수 있는 작업이 없습니다. 막힌 작업을 확인하세요.",allDone:"모든 작업이 완료됐습니다.",
not_initialized:"아직 그래프가 없습니다. dev-task init을 실행하면 자동으로 나타납니다.",invalid:"그래프를 읽을 수 없어 마지막 정상 상태를 보여 줍니다: ",noProjects:"표시할 프로젝트가 없습니다.",noContract:"작업 계약이 없습니다.",placeholder:"작업 또는 프로젝트 이름…",noMatch:"결과가 없습니다."};
const EN={about:"Project settings",name:"Name",place:"Location",objectives:"Objectives",rules:"Rules",rulesHint:"Included in every task directive.",documents:"Reference documents",documentsHint:"Read before every task.",changed:"Settings history",howto:"Change settings",howtoHint:"Ask your AI agent in the CLI or desktop app, or run this command yourself. Only possible while no task is active.",addProject:"To add another project, run dev-task init or dev-task view once in its folder.",switchProject:"Switch project",
graph:"Graph",flow:"Flow",step:n=>`Step ${n}`,find:"Quick switcher (Ctrl+O)",theme:"Toggle light/dark",left:"Left sidebar",right:"Right sidebar",fit:"Fit graph",zoomIn:"Zoom in",zoomOut:"Zoom out",settings:"Graph settings",
filters:"Filters",search:"Search tasks…",tree:"Hierarchy links",requires:"Prerequisite links",local:"Local graph (around selection)",depth:"Depth",groups:"Groups",display:"Display",arrows:"Arrows",fade:"Text fade threshold",size:"Node size",width:"Link thickness",
forces:"Forces",center:"Center force",repel:"Repel force",pull:"Link force",distance:"Link distance",reset:"Restore default settings",
open:"Open",in_progress:"In progress",verified:"Verified",implemented:"Implemented, not verified",failed:"Failed",blocked:"Blocked",
connected:"Live",lost:"Disconnected, retrying",updated:"updated",done:"verified",next:"Next",live:"Active",projects:"Projects",none:"None",
status:"Status",objective:"Objective",parent:"Parent",needs:"Requires",waiting:"Waiting for",neededBy:"Required by",summary:"Summary",goal:"Goal",acceptance:"Acceptance criteria",files:"Allowed files",steps:"Steps",exclude:"Exclusions",evidence:"Evidence",history:"History",
mission:"Mission",progress:"Progress",working:"In progress now",changes:"Files changed in this task",noChanges:"No files changed yet.",outside:"outside scope",supervised:"Supervisor running",branch:"Branch",focus:"Focus",nextTask:"Next task",noNext:"No task can start. Check blocked tasks.",allDone:"All tasks are verified.",
not_initialized:"No graph yet. It appears here as soon as you run dev-task init.",invalid:"The graph cannot be read; showing the last valid state: ",noProjects:"No projects to show.",noContract:"No contract.",placeholder:"Task or project name…",noMatch:"No results."};
const ko=(new URLSearchParams(location.search).get("lang")||navigator.language).startsWith("ko");
const T=ko?KO:EN;document.documentElement.lang=ko?"ko":"en";
const STATES=["open","in_progress","verified","implemented","failed","blocked"];
const ICONS={graph:"M7 7l10 4M7 7l3 11M10 18l7-7M9 6a3 3 0 11-6 0 3 3 0 016 0zM21 11a2.5 2.5 0 11-5 0 2.5 2.5 0 015 0zM12.5 19a2.5 2.5 0 11-5 0 2.5 2.5 0 015 0z",
search:"M18 11a7 7 0 11-14 0 7 7 0 0114 0zM21 21l-5-5",theme:"M12 3a9 9 0 109 9 7 7 0 01-9-9z",left:"M4 4h16v16H4zM9 4v16",right:"M4 4h16v16H4zM15 4v16",
settings:"M4 7h9M17 7h3M4 17h3M11 17h9M17 7a2 2 0 11-4 0 2 2 0 014 0zM11 17a2 2 0 11-4 0 2 2 0 014 0z",fit:"M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5",plus:"M12 5v14M5 12h14",minus:"M5 12h14",down:"M6 9l6 6 6-6",about:"M6 3h9l4 4v14H6zM15 3v4h4M9 12h7M9 16h7",updown:"M7 15l5 5 5-5M7 9l5-5 5 5"};
const $=id=>document.getElementById(id);
function h(tag,props={},...kids){
  const e=document.createElement(tag);
  for(const [k,v] of Object.entries(props)){
    if(v==null)continue;
    if(k==="color")e.style.setProperty("--c",`var(--${v})`);
    else if(k.startsWith("on"))e[k]=v;
    else if(k in e&&k!=="role")e[k]=v;
    else e.setAttribute(k,v);
  }
  e.append(...kids.flat().filter(x=>x!=null&&x!==false));return e;
}
function icon(name){
  const s=document.createElementNS("http://www.w3.org/2000/svg","svg"),p=document.createElementNS(s.namespaceURI,"path");
  s.setAttribute("viewBox","0 0 24 24");s.setAttribute("class","i");s.setAttribute("aria-hidden","true");p.setAttribute("d",ICONS[name]);s.append(p);return s;
}
const iconButton=(name,label,onclick,cls="")=>h("button",{type:"button",className:"icon "+cls,title:label,"aria-label":label,onclick},icon(name));
const store={get(k,d){try{return JSON.parse(localStorage.getItem("dtg."+k))??d}catch{return d}},set(k,v){try{localStorage.setItem("dtg."+k,JSON.stringify(v))}catch{}}};

// ---------- State ----------
const DEFAULTS={mode:"graph",tree:true,requires:true,local:false,depth:1,hidden:[],arrows:true,fade:.6,size:1,width:1,center:.4,repel:10,pull:.5,distance:95};
let cfg={...DEFAULTS,...store.get("settings",{})},query="";
let projects=[],current=null,data=null,tasks=new Map(),selected=null,about=false,loadedVersion=null,online=false,updatedAt=null;
const folded=new Set(store.get("folded",[]));
const parts=id=>id.replace("P","").split(".").map(Number);
const byNumber=(a,b)=>{const x=parts(a.id),y=parts(b.id);for(let i=0;i<Math.max(x.length,y.length);i++)if(x[i]!==y[i])return(x[i]??-1)-(y[i]??-1);return 0};
const stateOf=t=>data.active?.node===t.id?"in_progress":t.status;

// ---------- Graph ----------
const canvas=$("graph"),ctx=canvas.getContext("2d");
let nodes=[],links=[],shown=[],shownLinks=[],byId=new Map(),near=new Map();
let view={x:0,y:0,z:1},auto=true,overview=false,unsettled=true,lanes=[],steps=0,alpha=0,hover=null,drag=null,W=0,H=0,frame=0,colors={};
const calm=matchMedia("(prefers-reduced-motion:reduce)");
const hash=s=>{let v=2166136261;for(const c of s)v=Math.imul(v^c.codePointAt(0),16777619);return(v>>>0)/4294967296};

function buildGraph(fresh){
  const old=fresh?new Map():byId;byId=new Map();links=[];
  const add=(id,kind,label,state)=>{
    const was=old.get(id),up=byId.get(id.includes(".")?id.slice(0,id.lastIndexOf(".")):"");
    const a=hash(id)*Math.PI*2,n={id,kind,label,state,degree:0,shade:1,flash:0,
      x:was?.x??(up?.x??0)+Math.cos(a)*70,y:was?.y??(up?.y??0)+Math.sin(a)*70,vx:0,vy:0};
    if(was&&was.state!==state)n.flash=1;
    if(!was&&!fresh)n.flash=1;
    byId.set(id,n);return n;
  };
  const link=(a,b,type)=>{a=byId.get(a);b=byId.get(b);if(a&&b){links.push({a,b,type});a.degree++;b.degree++}};
  if(data){
    add("","project",data.name);
    for(const o of data.objectives){add(o.id,"objective",o.title);link("",o.id,"tree")}
    for(const t of [...tasks.values()].sort((a,b)=>a.id.length-b.id.length||(a.id<b.id?-1:1))){add(t.id,"task",t.title,stateOf(t));link(t.parent,t.id,"tree")}
    for(const t of tasks.values())for(const r of t.requires)link(r,t.id,"requires");
  }
  nodes=[...byId.values()];
  for(const n of nodes)n.r=n.kind==="project"?15:n.kind==="objective"?10:5.5+Math.sqrt(n.degree)*1.3;
  const changed=nodes.length!==old.size||nodes.some(n=>!old.has(n.id));
  if(fresh||changed)unsettled=true;
  filterGraph(fresh||changed?1:0);
}
function matches(t){const q=query.trim().toLowerCase();return!q||[t.id,t.title,t.summary,...(t.contract?.paths??[])].some(s=>s.toLowerCase().includes(q))}
function filterGraph(heat=.5){
  const on=new Set(),flow=cfg.mode==="flow";
  for(const n of nodes)if((n.kind!=="task"&&!flow)||n.kind==="task"&&!cfg.hidden.includes(n.state)&&matches(tasks.get(n.id)))on.add(n);
  if(query.trim())for(const n of [...on])if(n.kind==="objective"&&![...on].some(x=>x.kind==="task"&&x.id.startsWith(n.id+".")))on.delete(n);
  const usable=links.filter(l=>(flow?l.type==="requires":cfg[l.type])&&on.has(l.a)&&on.has(l.b));
  if(cfg.local&&selected&&byId.has(selected)){
    let ring=new Set([byId.get(selected)]);const keep=new Set(ring);
    for(let i=0;i<cfg.depth;i++){const more=new Set();for(const l of usable){if(ring.has(l.a)&&!keep.has(l.b))more.add(l.b);if(ring.has(l.b)&&!keep.has(l.a))more.add(l.a)}more.forEach(n=>keep.add(n));ring=more}
    for(const n of [...on])if(!keep.has(n))on.delete(n);
  }
  shown=[...on];shownLinks=usable.filter(l=>on.has(l.a)&&on.has(l.b));near=new Map(shown.map(n=>[n,new Set([n])]));
  for(const l of shownLinks){near.get(l.a).add(l.b);near.get(l.b).add(l.a)}
  if(hover&&!on.has(hover))hover=null;
  if(flow){alpha=0;layoutFlow();if(heat>=1&&auto)fit(true,overview);wake();return}
  if(unsettled){heat=1;unsettled=false}
  if(heat>=1){alpha=1;for(let i=0;i<(calm.matches?400:140);i++)tick();if(calm.matches)alpha=0;if(auto)fit(true)}
  else if(heat)alpha=Math.max(alpha,heat);
  wake();
}
// ---------- Flow layout ----------
// Columns are dependency steps and lanes are objectives. Rows line up across a lane, so the
// gaps between rows and columns are always free and links never run behind a block.
const BLOCK={w:180,h:70,gapX:46,gapY:26,label:32};
/** Order of work: finished tasks as they happened, then the active one, then what the engine picks next. */
function sequence(){
  const finished=new Map();for(const e of data.events)if(e.to==="verified")finished.set(e.node,e.seq);
  const all=[...tasks.values()].sort(byNumber),order=new Map(),take=t=>order.set(t.id,order.size+1);
  all.filter(t=>t.status==="verified").sort((a,b)=>(finished.get(a.id)??0)-(finished.get(b.id)??0)).forEach(take);
  if(data.active&&tasks.has(data.active.node)&&!order.has(data.active.node))take(tasks.get(data.active.node));
  for(let left=all.filter(t=>!order.has(t.id));left.length;left=left.filter(t=>!order.has(t.id))){
    const ready=left.filter(t=>t.requires.every(r=>order.has(r)));take(ready.find(t=>t.id===data.focus?.node)??ready[0]??left[0]);
  }
  return order;
}
function layoutFlow(){
  lanes=[];steps=0;if(!data)return;
  const depth=new Map(),deep=t=>{if(!depth.has(t.id)){depth.set(t.id,0);depth.set(t.id,Math.max(-1,...t.requires.map(r=>deep(tasks.get(r))))+1)}return depth.get(t.id)};
  const order=sequence();for(const n of shown)n.depth=deep(tasks.get(n.id));
  const columns=[...new Set(shown.map(n=>n.depth))].sort((a,b)=>a-b);steps=columns.length;
  let y=0;
  for(const o of data.objectives){
    const own=shown.filter(n=>n.id.startsWith(o.id+"."));if(!own.length)continue;
    const taken=new Set();let rows=0;
    for(const n of own){n.col=columns.indexOf(n.depth);n.order=order.get(n.id)}
    own.sort((a,b)=>a.col-b.col||a.order-b.order);
    for(const n of own){
      const before=tasks.get(n.id).requires.map(r=>byId.get(r)).filter(r=>own.includes(r)&&r.row!=null&&r.col<n.col).map(r=>r.row);
      const wish=before.length?Math.round(before.reduce((a,b)=>a+b)/before.length):0;let row=wish;
      for(let d=0;taken.has(n.col+":"+row);d++){row=wish+d;if(taken.has(n.col+":"+row)&&wish-d>=0)row=wish-d}
      taken.add(n.col+":"+row);n.row=row;rows=Math.max(rows,row+1);
    }
    for(const n of own){n.fx=n.col*(BLOCK.w+BLOCK.gapX)+BLOCK.w/2;n.fy=y+BLOCK.label+BLOCK.gapY+n.row*(BLOCK.h+BLOCK.gapY)+BLOCK.h/2}
    const height=BLOCK.label+rows*(BLOCK.h+BLOCK.gapY)+BLOCK.gapY,tasksHere=[...tasks.values()].filter(t=>t.id.startsWith(o.id+"."));
    lanes.push({y,height,title:o.title,count:`${tasksHere.filter(t=>t.status==="verified").length}/${tasksHere.length}`});y+=height+12;
  }
}
const place=n=>cfg.mode==="flow"?{x:n.fx,y:n.fy}:n;
function flowTarget(){
  if(!lanes.length)return{x:0,y:0,z:1};
  const w=steps*(BLOCK.w+BLOCK.gapX)-BLOCK.gapX+48,last=lanes.at(-1),top=-40,height=last.y+last.height-top,z=Math.min(1.2,(W-72)/w,(H-100)/height);
  if(overview||z>=.62)return{x:-(w/2-24)*z-20,y:-(top+height/2)*z+4,z};
  // Too long to read at once: show the current part instead, without scrolling past the edges.
  const now=byId.get(data.active?.node??data.next),n=shown.includes(now)?now:shown[0],zoom=.85;
  const clamp=(v,size,room)=>size<=room?size/2:Math.max(room/2,Math.min(size-room/2,v));
  return{x:-(clamp(n.fx+24,w,(W-72)/zoom)-24)*zoom-20,y:-(clamp(n.fy-top,height,(H-100)/zoom)+top)*zoom+4,z:zoom};
}
function chain(n){
  const all=new Set([n]);
  for(const [from,to] of[["a","b"],["b","a"]])for(let ring=[n];ring.length;)ring=shownLinks.filter(l=>ring.includes(l[from])&&!all.has(l[to])).map(l=>(all.add(l[to]),l[to]));
  return all;
}
function fitText(s,width){if(ctx.measureText(s).width<=width)return s;while(s&&ctx.measureText(s+"…").width>width)s=s.slice(0,-1);return s.trimEnd()+"…"}
function twoLines(s,width){
  if(ctx.measureText(s).width<=width)return[s];
  let cut=s.length;while(cut>1&&ctx.measureText(s.slice(0,cut)).width>width)cut--;
  const space=s.lastIndexOf(" ",cut);if(space>cut*.4)cut=space;
  return[s.slice(0,cut).trimEnd(),fitText(s.slice(cut).trimStart(),width)];
}
function drawFlow(focus){
  const {w,h:high,gapX,gapY,label}=BLOCK,z=view.z,wide=steps*(w+gapX)-gapX+48;let moving=false;
  ctx.textBaseline="middle";
  for(const lane of lanes){ctx.globalAlpha=1;ctx.fillStyle=colors.side;ctx.strokeStyle=colors.border;ctx.lineWidth=1;ctx.beginPath();ctx.roundRect(-24,lane.y,wide,lane.height,10);ctx.fill();ctx.stroke()}
  ctx.textAlign="center";ctx.fillStyle=colors.muted;ctx.font=`13px ${colors.font}`;
  for(let i=0;i<steps;i++)ctx.fillText(T.step(i+1),i*(w+gapX)+w/2,-16);
  const paths=shownLinks.map(l=>({l,lit:!!focus&&focus.has(l.a)&&focus.has(l.b)})).sort((a,b)=>a.lit-b.lit);
  for(const {l:{a,b},lit} of paths){
    const x1=a.fx+w/2,x2=b.fx-w/2-3,out=x1+8+a.row%4*5,done=a.state==="verified";
    const points=b.col-a.col===1?[[x1,a.fy],[out,a.fy],[out,b.fy],[x2,b.fy]]:
      (lift=>[[x1,a.fy],[out,a.fy],[out,lift],[x2-10,lift],[x2-10,b.fy],[x2,b.fy]])(b.fy-high/2-gapY/2+(a.row%3-1)*4);
    ctx.globalAlpha=focus&&!lit?.12:1;ctx.strokeStyle=ctx.fillStyle=lit?colors.accent:done?colors.verified:colors.muted;ctx.lineWidth=(lit?2:1.4)*cfg.width;
    ctx.beginPath();ctx.moveTo(...points[0]);
    for(let i=1;i<points.length-1;i++){const [px,py]=points[i-1],[x,y]=points[i],[nx,ny]=points[i+1];ctx.arcTo(x,y,nx,ny,Math.min(7,Math.hypot(x-px,y-py)/2,Math.hypot(nx-x,ny-y)/2))}
    ctx.lineTo(...points.at(-1));ctx.stroke();
    if(cfg.arrows){ctx.beginPath();ctx.moveTo(x2+3,b.fy);ctx.lineTo(x2-5,b.fy-4.5);ctx.lineTo(x2-5,b.fy+4.5);ctx.fill()}
  }
  ctx.globalAlpha=1;ctx.textAlign="left";
  const left=Math.min(Math.max(-10,(12-W/2-view.x)/z),wide-150);  // keep objective names in view while scrolling
  for(const lane of lanes){
    ctx.font=`600 15px ${colors.font}`;ctx.strokeStyle=colors.side;ctx.lineWidth=5;const title=fitText(lane.title,wide-90-left),size=ctx.measureText(title).width;
    ctx.strokeText(title,left,lane.y+label/2+3);ctx.fillStyle=colors.text;ctx.fillText(title,left,lane.y+label/2+3);
    ctx.font=`13px ${colors.font}`;ctx.strokeText(lane.count,left+size+10,lane.y+label/2+3);ctx.fillStyle=colors.muted;ctx.fillText(lane.count,left+size+10,lane.y+label/2+3);
  }
  const now=performance.now();
  for(const n of shown){
    const x=n.fx-w/2,y=n.fy-high/2,c=colors[n.state],live=n.state==="in_progress",next=n.id===data.next&&!live;
    const outline=(grow,color,alpha,line)=>{ctx.globalAlpha=alpha*n.shade;ctx.strokeStyle=color;ctx.lineWidth=line;ctx.beginPath();ctx.roundRect(x-grow,y-grow,w+grow*2,high+grow*2,8+grow);ctx.stroke()};
    ctx.globalAlpha=1;ctx.fillStyle=colors.bg;ctx.beginPath();ctx.roundRect(x,y,w,high,8);ctx.fill();
    ctx.save();ctx.clip();ctx.globalAlpha=n.shade*(live?.16:.08);ctx.fillStyle=c;ctx.fillRect(x,y,w,high);ctx.globalAlpha=n.shade;ctx.fillRect(x,y,5,high);ctx.restore();
    outline(0,n===hover?colors.text:next?colors.accent:c,next||live||n===hover?1:.55,next||live?2:1.2);
    if(n.id===selected)outline(3.5,colors.text,1,2);
    if(live){const p=calm.matches?.3:now/1500%1;outline(3+p*9,c,1-p,2);if(!calm.matches)moving=true}
    if(n.flash)outline((1-n.flash)*26,c,n.flash,3);
    ctx.globalAlpha=n.shade;ctx.textAlign="left";ctx.font=`12px ${colors.font}`;ctx.fillStyle=colors.muted;
    const tag=`${n.order} · ${n.id}`,used=ctx.measureText(tag).width;ctx.fillText(tag,x+14,y+16);
    ctx.textAlign="right";ctx.font=`600 12px ${colors.font}`;ctx.fillStyle=next?colors.accent:c;ctx.fillText(fitText(next?`${T.next} · ${T[n.state]}`:T[n.state],w-used-34),x+w-10,y+16);
    ctx.textAlign="left";ctx.font=`600 15px ${colors.font}`;ctx.fillStyle=colors.text;const lines=twoLines(n.label,w-26);
    lines.forEach((s,i)=>ctx.fillText(s,x+14,y+(lines.length===1?45:37+i*18)));
  }
  return moving;
}
function tick(){
  for(const n of shown){n.vx-=n.x*cfg.center*.05*alpha;n.vy-=n.y*cfg.center*.05*alpha}
  const push=cfg.repel*75*alpha;
  for(let i=0;i<shown.length;i++)for(let j=i+1;j<shown.length;j++){
    const a=shown[i],b=shown[j];let dx=a.x-b.x,dy=a.y-b.y;if(!dx&&!dy){dx=hash(a.id)-.5;dy=hash(b.id)-.5}
    const f=push/Math.max(dx*dx+dy*dy,120);a.vx+=dx*f;a.vy+=dy*f;b.vx-=dx*f;b.vy-=dy*f;
  }
  for(const {a,b,type} of shownLinks){
    const dx=b.x-a.x,dy=b.y-a.y,d=Math.hypot(dx,dy)||1,f=(d-cfg.distance*(type==="tree"?1:1.25))/d*cfg.pull*(type==="tree"?.5:.2)*alpha;
    a.vx+=dx*f;a.vy+=dy*f;b.vx-=dx*f;b.vy-=dy*f;
  }
  for(const n of shown){if(n===drag?.node){n.vx=n.vy=0;continue}n.vx*=.6;n.vy*=.6;n.x+=n.vx;n.y+=n.vy}
  alpha*=.985;if(alpha<.004)alpha=0;
}
function target(){
  if(cfg.mode==="flow")return flowTarget();
  if(!shown.length)return{x:0,y:0,z:1};
  let x0=1/0,x1=-1/0,y0=1/0,y1=-1/0;for(const n of shown){x0=Math.min(x0,n.x);x1=Math.max(x1,n.x);y0=Math.min(y0,n.y);y1=Math.max(y1,n.y)}
  const z=Math.max(.15,Math.min(1.5,(W-Math.min(190,W*.25))/(x1-x0+1),(H-Math.min(150,H*.25))/(y1-y0+1)));return{x:-(x0+x1)/2*z,y:-(y0+y1)/2*z,z};
}
function fit(now,whole=true){auto=true;overview=whole;if(now)view=target();wake()}
function zoom(k,px=W/2,py=H/2){auto=false;const z=Math.max(.1,Math.min(6,view.z*k)),f=z/view.z;view={x:(view.x-px+W/2)*f+px-W/2,y:(view.y-py+H/2)*f+py-H/2,z};wake()}
function wake(){if(!frame&&W)frame=requestAnimationFrame(draw)}
function draw(){
  frame=0;if(alpha)tick();
  let moving=alpha>0||!!drag;
  if(auto){const t=target();for(const k of["x","y","z"]){const d=t[k]-view[k];if(Math.abs(d)>(k==="z"?.001:.3)){view[k]+=d*(calm.matches?1:.18);moving=true}}}
  const ease=calm.matches?1:.2,focus=!hover?null:cfg.mode==="flow"?chain(hover):near.get(hover);
  for(const n of shown){const to=!focus||focus.has(n)?1:.16;if(Math.abs(to-n.shade)>.01){n.shade+=(to-n.shade)*ease;moving=true}else n.shade=to;
    if(n.flash>0){n.flash=calm.matches?0:Math.max(0,n.flash-.012);moving=true}}
  const ratio=devicePixelRatio||1,z=view.z;
  ctx.setTransform(ratio,0,0,ratio,0,0);ctx.clearRect(0,0,W,H);ctx.translate(W/2+view.x,H/2+view.y);ctx.scale(z,z);
  if(cfg.mode==="flow"){if(drawFlow(focus)||moving)wake();ctx.globalAlpha=1;return}
  for(const l of shownLinks){
    const lit=hover&&(l.a===hover||l.b===hover),dep=l.type==="requires";
    ctx.globalAlpha=lit?1:Math.min(l.a.shade,l.b.shade)*(dep?.75:1);ctx.strokeStyle=ctx.fillStyle=lit?colors.accent:dep?colors.muted:colors.line;
    ctx.lineWidth=cfg.width*(dep?1.3:1.1)/Math.min(1,Math.sqrt(z));
    const dx=l.b.x-l.a.x,dy=l.b.y-l.a.y,d=Math.hypot(dx,dy)||1,end=l.b.r*cfg.size+3,ex=l.b.x-dx/d*end,ey=l.b.y-dy/d*end;
    ctx.beginPath();ctx.moveTo(l.a.x,l.a.y);ctx.lineTo(dep?ex:l.b.x,dep?ey:l.b.y);ctx.stroke();
    if(dep&&cfg.arrows){const s=6*Math.sqrt(cfg.width);ctx.beginPath();ctx.moveTo(ex,ey);ctx.lineTo(ex-dx/d*s-dy/d*s*.55,ey-dy/d*s+dx/d*s*.55);ctx.lineTo(ex-dx/d*s+dy/d*s*.55,ey-dy/d*s-dx/d*s*.55);ctx.fill()}
  }
  const now=performance.now();
  for(const n of shown){
    const r=n.r*cfg.size,c=n.kind==="task"?colors[n.state]:n.kind==="project"?colors.accent:colors.text;
    ctx.globalAlpha=n.shade;ctx.fillStyle=c;ctx.beginPath();ctx.arc(n.x,n.y,r,0,7);ctx.fill();
    const ring=(size,color,a,w=1.6)=>{ctx.globalAlpha=a*n.shade;ctx.strokeStyle=color;ctx.lineWidth=w/z;ctx.beginPath();ctx.arc(n.x,n.y,size,0,7);ctx.stroke()};
    if(n.id===data.next&&n.state!=="in_progress")ring(r+4/z,colors.accent,1);
    if(n.state==="in_progress"){if(calm.matches)ring(r+5/z,c,1);else{const p=now/1500%1;ring(r+(3+p*16)/z,c,1-p,2);moving=true}}
    if(n.flash)ring(r+(1-n.flash)*42/z,c,n.flash,3);
    if(n.id===selected)ring(r+3/z,colors.text,1,2);
  }
  const text=Math.max(0,Math.min(1,(z-cfg.fade)/.25));ctx.textAlign="center";ctx.textBaseline="top";
  for(const n of shown){
    const strong=n===hover||n.id===selected||n.state==="in_progress",a=strong||n.kind!=="task"?1:Math.max(text,focus?.has(n)?1:0);if(!a)continue;
    ctx.globalAlpha=a*n.shade;ctx.fillStyle=strong||n.kind!=="task"?colors.text:colors.muted;ctx.font=`${n.kind==="task"?"":"600 "}${(n.kind==="task"?12:13)/z}px ${colors.font}`;
    const label=strong||n.label.length<=26?n.label:n.label.slice(0,25)+"…";
    ctx.strokeStyle=colors.bg;ctx.lineWidth=3.5/z;ctx.lineJoin="round";const y=n.y+n.r*cfg.size+6/z;ctx.strokeText(label,n.x,y);ctx.fillText(label,n.x,y);
  }
  ctx.globalAlpha=1;if(moving)wake();
}
function palette(){const s=getComputedStyle(document.documentElement);for(const k of["bg","side","line","text","muted","accent",...STATES])colors[k]=s.getPropertyValue("--"+k).trim();colors.border=colors.line;colors.line=document.documentElement.dataset.theme==="dark"?"#4a4a4a":"#c9c9c9";colors.font=getComputedStyle(document.body).fontFamily;wake()}
function at(e){const b=canvas.getBoundingClientRect(),px=e.clientX-b.left,py=e.clientY-b.top,x=(px-W/2-view.x)/view.z,y=(py-H/2-view.y)/view.z;
  if(cfg.mode==="flow")return{px,py,x,y,node:shown.find(n=>Math.abs(n.fx-x)<=BLOCK.w/2&&Math.abs(n.fy-y)<=BLOCK.h/2)??null};
  let best=null,d=1/0;for(const n of shown){const v=Math.hypot(n.x-x,n.y-y)-n.r*cfg.size;if(v<8/view.z&&v<d){d=v;best=n}}return{px,py,x,y,node:best}}
canvas.onpointerdown=e=>{if(e.button)return;const p=at(e);canvas.setPointerCapture(e.pointerId);drag={...p,moved:false,view:{...view}};canvas.classList.add("drag")};
canvas.onpointermove=e=>{const p=at(e);
  if(!drag){if(p.node!==hover){hover=p.node;canvas.classList.toggle("point",!!hover);wake()}return}
  if(!drag.moved&&Math.hypot(p.px-drag.px,p.py-drag.py)<4)return;drag.moved=true;
  if(drag.node&&cfg.mode==="graph"){drag.node.x=p.x;drag.node.y=p.y;alpha=Math.max(alpha,.3);auto=false}else{auto=false;view.x=drag.view.x+p.px-drag.px;view.y=drag.view.y+p.py-drag.py}wake()};
canvas.onpointerup=canvas.onpointercancel=e=>{const d=drag;drag=null;canvas.classList.remove("drag");if(d&&!d.moved&&e.type==="pointerup")select(d.node?.kind==="task"?d.node.id:null,true);wake()};
canvas.onpointerleave=()=>{if(!drag){hover=null;wake()}};
canvas.addEventListener("wheel",e=>{e.preventDefault();const p=at(e);zoom(Math.exp(-e.deltaY*(e.ctrlKey?.01:.0015)),p.px,p.py)},{passive:false});
new ResizeObserver(()=>{const b=canvas.getBoundingClientRect(),ratio=devicePixelRatio||1,first=!W;W=b.width;H=b.height;canvas.width=W*ratio;canvas.height=H*ratio;if(auto)fit(first,overview);if(W)draw()}).observe($("main"));

// ---------- Panels ----------
function select(id,reveal){
  selected=id&&tasks.has(id)?id:null;about=false;
  if(selected&&reveal){document.body.classList.remove("no-right");if(innerWidth<900)document.body.classList.add("no-left")}
  if(cfg.local)filterGraph();
  remember();renderTree();renderNote();wake();
}
function showAbout(){
  const visible=about&&!document.body.classList.contains("no-right");select(null);about=!visible;
  if(about){document.body.classList.remove("no-right");if(innerWidth<900)document.body.classList.add("no-left")}
  renderNote();$("right").scrollTop=0;
}
const remember=()=>{const next="#"+[current,selected].filter(Boolean).join("/");if(location.hash!==next)history.replaceState(null,"",next)};
const taskLink=id=>h("button",{type:"button",className:"link",title:tasks.get(id)?.title??"",onclick:()=>select(id),onmouseenter:()=>{hover=byId.get(id)&&shown.includes(byId.get(id))?byId.get(id):null;wake()},onmouseleave:()=>{hover=null;wake()}},id);
const taskLinks=ids=>ids.length?h("span",{className:"links"},ids.map(id=>h("span",{},taskLink(id)))):T.none;
function renderTree(){
  const box=$("tree"),top=box.scrollTop,rows=[];
  if(data){
    const kids=Map.groupBy?Map.groupBy(tasks.values(),t=>t.parent):[...tasks.values()].reduce((m,t)=>m.set(t.parent,[...(m.get(t.parent)??[]),t]),new Map());
    const row=t=>{const s=stateOf(t),children=(kids.get(t.id)??[]).sort(byNumber);
      return[h("button",{type:"button",role:"treeitem",className:"row","aria-selected":String(t.id===selected),title:`${t.id} ${t.title} — ${T[s]}`,onclick:()=>select(t.id,true)},
        h("span",{className:"dot",color:s}),h("span",{className:"name"},t.title),s==="in_progress"?h("span",{className:"tag live"},T.live):t.id===data.next?h("span",{className:"tag"},T.next):null),
        children.length?h("div",{className:"kids",role:"group"},children.map(row).flat()):null]};
    for(const o of data.objectives){
      const own=[...tasks.values()].filter(t=>t.id.startsWith(o.id+".")),key=current+o.id,isOpen=!folded.has(key);
      rows.push(h("button",{type:"button",role:"treeitem",className:"row folder","aria-expanded":String(isOpen),title:`${o.id} ${o.title}`,onclick:()=>{folded.has(key)?folded.delete(key):folded.add(key);store.set("folded",[...folded]);renderTree()}},
        icon("down"),h("span",{className:"name"},o.title),h("span",{className:"count"},`${own.filter(t=>t.status==="verified").length}/${own.length}`)));
      if(isOpen)rows.push(h("div",{className:"kids",role:"group"},(kids.get(o.id)??[]).sort(byNumber).map(row).flat()));
    }
  }
  box.replaceChildren(...rows);box.scrollTop=top;
}
function renderVaults(){
  const p=projects.find(p=>p.id===current);
  $("vault").replaceChildren(h("span",{className:"name"},p?.name??T.projects),...(p?.active?[h("span",{className:"live-dot"})]:[]),h("span",{className:"count"},p?`${p.verified}/${p.total}`:""),icon("updown"));
  $("vault").title=p?.path??T.switchProject;
  $("vaults").replaceChildren(h("div",{role:"menu","aria-label":T.projects},projects.map(p=>h("button",{type:"button",role:"menuitemradio","aria-checked":String(p.id===current),onclick:()=>{toggleVaults(false);open(p.id)}},
    h("div",{className:"line"},h("span",{className:"name"},p.name),p.active?h("span",{className:"live-dot",title:T.live}):null,h("span",{className:"count"},p.error?"!":`${p.verified}/${p.total}`)),h("div",{className:"path"},p.path)))),h("p",{className:"small"},T.addProject));
}
function toggleVaults(show){$("vaults").hidden=!show;$("vault").setAttribute("aria-expanded",String(show))}
const when=s=>new Date(s).toLocaleString(ko?"ko":"en",{month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"});
const bar=v=>{const i=h("i");i.style.width=v*100+"%";return i};
const section=(title,...body)=>[h("h2",{},title),...body];
const history_=events=>events.map(e=>h("p",{},h("span",{className:"state"},h("span",{className:"dot",color:e.to}),T[e.to]),h("span",{className:"small"},` · ${when(e.at)} `),selected?null:taskLink(e.node),h("div",{className:"small"},e.note)));
function changedFiles(){
  const a=data.active,allowed=tasks.get(a.node)?.contract?.paths??[];
  return a.files?.length?h("ul",{},a.files.map(f=>{const bad=!allowed.includes(f)&&!/^docs\/RUN_[\w-]+\.md$/.test(f);return h("li",{className:bad?"outside":"changed"},h("code",{},f.replace(/^OUTSIDE_SCOPE:/,"../")),bad?` — ${T.outside}`:"")})):h("p",{className:"small"},T.noChanges);
}
function renderNote(){
  const note=$("note");if(!data){note.replaceChildren();return}
  const t=tasks.get(selected);
  $("ribbon").querySelector(".about").setAttribute("aria-pressed",String(about));
  if(about){
    const path=projects.find(p=>p.id===current)?.path??"";
    note.replaceChildren(h("h1",{},T.about),h("div",{className:"props"},h("span",{},T.name),h("span",{},data.name),h("span",{},T.place),h("span",{},path)),
      ...section(T.mission,h("p",{className:"lines"},data.mission)),
      ...section(T.objectives,h("ul",{},data.objectives.map(o=>h("li",{},h("span",{className:"small"},o.id+" "),o.title)))),
      ...section(T.rules,h("p",{className:"small"},T.rulesHint),h("ol",{},data.rules.map(r=>h("li",{},r)))),
      ...section(T.documents,h("p",{className:"small"},T.documentsHint),data.documents.length?h("ul",{},data.documents.map(d=>h("li",{},h("code",{},d)))):h("p",{},T.none)),
      ...section(T.howto,h("p",{className:"small"},T.howtoHint),h("code",{},"dev-task settings --help")),
      ...(data.changes.length?section(T.changed,[...data.changes].reverse().map(e=>h("p",{},e.reason,h("span",{className:"small"}," · "+when(e.at)),h("div",{className:"small"},e.changed.join("; "))))):[]));
    return;
  }
  if(!t){
    const all=[...tasks.values()],done=all.filter(t=>t.status==="verified").length,a=data.active;
    note.replaceChildren(h("h1",{},data.name),...section(T.mission,h("p",{className:"lines"},data.mission),h("button",{type:"button",className:"link",onclick:showAbout},T.about)),
      ...section(T.progress,h("div",{},`${done} / ${all.length} ${T.done}`),h("div",{className:"bar"},bar(done/all.length))),
      ...(a?section(T.working,h("p",{},taskLink(a.node)," ",tasks.get(a.node)?.title??""),h("p",{className:"small"},`${T.branch}: ${a.branch}${data.supervised?" · "+T.supervised:""}`),h("h2",{},T.changes),changedFiles()):
        section(T.nextTask,data.next?h("p",{},taskLink(data.next)," ",tasks.get(data.next).title):h("p",{className:"small"},done===all.length?T.allDone:T.noNext))),
      ...(data.focus?section(T.focus,h("p",{},taskLink(data.focus.node)," ",data.focus.reason)):[]),
      ...(data.events.length?section(T.history,...history_([...data.events].reverse().slice(0,15))):[]));
    return;
  }
  const s=stateOf(t),c=t.contract,events=data.events.filter(e=>e.node===t.id).reverse(),after=[...tasks.values()].filter(x=>x.requires.includes(t.id)).map(x=>x.id);
  const objective=data.objectives.find(o=>o.id===t.id.split(".")[0]);
  note.replaceChildren(h("h1",{},t.title),h("div",{className:"props"},h("span",{},"ID"),h("span",{},t.id),h("span",{},T.status),h("span",{className:"state"},h("span",{className:"dot",color:s}),T[s]),
      h("span",{},T.objective),h("span",{},objective.title),...(tasks.has(t.parent)?[h("span",{},T.parent),h("span",{},taskLink(t.parent))]:[]),h("span",{},T.needs),h("span",{},taskLinks(t.requires)),
      ...(t.waiting.length?[h("span",{},T.waiting),h("span",{},taskLinks(t.waiting))]:[]),h("span",{},T.neededBy),h("span",{},taskLinks(after))),
    ...(s==="in_progress"?section(T.changes,changedFiles()):[]),
    ...section(T.summary,h("p",{},t.summary)),
    ...(c?[...section(T.goal,h("p",{},c.goal)),
      ...section(T.acceptance,h("ul",{className:"checks"},c.acceptance.map(a=>{const r=t.results?.[a.id];return h("li",{},h("span",{className:"box "+(r?.status??""),title:r?.status??"",role:"img","aria-label":r?.status??"—"},{PASS:"✓",FAIL:"✕"}[r?.status]??""),h("div",{},`${a.id}. ${a.text}`,r?h("div",{className:"small"},`${r.status} — ${r.evidence}`):null))}))),
      ...section(T.files,h("ul",{},c.paths.map(p=>h("li",{},h("code",{},p))))),...section(T.steps,h("ol",{},c.steps.map(x=>h("li",{},x)))),...section(T.exclude,h("ul",{},c.exclude.map(x=>h("li",{},x))))]:[h("p",{className:"small"},T.noContract)]),
    ...(t.evidence.length?section(T.evidence,h("ul",{},t.evidence.map(e=>h("li",{},h("code",{},`${e.report} @ ${e.commit.slice(0,8)}`))))):[]),
    ...(events.length?section(T.history,...history_(events)):[]));
}
function renderStatus(){
  const counts=data?STATES.map(s=>[s,[...tasks.values()].filter(t=>stateOf(t)===s).length]).filter(x=>x[1]):[];
  $("status").replaceChildren(...counts.map(([s,n])=>h("span",{className:"state",title:T[s]},h("span",{className:"dot",color:s}),String(n))),
    h("span",{className:online?"on":"off"},online?`${T.connected}${updatedAt?` · ${updatedAt.toLocaleTimeString(ko?"ko":"en")} ${T.updated}`:""}`:T.lost));
}
function renderNotice(error){const n=$("notice");n.hidden=!error;n.textContent=error==="none"?T.noProjects:error==="not_initialized"?T.not_initialized:error?T.invalid+error:""}
function renderSettings(){
  const set=(k,v,heat=.5)=>{cfg[k]=v;store.set("settings",cfg);filterGraph(heat)};
  const check=(k,heat)=>h("label",{},h("span",{},T[k]),h("input",{type:"checkbox",checked:cfg[k],onchange:e=>set(k,e.target.checked,heat)}));
  const range=(k,label,min,max,step,heat)=>h("label",{className:"range"},T[label],h("input",{type:"range",min,max,step,value:cfg[k],oninput:e=>set(k,+e.target.value,heat)}));
  const group=(k,...body)=>h("details",{open:store.get("open."+k,k==="filters"||k==="groups"),ontoggle:e=>store.set("open."+k,e.target.open)},h("summary",{},T[k]),h("div",{className:"body"},body));
  const flow=cfg.mode==="flow";
  $("settings").replaceChildren(
    group("filters",h("input",{type:"search",placeholder:T.search,"aria-label":T.search,value:query,oninput:e=>{query=e.target.value;filterGraph()}}),...(flow?[]:[check("tree"),check("requires")]),check("local"),range("depth","depth",1,4,1)),
    group("groups",...STATES.map(s=>h("label",{},h("span",{className:"dot",color:s}),h("span",{},T[s]),h("input",{type:"checkbox",checked:!cfg.hidden.includes(s),onchange:e=>set("hidden",e.target.checked?cfg.hidden.filter(x=>x!==s):[...cfg.hidden,s])})))),
    group("display",check("arrows",0),...(flow?[]:[range("fade","fade",.1,3,.05,0),range("size","size",.4,3,.1,0)]),range("width","width",.3,4,.1,0)),
    ...(flow?[]:[group("forces",range("center","center",0,1,.02,.6),range("repel","repel",0,30,.5,.6),range("pull","pull",0,1,.02,.6),range("distance","distance",30,300,5,.6))]),
    h("button",{type:"button",className:"reset",onclick:()=>{cfg={...DEFAULTS,mode:cfg.mode};query="";store.set("settings",cfg);renderSettings();filterGraph(.8);fit()}},T.reset));
}
function renderModes(){$("modes").replaceChildren(...["graph","flow"].map(m=>h("button",{type:"button","aria-pressed":String(cfg.mode===m),onclick:()=>{
  if(cfg.mode===m)return;cfg.mode=m;store.set("settings",cfg);hover=null;auto=true;overview=false;renderModes();renderSettings();filterGraph(m==="flow"?1:.05);fit(true,false)}},T[m])))}
// ---------- Quick switcher ----------
let choices=[],choice=0;
function openSwitcher(){$("query").value="";find();$("switcher").showModal();$("query").focus()}
function find(){
  const q=$("query").value.trim().toLowerCase(),hit=(...s)=>s.some(x=>x.toLowerCase().includes(q));
  choices=[...[...tasks.values()].filter(t=>hit(t.id,t.title)).map(t=>({label:t.title,hint:t.id,color:stateOf(t),go:()=>{select(t.id,true);const n=byId.get(t.id);if(shown.includes(n)){auto=false;const p=place(n);view={...view,x:-p.x*view.z,y:-p.y*view.z};wake()}}})),
    ...projects.filter(p=>p.id!==current&&hit(p.name)).map(p=>({label:p.name,hint:T.projects,color:"accent",go:()=>open(p.id)}))].slice(0,60);
  choice=0;renderFound();
}
function renderFound(){$("found").replaceChildren(...(choices.length?choices.map((c,i)=>h("button",{type:"button",role:"option",tabIndex:-1,className:"row","aria-selected":String(i===choice),onclick:()=>{$("switcher").close();c.go()}},h("span",{className:"dot",color:c.color}),h("span",{className:"name"},c.label),h("span",{className:"count"},c.hint))):[h("p",{className:"small"},T.noMatch)]));$("found").children[choice]?.scrollIntoView({block:"nearest"})}
$("query").placeholder=T.placeholder;$("query").setAttribute("aria-label",T.placeholder);$("query").oninput=find;
$("query").onkeydown=e=>{if(e.isComposing)return;if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();choice=Math.max(0,Math.min(choices.length-1,choice+(e.key==="ArrowDown"?1:-1)));renderFound()}else if(e.key==="Enter"&&choices[choice]){e.preventDefault();$("switcher").close();choices[choice].go()}};
$("switcher").onclick=e=>{if(e.target===$("switcher"))$("switcher").close()};

// ---------- Live data ----------
function open(id,task=null){
  if(id===current&&data){if(task)select(task);return}
  current=id;data=null;tasks=new Map();selected=task;about=false;loadedVersion=null;auto=true;overview=false;hover=null;store.set("project",id);
  buildGraph(true);load();  // never draw the previous project with no data
}
async function load(){
  const p=projects.find(p=>p.id===current);if(!p||p.version===loadedVersion)return;
  const id=current,first=!data;loadedVersion=p.version;let r;
  try{const response=await fetch("/api/project/"+id);if(!response.ok)throw 0;r=await response.json()}catch{if(id===current)loadedVersion=null;return}
  if(id!==current)return;
  loadedVersion=r.version;data=r.data;tasks=new Map((data?.tasks??[]).map(t=>[t.id,t]));if(!tasks.has(selected))selected=null;updatedAt=new Date();
  document.title=(data?.name??p.name)+" · "+T.graph;canvas.setAttribute("role","img");canvas.setAttribute("aria-label",`${T.graph}: ${data?.name??p.name}`);
  buildGraph(first);renderTree();renderVaults();renderNote();renderStatus();renderNotice(r.error);remember();
  const latest=projects.find(p=>p.id===current);if(latest&&latest.version>loadedVersion)load();
}
function connect(){
  const source=new EventSource("/api/events");
  source.onopen=()=>{online=true;renderStatus()};source.onerror=()=>{online=false;renderStatus()};
  source.onmessage=e=>{
    online=true;projects=JSON.parse(e.data).projects;renderVaults();
    if(!projects.some(p=>p.id===current)){
      const [id,task]=location.hash.slice(1).split("/"),pick=[id,store.get("project")].find(x=>projects.some(p=>p.id===x))??projects.find(p=>p.active)?.id??projects[0]?.id;
      if(!pick){current=data=null;tasks=new Map();buildGraph(true);renderTree();renderNote();renderStatus();renderNotice("none");return}
      open(pick,id===pick?task:null);
    }else load();
    renderStatus();
  };
}
// ---------- Shell ----------
const dark=matchMedia("(prefers-color-scheme:dark)");
function theme(){document.documentElement.dataset.theme=store.get("theme")??(dark.matches?"dark":"light");palette()}
const side=k=>{document.body.classList.toggle("no-"+k)};
$("ribbon").append(iconButton("left",T.left,()=>side("left")),iconButton("search",T.find,openSwitcher),iconButton("graph",T.graph,()=>{select(null);fit(false,false)}),iconButton("about",T.about,showAbout,"about"),
  iconButton("theme",T.theme,()=>{store.set("theme",document.documentElement.dataset.theme==="dark"?"light":"dark");theme()},"push"),iconButton("right",T.right,()=>side("right")));
$("tools").append(iconButton("settings",T.settings,e=>{const s=$("settings");s.hidden=!s.hidden;e.currentTarget.setAttribute("aria-pressed",String(!s.hidden))}),iconButton("plus",T.zoomIn,()=>zoom(1.3)),iconButton("minus",T.zoomOut,()=>zoom(1/1.3)),iconButton("fit",T.fit,()=>fit()));
$("vault").onclick=()=>toggleVaults($("vaults").hidden);
document.addEventListener("pointerdown",e=>{if(!e.target.closest("#vault,#vaults"))toggleVaults(false)});
document.addEventListener("keydown",e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="o"){e.preventDefault();openSwitcher()}else if(e.key==="Escape"&&!$("switcher").open){toggleVaults(false);if(selected||about)select(null)}});
if(innerWidth<900)document.body.classList.add("no-left","no-right");
dark.addEventListener("change",theme);calm.addEventListener("change",wake);theme();renderModes();renderSettings();renderStatus();connect();
