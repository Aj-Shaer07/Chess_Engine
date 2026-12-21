"use strict";
const $ = id => document.getElementById(id);
const icons = {
  castle:"M3 2h4v4h3V2h4v4h3V2h4v7l-3 3 1 7H5l1-7-3-3zM3 22h18M7 10h10",
  board:"M3 3h18v18H3zM3 9h18M3 15h18M9 3v18M15 3v18",
  history:"M3 11a9 9 0 1 1 2 7M3 4v7h6m3-4v6l3 2",
  sound:"M3 9h4l5-5v16l-5-5H3zM16 8q4 4 0 8M19 5q7 7 0 14",
  mute:"M3 9h4l5-5v16l-5-5H3zM16 9l6 6m0-6-6 6",
  settings:"M4 7h5m4 0h7M4 17h9m4 0h3M13 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  bot:"M5 7h14q2 0 2 2v9q0 2-2 2H5q-2 0-2-2V9q0-2 2-2M12 7V3h-2M8 12v3m8-3v3M1 12v4m22-4v4",
  user:"M17 8a5 5 0 1 1-10 0 5 5 0 0 1 10 0M3 21q0-6 9-6t9 6",
  infinity:"M12 12C6 2 1 6 1 12s5 10 11 0 11-6 11 0-5 10-11 0",
  list:"M4 6h1m4 0h12M4 12h1m4 0h12M4 18h1m4 0h12",
  pulse:"M2 12h5l4-9 4 18 3-9h4",first:"M5 5v14M18 5l-7 7 7 7",last:"M19 5v14M6 5l7 7-7 7",
  left:"M15 5l-7 7 7 7",right:"M9 5l7 7-7 7",undo:"M3 10h11q7 0 7 9M9 4l-6 6 6 6",
  flip:"M3 9h17l-5-5M21 15H4l5 5",flag:"M5 22V4q4-3 8 0t8 0v10q-4 3-8 0t-8 0",
  plus:"M4 12h16M12 4v16",close:"M5 5l14 14M5 19 19 5"
};
const icon = name => `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[name]}"/></svg>`;
document.querySelectorAll("[data-icon]").forEach(el=>el.insertAdjacentHTML("afterbegin",icon(el.dataset.icon)));

// Original pieces share a weighted base and contrasting engraved details.
const shapes = {
  p:"M14 48Q14 41 24 33C18 29 19 23 25 20A9 9 0 1 1 39 20C45 23 46 29 40 33Q50 41 50 48Z",
  r:"M14 48L19 41V24L12 18V7H21V13H28V7H36V13H43V7H52V18L45 24V41L50 48Z",
  b:"M13 48Q28 41 22 34C7 22 27 14 29 11A5 5 0 1 1 35 11C37 14 57 22 42 34Q36 41 51 48Z",
  n:"M12 48Q15 40 25 34L30 24L17 34Q10 36 7 29L17 15L24 12L23 5L32 10L39 6L39 12Q54 19 52 48Z",
  q:"M17 48L19 39L8 15L23 28L20 10L30 26L32 7L35 26L45 10L41 28L56 15L45 39L47 48Z",
  k:"M17 48L19 37C1 21 15 12 27 21L32 25L37 21C49 12 63 21 45 37L47 48ZM32 25Q17 11 32 11Q47 11 32 25ZM32 11V2M26 6H38"
};
const engraving = {
  p:"M23 34Q32 32 41 34", r:"M14 18H50M19 24H45M19 41H45",
  n:"M37 20Q45 30 30 43M21 19l3-1M12 28h1", b:"M22 34H42M23 39H41M32 20V30M27 25H37",
  q:"M18 36Q32 31 46 36M19 41Q32 36 45 41",k:"M19 37Q32 31 45 37M19 42Q32 36 45 42M32 25V34"
};
const white = p => p === p.toUpperCase();
function piece(p){
  const type=p.toLowerCase(), ink=white(p)?"#19211f":"#0a100e";
  const jewels=type==="q"?[[8,15],[20,10],[32,7],[45,10],[56,15]].map(([x,y])=>`<circle cx="${x}" cy="${y}" r="3.3"/>`).join(""):"";
  return `<svg class="piece" aria-hidden="true" viewBox="0 0 64 64" fill="${white(p)?"#fffaf0":"#222827"}" stroke="${ink}" stroke-width="2.65" stroke-linecap="round" stroke-linejoin="round">
  <path d="${shapes[type]}"/>${jewels}<path d="M13 48H51Q55 50 55 56H9Q9 50 13 48Z"/>
  <path d="${engraving[type]}M14 48H50" fill="none" stroke="${white(p)?ink:"#b7c4bf"}" stroke-width="2"/></svg>`;
}

