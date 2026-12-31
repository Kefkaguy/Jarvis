// Particle geometry, timing and projection adapted from the supplied Javis OS Windows design.
new QWebChannel(qt.webChannelTransport, channel=>{
const bridge=channel.objects.desktop
const act=(key,arg='')=>key==='import'?showImport():bridge.action(key,String(arg))
const PAGES=[
 ['Talk','Talk',0,220],['Brain','Graph',3,265],['Brain','Chat',0,200],
 ['Brain','Notes',4,175],['Brain','Music memory',5,310],
 ['Capabilities','Computer',4,190],['Capabilities','Voice',2,160],['Capabilities','Search',6,45],
 ['Work','Activity',2,165],['Work','Apps',2,165],['Work','Scheduled',5,35],
 ['Connections','Musicle',1,190],['Connections','Library',6,20],
 ['System','Settings',5,230],['System','Local AI',3,230],['System','Account',0,150]
].map(([g,n,s,h])=>({g,n,s,h}))
const groups=[...new Set(PAGES.slice(1).map(p=>p.g))]
function el(parent,tag,css='',txt=''){
 const e=document.createElement(tag);parent.append(e);e.style.cssText=css;e.textContent=txt;return e
}
function btn(parent,text,fn,css='',on=false){
 const b=el(parent,'button',css,text);b.onclick=fn;b.setAttribute('aria-pressed',String(on));return b
}
el(document.head,'style','',`
@font-face{font-family:Outfit;src:url(data:font/woff2;base64,FONT_BYTES);font-weight:100 900}
:root{--accent:#5cc8ff;--text:#eef3f8;--muted:#8a97a8;--line:#ffffff14;--surface:#ffffff08}
header,section,aside,button,input,select,h1{pointer-events:auto}
body{margin:0;overflow:hidden;height:100vh;color:var(--text);font:300 16px Outfit,'Segoe UI',sans-serif;background:radial-gradient(ellipse 70% 62% at 50% 40%,#101b2b 0,#0a0f17 55%,#07090d 100%) #07090d}
button{font:inherit;cursor:pointer;min-height:44px;border:1px solid var(--line);background:var(--surface);color:var(--text);border-radius:999px;padding:0 18px;transition:background .18s,border-color .18s,color .18s}
button:hover{background:#ffffff12;border-color:#ffffff26}
button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
button[aria-pressed=true]{background:#ffffff17;border-color:#ffffff26;color:#fff}
@keyframes a{from{opacity:0;transform:translateY(8px)}}input{outline:none;caret-color:var(--accent)}
::-webkit-scrollbar{width:5px}::-webkit-scrollbar-thumb{background:#ffffff26;border-radius:5px}
header button{white-space:nowrap}
header .brand{display:flex;align-items:center;gap:10px;border:0;background:transparent;font-size:17px;font-weight:500;padding:0 8px;margin-right:16px}
header .brand:before{content:'';width:8px;height:8px;border-radius:50%;background:var(--accent);box-shadow:0 0 12px var(--accent)}
header .tab{min-height:32px;padding:0 14px;border:0;background:transparent;font-size:14px;font-weight:400;color:var(--muted)}
header .tab:hover{color:var(--text);background:#ffffff0a}
header .tab[aria-pressed=true]{background:#ffffff14;color:#fff}
header .mic{min-height:30px;display:flex;align-items:center;gap:8px;font-size:13px;margin-left:auto;padding:0 14px}
header .mic:before{content:'';width:6px;height:6px;border-radius:50%;background:#58e0a8}
header .mic.off:before{background:#6d7785}
header .win{border:0;background:transparent;width:42px;padding:0;min-height:34px;color:var(--muted)}
@media(max-width:1119px){header .tab{padding:0 9px}header .brand{margin-right:4px}}
#bar{background:#ffffff0a;border:1px solid var(--line);border-radius:999px;box-shadow:0 12px 40px #0005;transition:border-color .2s}
#bar:focus-within{border-color:#5cc8ff66}
#bar input::placeholder{color:#728094}
#bar button{width:44px;min-height:44px;padding:0;flex:none;display:grid;place-items:center;border:0}
#bar svg{width:20px;height:20px;pointer-events:none}
#bar .talk{background:var(--accent);color:#04121c}
#bar .talk:hover{background:#82d5ff}
#bar .go{background:transparent;color:var(--muted)}
#bar .go:hover{color:#fff;background:#ffffff10}
.seg{position:absolute;left:50%;transform:translateX(-50%);top:72px;display:flex;gap:2px;padding:4px;border-radius:999px;background:var(--surface);border:1px solid #ffffff0d;pointer-events:auto}
.seg button{min-height:32px;border:0;background:transparent;font-size:14px;color:var(--muted);white-space:nowrap}
.seg button[aria-pressed=true]{background:#ffffff17;color:#fff}
.mini{min-height:30px;padding:0 14px;font-size:13px;flex:none}
.modelTools{padding:18px 20px;background:#11202b;border:1px solid #5cc8ff23;border-radius:18px;margin-bottom:16px}
.modelTools button{min-height:34px;font-size:14px;padding:0 16px}
.modelSwitch{display:flex;align-items:center;gap:10px;flex:none;padding:0 4px;background:none;border:none;font-size:14px;color:var(--muted)}
.modelSwitch i{width:44px;height:26px;border-radius:16px;background:#3a444f;position:relative;transition:background .18s}
.modelSwitch i:after{content:'';position:absolute;left:4px;top:4px;width:18px;height:18px;background:white;border-radius:50%;transition:transform .18s}
.modelSwitch[aria-checked=true]{color:var(--accent)}
.modelSwitch[aria-checked=true] i{background:var(--accent)}
.modelSwitch[aria-checked=true] i:after{transform:translateX(18px);background:#091925}
.modelSwitch:disabled{opacity:.42;cursor:default}
.row{box-sizing:border-box;display:flex;align-items:center;gap:16px;width:100%;text-align:left;padding:13px 18px;margin-bottom:8px;border:1px solid #ffffff0d;border-radius:16px;background:var(--surface);animation:a .35s ease backwards}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}`)
let fieldCanvas=el(document.body,'canvas','position:absolute;inset:0;width:100%;height:100%;pointer-events:none')
const field=Visuals.createField(fieldCanvas)
const canvas=el(document.body,'canvas','position:absolute;inset:0;width:100%;height:100%;z-index:1')
const nav=el(document.body,'div','position:absolute;inset:0;z-index:2;pointer-events:none'),footer=el(document.body,'div','z-index:3')
footer.id='bar'
const talk=btn(footer,'',()=>act('record'));talk.className='talk';talk.title='Talk to Jarvis';talk.setAttribute('aria-label',talk.title)
const input=el(footer,'input','flex:1;min-width:0;background:transparent;border:0;color:var(--text);font:inherit;padding:0 12px')
input.placeholder='Type a request or say “Jarvis” anywhere in a sentence…'
const send=()=>{let text=input.value.trim();if(!text)return;input.value='';const i=PAGES.findIndex(p=>p.n.toLowerCase()===text.toLowerCase()||p.g.toLowerCase()===text.toLowerCase());if(i>=0)return orb.go(i,text);orb.go(0);act('submit',text)}
const goButton=btn(footer,'',send);goButton.className='go';goButton.title='Send';goButton.setAttribute('aria-label','Send')
input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)send()}
input.oninput=()=>act('typing')
document.onkeydown=e=>{if(!onboarding&&!dialog.open&&e.key==='Escape'){dismiss();orb.go(0)}}
const TAU=Math.PI*2
// Colour pairs for each thing Jarvis can be doing.
const MOODS={idle:['#8fd6ff','#4a7dff'],listening:['#8ff5e2','#35b8ff'],thinking:['#c3b5ff','#5b8cff'],speaking:['#f1faff','#5cc8ff'],playing:['#8fd6ff','#6a78ff']}
const rgb=hex=>[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255)
// Playback controls stay mounted while conversational pages change.
const dock=el(document.body,'div')
dock.id='player'
el(document.head,'style','',`
#player{position:absolute;bottom:94px;left:50%;transform:translateX(-50%);display:none;grid-template-columns:minmax(0,1fr) minmax(310px,1.25fr) minmax(0,1fr);align-items:center;gap:22px;z-index:3;box-sizing:border-box;width:min(1100px,95%);background:#0f141cf2;border:1px solid var(--line);border-radius:22px;box-shadow:0 18px 55px #0007;padding:11px 19px}
#player .rail{display:flex;gap:7px;align-items:center;min-width:0}
#player button{min-height:0;height:33px;min-width:33px;padding:0;display:grid;place-items:center;border:none;background:transparent;color:#a9cbdc;position:relative;transition:background .15s,color .15s,transform .15s}
#player button:hover{background:#5cc8ff17;color:white;transform:scale(1.06)}
#player button:active{transform:scale(.93)}
#player svg{width:19px;height:19px;pointer-events:none}
#player button.main{width:39px;height:39px;border-radius:50%;background:#eef3f8;color:#0b1119}
#player .main svg{width:21px;height:21px}
#player button[aria-pressed=true]{color:var(--accent)}
#player .bars{height:46px;width:46px;flex:none;border-radius:13px;display:flex;align-items:center;justify-content:center;gap:3px;background:#ffffff0a}
#player .bars i{display:block;width:2px;border-radius:3px;background:var(--accent);animation:level .9s ease-in-out infinite alternate}
@keyframes level{from{transform:scaleY(.35)}to{transform:scaleY(1.08)}}
#player input[type=range]{appearance:none;cursor:pointer;height:4px;outline-offset:6px;border-radius:10px;margin:7px 3px;min-width:0;background:linear-gradient(90deg,var(--accent) var(--progress),#5cc8ff26 var(--progress))}
#player input[type=range]::-webkit-slider-thumb{appearance:none;border:none;height:10px;width:10px;border-radius:50%;background:#ecf3ff;box-shadow:0 0 9px #9ccaff62}
#player .time{font-size:12px;color:#8a97a8;font-variant-numeric:tabular-nums;min-width:30px}
@keyframes spin{to{transform:rotate(360deg)}}
#player .busy svg{animation:spin .9s linear infinite}
@media(max-width:1120px){#player{gap:12px;padding-inline:14px}#player .rail{gap:4px}}
`)
const paths={
 mic:'M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3Z M5 11a7 7 0 0 0 14 0 M12 18v3',send:'M5 12h14 M13 6l6 6-6 6',
 restart:'M5 5v14 M19 5L8 12l11 7Z',next:'M19 5v14 M5 5l11 7-11 7Z',
 toggle:'M7 4v16l13-8Z',pause:'M7 5h3v14H7Z M14 5h3v14h-3Z',
 busy:'M21 12a9 9 0 1 1-9-9',retry:'M3 5v6h6 M3 11a9 9 0 1 1 2 7',
 save:'M12 21 4 13C-3 5 7 0 12 7 17 0 27 5 20 13Z',
 reject:'M3 5h14v10H11l-2 6q-4 0-2-6H5q-3 0-3-3Z M21 5v10',
 video:'M3 5h18v14H3Z M10 9l5 3-5 3Z',queue:'M3 6h17M3 12h11M3 18h8M17 14l5 3-5 3Z',
 volume:'M3 9h4l5-4v14l-5-4H3Z M16 9q3 3 0 6 M19 6q6 6 0 12',
 muted:'M3 9h4l5-4v14l-5-4H3Z M16 10l5 5 M21 10l-5 5'
}
function icon(b,k,fill=false){
 if(b.dataset.icon===k+fill)return
 b.dataset.icon=k+fill
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path')
 svg.setAttribute('viewBox','0 0 24 24')
 for(const [name,v] of Object.entries({d:paths[k],stroke:'currentColor','stroke-width':'1.65','stroke-linecap':'round','stroke-linejoin':'round',fill:fill?'currentColor':'none'}))path.setAttribute(name,v)
 svg.append(path);b.replaceChildren(svg)
}
icon(talk,'mic');icon(goButton,'send')
function rail(parent,css=''){const r=el(parent,'div',css);r.className='rail';return r}
function control(parent,key,name,fn){
 const b=btn(parent,'',fn||(()=>act(key)))
 b.title=name;b.setAttribute('aria-label',name);icon(b,key);return b
}
const left=rail(dock)
const bars=el(left,'div','margin-right:6px');bars.className='bars'
;[10,20,28,16,12].forEach((n,i)=>el(bars,'i','height:'+n+'px;animation-delay:-'+i*.37+'s'))
const meta=el(left,'div','flex:1;min-width:0')
const truncate='white-space:nowrap;overflow:hidden;text-overflow:ellipsis'
const song=el(meta,'div','font-size:16px;font-weight:500;'+truncate)
const artist=el(meta,'div','font-size:13px;margin-top:2px;color:#8a97a8;'+truncate)
const love=control(left,'save','Save to favorites')
const middle=el(dock,'div'),buttons=rail(middle,'justify-content:center;gap:18px')
control(buttons,'restart','Restart song')
const play=control(buttons,'toggle','Play or pause');play.className='main'
control(buttons,'next','Next song')
const timeline=rail(middle,'margin-top:5px')
const clock=el(timeline,'span');clock.className='time'
function slider(parent,name,style){
 const bar=el(parent,'input',style)
 bar.type='range';bar.setAttribute('aria-label',name)
 bar.paint=()=>bar.style.setProperty('--progress',100*Number(bar.value)/Math.max(1,Number(bar.max||100))+'%')
 bar.oninput=()=>{bar.dragging=true;bar.paint();if(name==='seek')clock.textContent=fmt(bar.value)}
 bar.onchange=()=>{bar.dragging=false;act(name,bar.value)}
 bar.onpointercancel=bar.onblur=()=>bar.dragging=false
 return bar
}
const seek=slider(timeline,'seek','flex:1')
const end=el(timeline,'span','text-align:right');end.className='time'
const right=rail(dock,'justify-content:flex-end')
control(right,'reject','Dislike and skip')
const video=control(right,'video','Show video')
const queue=control(right,'queue','Up next')
el(right,'div','height:20px;width:1px;background:#ffffff24;margin:0 6px')
let beforeMute=48
const mute=control(right,'volume','Mute',()=>{if(+volume.value)beforeMute=+volume.value;act('volume',+volume.value?0:beforeMute)})
const volume=slider(right,'volume','width:85px')
const fmt=n=>Math.floor(n/60)+':'+String(n%60).padStart(2,'0')
function transport(s,home){
 dock.style.display=home&&s.track?'grid':'none'
 if(!home||!s.track)return
 song.title=song.textContent=s.track;artist.textContent=s.loading||s.artist
 artist.title=s.timing||s.loading||s.artist
 artist.style.color=s.loading?'#ffbc63':'#a3b0c0'
 seek.disabled=!!s.loading||!s.duration
 if(!seek.dragging){clock.textContent=fmt(s.position);seek.max=s.duration||1;seek.value=s.position;seek.paint()}
 end.textContent=fmt(s.duration)
 if(!volume.dragging){volume.value=s.volume;volume.paint()}
 video.setAttribute('aria-pressed',s.video);video.title=s.video?'Return to orb':'Show video'
 play.disabled=s.play==='Loading…';play.classList.toggle('busy',play.disabled)
 icon(play,play.disabled?'busy':s.play==='Pause'?'pause':s.play==='Retry'?'retry':'toggle',s.play==='Pause'||s.play==='Play')
 play.title=s.loading||s.play;play.setAttribute('aria-label',play.title)
 for(const i of bars.children)i.style.animationPlayState=s.play==='Pause'?'running':'paused'
 queue.title='Up next · '+s.count+' songs'
 icon(mute,s.volume?'volume':'muted');mute.title=s.volume?'Mute':'Restore volume'
 icon(love,'save',s.saved);love.setAttribute('aria-pressed',s.saved);love.title=s.saved?'Remove favorite':'Save to favorites'
}
const drawer=el(document.body,'aside','display:none;position:absolute;top:64px;right:16px;bottom:177px;z-index:5;width:min(430px,40vw);border:1px solid #ffffff14;background:#10151df7;box-shadow:0 20px 80px #000a;border-radius:20px;padding:18px;flex-direction:column;gap:12px')
const row=el(drawer,'div','display:flex;align-items:center;gap:6px')
const choices=el(row,'select','flex:1;min-width:0;color:#fff;font:inherit;background:#171e28;color-scheme:dark;border-radius:12px;padding:10px;border:0')
choices.onchange=()=>act('catalog',choices.value)
btn(row,'Import',()=>act('import'))
function dismiss(){locations.style.display='none';if(drawer.style.display!=='none'){drawer.style.display='none';act('dismiss')}}
btn(row,'×',dismiss)
const filter=el(drawer,'input','font:inherit;color:white;background:transparent;border:0;border-bottom:1px solid #ffffff1f;padding:6px')
filter.placeholder='Filter songs or artists'
const summary=el(drawer,'div','font-size:13px;color:#9fb7df')
const results=el(drawer,'div','overflow:auto;flex:1')
let activeList
function displaySongs(){
 const {rows,version,key,total}=activeList
 const query=filter.value.toLowerCase()
 const ids=rows.map((_,i)=>i).filter(i=>(rows[i][0]+' '+rows[i][1]).toLowerCase().includes(query))
 summary.textContent=ids.length+' of '+total+' tracks · '+rows.filter(r=>r[2]).length+' ready'
 results.replaceChildren()
 let cursor=0
 function more(){
 const limit=Math.min(ids.length,cursor+60)
 for(;cursor<limit;cursor++){
 const i=ids[cursor], [title,by,ready]=rows[i]
 const item=btn(results,'',()=>{act('select',version+':'+i);dismiss();orb.go(0)},'display:block;width:100%;text-align:left;padding:10px;border:0;border-radius:10px;background:transparent')
 item.onmouseenter=()=>item.style.background='#ffffff0f'
 item.onmouseleave=()=>item.style.background='transparent'
 el(item,'div','overflow-wrap:anywhere',title)
 el(item,'div','font-size:13px;color:#8a97a8',by+(ready?'':' · Find on YouTube'))
 }
 }
 results.onscroll=()=>{if(results.scrollHeight-results.scrollTop-results.clientHeight<220)more()}
 more()
}
filter.oninput=displaySongs
const locations=el(document.body,'aside','display:none;position:absolute;top:70px;bottom:178px;right:18px;width:min(470px,43vw);box-sizing:border-box;padding:18px;overflow:auto;border:1px solid var(--line);background:#10151dfa;border-radius:20px;z-index:6')
bridge.paths.connect(raw=>{
 const {version,paths,exact,partial,copied}=JSON.parse(raw)
 dismiss()
 locations.replaceChildren()
 if(!paths?.length)return
 if(orb.live.video)act('hideVideo')
 locations.style.display='block'
 const header=el(locations,'div','display:flex;align-items:center;gap:12px')
 el(header,'strong','flex:1',exact?'Exact matches · '+exact:'Closest names')
 btn(header,'Close',dismiss)
 el(locations,'p','font-size:13px;color:var(--muted)',[copied?'Path copied':'Select a path to copy it',partial?'Partial search':'',exact>paths.length?'First '+paths.length+' shown':''].filter(Boolean).join(' · '))
 paths.forEach((path,i)=>{
 const b=btn(locations,'',()=>act('copyPath',version+':'+(i+1)),'display:block;text-align:left;width:100%;border-radius:12px;font-size:14px;line-height:1.5;overflow-wrap:anywhere;padding:12px;margin-bottom:8px')
 el(b,'span','color:var(--accent)',(i+1)+'  ·  ')
 el(b,'span','',path)
 b.title='Copy path'
 })
})
bridge.catalog.connect(raw=>{
 locations.style.display='none'
 const next=JSON.parse(raw),same=drawer.style.display==='flex'&&next.key===activeList?.key
 const old=same?results.scrollTop:0
 activeList=next
 if(orb.live.video)act('hideVideo')
 if(!same)filter.value=''
 drawer.style.display='flex'
 choices.replaceChildren()
 for(const [key,name] of [['queue','Up next'],['all','Library'],['favorites','Favorites'],...next.groups])choices.add(new Option(name,key))
 choices.value=next.key
 displaySongs();results.scrollTop=old
})
class LivingOrb{
 constructor(){
 Object.assign(this,{state:{at:0},mx:0,my:0,cx:.5,cy:.4,S:130,dim:1,ang:0,px:-99,py:-99,nodes:[],links:[],data:{},live:{},frames:0,bootAt:0,renderer:field.renderer,
  moods:{listen:0,think:0,speak:0,play:0},level:0,colors:MOODS.idle.map(rgb),history:new Array(48).fill(0),historyAt:0})
 this.go(0)
 const q=matchMedia('(prefers-reduced-motion:reduce)')
 let last=0
 const loop=ms=>{requestAnimationFrame(loop);if(document.hidden||this.live.suspended||ms-last<(q.matches?150:field.renderer==='webgl2'?15:33))return;last=ms;this.draw(q.matches?0:ms/1000,q.matches,ms)}
 requestAnimationFrame(loop)
 }
 setState(update){Object.assign(this.state,update);this.render()}
 graph(g,cx,cy,S,ky,sy,kx,sx){
 const P=this.nodes.map(n=>{const X=n.p[0]*ky+n.p[2]*sy,Z=-n.p[0]*sy+n.p[2]*ky,Y=n.p[1]*kx-Z*sx,z=n.p[1]*sx+Z*kx,s=3.4/(3.4+z);return[cx+X*S*s,cy+Y*S*s,s]})
 let near=null,best=196
 P.forEach((p,i)=>{const d=(p[0]-this.px)**2+(p[1]-this.py)**2;if(d<best){best=d;near=i}})
 this.near=near
 const sel=this.state.sel,f=near!==null?near:sel?sel.i:null,lit=new Set([f])
 g.lineWidth=1
 this.links.forEach(([a,b])=>{const on=a===f||b===f;if(on){lit.add(a);lit.add(b)}g.strokeStyle=on?'#5cc8ff':'rgba(255,255,255,'+(f===null?.11:.04)+')';g.beginPath();g.moveTo(P[a][0],P[a][1]);g.lineTo(P[b][0],P[b][1]);g.stroke()})
 g.textAlign='center'
 this.nodes.forEach((n,i)=>{
 const p=P[i],on=f===null||lit.has(i)
 g.globalAlpha=on?1:.25
 if(n.hub){g.fillStyle='rgba(92,200,255,.14)';g.beginPath();g.arc(p[0],p[1],15*p[2],0,TAU);g.fill()}
 g.fillStyle=n.hub?'#5cc8ff':'#dbe6f2';g.beginPath();g.arc(p[0],p[1],(n.hub?5.5:3)*p[2],0,TAU);g.fill()
 if(n.hub||(f!==null&&lit.has(i))){g.font=(n.hub?'14px':'12px')+' Outfit,sans-serif';g.fillStyle='#eef3f8';g.fillText(n.name,p[0],p[1]-20*(n.hub?1:.6))}
 })
 g.globalAlpha=1
 }
 open(){const i=this.near;if(i===null||i===undefined)return;const n=this.nodes[i],links=this.links.filter(l=>l.includes(i)).slice(0,5).map(([a,b])=>this.nodes[a===i?b:a].name);this.setState({sel:{i,name:n.name,group:n.group,links}})}
 // Fade the sphere in again, for example after first-run setup.
 wake(){this.bootAt=0;this.go(0)}
 draw(t,still,ms){
 const W=innerWidth,H=innerHeight,d=Math.min(devicePixelRatio||1,1.5)
 const home=this.state.at===0,gr=PAGES[this.state.at].n==='Graph'
 const dt=Math.min(.08,(ms-(this.last||ms-16))/1000)
 this.last=ms;this.frames++
 if(!this.bootAt)this.bootAt=ms
 const e=still?1:1-Math.exp(-dt*8)
 // Ease between moods so nothing snaps.
 const phase=this.live.phase||'idle'
 for(const [key,name] of [['listen','listening'],['think','thinking'],['speak','speaking'],['play','playing']])this.moods[key]+=((phase===name)-this.moods[key])*e
 const heard=Math.min(1,(this.live.level||0)*1.25)
 this.level+=(heard-this.level)*(1-Math.exp(-dt*(heard>this.level?28:7)))
 MOODS[phase].map(rgb).forEach((target,i)=>this.colors[i]=this.colors[i].map((v,j)=>v+(target[j]-v)*e*.7))
 if(ms-this.historyAt>33){this.historyAt=ms;this.history.unshift(this.level);this.history.pop()}
 const track=!!this.live.track
 this.cx+=((onboarding?.23:.5)-this.cx)*e
 this.cy+=((onboarding?.48:gr?.6:track?.33:.4)-this.cy)*e
 this.S+=((onboarding?Math.min(W*.13,H*.19):gr?Math.min(W*.24,H*.24):Math.min(W*.16,H*(track?.15:.2)))-this.S)*e
 // Only the home screen and first-run setup have the sphere. Other pages stay quiet.
 this.dim+=((home||onboarding?1:0)-this.dim)*e
 const cx=W*this.cx,cy=H*this.cy,S=this.S
 if(gr&&this.near==null&&!still)this.ang+=dt*.05
 const yaw=gr?this.ang:t*.12+this.mx*.6,pitch=(gr?.6:.3)+this.my*.4
 const boot=still?1:Math.min(1,(ms-this.bootAt)/1400)
 field.draw({width:W,height:H,dpr:d,time:t,center:[cx,cy],scale:S,yaw,pitch,boot,dim:this.dim,dust:boot*(.4+.6*this.dim),
  listen:this.moods.listen,think:this.moods.think,speak:this.moods.speak,play:this.moods.play,level:this.level,
  colorA:this.colors[0],colorB:this.colors[1]})
 const w=Math.round(W*d),h=Math.round(H*d)
 if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
 const g=canvas.getContext('2d');g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,W,H)
 if(!gr)Visuals.drawHalo(g,{x:cx,y:cy,r:S,time:still?0:t,alpha:this.dim*boot,level:this.level,history:this.history,
  rgb:this.colors[1].map(v=>Math.round(v*255)).join(','),voice:Math.max(this.moods.listen,this.moods.speak),
  busy:this.live.loading?1:this.moods.think})
 if(gr)this.graph(g,cx,cy,S,Math.cos(yaw),Math.sin(yaw),Math.cos(pitch),Math.sin(pitch))
 else this.near=null
 }
 go(at){
 dismiss()
 if(this.live.video)act('hideVideo')
 this.setState({at,sel:null})
 // Memory and the open apps may have changed since the page was last drawn.
 if(at)act(PAGES[at].n==='Local AI'?'models':'refresh')
 }
 build(data){
 const scrolled=this.list?.scrollTop||0
 this.data=data;this.nodes=[];this.links=[];this.state.sel=null
 const groups=Object.entries(data.graph)
 groups.forEach(([name,items],k)=>{
 const a=k/groups.length*TAU,hub=this.nodes.length
 this.nodes.push({name,group:name,hub:true,p:[Math.cos(a),0,Math.sin(a)]})
 items.forEach((item,j)=>{
 let d=.25+.55*Math.sqrt((j+1)/items.length),q=j*2.39996
 this.links.push([hub,this.nodes.length])
 this.nodes.push({name:item,group:name,p:[Math.cos(a)+d*Math.cos(q),.3*Math.sin(3*q),Math.sin(a)+d*Math.sin(q)]})
 })})
 if(this.state.at){this.render();if(this.list)this.list.scrollTop=scrolled}
 }
 sync(info){
 this.live=info
 const on=info.wake==='on'
 this.mute.textContent={on:'Mic on',starting:'Mic starting…',off:'Mic off'}[info.wake];this.mute.classList.toggle('off',!on)
 this.mute.title=on?'Stop listening for Jarvis':'Listen for Jarvis'
 transport(info,!this.state.at)
 if(this.title){
 this.caption.style.top=info.track?'min(60%,calc(100% - 270px))':'68%'
 this.title.textContent=info.title
 this.line.textContent=info.line
 this.line.title=info.line
 }
 }
 render(){
 nav.replaceChildren();this.title=null;this.list=null
 const at=this.state.at,P=PAGES[at],home=at===0
 const header=el(nav,'header','position:absolute;z-index:2;top:0;left:0;right:0;height:60px;display:flex;align-items:center;gap:2px;padding:0 10px 0 20px')
 header.onmousedown=e=>{if(e.target===header)act('move')}
 header.ondblclick=e=>{if(e.target===header)act('max')}
 btn(header,'Jarvis',()=>this.go(0)).className='brand'
 const pick=g=>this.go(PAGES.findIndex(p=>p.g===g))
 groups.forEach(g=>btn(header,g,()=>pick(g),'',P.g===g).className='tab')
 btn(header,'Library',()=>act('library')).className='tab'
 this.mute=btn(header,'Mic',()=>act('mute'));this.mute.className='mic'
 const controls=el(header,'div','display:flex;margin-left:10px')
 ;[['─','min'],['☐','max'],['✕','close']].forEach(([s,k])=>btn(controls,s,()=>act(k)).className='win')
 footer.style.cssText='position:absolute;z-index:3;bottom:20px;left:50%;transform:translateX(-50%);display:flex;align-items:center;gap:6px;padding:6px;box-sizing:border-box;width:min(620px,92%)'
 if(home){
 this.caption=el(nav,'div','pointer-events:auto;position:absolute;left:10%;right:10%;top:68%;text-align:center')
 this.title=el(this.caption,'h1','margin:0;font-size:clamp(24px,4vh,32px);font-weight:300;text-overflow:ellipsis;overflow:hidden;white-space:nowrap','Jarvis')
 this.line=el(this.caption,'div','margin:6px auto 0;color:var(--muted);max-width:640px;line-height:21px;max-height:42px;overflow:auto','Waking up…')
 if(this.live.title)this.sync(this.live)
 return
 }
 if(this.live.title)this.sync(this.live)
 const sub=el(nav,'div');sub.className='seg'
 PAGES.filter(p=>p.g===P.g).forEach(p=>btn(sub,p.n,()=>this.go(PAGES.indexOf(p)),'',p===P))
 const panel=el(nav,'section','position:absolute;left:calc(50% - min(380px,46%));width:min(760px,92%);top:136px;bottom:96px;overflow:auto;animation:a .3s ease backwards;'+(at===1?'pointer-events:none;text-align:center':''))
 el(panel,'h1','margin:0 0 16px;font-size:30px;font-weight:300',P.n)
 if(at===1){
 el(panel,'div','color:var(--muted)','Hover to trace links. Click a point to open it.')
 const n=this.state.sel
 if(n){
 const note=el(nav,'aside','position:absolute;right:24px;top:150px;width:250px;max-height:50vh;overflow:auto;padding:18px 20px;border-radius:20px;background:#10151df2;border:1px solid var(--line)')
 el(note,'div','font-size:21px;overflow-wrap:anywhere',n.name)
 n.links.forEach(t=>el(note,'p','color:var(--muted)',t))
 btn(note,'Close',()=>this.setState({sel:null}))
 }
 return
 }
 this.list=panel
 if(P.n==='Activity')el(panel,'p','color:var(--muted);margin:-8px 0 14px','Ask Jarvis “what did I do yesterday?”')
 const rows=this.data.pages?.[P.n]||[]
 if(!rows.length)el(panel,'p','color:var(--muted)',P.n==='Activity'?'Nothing recorded yet. App tracking is under System, Settings.':'Nothing saved yet.')
 const list=el(panel,'div')
 const removes=['forget','forget_song','forget_app','unassign','wipe']
 const queries=this.queries||(this.queries={})
 function display(query=''){
 queries[P.n]=query
 list.replaceChildren()
 const wanted=query.toLowerCase()
 rows.filter(row=>!wanted||row[3]==='modelTools'||(row[3]!=='head'&&(row[0]+' '+row[1]+' '+(row[4]||'')).toLowerCase().includes(wanted))).forEach(([name,sub,label,key,arg,disabled],j)=>{
 if(key==='head'){el(list,'div','margin:18px 6px 8px;font-size:13px;color:var(--muted)',name);return}
 if(key==='modelTools'){
 const box=el(list,'div');box.className='modelTools'
 el(box,'div','font-size:19px;overflow-wrap:anywhere',name)
 const detail=el(box,'div','font-size:14px;color:#a9b9c8;margin:6px 0 14px',arg?'Scanning local drives… '+sub:sub)
 detail.setAttribute('role','status')
 const controls=el(box,'div','display:flex;gap:8px;flex-wrap:wrap')
 for(const [txt,op] of [['Add folder','addModelFolder'],['Refresh','refreshModels'],[label,'scanModels']]){
 const b=btn(controls,txt,()=>act(op));b.disabled=disabled&&op!=='scanModels'
 }
 return
 }
 if(key==='modelSwitch'){
 const row=el(list,'div');row.className='row'
 const text=el(row,'div','min-width:0;flex:1;overflow-wrap:anywhere')
 el(text,'div','font-size:17px',name)
 el(text,'div','font-size:13px;color:var(--muted);margin-top:3px',sub)
 const path=el(text,'div','font-size:12px;color:#8698aa;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-top:4px',arg);path.title=arg
 const on=label==='On'
 const b=el(row,'button','',label);b.className='modelSwitch';el(b,'i')
 b.setAttribute('role','switch');b.setAttribute('aria-checked',on);b.setAttribute('aria-label',name)
 b.disabled=disabled;b.onclick=()=>{b.disabled=true;act(on?'stopModel':'useModel',arg)}
 return
 }
 const remove=removes.includes(key)
 const b=el(list,key&&!remove?'button':'div','animation-delay:'+Math.min(.3,j*.04)+'s');b.className='row'
 const c=el(b,'span','flex:1;min-width:0;overflow-wrap:anywhere')
 el(c,'span','display:block;font-size:17px;font-weight:400;white-space:pre-wrap',name)
 el(c,'span','display:block;font-size:13px;color:var(--muted)',sub)
 if(remove){const x=btn(b,label,()=>act(key,arg??''));x.className='mini';x.setAttribute('aria-label',label+' '+name)}
 else if(key){el(b,'span','font-size:13px;color:var(--accent);white-space:nowrap',label);b.onclick=()=>act(key,arg??'')}
 })}
 if(['Chat','Notes','Apps','Music memory','Local AI'].includes(P.n)){
 const f=el(panel,'input','box-sizing:border-box;width:100%;background:var(--surface);color:white;border:1px solid var(--line);padding:11px 18px;margin-bottom:12px;border-radius:999px;font:inherit')
 f.placeholder='Search '+P.n.toLowerCase();f.value=queries[P.n]||'';f.oninput=()=>display(f.value);panel.insertBefore(f,list)
 display(f.value)
 }else display()
 }
}
const orb=new LivingOrb()
window.__orb=orb
const dialog=el(document.body,'dialog')
dialog.id='transfer'
el(document.head,'style','',`
#transfer{border:1px solid #ffffff14;background:#10151d;box-shadow:0 40px 140px #000c;border-radius:24px;color:#eef3ff;width:min(540px,80vw);padding:32px;font:inherit}
#transfer::backdrop{background:#03060ecc;backdrop-filter:blur(12px)}
#transfer h2{font-size:36px;font-weight:400;letter-spacing:-1px;margin:10px 0}
#transfer p{color:#adbbdb;font-size:15px;line-height:1.5}
#transfer select,#transfer input,.linkrows select{color-scheme:dark;color:#ecf0ff;border:1px solid #ffffff17;border-radius:12px;background:#171e28;font:inherit;min-width:0;padding:12px}
.linkrows {max-height:215px;overflow:auto;display:flex;flex-direction:column;gap:8px;margin:16px 0 12px;padding-right:4px}
.linkrows .item{display:flex;align-items:center;gap:7px}
.linkrows button{min-height:36px;padding:0 11px}
.linkrows input{flex:1;min-width:0}
#intro .linkrows select,#transfer .linkrows select{width:124px;padding:11px;font-size:14px}
#transfer .primary{background:#5cc8ff;border:none;color:#02121f;font-weight:500;padding:0 24px}
#transfer .primary:disabled{opacity:.5}
#transfer button:hover{transform:translateY(-1px)}
#transfer .minor{background:none;border:0;padding:0 4px;color:#afc4ff;font-size:14px}
`)
function linkFields(parent,model,activities){
 const rows=el(parent,'div');rows.className='linkrows'
 const redraw=()=>{
 rows.replaceChildren()
 for(const item of model.links){
 const row=el(rows,'div');row.className='item'
 const field=el(row,'input');field.type='url';field.value=item.link;field.placeholder='Spotify or YouTube playlist URL';field.maxLength=2048
 field.oninput=()=>item.link=field.value.trim()
 field.onpaste=e=>{
 const parts=e.clipboardData.getData('text/plain').trim().split(/\s+/)
 if(parts.length<2)return
 e.preventDefault()
 item.link=parts.shift()
 model.links.splice(model.links.indexOf(item)+1,0,...parts.map(link=>({link,activity:item.activity})))
 redraw()
 }
 const select=el(row,'select');select.title='When do you listen to this playlist?'
 select.add(new Option('Any activity',''))
 for(const v of new Set(activities.filter(Boolean)))select.add(new Option(v,v))
 select.value=item.activity;select.onchange=()=>item.activity=select.value
 const remove=btn(row,'×',()=>{model.links.splice(model.links.indexOf(item),1);if(!model.links.length)model.links.push({link:'',activity:''});redraw()})
 remove.title='Remove playlist'
 }
 }
 redraw()
 btn(parent,'＋ Add playlist',()=>{model.links.push({link:'',activity:''});redraw();rows.scrollTop=rows.scrollHeight;rows.lastChild.firstChild.focus()},'min-height:37px;font-size:14px')
}
const invalidLinks=rows=>rows.some(({link})=>link.trim()&&!/^(?:spotify:playlist:[\w]+|https:\/\/(?:[\w-]+\.)?(?:spotify\.com|spotify\.link|spoti\.fi|youtube\.com|youtu\.be)\/)/i.test(link))
let pendingImport=false,importModel={links:[{link:'',activity:''}]},importStatus=''
function showImport(){
 if(orb.live.video)act('hideVideo')
 dialog.replaceChildren()
 el(dialog,'div','font-size:13px;color:#5cc8ff','Your library')
 btn(dialog,'×',()=>dialog.close(),'position:absolute;right:22px;top:20px;min-height:34px;padding:0;width:34px')
 el(dialog,'h2','','Bring your playlists')
 el(dialog,'p','','Paste one link or several at once. Choose an activity for each playlist, or leave it open.')
 linkFields(dialog,importModel,orb.data.activities||[])
 const status=el(dialog,'p','color:#5cc8ff;font-size:14px;min-height:20px',importStatus);status.id='importStatus'
 const actions=el(dialog,'div','display:flex;gap:14px;flex-wrap:wrap;align-items:center;border-top:1px solid #ffffff18;padding-top:20px')
 for(const [label,key] of [['Spotify','connect'],['YouTube','youtube'],['CSV or JSON','file']]){
 const more=btn(actions,label,()=>{dialog.close();act(key)});more.className='minor'
 }
 const start=btn(actions,'Import playlists',()=>{
 if(invalidLinks(importModel.links)){status.textContent='Check the playlist links and try again.';return}
 act('batch',JSON.stringify(importModel.links))
 },'margin-left:auto')
 start.className='primary';start.disabled=pendingImport
 if(!dialog.open)dialog.showModal()
}
bridge.importing.connect(raw=>{
 const event=JSON.parse(raw)
 importStatus=event.message
 pendingImport=['progress','busy'].includes(event.kind)
 if(event.kind==='done'){
 importModel.links=event.failed.length?event.failed.map(link=>importModel.links.find(x=>x.link===link)||{link,activity:''}):[{link:'',activity:''}]
 if(dialog.open){
 if(event.failed.length)showImport()
 else {dialog.close();act('library')}
 }
 }
 if(dialog.open){dialog.querySelector('#importStatus').textContent=importStatus;dialog.querySelector('.primary').disabled=pendingImport}
})

