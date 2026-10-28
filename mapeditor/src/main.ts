import {Application, Assets, Container, Graphics, Rectangle, Sprite, Text, Texture} from 'pixi.js';
import {fromIso, screenToTile, toIso} from './iso';
import {boundarySprites, buildings, bridgeScene, connectedBuildings, eraseStairs, edgeKey, floorKey, key, putEdge, putFloor, rotate, same, stampBridge, stampStairs} from './model';
import type {Catalog, Edge, Frame, Result, Scene, XYZ} from './model';
import './style.css';

const $ = <T extends HTMLElement=HTMLElement>(id:string)=>document.getElementById(id) as T;
const options = (values:string[])=>values.map((v,i)=>`<option value="${i}">${v}</option>`).join('');
document.querySelector('#app')!.innerHTML=`
<header><div class="brand"><b>XYZ</b><span>SPATIAL PLAYGROUND</span></div><span class="tag">EXPERIMENTAL · LOCAL</span><div class="spacer"></div><button id="stairsPreset">Buildings + stairs</button><button id="preset">No stairs</button><button id="bridgePreset">Above / below bridge</button><button id="save">Export</button><button id="load">Import</button><input type="file" id="file" accept="application/json" hidden></header>
<main><aside class="left"><div class="eyebrow">01 / BUILD</div><h2>Place the structure.</h2><p class="muted">Five-foot tiles. Independent surfaces at every height.</p>
<div class="layer-controls"><label>View / edit layer <div id="layerButtons" class="layer-buttons"></div></label>
<div class="row"><button id="down" aria-label="Lower active layer">−</button><input id="z" aria-label="Active Z layer" type="number" min="0" max="24" value="0"><button id="up" aria-label="Raise active layer">+</button><span id="feet">0 ft</span></div>
<button id="normalView" class="wide" aria-pressed="false">Normal rendering</button>
<button id="sensoryHighlights" class="wide active" aria-pressed="true">Hide sensory highlights</button>
<label>Show <select id="view"><option value="all">Focus layer · others ghosted</option><option value="cut">Cut away above active layer</option><option value="solo">Only active layer</option><option value="normal">Normal · all layers opaque</option></select></label>
<label class="check"><input type="checkbox" id="followObserver" checked>Follow observer's layer</label>
<label>Other layers <output id="ghostValue">20%</output><input id="ghostOpacity" type="range" min="0" max="60" step="5" value="20" aria-label="Other layer opacity"></label>
<label class="check"><input type="checkbox" id="hideWalls">Hide walls, doors & windows</label><p class="view-note">View only — hidden geometry still blocks probes.</p></div>
<div id="palette"></div>
<label>Boundary side / stamp rotation<select id="direction">${options(['East → +X','South → +Y','West → −X','North → −Y'])}</select></label>
<div class="row"><button id="undo">Undo</button><button id="fit">Fit scene</button><button id="camera">Rotate view</button></div>
<details><summary>Stairs & bridges</summary><p class="muted">Stamp artwork and upper supports. Broad / spiral stairs open a shaft and connect real landings. Other stamps retain illustrative endpoint links. Stair volumes are not collision meshes. Bridge banks / curved undersides are not yet collision volumes.</p><div id="assemblies"></div></details>
<details><summary>Scene controls</summary><label>Storeys in facing buildings<select id="stories">${options(['1','2','3','4','5','6'])}</select></label><button id="rebuild">Rebuild facing buildings</button><button id="clear">Empty ground patch</button></details>
<div class="hint">Click or drag to paint at active Z.<br>Middle / right drag to pan · wheel to zoom.<br>Q / E rotate view left / right.<br>1 / 2 select previous / next observer.<br>R rotates placement · Ctrl Z undoes.</div></aside>
<section id="viewport"><div class="canvas-label"><span id="sceneName"></span><small id="cursor">Move over the grid</small><small id="geometryNote"></small></div><div id="canvas"></div><div class="legend"><span class="green"></span>Reached <span class="red"></span>Blocked / beyond range <span class="gray"></span>No query <span id="busy"></span></div><div id="toast" role="status"></div></section>
<aside class="right"><div class="eyebrow">02 / PROBE</div><h2>Look across levels.</h2><label>Observer<select id="observer"></select></label><button id="pickProbe" class="wide">Pick a point on the active floor</button>
<div class="row modes"><button data-query="vision" class="active">Vision</button><button data-query="light">Light</button><button data-query="movement">Move</button></div>
<div id="routeControls" hidden><label>Destination<select id="destination"></select></label><button id="pickDestination" class="wide">Pick destination on active floor</button><p id="routeStatus" class="muted"></p></div>
<label>Solver<select id="solver"><option value="floor_gaps">2D + floor openings</option><option value="height_corners">2D + height limits · 5 points</option><option value="height_limits">2D + height limits</option><option value="ledge_near">2D + openings + near-drop rule</option><option value="flat_layers">Flat 2D · no ceiling rule</option><option value="shared_xy">3D point · Shared XY</option><option value="reference">3D point · Reference</option></select></label><p id="solverRule" class="muted"></p>
<label id="ledgeControl" hidden>Near-drop distance (ft)<input id="ledgeDistance" type="number" min="0" max="100" step="5" value="10"></label>
<div class="row"><label>Range (ft)<input id="range" type="number" min="5" max="500" step="5" value="150"></label><label>Point height (ft)<input id="eye" type="number" min="0.5" max="9.5" step="0.5" value="6"></label></div>
<label class="check"><input type="checkbox" id="compare"> Compare with 3D point</label><div class="row"><button id="run" class="primary">Run probe</button><button id="repeat">Time ×5</button></div>
<div id="metrics" class="metrics"><span>Waiting for server</span></div><div id="comparison"></div>
<div class="eyebrow subsection">ALL RECEIVER LEVELS</div><p class="muted">Each map is evaluated from the same observer. Click a map to inspect that level.</p><div id="levels"></div>
<div class="eyebrow subsection">OBSERVER / TARGET POINTS</div><div id="targets"></div>
<details><summary>Rules being tested</summary><p id="rulesDetail" class="muted"></p></details>
<details><summary>Timing history</summary><button id="exportTimings">Export measurements</button><div id="history"></div></details></aside></main>`;