const dialog=document.querySelector("dialog");
function modal(title,html){
  document.querySelector("h2").textContent=title;
  $("content").innerHTML=html;
  dialog.showModal();
}
$("close").onclick=()=>dialog.close();
const read=(key,fallback)=>JSON.parse(localStorage.getItem("evergreen."+key) || "null") ?? fallback;
const write=(key,value)=>localStorage.setItem("evergreen."+key,JSON.stringify(value));
const prefs=read("settings",{sound:true,labels:true,hints:true,theme:"forest"});
const defaultBot=document.documentElement.dataset.defaultBot;
const bots={
  "nnue-v2":{name:"NNUE v2",icon:"bot",detail:"Neural evaluation"},
  "nnue-v3":{name:"NNUE v3",icon:"bot",detail:"Position-aware network"},
  classical:{name:"Classical",icon:"castle",detail:"Handcrafted evaluation"}
};
const opponents=document.documentElement.dataset.bots?.split(" ") || [defaultBot];
function restoreBot(g){
  if(!opponents.includes(g.bot)) g.bot=g.positions.length?"classical":defaultBot;
  return g;
}
const fresh=(side="w",depth=4,bot=defaultBot)=>({side,depth,bot,positions:[],resigned:false,date:Date.now()});
let game=restoreBot(read("current",fresh())), cursor=game.positions.length, flipped=game.side==="b";
let selected=null, busy=false, error=false, stats=false, request=null, audio;
// An analysis session has its own root and never enters the saved game list.
let study=false, editing=false, playSession=null, studySession=null;
function saveGame(){
  if(!study) write("current",game);
}
const end=()=>game.positions.length;
const latest=()=>game.positions.at(-1) || game.root;
const finished=()=>game.flag || game.resigned || (latest() && latest().result!=="*");
const turnAt=i=>(game.positions[i-1] || game.root)?.fen.split(" ")[1] || "w";
const humanTurn=()=>!game.match && game.side===turnAt(end());
const start="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const position=()=>game.positions[cursor-1] || game.root || {fen:start,legal:initial};
// A new game is playable even while the service is waking up.
const initial=[..."abcdefgh"].flatMap(f=>[f+"2"+f+"3",f+"2"+f+"4"])
  .concat("b1a3","b1c3","g1f3","g1h3");
let preview=null;
const visiblePreview=()=>cursor===end()?preview:null;
// A premove belongs only to the pending engine turn. Never persist it.
let queued=null, options=[], choosingPremove=false;
const canQueue=()=>!game.match && busy && !humanTurn() && prefs.premoves!==false && options.length>0;
function availableMoves(){
  if(editing || finished() || cursor!==end()) return [];
  if(canQueue()) return options;
  return !busy && humanTurn()?position().legal:[];
}
function clearInput(){
  selected=drag=queued=null;
  if(choosingPremove) dialog.close();
  choosingPremove=false;
}
function cancelPremove(){
  clearInput();
  render();
}
dialog.addEventListener("close",()=>{choosingPremove=false});
function submitMove(move){
  if(canQueue()){
    selected=null;
    queued=move;
    render();
  }else if(availableMoves().includes(move)){
    advance(move);
  }
}
function squares(fen){
  const map={};
  fen.split(" ")[0].split("/").forEach((rank,r)=>{
    let col=0;
    for(const ch of rank){
      if(Number(ch)) col+=Number(ch);
      else map["abcdefgh"[col++]+(8-r)]=ch;
    }
  });
  return map;
}
// Only preview moves from the confirmed legal list. History and FEN stay
// server-authoritative, so a failed request just drops the preview.
function previewMove(fen,move){
  const map=squares(fen), from=move.slice(0,2), to=move.slice(2,4);
  const piece=map[from], type=piece.toLowerCase();
  const enPassant=type==="p" && from[0]!==to[0] && !map[to];
  const capture=!!map[to] || enPassant;
  if(enPassant) delete map[to[0]+from[1]];
  if(type==="k" && Math.abs(from.charCodeAt(0)-to.charCodeAt(0))===2){
    const short=to[0]==="g", rook=(short?"h":"a")+from[1];
    map[(short?"f":"d")+from[1]]=map[rook];
    delete map[rook];
  }
  map[to]=move[4]?(white(piece)?move[4].toUpperCase():move[4]):piece;
  delete map[from];
  return {map,move,capture};
}
function tone(capture=latest()?.san.includes("x")){
  if(!prefs.sound || !audio) return;
  const o=audio.createOscillator(),g=audio.createGain(),t=audio.currentTime;
  o.connect(g).connect(audio.destination);
  o.frequency.value=capture?350:550;
  o.frequency.exponentialRampToValueAtTime(100,t+.07);
  g.gain.value=.17;
  g.gain.exponentialRampToValueAtTime(.001,t+.09);
  o.start();o.stop(t+.1);
}
document.addEventListener("pointerdown",()=>{if(prefs.sound && window.AudioContext) audio??=new AudioContext()});
async function post(path,moves,signal,fen=game.root?.fen,includePremoves=false){
  const {bot,depth}=game.match?.[turnAt(end())] || game;
  const response=await fetch("/api/"+path,{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({fen,moves,bot,depth,include_premoves:includePremoves}),signal});
  if(!response.ok) throw Error(response.status===400?"Invalid position. Check the kings, pawns and side to move.":"Position unavailable");
  return response.json();
}
function flagIfExpired(now){
  const c=game.clock;
  if(!c?.active || finished() || ChessClock.remaining(c,c.active,now)>0) return false;
  game.flag=c.active;
  ChessClock.pause(c,now);
  stopSearch();
  if(dialog.open && ($("confirm") || dialog.querySelector("[data-promote]"))) dialog.close();
  cursor=end();
  saveGame();
  render();
  return true;
}
function pauseGame(){
  const now=preview?.at??Date.now();
  if(game.clock && !flagIfExpired(now)){
    ChessClock.pause(game.clock,now);
    saveGame();
  }
}
function updateClocks(){
  const c=game.clock;
  if(!c) return;
  const now=preview?.at??Date.now();
  if(flagIfExpired(now)) return;
  for(const side of ["w","b"]){
    const el=$("clock-"+side);
    if(!el) continue;
    const left=ChessClock.remaining(c,side,now);
    const text=ChessClock.format(left);
    if(el.textContent!==text) el.textContent=text;
    el.classList.toggle("running",c.active===side && !preview);
    el.classList.toggle("low",left<10000);
  }
}
setInterval(()=>{if(game.clock?.active) updateClocks()},100);