canvas.onpointerleave=()=>{orb.px=orb.py=-99;orb.mx=orb.my=0}
canvas.onpointermove=e=>{orb.px=e.clientX;orb.py=e.clientY;orb.mx=(orb.px/innerWidth-.5)*.4;orb.my=(orb.py/innerHeight-.5)*.4}
canvas.onclick=e=>{if(orb.state.at===1)orb.open();else if(!orb.state.at){if(drawer.style.display==='flex')dismiss();else act('record')}}
bridge.state.connect(s=>orb.sync(JSON.parse(s)))
bridge.library.connect(s=>orb.build(JSON.parse(s)))
// First-run profile, also available from System.
let onboarding=null
const intro=el(document.body,'div','display:none')
intro.id='intro'
el(document.head,'style','',`
#intro{position:fixed;inset:52px 0 0;z-index:10;align-items:center;justify-content:center;background:radial-gradient(ellipse at 22% 50%,#14263d55,transparent 55%),linear-gradient(100deg,transparent 38%,#0a0f17 62%);color:#edf3ff}
#intro .step{width:min(45vw,560px);margin-left:41vw;max-height:calc(100vh - 105px);overflow:auto;padding:16px 12px;animation:stepIn .42s cubic-bezier(.19,.9,.25,1)}
#intro h2{font-size:clamp(37px,3.7vw,62px);line-height:1.04;font-weight:400;letter-spacing:-.045em;margin:23px 0 14px;text-wrap:balance}
#intro p{color:#b4c0de;font-size:17px;line-height:1.5;margin:0 0 23px}
#intro input:not([type=checkbox]),#intro textarea,#intro select{box-sizing:border-box;width:100%;min-width:0;background:#171e28;color:#f5f8fc;border:1px solid #ffffff17;border-radius:14px;padding:14px 16px;font:inherit;outline:none}
#intro input:focus,#intro textarea:focus{border-color:#5cc8ff;box-shadow:0 0 0 3px #5cc8ff24}
#intro label{display:flex;align-items:center;gap:12px;margin:14px 0;line-height:1.4}
#intro input[type=checkbox]{width:19px;height:19px;accent-color:#5cc8ff}
#intro button{background:#ffffff09}
#intro button.next{background:#5cc8ff;color:#02121f;padding:0 26px;font-weight:500}
#intro .sub{font-size:14px;color:#9badd4;margin:10px 0}
@keyframes stepIn{from{opacity:0;transform:translateY(15px)}}
`)
// Soft original chord bed. No files, network requests, or long buffered clips.
let sound=null,muted=false
function fadeOut(){
 if(!sound)return
 const {ctx,master}=sound,t=ctx.currentTime
 master.gain.cancelScheduledValues(t);master.gain.setTargetAtTime(0,t,.15)
 sound=null;setTimeout(()=>ctx.close(),950)
}
function ambient(step){
 if(muted)return
 if(!sound){
 const ctx=new AudioContext(),master=ctx.createGain()
 master.gain.value=0;master.connect(ctx.destination);master.gain.setTargetAtTime(.057,ctx.currentTime,.65)
 const voices=[0,1,2,3,4].map(i=>{
 const note=ctx.createOscillator(),level=ctx.createGain(),swell=ctx.createOscillator(),amount=ctx.createGain()
 const pan=ctx.createStereoPanner();pan.pan.value=(i-2)*.26
 note.detune.value=i%2?3:-3
 level.gain.value=.17-.018*i;amount.gain.value=.055;swell.frequency.value=.054+.011*i
 swell.connect(amount).connect(level.gain);note.connect(level).connect(pan).connect(master)
 swell.start();note.start();return note
 })
 sound={ctx,master,voices}
 }
 const {ctx,master,voices}=sound
 ctx.resume().catch(()=>{})
 const chord=[[146.83,220,277.18,329.63,440],[123.47,185,277.18,293.66,369.99],[98,196,246.94,293.66,440],[110,220,277.18,329.63,493.88]][step]
 const t=ctx.currentTime
 voices.forEach((v,i)=>v.frequency.setTargetAtTime(chord[i],t,.16))
 for(let i=0;i<3;i++){
 const bell=ctx.createOscillator(),g=ctx.createGain(),start=t+.12+i*.15
 bell.frequency.value=chord[2+i]*2
 g.gain.setValueAtTime(0,start);g.gain.linearRampToValueAtTime(.13,start+.035);g.gain.exponentialRampToValueAtTime(.0001,start+2.6)
 bell.connect(g).connect(master);bell.start(start);bell.stop(start+2.7)
 }
}
window.addEventListener('pointerdown',()=>{if(onboarding&&sound?.ctx.state==='suspended')sound.ctx.resume()})
function showIntro(step){
 ambient(step)
 const p=onboarding
 intro.replaceChildren()
 intro.style.display='flex'
 nav.style.visibility='hidden'
 const chrome=el(intro,'div','position:fixed;top:0;left:0;right:0;height:52px;display:flex;align-items:center;padding:0 24px;font-size:17px;font-weight:500','Jarvis')
 chrome.onmousedown=e=>{if(e.target===chrome)act('move')}
 const audio=btn(chrome,muted?'Sound off':'Sound on',()=>{
 muted=!muted;audio.textContent=muted?'Sound off':'Sound on'
 act('quietIntro',muted?'1':'0')
 if(muted)fadeOut();else ambient(step)
 },'margin-left:auto;min-height:32px;font-size:14px')
 btn(chrome,'─',()=>act('min'),'margin-left:10px;border:0;background:none')
 btn(chrome,'✕',()=>act('close'),'border:0;background:none')
 footer.style.visibility='hidden'
 dock.style.visibility='hidden'
 const frame=el(intro,'div')
 frame.className='step'
 const trail=el(frame,'div','display:flex;align-items:center;gap:7px')
 for(let i=0;i<4;i++)el(trail,'span','height:4px;border-radius:5px;width:38px;background:'+(i<=step?'#5cc8ff':'#ffffff1f'))
 el(trail,'span','font-size:13px;margin-left:auto;color:var(--muted)',['Welcome','Interests','Activities','Music'][step])
 const heading=el(frame,'h2','',["What should I call you?",p.name.trim()?'What do you enjoy, '+p.name.trim()+'?':'What do you enjoy?','Connect your activities','Bring your music along'][step])
 heading.style.overflowWrap='anywhere'
 el(frame,'p','',[
 'I’m Jarvis, your personal DJ. Let’s make this space yours.',
 'Tell me what you do in your free time. Mention games, creative tools or other apps you use.',
 'Check which apps go with each activity. These are suggestions you can edit.',
 'Paste public Spotify or YouTube links together, or add them individually.'
 ][step])
 function field(key,hint,tag='input'){
 const f=el(frame,tag);f.value=p[key];f.placeholder=hint
 f.maxLength=key==='name'?50:600
 f.oninput=()=>p[key]=f.value
 return f
 }
 function check(key,label){
 const l=el(frame,'label'),b=el(l,'input');b.type='checkbox';b.checked=p[key]
 b.onchange=()=>p[key]=b.checked
 el(l,'span','',label)
 }
 let focus=null
 if(step===0){
 focus=field('name','Your first name or nickname')
 check('wake','Listen for “Jarvis” in any sentence, on this PC only')
 el(frame,'div','font-size:14px;color:#aebede','The microphone listens while Musicle is open. You can mute it anytime.')
 }else if(step===1){
 focus=field('interests','I play games with friends, write code and draw…','textarea')
 focus.rows=4
 const chips=el(frame,'div','display:flex;flex-wrap:wrap;gap:6px;margin-top:10px')
 for(const label of ['Gaming','Coding','Reading','Working out','Design'])btn(chips,'+ '+label,()=>{
 if(!p.interests.toLowerCase().includes(label.toLowerCase()))p.interests=focus.value=[p.interests,label].filter(Boolean).join(', ')
 },'font-size:14px;min-height:34px')
 }else if(step===2){
 const message=el(frame,'div','font-size:14px;color:#5cc8ff;margin-bottom:8px')
 const opened=el(frame,'div','display:flex;flex-wrap:wrap;gap:5px;max-height:76px;overflow:auto;margin-bottom:8px')
 const picker=el(frame,'select','margin-bottom:8px')
 const appName=exe=>p.detected.find(app=>app.exe===exe||app.name.toLowerCase()===exe)?.name||exe+' (not found)'
 const rows=el(frame,'div','max-height:170px;overflow:auto')
 const draw=()=>{
 rows.replaceChildren()
 for(const item of p.pairs){
 const pair=el(rows,'div','display:flex;align-items:center;gap:7px;margin-bottom:7px')
 el(pair,'div','flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:15px',appName(item.exe))
 const f=el(pair,'input','flex:1;padding:9px 11px')
 f.placeholder='Activity';f.value=item.activity;f.maxLength=60;f.oninput=()=>item.activity=f.value
 btn(pair,'×',()=>{p.pairs=p.pairs.filter(x=>x!==item);draw()},'min-height:34px')
 }}
 p.addApp=exe=>{exe=exe.toLowerCase();if(!p.pairs.some(x=>x.exe===exe))p.pairs.push({activity:'',exe});draw();rows.scrollTop=rows.scrollHeight}
 p.showApps=found=>{
 p.detected=found
 opened.replaceChildren();picker.replaceChildren()
 for(const app of found.filter(app=>app.open))btn(opened,app.name,()=>p.addApp(app.exe),'min-height:29px;padding:0 10px;font-size:13px')
 picker.add(new Option('Add an installed app…',''))
 for(const app of [...found].sort((a,b)=>a.name.localeCompare(b.name)))picker.add(new Option(app.name,app.exe))
 draw()
 }
 picker.onchange=()=>{if(picker.value)p.addApp(picker.value);picker.value=''}
 p.refresh=()=>{message.textContent=p.busy?'Matching your apps…':'Open now. Pick what you use and name the activity.';draw()}
 p.showApps(p.detected);p.refresh()
 btn(frame,'Browse for an app',()=>act('browseApp'),'font-size:14px;min-height:34px')
 btn(frame,'Look again',()=>act('scanApps'),'font-size:14px;min-height:34px;margin-left:8px')
 check('tracking','Remember foreground apps and approximate active time')
 el(frame,'div','color:#aebede;font-size:14px','Local only. No chat messages or keystrokes.')
 }else{
 linkFields(frame,p,p.pairs.map(x=>x.activity.trim()))
 check('learn','Learn from my playlists, likes and repeat listens')
 el(frame,'div','margin-top:10px;color:#aebede;font-size:14px','Your requests come first. Taste only helps rank relevant songs.')
 }
 const error=el(frame,'div','color:#ffcba9;font-size:14px;margin-top:9px')
 const controls=el(frame,'div','display:flex;gap:12px;align-items:center;margin-top:25px')
 function finish(skip){
 if(!skip&&invalidLinks(p.links)){
 error.textContent='Paste a Spotify or YouTube playlist link, or leave this blank.'
 return
 }
 p.apps=Object.fromEntries(p.pairs.map(x=>[x.exe.trim(),x.activity.trim()]).filter(x=>x[0]&&x[1]))
 const {detected,...answers}=p
 p.skip=skip
 fadeOut();act('complete',JSON.stringify({...answers,skip}))
 onboarding=null;intro.style.display='none';intro.replaceChildren()
 for(const w of [nav,footer,dock])w.style.visibility=''
 orb.wake()
 }
 if(step)btn(controls,'Back',()=>showIntro(step-1))
 btn(controls,'Skip setup',()=>finish(true),'border:0;background:transparent;color:#aebede')
 const next=btn(controls,step===3?'Open Musicle  →':'Continue  →',()=>{
 if(step===3)return finish(false)
 if(step===1&&p.interests.trim()&&p.last!==p.interests){
 p.last=p.interests;p.busy=true;act('suggest',p.interests)
 }
 showIntro(step+1)
 },'margin-left:auto')
 next.className='next'
 if(focus){focus.focus();if(focus.tagName==='INPUT')focus.onkeydown=e=>{if(e.key==='Enter')next.click()}}
}
bridge.setup.connect(raw=>{
 const p=JSON.parse(raw)
 muted=!!p.quiet
 onboarding={...p,pairs:Object.entries(p.apps).map(([exe,activity])=>({exe,activity})),last:p.interests,links:[{link:'',activity:''}]}
 dismiss();orb.go(0);showIntro(0)
})
bridge.inventory.connect(raw=>onboarding?.showApps?.(JSON.parse(raw)))
bridge.executable.connect(exe=>onboarding?.addApp?.(exe))
bridge.suggested.connect(raw=>{
 const result=JSON.parse(raw),p=onboarding
 if(!p||result.text!==p.interests)return
 p.busy=false
 for(const [exe,activity] of Object.entries(result.apps)){
 if(!p.pairs.some(x=>x.exe.toLowerCase()===exe))p.pairs.push({exe,activity})
 }
 p.refresh?.()
})

act('ready')
})