let scene:Scene=connectedBuildings(), z=0, direction=0, camera=0, tool='probe', query='vision', origin:XYZ=scene.probes[0].point;
let destination:XYZ|null=scene.probes[2].point;
let result:Result|null=null, revision=0, requestId=0, zoom=.45, pan={x:0,y:0}, history:Scene[]=[];
let catalog:Catalog={}, textureCache=new Map<string,Texture>(), hover:XYZ|null=null;
let previousLayerView='all';
let showSensoryHighlights=true;
const timings:object[]=[];
const app = new Application();
const canvasHost=$('canvas');
await app.init({resizeTo:canvasHost,background:'#111b24',antialias:false,resolution:window.devicePixelRatio||1,autoDensity:true});
canvasHost.append(app.canvas);
const world=new Container();app.stage.addChild(world);
const toolList=[['probe','◎','Probe point'],['wood','▱','Wooden floor'],['ground','▱','Stone ground'],['wall','▰','Wall'],['window','▣','Window'],['door','▯','Closed door'],['door_open','◩','Open door'],['toggle','⇄','Toggle door'],['erase_edge','×','Erase boundary'],['erase_floor','×','Erase floor'],['erase_stairs','×','Erase stairs']];
const assemblies=[['timber_stairs','↗','Timber stairs'],['stone_stairs','↗','Stone stairs'],['spiral_stairs','↻','Spiral stairs'],['broad_stairs','↗','Broad stairs'],['bridge','═','Timber bridge'],['stone_bridge','═','Stone bridge']];
function palette(where:string,items:string[][]) {$(where).innerHTML=items.map(([id,icon,label])=>`<button data-tool="${id}" title="${label}"><span>${icon}</span>${label}</button>`).join('');}
palette('palette',toolList);palette('assemblies',assemblies);
function setTool(value:string) {tool=value;document.querySelectorAll<HTMLButtonElement>('[data-tool]').forEach(b=>b.classList.toggle('active',b.dataset.tool===tool));$('pickProbe').classList.toggle('active',tool==='probe');$('pickDestination').classList.toggle('active',tool==='destination');draw();}
document.querySelectorAll<HTMLButtonElement>('[data-tool]').forEach(b=>b.onclick=()=>setTool(b.dataset.tool!));
function toast(message:string) {$('toast').textContent=message;window.setTimeout(()=>{$('toast').textContent='';},6000);}
function project(x:number,y:number,height:number) {const [rx,ry]=rotate(x,y,camera);const p=toIso(rx,ry);return {x:p.sx,y:p.sy-height*64};}
function atScreen(x:number,y:number):XYZ {const point=world.toLocal({x,y});const [a,b]=screenToTile(point.x,point.y+z*64);const [gx,gy]=rotate(a,b,(4-camera)%4);return [gx,gy,z];}
function addSprite(asset:string,x:number,y:number,height:number,rotation=0,alpha=1) {
  const frames=catalog[asset]?.[['e','s','w','n'][(rotation+camera)%4]];
  if(!frames)return;
  const point=project(x,y,height);
  for(const f of frames) {
    const id=f.url+f.rect.join();let texture=textureCache.get(id);
    if(!texture){texture=new Texture({source:Assets.get<Texture>(f.url).source,frame:new Rectangle(...f.rect)});textureCache.set(id,texture);}
    const s=new Sprite(texture);s.scale.set(f.scale);s.position.set(point.x-f.pivot[0]*f.scale,point.y-f.pivot[1]*f.scale);s.alpha=alpha;world.addChild(s);
  }
}
function diamond(g:Graphics,x:number,y:number,height:number,color:number,alpha=.2,outline=0) {
  const p=project(x,y,height);g.poly([p.x,p.y-32,p.x+64,p.y,p.x,p.y+32,p.x-64,p.y]).fill({color,alpha});
  if(outline)g.stroke({color:outline,width:1/zoom,alpha:.6});
}
function visibleLevel(height:number) {const mode=$<HTMLSelectElement>('view').value;return mode==='normal'||mode==='all'||(mode==='cut'?height<=z:height===z);}
function floorAlpha(height:number) {return $<HTMLSelectElement>('view').value==='all'&&height!==z?Number($<HTMLInputElement>('ghostOpacity').value)/100:1;}
function draw() {
  for(const child of world.removeChildren())child.destroy();
  world.position.set(pan.x,pan.y);world.scale.set(zoom);
  const normalView=$<HTMLSelectElement>('view').value==='normal';
  const grid=new Graphics();grid.visible=!normalView;world.addChild(grid);
  const minX=scene.floors.length?Math.min(...scene.floors.map(f=>f.x)):-3,maxX=scene.floors.length?Math.max(...scene.floors.map(f=>f.x)):5;
  const minY=scene.floors.length?Math.min(...scene.floors.map(f=>f.y)):-3,maxY=scene.floors.length?Math.max(...scene.floors.map(f=>f.y)):5;
  for(let x=minX;x<=maxX;x++)for(let y=minY;y<=maxY;y++)diamond(grid,x,y,z,0x253746,.05,0x34434d);
  const reached=new Set(result?.reached.map(key)), evaluated=new Set(result?.evaluated.map(key)), bright=new Set(result?.bright.map(key));
  const levels=[...new Set([...scene.floors.map(f=>f.z),...scene.edges.map(e=>e.z),...scene.props.map(p=>p.z)])].sort((a,b)=>a-b);
  for(const height of levels) {
    if(!visibleLevel(height))continue;
    const alpha=floorAlpha(height), floors=scene.floors.filter(f=>f.z===height).sort((a,b)=>project(a.x,a.y,0).y-project(b.x,b.y,0).y);
    if(alpha===0)continue;
    for(const f of floors)addSprite(f.material,f.x,f.y,height,0,alpha);
    const overlay=new Graphics();overlay.alpha=alpha;overlay.visible=showSensoryHighlights;world.addChild(overlay);
    for(const f of floors) {
      const k=floorKey(f), color=result&&evaluated.has(k)?(reached.has(k)?(query==='light'&&!bright.has(k)?0x8ca85b:0x43e0a0):0xee626a):0x8eb0c9;
      diamond(overlay,f.x,f.y,height,color,result?.evaluated.length?.30:.03,0x9cb1bb);
    }
    const objects=[...boundarySprites(scene.edges.filter(e=>e.z===height&&(e.kind==='cliff'||!$<HTMLInputElement>('hideWalls').checked))),...scene.props.filter(p=>p.z===height)];
    objects.sort((a,b)=>project(a.x,a.y,0).y-project(b.x,b.y,0).y);
    for(const o of objects)addSprite(o.asset,o.x,o.y,o.z,o.rotation,alpha*(o.asset.startsWith('wall')&&!normalView?.80:1));
    // Always readable point markers, at their own floor's drawing depth.
    for(const [i,p] of scene.probes.entries())if(p.point[2]===height) {
      const q=project(p.point[0],p.point[1],height);const isOrigin=same(origin,p.point);
      const g=new Graphics().circle(q.x,q.y-8,12).fill(isOrigin?0xf7d27a:showSensoryHighlights&&reached.has(key(p.point))?0x43e0a0:0x718795).stroke({color:0x111b24,width:3});g.alpha=alpha;world.addChild(g);
      const label=new Text({text:String(i+1),style:{fontSize:17,fill:0x102028,fontFamily:'monospace',fontWeight:'bold'}});label.anchor.set(.5);label.position.set(q.x,q.y-8);label.alpha=alpha;world.addChild(label);
    }
  }
  if(query==='movement') {
    const paths=new Graphics();world.addChild(paths);
    for(const link of scene.links)if(visibleLevel(link.a[2])||visibleLevel(link.b[2])) {
      const a=project(...link.a),b=project(...link.b);
      paths.moveTo(a.x,a.y-5).lineTo(b.x,b.y-5).stroke({color:0x78a5bf,width:1.5/zoom,alpha:.45});
      for(const p of [a,b])paths.circle(p.x,p.y-5,4/zoom).stroke({color:0x78a5bf,width:1/zoom,alpha:.7});
    }
    const route=result?.route??[];
    for(let i=1;i<route.length;i++)if(visibleLevel(route[i-1][2])||visibleLevel(route[i][2])) {
      const a=project(...route[i-1]),b=project(...route[i]);
      paths.moveTo(a.x,a.y-7).lineTo(b.x,b.y-7).stroke({color:0x74dcff,width:3/zoom,alpha:.95});
    }
    if(destination&&visibleLevel(destination[2]))diamond(paths,...destination,0x74dcff,.2,0x74dcff);
  }
  const marker=new Graphics();world.addChild(marker);
  if(visibleLevel(origin[2])) {const p=project(...origin);marker.circle(p.x,p.y-8,20).stroke({color:0xffdc80,width:3/zoom,alpha:floorAlpha(origin[2])});}
  if(hover) {
    if(['wall','window','door','door_open','toggle','erase_edge'].includes(tool)) {
      const e=boundary(hover),p1=e.side==='east'?[e.x+.5,e.y-.5]:[e.x-.5,e.y+.5],p2=e.side==='east'?[e.x+.5,e.y+.5]:[e.x+.5,e.y+.5];
      const a=project(p1[0],p1[1],z),b=project(p2[0],p2[1],z);marker.moveTo(a.x,a.y).lineTo(b.x,b.y).stroke({color:0xffdc80,width:4/zoom});
    } else diamond(marker,...hover,0xffdc80,.24,0xffdc80);
  }
  $('sceneName').textContent=`${scene.name} / Z ${z} / ${scene.floors.length} surfaces`;
  $('geometryNote').textContent=scene.props.some(p=>p.asset.startsWith('bridge_')||p.asset==='stone_bridge')?'Bridge probe: deck blocks rays; banks, girders and curved undersides are artwork only.':'';
}
function fit() {
  const points=scene.floors.map(f=>project(f.x,f.y,f.z));
  if(!points.length)return;
  const minX=Math.min(...points.map(p=>p.x))-90,maxX=Math.max(...points.map(p=>p.x))+90,minY=Math.min(...points.map(p=>p.y))-180,maxY=Math.max(...points.map(p=>p.y))+65;
  zoom=Math.min(canvasHost.clientWidth/(maxX-minX),canvasHost.clientHeight/(maxY-minY))*.86;
  pan={x:canvasHost.clientWidth/2-(minX+maxX)/2*zoom,y:canvasHost.clientHeight/2-(minY+maxY)/2*zoom};draw();
}
function snapshot(){history.push(structuredClone(scene));if(history.length>40)history.shift();}
function changed(){if(!scene.floors.some(f=>floorKey(f)===key(origin))&&scene.floors.length)origin=scene.probes[0]?.point??[scene.floors[0].x,scene.floors[0].y,scene.floors[0].z];if(destination&&!scene.floors.some(f=>floorKey(f)===key(destination!)))destination=null;revision++;requestId++;result=null;$('busy').textContent='';$('metrics').textContent='Scene changed · run a probe';$('comparison').textContent='';renderData();draw();try{localStorage.setItem('xyz-playground',JSON.stringify(scene));}catch{}}
function boundary(p:XYZ):Edge {const [x,y,z]=p;return {x:x-(direction===2?1:0),y:y-(direction===3?1:0),z,side:direction%2===0?'east':'south',flipped:direction>=2,kind:'wall',open:false,height:2};}
function apply(p:XYZ) {
  const [x,y,height]=p;if(x < -64||x>64||y < -64||y>64)return;
  if(assemblies.some(a=>a[0]===tool)&&height>22){toast('This stamp needs two height steps above its base.');return;}
  if(tool==='probe'||tool==='destination') {if(!scene.floors.some(f=>floorKey(f)===key(p))){toast('Choose an existing floor at the active height.');return;}if(tool==='probe')origin=p;else destination=p;renderData();void run();return;}
  if(['wood','ground'].includes(tool))putFloor(scene,{x,y,z:height,material:tool});
  else if(['wall','window','door','door_open','erase_edge','toggle'].includes(tool)) {
    const e=boundary(p);if(tool==='erase_edge')scene.edges=scene.edges.filter(b=>edgeKey(e)!==edgeKey(b));
    else if(tool==='toggle'){const old=scene.edges.find(b=>edgeKey(e)===edgeKey(b));if(old?.kind==='door')old.open=!old.open;}
    else putEdge(scene,{...e,kind:tool==='door_open'?'door':tool as Edge['kind'],open:tool==='door_open'});
  } else if(tool==='erase_floor') {
    eraseStairs(scene,p);
    scene.floors=scene.floors.filter(f=>floorKey(f)!==key(p));scene.props=scene.props.filter(f=>floorKey({...f,material:''})!==key(p));
    scene.links=scene.links.filter(l=>!same(l.a,p)&&!same(l.b,p));scene.probes=scene.probes.filter(q=>!same(q.point,p));
  } else if(tool==='erase_stairs')eraseStairs(scene,p);
  else if(tool==='bridge'||tool==='stone_bridge')stampBridge(scene,x,y,height,direction,tool==='stone_bridge');
  else {
    const authored=tool==='broad_stairs'||tool==='spiral_stairs';
    if(!stampStairs(scene,x,y,height,authored?(direction+1)%4:direction,tool)){toast('The complete stair must fit inside the grid bounds.');return;}
    toast(authored?'Stair shaft and landings placed. Move mode shows the route.':'Illustrative stair endpoints linked; artwork footprint is approximate.');
  }
  changed();
}
let dragging=false,panning=false,lastCell='',pointer={x:0,y:0};
app.canvas.addEventListener('contextmenu',e=>e.preventDefault());
app.canvas.addEventListener('pointerdown',e=>{app.canvas.setPointerCapture(e.pointerId);pointer={x:e.offsetX,y:e.offsetY};panning=e.button!==0;dragging=true;lastCell='';if(!panning){if(tool!=='probe'&&tool!=='destination')snapshot();const p=atScreen(e.offsetX,e.offsetY);lastCell=key(p);apply(p);}});
app.canvas.addEventListener('pointermove',e=>{if(panning&&dragging){pan.x+=e.offsetX-pointer.x;pan.y+=e.offsetY-pointer.y;}pointer={x:e.offsetX,y:e.offsetY};hover=atScreen(e.offsetX,e.offsetY);$('cursor').textContent=`X ${hover[0]}  Y ${hover[1]}  Z ${hover[2]}`;if(dragging&&!panning&&tool!=='probe'&&tool!=='destination'&&!assemblies.some(a=>a[0]===tool)&&tool!=='toggle'&&lastCell!==key(hover)){lastCell=key(hover);apply(hover);}draw();});
app.canvas.addEventListener('pointerup',()=>{dragging=false;panning=false;});
app.canvas.addEventListener('pointerleave',()=>{hover=null;draw();});
app.canvas.addEventListener('wheel',e=>{e.preventDefault();const before=world.toLocal({x:e.offsetX,y:e.offsetY});zoom=Math.max(.12,Math.min(2.5,zoom*Math.exp(-e.deltaY*.001)));pan={x:e.offsetX-before.x*zoom,y:e.offsetY-before.y*zoom};draw();},{passive:false});