async function advance(move){
  if(game.paused){stopSearch();render();return}
  request?.abort();
  let playedAt=Date.now();
  if(game.clock && !finished()){
    ChessClock.start(game.clock,turnAt(end()),playedAt);
    if(flagIfExpired(playedAt)) return;
    if(!move) saveGame();
  }
  request=new AbortController();
  const {signal}=request;
  clearInput();
  options=[];
  busy=true; error=false;
  preview=null;
  if(!move) render();
  try{
    const moves=game.positions.map(p=>p.move);
    // Start the search alongside premove generation. Handle early failures
    // immediately, but always confirm the human move before applying a reply.
    let search;
    function startSearch(){
      search=post("engine-move",moves,signal).then(reply=>({reply}),failure=>({failure}));
    }
    // An engine-first setup or a resumed game has no pending options.
    if(game.match && !finished()) startSearch();
    else if(!signal.aborted && !humanTurn() && !finished()){
      startSearch();
      const pending=await post("position",moves,signal,game.root?.fen,true);
      if(signal.aborted) return;
      // A saved game from an older client can already be drawn.
      if(pending.result!=="*"){
        Object.assign(latest(),{result:pending.result,reason:pending.reason,legal:[]});
        ChessClock.pause(game.clock,Date.now());
        saveGame();
        return;
      }
      options=pending.premoves;
      render();
    }
    if(signal.aborted) return;
    while(!finished() && (move || !humanTurn())){
      const engine=!humanTurn();
      let result;
      if(engine){
        const {reply,failure}=await search;
        if(failure) throw failure;
        if(signal.aborted) return;
        const {uci,san,fen,legal,result:score,reason,is_check,info}=reply;
        if(!uci) throw Error("Missing engine reply");
        move=uci;
        moves.push(move);
        playedAt=Date.now();
        result={san,fen,legal,result:score,reason,check:is_check,info,draw_on_timeout:reply.draw_on_timeout};
        options=[];
      }else{
        // Stop charging the player at submission, before server confirmation.
        preview={...previewMove(position().fen,move),at:playedAt};
        render();
        tone(preview.capture);
        moves.push(move);
        startSearch();
        const {premoves=[],...confirmed}=await post("position",moves,signal,game.root?.fen,true);
        if(signal.aborted) return;
        preview=null;
        result=confirmed;
        options=premoves;
      }
      if(game.clock){
        if(flagIfExpired(playedAt)) return;
        ChessClock.complete(game.clock,playedAt);
        result.times={w:game.clock.w,b:game.clock.b};
        if(!game.match && result.result==="*") ChessClock.start(game.clock,result.fen.split(" ")[1],playedAt);
      }
      const follow=cursor===end();
      game.positions.push({...result,move});
      if(follow) cursor=end();
      saveGame();
      // Validate against the actual reply, including check and game over.
      move=engine && follow && result.legal.includes(queued)?queued:null;
      clearInput();
      if(engine) tone();
      if(game.match && !finished()){
        // Give spectators time to see book moves without charging either bot.
        render();
        await new Promise(resolve=>setTimeout(resolve,350));
        if(signal.aborted) return;
        if(game.clock){
          ChessClock.start(game.clock,turnAt(end()),Date.now());
          saveGame();
          updateClocks();
          if(signal.aborted) return;
        }
        startSearch();
      }else if(!move && !humanTurn() && !finished()) render();
    }
  }catch(e){
    if(!signal.aborted){
      pauseGame();
      if(signal.aborted) return;
      stopSearch();
      error=true;
      console.error(e);
      render();
    }
  }finally{
    if(!signal.aborted){busy=false;preview=null;options=[];clearInput();render()}
  }
}