function setZ(value:number) {z=Math.max(0,Math.min(24,value));$<HTMLInputElement>('z').value=String(z);$('feet').textContent=`${z*5} ft`;draw();renderLevels();}
function selectLayer(value:number){$<HTMLInputElement>('followObserver').checked=false;setZ(value);}
$('up').onclick=()=>selectLayer(z+1);$('down').onclick=()=>selectLayer(z-1);$('z').onchange=()=>selectLayer(Number($<HTMLInputElement>('z').value));
function updateView(){
  const mode=$<HTMLSelectElement>('view').value,normal=mode==='normal';
  if(!normal)previousLayerView=mode;
  $('normalView').textContent=normal?'Return to layer view':'Normal rendering';
  $('normalView').classList.toggle('active',normal);$('normalView').setAttribute('aria-pressed',String(normal));
  $<HTMLInputElement>('ghostOpacity').disabled=mode!=='all';draw();
}
$('view').onchange=updateView;
$('normalView').onclick=()=>{$<HTMLSelectElement>('view').value=$<HTMLSelectElement>('view').value==='normal'?previousLayerView:'normal';updateView();};
$('sensoryHighlights').onclick=()=>{
  showSensoryHighlights=!showSensoryHighlights;
  $('sensoryHighlights').textContent=showSensoryHighlights?'Hide sensory highlights':'Show sensory highlights';
  $('sensoryHighlights').classList.toggle('active',showSensoryHighlights);
  $('sensoryHighlights').setAttribute('aria-pressed',String(showSensoryHighlights));draw();
};
$('hideWalls').onchange=draw;
$('ghostOpacity').oninput=()=>{$('ghostValue').textContent=$<HTMLInputElement>('ghostOpacity').value+'%';draw();};
$('followObserver').onchange=()=>{if($<HTMLInputElement>('followObserver').checked)setZ(origin[2]);};
$('direction').onchange=()=>{direction=Number($<HTMLSelectElement>('direction').value);draw();};
function rotateView(step:number){camera=(camera+step+4)%4;fit();}
$('fit').onclick=fit;$('camera').onclick=()=>rotateView(1);
function undo(){const previous=history.pop();if(previous){scene=previous;changed();}}
$('undo').onclick=undo;
window.addEventListener('keydown',e=>{
  const target=e.target as HTMLElement;
  if(['INPUT','SELECT','TEXTAREA'].includes(target.tagName)||target.isContentEditable)return;
  const key=e.key.toLowerCase();
  if(!e.ctrlKey&&!e.metaKey&&!e.altKey&&(key==='q'||key==='e')){
    e.preventDefault();if(!e.repeat)rotateView(key==='q'?-1:1);return;
  }
  if(!e.ctrlKey&&!e.metaKey&&!e.altKey&&(key==='1'||key==='2')){
    e.preventDefault();if(!e.repeat)cycleObserver(key==='1'?-1:1);return;
  }
  if(key==='r'){direction=(direction+1)%4;$<HTMLSelectElement>('direction').value=String(direction);draw();}
  if((e.ctrlKey||e.metaKey)&&key==='z'){e.preventDefault();undo();}
});
function replace(s:Scene){snapshot();scene=s;destination=s.probes[Math.min(2,s.probes.length-1)]?.point??null;origin=s.probes[0]?.point??[s.floors[0].x,s.floors[0].y,s.floors[0].z];setZ(origin[2]);changed();fit();void run();}
$('stairsPreset').onclick=()=>replace(connectedBuildings());$('preset').onclick=()=>replace(buildings());$('bridgePreset').onclick=()=>replace(bridgeScene());
$<HTMLSelectElement>('stories').value='2';$('rebuild').onclick=()=>replace(connectedBuildings(Number($<HTMLSelectElement>('stories').value)+1));
$('clear').onclick=()=>replace({version:1,name:'Empty ground',floors:Array.from({length:25},(_,i)=>({x:i%5,y:Math.floor(i/5),z:0,material:'ground'})),edges:[],props:[],links:[],probes:[{name:'Origin',point:[2,2,0]}]});
function download(name:string,data:unknown){const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=name;a.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000);}
$('save').onclick=()=>download('xyz-scene.json',scene);$('load').onclick=()=>$('file').click();
$('file').onchange=async()=>{const file=$<HTMLInputElement>('file').files?.[0];if(!file)return;try{const data=JSON.parse(await file.text());const r=await fetch('/api/validate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});if(!r.ok)throw new Error(await r.text());replace(await r.json());toast('Imported scene.');}catch(e){toast(`Import rejected: ${String(e)}`);}$<HTMLInputElement>('file').value='';};
$('pickProbe').onclick=()=>setTool('probe');
$('pickDestination').onclick=()=>setTool('destination');
$('destination').onchange=()=>{destination=scene.probes[Number($<HTMLSelectElement>('destination').value)]?.point??destination;void run();};
function selectObserver(index:number){const probe=scene.probes[index];if(probe){origin=probe.point;if($<HTMLInputElement>('followObserver').checked)setZ(origin[2]);void run();}}
function cycleObserver(step:number){
  const count=scene.probes.length;if(!count)return;
  const current=scene.probes.findIndex(p=>same(p.point,origin));
  selectObserver(current<0?(step>0?0:count-1):(current+step+count)%count);
}
$('observer').onchange=()=>selectObserver(Number($<HTMLSelectElement>('observer').value));
document.querySelectorAll<HTMLButtonElement>('[data-query]').forEach(b=>b.onclick=()=>{query=b.dataset.query!;setTool(query==='movement'?'destination':'probe');document.querySelectorAll('[data-query]').forEach(v=>v.classList.toggle('active',v===b));void run();});
for(const id of ['solver','range','eye','compare','ledgeDistance'])$(id).onchange=()=>void run();
$('run').onclick=()=>void run();$('repeat').onclick=()=>void run(5);$('exportTimings').onclick=()=>download('xyz-timings.json',timings);
async function run(repeats=1) {
  const policy=$<HTMLSelectElement>('solver').value;
  $('routeControls').hidden=query!=='movement';
  for(const id of ['solver','eye','compare'])$<HTMLInputElement>(id).disabled=query==='movement';
  $('ledgeControl').hidden=query==='movement'||policy!=='ledge_near';
  $('solverRule').textContent=policy==='floor_gaps'?'2D walls at both floors. Looking across heights needs an opening in each intervening floor along the map route. No edge angles.'
    :policy==='height_corners'?'2D walls once; height limits from centre + four corners. A single sample must clear all floors. Can look over the cliff lip; no wall-corner peeking.'
    :policy==='height_limits'?'2D walls plus precomputed height fractions: each floor must be open where the sightline crosses it. Tile-centre viewpoint; no leaning.'
    :policy==='ledge_near'?'Floor-opening rule, plus a near-drop cutoff. Occupants of an edge tile can still look down. Range is measured on the map.'
    :policy==='flat_layers'?'Control: 2D walls at both floors, ignoring ceilings and decks. This can see through floors.'
    :'Point-to-point 3D rays, four feet above each support by default.';
  $('rulesDetail').textContent=policy==='height_corners'
    ?'One 2D wall test from the tile centre. Floor crossings try the centre, then four corners just inside the occupied tile at the selected point height. A target is reached if one consistent sample clears every floor; the target stays at its centre. Precomputed height fractions and corner offsets share the 2D work. Wall-corner peeking is not modeled; this is not five full 3D rays. Range and light brightness use centre-to-centre XYZ distance. Light is bright within half range. No cover or illumination-dependent perception.'
    :policy==='height_limits'
    ?'2D boundary sight at both endpoint floors. For every crossed floor, a height-table lookup locates the crossing on the map; an occupied tile blocks it. Closed floor seams block too. Both points use the selected height above their supports. This can hide nearby lower tiles behind the cliff lip. Walls remain a 2D approximation, including windows; this is not the full 3D point solver. Range and bright/dim light bands use XYZ distance. Light uses the same visibility; bright within half range. No cover or illumination-dependent perception.'
    :['flat_layers','floor_gaps','ledge_near'].includes(policy)
    ?'2D boundary sight at both endpoint floors; cross-floor views ignore cliff faces. '+(policy==='flat_layers'?'Ceilings and decks are ignored. ':'Each intervening floor needs a gap somewhere along the map route; gaps need not align on a 3D ray. ')+(policy==='ledge_near'?'The near-drop cutoff applies unless the higher point is on an edge tile. ':'')+'Point height selects wall/window bands. Range is planar; light uses the same visibility, bright within half the range. No cover or illumination-dependent perception.'
    :'Point-to-point geometric visibility at the chosen height above each support. Floors are opaque horizontal surfaces. Walls have finite height; window apertures pass sight. Open doors clear their boundary. Face corners block rays. Range is Euclidean in XYZ; light uses the same visibility, bright within half the range. No cover or illumination-dependent perception.';
  if(query==='movement') {
    $('solverRule').textContent='Shortest routes over floors and stairs. Walls, windows and closed doors block movement.';
    $('rulesDetail').textContent='Cardinal floor steps cost 5ft. Broad flights cost 25ft, spirals 20ft, in either direction. Only authored stair links connect heights; sharing XY never connects floors. The selected range is a movement budget. Stair shafts are authored openings; no creature size or solid stair-volume collision is simulated.';
  }
  const id=++requestId,rev=revision,start=performance.now();result=null;renderData();draw();$('busy').textContent='Computing…';
  try {
    const request={document:scene,origin,destination:query==='movement'?destination:null,query,solver:policy,range_feet:Number($<HTMLInputElement>('range').value),eye_height:Number($<HTMLInputElement>('eye').value)/5,ledge_distance:Number($<HTMLInputElement>('ledgeDistance').value)/5,compare:$<HTMLInputElement>('compare').checked,repeats};
    const r=await fetch('/api/probe',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request)});
    if(!r.ok)throw new Error(await r.text());const data:Result=await r.json();
    if(id!==requestId||rev!==revision)return;
    result=data;const roundTrip=performance.now()-start;
    timings.push({at:new Date().toISOString(),scene:scene.name,origin,range_feet:request.range_feet,eye_height:request.eye_height,...data,round_trip_ms:roundTrip});if(timings.length>200)timings.shift();
    $('metrics').innerHTML=`<div><b>${data.timing.solve_ms.toFixed(2)}<small> ms</small></b><span>solve ${repeats>1?'· median of '+repeats:''}</span></div><div><b>${data.timing.prepare_ms.toFixed(2)}<small> ms</small></b><span>${data.timing.preparation_reused?'scene check · reused':'prepare scene'}</span></div><div><b>${data.timing.total_ms.toFixed(2)}<small> ms</small></b><span>server incl. comparison</span></div><div><b>${roundTrip.toFixed(1)}<small> ms</small></b><span>browser round trip</span></div><p>${data.counts.tiles} tiles · ${data.counts.unique_xy} XY · ${data.counts.levels} levels<br>${data.counts.wall_planes} boundary planes · CPU ${data.timing.cpu_ms.toFixed(2)} ms</p>`;
    const c=data.comparison;$('comparison').className=c?.approximate?'muted':c?.mismatches.length?'failure':'success';$('comparison').textContent=c?`${c.approximate?c.mismatches.length+' tiles differ from 3D point':c.mismatches.length?'DISAGREEMENT: '+c.mismatches.length+' tiles':'Both solvers agree'} · ${c.solver} ${c.solve_ms.toFixed(2)} ms`:data.query==='movement'?'Shortest floor / stair paths':'Comparison off';
    $('history').textContent=timings.slice(-8).map(t=>{const v=t as {solver:string;timing:{solve_ms:number};counts:{tiles:number}};return `${v.solver}: ${v.timing.solve_ms.toFixed(2)} ms / ${v.counts.tiles} tiles`;}).join('\n');
    renderData();draw();
  }catch(e){if(id===requestId){result=null;toast(`Probe failed: ${String(e)}`);$('comparison').textContent='No result';draw();}}finally{if(id===requestId)$('busy').textContent='';}
}
function renderData() {
  $('destination').innerHTML=scene.probes.map((p,i)=>`<option value="${i}">${i+1}. ${p.name.replace(/[<&]/g,'')} / Z ${p.point[2]}</option>`).join('')+'<option value="-1">Custom destination</option>';
  $<HTMLSelectElement>('destination').value=String(scene.probes.findIndex(p=>destination&&same(p.point,destination)));
  $('routeStatus').textContent=!destination?'Choose a destination.':!result||result.query!=='movement'?'Run Move to show a route.':result.route_cost_feet===null?'No route within the movement budget.':`${result.route_cost_feet.toFixed(1)} ft · ${result.route.length-1} moves · ${result.route.filter((p,i)=>i>0&&p[2]!==result!.route[i-1][2]).length} stair transfers`;
  $('observer').innerHTML=scene.probes.map((p,i)=>`<option value="${i}">${i+1}. ${p.name.replace(/[<&]/g,'')} / Z ${p.point[2]}</option>`).join('')+'<option value="-1">Custom point</option>';
  $<HTMLSelectElement>('observer').value=String(scene.probes.findIndex(p=>same(p.point,origin)));
  const reached=new Set(result?.reached.map(key));
  $('targets').innerHTML=scene.probes.map((p,i)=>`<button class="target" data-probe="${i}"><span>${i+1}. ${p.name.replace(/[<&]/g,'')}</span><b class="${result?(reached.has(key(p.point))?'yes':'no'):''}">${result?(reached.has(key(p.point))?'YES':'NO'):'—'}</b></button>`).join('');
  document.querySelectorAll<HTMLButtonElement>('[data-probe]').forEach(b=>b.onclick=()=>selectObserver(Number(b.dataset.probe)));renderLevels();
}
function renderLevels() {
  const layerHeights=[...new Set([...scene.floors.map(f=>f.z),z])].sort((a,b)=>a-b);
  $('layerButtons').innerHTML=layerHeights.map(height=>`<button data-view-layer="${height}" class="${height===z?'active':''}" aria-pressed="${height===z}">Z ${height}</button>`).join('');
  document.querySelectorAll<HTMLButtonElement>('[data-view-layer]').forEach(b=>b.onclick=()=>selectLayer(Number(b.dataset.viewLayer)));
  const reached=new Set(result?.reached.map(key)), minX=Math.min(...scene.floors.map(f=>f.x)),minY=Math.min(...scene.floors.map(f=>f.y)),maxX=Math.max(...scene.floors.map(f=>f.x)),maxY=Math.max(...scene.floors.map(f=>f.y));
  const w=maxX-minX+1,h=maxY-minY+1;
  $('levels').innerHTML=[...new Set(scene.floors.map(f=>f.z))].sort((a,b)=>b-a).map(level=>{
    const floors=scene.floors.filter(f=>f.z===level),count=floors.filter(f=>reached.has(floorKey(f))).length;
    return `<button class="level ${level===z?'active':''}" data-level="${level}"><span>Z ${level} · ${level*5} ft <small>${result?count+' / '+floors.length+' reached':floors.length+' tiles'}</small></span><svg viewBox="0 0 ${w} ${h}">${floors.map(f=>`<rect x="${f.x-minX+.06}" y="${f.y-minY+.06}" width=".88" height=".88" fill="${result?(reached.has(floorKey(f))?'#43d59c':'#d65d68'):'#506574'}"/>`).join('')}${scene.probes.filter(p=>p.point[2]===level).map(p=>`<circle cx="${p.point[0]-minX+.5}" cy="${p.point[1]-minY+.5}" r=".3" fill="${same(p.point,origin)?'#ffe29b':'#fff'}"/>`).join('')}</svg></button>`;
  }).join('');
  document.querySelectorAll<HTMLButtonElement>('[data-level]').forEach(b=>b.onclick=()=>selectLayer(Number(b.dataset.level)));
}
try {
  catalog=await (await fetch('/catalog.json')).json();
  const urls=[...new Set(Object.values(catalog).flatMap(poses=>Object.values(poses).flatMap(frames=>frames.map(f=>f.url))))];
  await Assets.load(urls);for(const url of urls){const t=Assets.get<Texture>(url);t.source.scaleMode='nearest';t.source.autoGenerateMipmaps=false;}
  setTool('probe');renderData();fit();void run();
}catch(e){toast(`Assets failed to load. Run prepare_assets.py. ${String(e)}`);}
new ResizeObserver(()=>draw()).observe(canvasHost);