function result(g){
  if(g.resigned) return "You resigned";
  const last=g.positions.at(-1) || g.root;
  if(g.flag){
    if(last?.draw_on_timeout) return "Draw on time";
    if(g.match) return bots[g.match[g.flag==="w"?"b":"w"].bot].name+" won on time";
    return g.flag===g.side?"You lost on time":"You won on time";
  }
  if(!last || last.result==="*") return "In progress";
  if(last.result==="1/2-1/2"){
    if(last.reason==="threefold repetition") return "Draw by repetition";
    if(last.reason==="fifty moves") return "Draw by 50-move rule";
    return "Draw";
  }
  if(g.match) return bots[g.match[last.result==="1-0"?"w":"b"].bot].name+" won";
  return (last.result==="1-0")===(g.side==="w")?"You won":"Engine won";
}
function depthOptions(prefix="",depth=game.depth){
  return [1,2,3,4,5,6,7,8].map(n=>
    `<option value="${n}" ${n===depth?"selected":""}>${prefix}${n}</option>`
  ).join("");
}
function player(side){
  const you=side===game.side, bot=bots[game.bot];
  const active=(visiblePreview()?side!==game.side:turnAt(cursor)===side) && !finished();
  const pending=you && canQueue() && cursor===end();
  const indicator=queued
    ? `<button id="cancelPremove" title="Cancel premove" aria-label="Cancel premove">Queued ${queued} ${icon("close")}</button>`
    : '<span class="premoveHint">Premove</span>';
  const entrant=game.match?.[side];
  const control=entrant?matchControl(entrant):game.clock;
  const display=control
    ? `<span class="clock timed" id="clock-${side}" role="timer" aria-label="${side==="w"?"White":"Black"} clock" title="${controlLabel(control)}"></span>`
    : pending?"":`<span class="clock" title="Unlimited time">${icon("infinity")}</span>`;
  if(entrant){
    const rival=bots[entrant.bot];
    return `<span class="avatar ${entrant.bot}">${icon(rival.icon)}</span>
      ${rival.name} <span class="badge">${side==="w"?"White":"Black"} &middot; Depth ${entrant.depth}</span>
      ${active && !game.paused?'<i class="turn"></i>':""}<div class="spacer"></div>${display}`;
  }
  const clock=!you && !study
    ? `<button id="timeControlButton" title="Choose time control for a new game" aria-label="Time control">${game.clock?display:"Time control"} ▾</button>`
    : display;
  return `<span class="avatar ${you?"":game.bot}">${icon(you?"user":bot.icon)}</span>
    ${you ? `You <span class="badge">${side==="w"?"White":"Black"}</span>`
          : `<button id="opponent" title="${study?"Edit position":"New game"} with another bot">${bot.name} &#9662;</button> <select id="liveDepth" aria-label="Engine depth" title="Depth for the next search. Higher levels take longer.">${depthOptions("Depth ")}</select>`}
    ${active?'<i class="turn"></i>':""}<div class="spacer"></div>${pending?indicator:""}${clock}`;
}
function drawBoard(){
  const pos=editing?{}:visiblePreview() || position();
  const map=editing?draft:pos.map || squares(pos.fen);
  const hints=selected?availableMoves():[];
  const names={p:"pawn",n:"knight",r:"rook",b:"bishop",k:"king",q:"queen"};
  let html="";
  for(let i=0;i<64;i++){
    const j=flipped?63-i:i, file="abcdefgh"[j%8], rank=8-Math.floor(j/8);
    const sq=file+rank,p=map[sq];
    const classes=["square"];
    if((j%8+rank)%2) classes.push("dark");
    if(pos.move?.includes(sq)) classes.push("moved");
    if(selected===sq) classes.push("selected");
    if(queued?.includes(sq)) classes.push("queued");
    if(pos.check && p===(turnAt(cursor)==="b"?"k":"K")) classes.push("check");
    if(selected && prefs.hints && hints.some(m=>m.startsWith(selected+sq))) classes.push(p?"capture":"target");
    const label=p?(white(p)?"White ":"Black ")+names[p.toLowerCase()]:"empty";
    html+=`<button class="${classes.join(" ")}" data-square="${sq}" aria-label="${sq} ${label}">
      ${prefs.labels && !(i%8)?'<span class="rank">'+rank+'</span>':""}
      ${prefs.labels && i>=56?'<span class="file">'+file+'</span>':""}
      ${p?piece(p):""}</button>`;
  }
  $("board").innerHTML=html;
}
function renderPanel(){
  const panel=$("panel");
  $("statsTab").classList.toggle("active",stats);
  $("movesTab").classList.toggle("active",!stats);
  if(stats){
    const info=game.positions.slice(0,cursor).reverse().find(p=>p.info)?.info;
    const rows=game.match?["w","b"].map(side=>{
      const entry=game.match[side];
      return [(side==="w"?"White":"Black")+" / "+bots[entry.bot].name,
        "D"+entry.depth+" / "+controlLabel(matchControl(entry))];
    }):[["Opponent","Evergreen "+bots[game.bot].name],["Next search depth",game.depth],["Playing as",game.side==="w"?"Black":"White"]];
    if(game.match && cursor) rows.push(["Last move",bots[game.match[turnAt(cursor-1)].bot].name]);
    if(info?.depth) rows.push(["Depth reached",info.depth],["White evaluation",Math.abs(info.eval_cp)>99000?"Mate":(info.eval_cp/100).toFixed(2)],["Nodes",(info.nodes+info.qnodes).toLocaleString()],["Search time",info.time_ms+" ms"]);
    else rows.push(["Last search",info?"Book / tablebase":"No engine move"]);
    panel.innerHTML=rows.map(([key,v])=>`<div class="stat">${key}<b>${v}</b></div>`).join("");
  }else if(!end()){
    panel.innerHTML=`<div class="empty">${icon("castle")}<strong>No moves yet</strong>${humanTurn()?"Make your first move to begin.":"Waiting for the opening move."}</div>`;
  }else{
    let html="";
    const fields=(game.root?.fen || start).split(" ");
    const firstNumber=Number(fields[5]);
    game.positions.forEach((p,i)=>{
      const ply=i+(fields[1]==="b"?1:0);
      if(i===0 || ply%2===0) html+='<div class="row"><span>'+(firstNumber+Math.floor(ply/2))+'.</span>';
      if(i===0 && ply===1) html+="<span>…</span>";
      html+=`<button data-ply="${i+1}" class="${cursor===i+1?"active":""}">${p.san}</button>`;
      if(ply%2 || i+1===end()) html+="</div>";
    });
    panel.innerHTML=html;
    const active=panel.querySelector(".active");
    if(active) panel.scrollTop=active.offsetTop-panel.offsetTop-panel.clientHeight/2;
    else panel.scrollTop=0;
  }
  if(error){
    panel.innerHTML='<div class="empty">Connection interrupted<button id="retry">Retry</button></div>';
    $("retry").onclick=()=>advance();
  }
}
function render(){
  $("play").classList.toggle("active",!study);
  $("analysis").classList.toggle("active",study);
  $("editor").hidden=!editing;
  $("matchPanel").hidden=editing;
  $("studyActions").hidden=!study;
  $("gameActions").hidden=study;
  $("botMatch").hidden=opponents.length<2;
  $("undo").hidden=!!game.match;
  $("resign").hidden=study || !!game.match;
  $("pauseMatch").hidden=$("rematch").hidden=!game.match;
  $("pauseMatch").disabled=!!finished() || error;
  $("pauseMatch").textContent=game.paused?"Resume":"Pause";
  $("mode").textContent=study?"ANALYSIS":game.match?"BOT VS BOT":"PLAY VS ENGINE";
  $("sound").innerHTML=icon(prefs.sound?"sound":"mute");
  $("sound").setAttribute("aria-pressed",prefs.sound);
  if(editing){drawPalette();drawBoard();return}
  $("top").innerHTML=player(flipped?"w":"b");
  $("bottom").innerHTML=player(flipped?"b":"w");
  if($("cancelPremove")) $("cancelPremove").onclick=cancelPremove;
  if($("timeControlButton")) $("timeControlButton").onclick=()=>$("new").click();
  if($("opponent")) $("opponent").onclick=()=>$(study?"editPosition":"new").click();
  if($("liveDepth")) $("liveDepth").onchange=e=>{
    game.depth=Number(e.target.value);
    saveGame();
    renderPanel();
  };
  $("status").textContent=cursor!==end()?"Reviewing":error?"Offline":finished()?result(game):
    game.paused?"Paused":game.match?bots[game.match[turnAt(end())].bot].name+" to move":
    visiblePreview() || !humanTurn()?"Thinking…":latest()?.check?"In check":"Your move";
  $("first").disabled=$("previous").disabled=!cursor;
  $("next").disabled=$("last").disabled=cursor===end();
  $("undo").disabled=game.resigned || end()<(game.side===turnAt(0)?1:2);
  $("resign").disabled=!!finished() || !end();
  drawBoard();renderPanel();updateClocks();
}
function choose(sq){
  if(editing) return place(sq);
  const legal=availableMoves();
  if(!legal.length) return;
  if(queued) return cancelPremove();
  const moves=legal.filter(m=>m.startsWith(selected+sq));
  if(moves.length===1) return submitMove(moves[0]);
  if(moves.length){
    choosingPremove=canQueue();
    modal("Promote pawn",'<div class="choices">'+moves.map(m=>`<button aria-label="Promote to ${m[4]}" data-promote="${m}">${piece(game.side==="w"?m[4].toUpperCase():m[4])}</button>`).join("")+"</div>");
    $("content").querySelectorAll("button").forEach(b=>b.onclick=()=>{dialog.close();submitMove(b.dataset.promote)});
    return;
  }
  selected=selected!==sq && legal.some(m=>m.startsWith(sq))?sq:null;
  drawBoard();
}
const board=$("board");
let drag=null;
board.onpointerdown=e=>{
  const cell=e.target.closest("[data-square]");
  if(!cell || e.button!==0) return;
  if(queued) return;
  const sq=cell.dataset.square;
  if(editing ? !draft[sq] : !availableMoves().some(m=>m.startsWith(sq))) return;
  drag={sq,x:e.clientX,y:e.clientY};
  board.setPointerCapture(e.pointerId);
};
board.onpointermove=e=>{
  if(!drag) return;
  const x=e.clientX-drag.x,y=e.clientY-drag.y;
  if(!drag.el && Math.hypot(x,y)>5){
    if(!editing){selected=drag.sq;drawBoard()}
    drag.el=board.querySelector(`[data-square="${drag.sq}"] .piece`);
    drag.el.style.zIndex=5;
  }
  if(drag.el) drag.el.style.transform=`translate(${x}px,${y}px)`;
};
board.onpointercancel=()=>{drag=null;drawBoard()};
board.onpointerup=e=>{
  if(e.button!==0) return;
  const dest=document.elementFromPoint(e.clientX,e.clientY)?.closest("[data-square]");
  if(editing && drag?.el){
    const from=drag.sq;
    drag=null;
    if(dest && dest.dataset.square!==from){
      draft[dest.dataset.square]=draft[from];
      delete draft[from];
      changedBoard();
    }else drawBoard();
    return;
  }
  const dragged=drag?.el;
  drag=null;
  if(dest) choose(dest.dataset.square);
  if(dragged?.isConnected) drawBoard();
};
board.onclick=e=>{if(!e.detail && e.target.dataset.square) choose(e.target.dataset.square)};
function view(i){
  clearInput();
  cursor=Math.min(end(),Math.max(0,i));render();
}
$("panel").onclick=e=>{if(e.target.dataset.ply) view(Number(e.target.dataset.ply))};
$("first").onclick=()=>view(0);
$("previous").onclick=()=>view(cursor-1);
$("next").onclick=()=>view(cursor+1);
$("last").onclick=()=>view(end());
document.onkeydown=e=>{
  if(dialog.open || editing) return;
  if(e.key==="Escape" && (queued || selected)) return cancelPremove();
  if(e.target.tagName==="SELECT") return;
  if(e.key==="ArrowLeft") view(cursor-1);
  if(e.key==="ArrowRight") view(cursor+1);
};
$("flip").onclick=()=>{flipped=!flipped;view(cursor)};
$("statsTab").onclick=()=>{stats=true;renderPanel()};
$("movesTab").onclick=()=>{stats=false;renderPanel()};
$("undo").onclick=()=>{
  request?.abort();
  game.positions.splice(end()-(humanTurn()?2:1));
  if(game.clock){ChessClock.restore(game.clock,latest()?.times);delete game.flag}
  saveGame();
  cursor=end(); advance();
};
$("resign").onclick=()=>{
  modal("Resign this game?",'<button id="confirm" class="primary">Resign</button>');
  $("confirm").onclick=()=>{
    pauseGame();
    if(finished()) return;
    stopSearch();game.resigned=true;
    saveGame();dialog.close();view(end());
  };
};

function switchGame(next){
  if(study) leaveStudy(false);
  pauseGame();
  const saved=read("games",[]).filter(g=>g.date!==next.date);
  if(end() || game.flag) saved.unshift(game);
  write("games",saved.slice(0,12));
  game=restoreBot(next);
  saveGame();
  cursor=end(); flipped=game.side==="b"; stats=false;
  dialog.close(); advance();
}
const controls=[
  ["10 min",600,0],["5 min",300,0],["3 + 2",180,2],
  ["3 min",180,0],["1 min",60,0],["1 + 1",60,1],
  ["Unlimited",0,0],["Custom"]
];
function controlLabel(c){
  if(!c) return "Unlimited";
  return ChessClock.format(c.base)+(c.increment?" + "+c.increment/1000+"s":"");
}
function customFields(prefix=""){
  return `<div class="customTime" id="${prefix}customTime" hidden>
      <label>Minutes<input id="${prefix}minutes" type="number" min="0" max="1440" required></label>
      <label>Seconds<input id="${prefix}seconds" type="number" min="0" max="59" required></label>
      <label>Increment (s)<input id="${prefix}increment" type="number" min="0" max="600" required></label>
    </div>`;
}
function readCustom(prefix=""){
  const [min,sec,inc]=["minutes","seconds","increment"].map(id=>$(prefix+id));
  min.setCustomValidity("");
  for(const field of [min,sec,inc]) if(!field.reportValidity()) return;
  const seconds=min.valueAsNumber*60+sec.valueAsNumber;
  if(!seconds){
    min.setCustomValidity("Choose at least one second of starting time.");
    min.reportValidity();
    return;
  }
  return {seconds,increment:inc.valueAsNumber};
}
function matchControl(entry){
  return entry.seconds?{base:entry.seconds*1000,increment:entry.increment*1000}:null;
}
function startMatch(w,b){
  const next=fresh();
  next.match={w,b};
  next.clock=ChessClock.match(next.match);
  switchGame(next);
}
$("pauseMatch").onclick=()=>{
  if(!game.match || finished()) return;
  if(game.paused){
    game.paused=false;
    cursor=end();
    saveGame();
    advance();
  }else{
    pauseGame();
    if(finished()) return;
    stopSearch();
    game.paused=true;
    saveGame();
    render();
  }
};
$("rematch").onclick=()=>startMatch(game.match.b,game.match.w);
$("botMatch").onclick=()=>{
  const previous=Object.values(game.match || {});
  const entries=opponents.map(bot=>previous.find(e=>e.bot===bot) ||
    {bot,depth:game.depth,seconds:0,increment:0});
  modal("Bot vs bot",`
    <div class="matchSettings">${["White","Black"].map(side=>`
      <label>${side}<select id="${side.toLowerCase()}Bot">${entries.map(({bot})=>
        `<option value="${bot}">${bots[bot].name}</option>`).join("")}</select></label>`).join("")}</div>
    ${entries.map(({bot,depth})=>`
      <fieldset class="matchEntry">
        <legend><span class="avatar ${bot}">${icon(bots[bot].icon)}</span>${bots[bot].name}
          <span class="badge" id="${bot}Color"></span></legend>
        <div class="matchSettings">
          <label>Depth<select id="${bot}Depth">${depthOptions("",depth)}</select></label>
          <label>Time control<select id="${bot}Time">${controls.map(([label],i)=>
            `<option value="${i}">${label}</option>`).join("")}</select></label>
        </div>
        ${customFields(bot)}
      </fieldset>`).join("")}
    <div class="timeNote">Both bots search at full depth. A bot can lose on time.</div>
    <button class="primary" id="startMatch">Start match</button>`);
  const white=$("whiteBot"), black=$("blackBot");
  white.value=game.match?.w.bot || defaultBot;
  black.value=game.match?.b.bot || "classical";
  function showPair(){
    for(const {bot} of entries){
      const badge=$(bot+"Color");
      badge.closest("fieldset").hidden=bot!==white.value && bot!==black.value;
      badge.textContent=white.value===bot?"White":"Black";
    }
  }
  for(const [picker,other] of [[white,black],[black,white]]){
    picker.onchange=()=>{
      if(picker.value===other.value) other.value=picker.dataset.previous;
      showPair();
      for(const el of [picker,other]) el.dataset.previous=el.value;
    };
    picker.dataset.previous=picker.value;
  }
  showPair();
  for(const {bot,seconds,increment} of entries){
    const select=$(bot+"Time");
    const preset=controls.findIndex(([,s,i])=>s===seconds && i===increment);
    select.selectedIndex=preset<0?controls.length-1:preset;
    $(bot+"minutes").value=Math.floor((seconds || 300)/60);
    $(bot+"seconds").value=seconds%60;
    $(bot+"increment").value=increment;
    select.onchange=()=>{$(bot+"customTime").hidden=controls[select.selectedIndex][1]!==undefined};
    select.onchange();
  }
  $("startMatch").onclick=()=>{
    const sides={};
    for(const {bot} of entries){
      if(bot!==white.value && bot!==black.value) continue;
      const [,seconds,increment]=controls[$(bot+"Time").selectedIndex];
      const time=seconds===undefined?readCustom(bot):{seconds,increment};
      if(!time) return;
      sides[white.value===bot?"w":"b"]={bot,depth:Number($(bot+"Depth").value),...time};
    }
    startMatch(sides.w,sides.b);
  };
};
$("new").onclick=()=>{
  modal("New game",`
    <fieldset class="botPicker"><legend>Opponent</legend>
      <div class="timeGrid">${opponents.map(id=>`
        <label><input type="radio" name="bot" value="${id}" ${id===game.bot?"checked":""}>
          <span class="${id}">${icon(bots[id].icon)}${bots[id].name}<small>${bots[id].detail}</small></span>
        </label>`).join("")}</div>
    </fieldset>
    <label>Play as<select id="side"><option value="w">White</option><option value="b">Black</option><option value="random">Random</option></select></label>
    <label>Engine depth<select id="depth">${depthOptions()}</select></label>
    <fieldset id="timeControl"><legend>Time control</legend>
      <div class="timeGrid">${controls.map(([label],i)=>`<label><input type="radio" name="time" value="${i}"><span>${label}</span></label>`).join("")}</div>
    </fieldset>
    ${customFields()}
    <div class="timeNote">Both clocks use the same time control. The engine plays at full depth and can run out of time.</div>
    <button class="primary" id="start">Start game</button>`);
  $("side").value=game.side;
  const choices=[...$("timeControl").querySelectorAll("input")];
  const base=(game.clock?.base || 0)/1000, bonus=(game.clock?.increment || 0)/1000;
  const current=controls.findIndex(([,s,i])=>s===base && i===bonus);
  const custom=choices.at(-1);
  (choices[current] || custom).checked=true;
  $("minutes").value=Math.floor((base || 300)/60);
  $("seconds").value=base%60;
  $("increment").value=bonus;
  const showCustom=()=>{$("customTime").hidden=!custom.checked};
  $("timeControl").onchange=showCustom;
  showCustom();
  $("minutes").oninput=$("seconds").oninput=()=>$("minutes").setCustomValidity("");
  $("start").onclick=()=>{
    let side=$("side").value;
    if(side==="random") side=Math.random()<.5?"b":"w";
    let [,seconds,increment]=controls[choices.findIndex(el=>el.checked)];
    if(custom.checked){
      const time=readCustom();
      if(!time) return;
      ({seconds,increment}=time);
    }
    const next=fresh(side,Number($("depth").value),dialog.querySelector('[name="bot"]:checked').value);
    if(seconds) next.clock=ChessClock.create(seconds,increment);
    switchGame(next);
  };
};
$("games").onclick=()=>{
  const saved=read("games",[]);
  modal("Saved games",saved.length?saved.map((g,i)=>`<button class="saved" data-game="${i}"><span>${g.match?"Bot vs bot":bots[restoreBot(g).bot].name}<br>${new Date(g.date).toLocaleDateString()} · ${Math.ceil(g.positions.length/2)} moves</span> <b>${g.match?"":controlLabel(g.clock)+" &middot; "}${result(g)}</b></button>`).join(""):"Start a new game to save your current one here. Your last 12 games stay on this device.");
  $("content").querySelectorAll("button").forEach(b=>b.onclick=()=>switchGame(saved[b.dataset.game]));
};
function applySettings(){
  const themes={forest:["#f2e8cd","#799583"],slate:["#e2e6ed","#788ca6"],walnut:["#f6dfbf","#ae7857"]};
  const [light,dark]=themes[prefs.theme];
  board.style.setProperty("--light",light);
  board.style.setProperty("--dark",dark);
  write("settings",prefs);
  render();
}
$("settings").onclick=()=>{
  modal("Board settings",`<label>Board theme<select id="theme"><option value="forest">Forest</option><option value="slate">Slate</option><option value="walnut">Walnut</option></select></label>
  <label>Coordinates<input type="checkbox" id="labels"></label>
  <label>Legal moves<input type="checkbox" id="hints"></label>
  <label>Premoves<input type="checkbox" id="premoves"></label>`);
  $("theme").value=prefs.theme;
  $("theme").onchange=e=>{prefs.theme=e.target.value;applySettings()};
  for(const key of ["labels","hints","premoves"]){
    $(key).checked=prefs[key]!==false;
    $(key).onchange=e=>{
      prefs[key]=e.target.checked;
      if(key==="premoves") clearInput();
      applySettings();
    };
  }
};
$("sound").onclick=()=>{prefs.sound=!prefs.sound;applySettings();tone()};

// Position editor. Keep the FEN counters when importing a game position.
const presets={
  start,
  empty:"8/8/8/8/8/8/8/8 w - - 0 1",
  defense:"8/p3bp2/1kp1p1p1/2p1P2p/1PK2P2/2P1B3/P4P1P/8 b - - 0 23",
  breakthrough:"3B4/6pp/1pk2p2/3n1P2/p2K2P1/P7/7P/8 b - - 3 46",
  mate:"8/8/8/4qk1K/7P/8/8/8 b - - 0 65",
  queen:"8/2k4q/8/3K4/8/8/8/8 b - - 1 90",
  rook:"7k/8/8/8/8/8/8/KR6 w - - 0 1"
};
let draft={}, tool="", counters=[];
const rights=[...$("rights").querySelectorAll("input")];
const home={K:["e1","h1","K","R"],Q:["e1","a1","K","R"],
            k:["e8","h8","k","r"],q:["e8","a8","k","r"]};
function snapshot(){
  return {game,cursor,flipped,stats,editing};
}
function stopSearch(){
  request?.abort();
  busy=error=false;
  preview=null;
  clearInput();
  options=[];
}
function restore(session){
  ({game,cursor,flipped,stats,editing}=session);
  if(editing) render();
  else advance();
}
function leaveStudy(resume=true){
  stopSearch();
  studySession=snapshot();
  study=false;
  history.replaceState(null,"",location.pathname+location.search);
  if(resume) restore(playSession);
  else {game=playSession.game;editing=false}
}
$("play").onclick=()=>study?leaveStudy():view(end());
$("analysis").onclick=()=>{
  if(study) return;
  pauseGame();
  stopSearch();
  playSession={...snapshot(),fen:position().fen};
  study=true;
  history.replaceState(null,"","#analysis");
  if(studySession) return restore(studySession);
  game=fresh(game.side,game.depth,game.bot);
  cursor=0;
  setup(playSession.fen,"current");
};
function setup(fen,preset="custom"){
  stopSearch();
  editing=true;
  tool="";
  $("studyBot").innerHTML=opponents.map(id=>`<option value="${id}">${bots[id].name}</option>`).join("");
  $("studyBot").value=game.bot;
  $("studyDepth").innerHTML=depthOptions();
  $("studySide").value=game.side;
  loadDraft(fen,preset);
}
function loadDraft(fen,preset){
  const [layout,turn,castle,...rest]=fen.split(" ");
  draft=squares(layout);
  counters=rest;
  $("turn").value=turn;
  for(const box of rights) box.checked=castle.includes(box.value);
  $("preset").value=preset;
  updateDraft();
  render();
}
function updateDraft(){
  const ranks=[];
  for(let rank=8;rank>=1;rank--){
    const row=Array.from("abcdefgh",file=>draft[file+rank] || "1").join("");
    ranks.push(row.replace(/1+/g,blank=>blank.length));
  }
  for(const box of rights){
    const [king,rook,k,r]=home[box.value];
    box.disabled=draft[king]!==k || draft[rook]!==r;
    if(box.disabled) box.checked=false;
  }
  const castle=rights.filter(b=>b.checked).map(b=>b.value).join("") || "-";
  $("fen").value=[ranks.join("/"),$("turn").value,castle,...counters].join(" ");
  feedback();
}
function feedback(message=""){
  $("feedback").classList.toggle("invalid",!!message);
  $("feedback").textContent=message || ($("turn").value===$("studySide").value?
    "You move first.":bots[$("studyBot").value].name+" moves first.");
}
function drawPalette(){
  const labels=["king","queen","rook","bishop","knight","pawn"];
  for(const id of ["top","bottom"]){
    const isWhite=(id==="bottom")!==flipped;
    const pieces=isWhite?"KQRBNP":"kqrbnp";
    $(id).innerHTML=Array.from(pieces,(p,i)=>
      `<button class="tool" data-tool="${p}" aria-pressed="${tool===p}" aria-label="Place ${isWhite?"white":"black"} ${labels[i]}">${piece(p)}</button>`).join("")+
      (id==="top"?`<button data-tool="" aria-pressed="${tool===""}" title="Remove a piece">${icon("close")}Erase</button>`:
        `<button id="clearBoard">Clear</button>`);
    $(id).querySelectorAll("[data-tool]").forEach(b=>b.onclick=()=>{
      tool=b.dataset.tool;
      drawPalette();
    });
  }
  $("clearBoard").onclick=()=>loadDraft(presets.empty,"empty");
}
function place(sq,remove=false){
  if(!tool || remove || draft[sq]===tool) delete draft[sq];
  else{
    if(tool.toLowerCase()==="k"){
      for(const cell in draft) if(draft[cell]===tool) delete draft[cell];
    }
    draft[sq]=tool;
  }
  changedBoard();
}
function changedBoard(){
  $("preset").value="custom";
  counters=["-","0","1"];
  updateDraft();
  drawBoard();
}
board.oncontextmenu=e=>{
  if(!editing && !canQueue()) return;
  e.preventDefault();
  if(!editing) return cancelPremove();
  const cell=e.target.closest("[data-square]");
  if(cell) place(cell.dataset.square,true);
};
$("preset").onchange=e=>{
  const key=e.target.value;
  if(key==="custom") return;
  if(["defense","breakthrough","mate","queen","rook"].includes(key)) $("studySide").value=key==="rook"?"b":"w";
  loadDraft(key==="current"?playSession.fen:presets[key],key);
};
$("turn").onchange=()=>{counters[0]="-";updateDraft()};
$("studyBot").onchange=$("studySide").onchange=()=>feedback();
$("rights").onchange=updateDraft;
$("fen").onfocus=e=>e.target.select();
$("fen").onkeydown=e=>{if(e.key==="Enter") validateDraft(false)};
async function validateDraft(play){
  const fen=$("fen").value.trim();
  if(!fen) return feedback("Enter a FEN or place pieces on the board.");
  request=new AbortController();
  const {signal}=request;
  try{
    const root=await post("position",[],signal,fen);
    if(signal.aborted || fen!==$("fen").value.trim()) return;
    if(!play) return loadDraft(root.fen,"custom");
    if(root.result!=="*"){
      loadDraft(root.fen,"custom");
      return feedback("Game over — "+root.reason+". Edit the position to play.");
    }
    game={...fresh($("studySide").value,Number($("studyDepth").value),$("studyBot").value),root};
    startLine();
  }catch(e){
    if(!signal.aborted) feedback(e.message);
  }
}
function startLine(){
  stopSearch();
  game.positions=[];
  cursor=0;
  editing=stats=false;
  flipped=game.side==="b";
  advance();
}
$("loadFen").onclick=()=>validateDraft(false);
$("begin").onclick=()=>validateDraft(true);
$("editPosition").onclick=()=>setup(position().fen);
$("restartLine").onclick=startLine;
applySettings();
if(location.hash==="#analysis") $("analysis").click();
else advance();
window.addEventListener("hashchange",()=>{
  if(location.hash==="#analysis") $("analysis").click();
  else if(study) leaveStudy();
});
