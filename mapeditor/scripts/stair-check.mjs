import assert from 'node:assert/strict';
import {writeFile,readFile} from 'node:fs/promises';
import {connectedBuildings,stampStairs,eraseStairs,rotate,key} from '../src/model.ts';
import {chromium} from '/mnt/c/Users/tommaso/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright/index.mjs';
const out='mapeditor/artifacts/';
const empty=()=>({version:1,name:'Stair edit check',floors:[],edges:[],props:[],links:[],probes:[]});
for(const asset of ['broad_stairs','spiral_stairs'])for(let r=0;r<4;r++){
 const scene=empty();assert(stampStairs(scene,0,0,0,r,asset));assert.equal(scene.props[0].rotation,r);
 const [x,y]=rotate(1,0,r),[tx,ty]=rotate(1,-1,r);
 assert(scene.links.some(l=>key(l.b)===key([tx,ty,2])));
 assert(!scene.floors.some(f=>key([f.x,f.y,f.z])===key([x,y,2])));
 const body=rotate(1,1,r);eraseStairs(scene,[...body,0]);assert.equal(scene.props.length,0);assert.equal(scene.links.length,0);
}
const overlap=empty();stampStairs(overlap,0,0,0,0,'broad_stairs');stampStairs(overlap,0,0,0,1,'broad_stairs');
assert.equal(overlap.props.length,2);eraseStairs(overlap,[0,0,0]);assert.equal(overlap.props.length,0);assert.equal(overlap.links.length,0);
const scene=connectedBuildings();assert.equal(scene.props.length,6);assert.equal(scene.links.length,10);assert.equal(scene.probes.length,29);
await writeFile(out+'connected-stairs.json',JSON.stringify(scene,null,2));
async function probe(document,from,to,range=300){const response=await fetch('http://127.0.0.1:8019/api/probe',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({document,origin:from,destination:to,range_feet:range,query:'movement',repeats:5})});assert.equal(response.status,200,await response.clone().text());return response.json();}
const rows=[];
for(const [from,to] of [[0,2],[2,0],[3,5],[5,3],[6,21],[21,6],[6,26],[6,28]]){
 const result=await probe(scene,scene.probes[from].point,scene.probes[to].point);assert(result.route.length>0);
 assert.deepEqual(result.route[0],scene.probes[from].point);assert.deepEqual(result.route.at(-1),scene.probes[to].point);
 for(let i=1;i<result.route.length;i++){
  const a=result.route[i-1],b=result.route[i];
  if(a[2]!==b[2])assert(scene.links.some(l=>(key(l.a)===key(a)&&key(l.b)===key(b))||(key(l.a)===key(b)&&key(l.b)===key(a))));
 }
 rows.push({from:from+1,to:to+1,cost:result.route_cost_feet,timing:result.timing});
}
const disconnected=structuredClone(scene);disconnected.links=[];
assert.equal((await probe(disconnected,scene.probes[0].point,scene.probes[2].point)).route.length,0);
const browser=await chromium.launch({headless:true,executablePath:'/home/tommaso/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome',args:['--no-sandbox']});
const page=await browser.newPage({viewport:{width:1600,height:1000}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
async function act(f){const wait=page.waitForResponse(r=>r.url().endsWith('/api/probe'));await f();const response=await wait;assert.equal(response.status(),200,await response.text());const data=await response.json();await page.waitForFunction(()=>document.getElementById('busy').textContent==='');return data;}
await act(()=>page.goto('http://127.0.0.1:5178'));
let move=await act(()=>page.click('[data-query="movement"]'));assert.equal(move.route_cost_feet,120);
assert((await page.locator('#routeStatus').innerText()).includes('2 stair transfers'));
await page.check('#hideWalls');await page.selectOption('#view','normal');
await page.screenshot({path:out+'stairs-building-route.png'});
await page.locator('#range').fill('300');await act(()=>page.locator('#range').dispatchEvent('change'));
await act(()=>page.selectOption('#observer','6'));move=await act(()=>page.selectOption('#destination','26'));assert.equal(move.route_cost_feet,55);
await page.screenshot({path:out+'stairs-cliff-route.png'});
const tiny=empty();stampStairs(tiny,0,0,0,0,'broad_stairs');tiny.probes=[{name:'Bottom',point:[0,3,0]},{name:'Top',point:[0,-1,2]},{name:'Anchor',point:[0,0,0]}];
await act(()=>page.setInputFiles('#file',{name:'stairs.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(tiny))}));
await act(()=>page.selectOption('#destination','1'));await page.selectOption('#view','solo');
async function clickTile(x,y,z){
 const rect=await page.locator('canvas').boundingBox();
 const pts=tiny.floors.map(f=>({x:(f.x-f.y)*64,y:(f.x+f.y)*32-f.z*64}));
 const minX=Math.min(...pts.map(p=>p.x))-90,maxX=Math.max(...pts.map(p=>p.x))+90,minY=Math.min(...pts.map(p=>p.y))-180,maxY=Math.max(...pts.map(p=>p.y))+65;
 const zoom=Math.min(rect.width/(maxX-minX),rect.height/(maxY-minY))*.86;
 const px=rect.x+rect.width/2+((x-y)*64-(minX+maxX)/2)*zoom,py=rect.y+rect.height/2+((x+y)*32-z*64-(minY+maxY)/2)*zoom;
 await page.mouse.move(px,py);assert.equal((await page.locator('#cursor').innerText()).replace(/\s+/g,' '),`X ${x} Y ${y} Z ${z}`);await page.mouse.click(px,py);
}
await page.click('[data-tool="erase_floor"]');await clickTile(0,0,0);
assert.equal((await act(()=>page.click('#run'))).route.length,0);
await page.click('#undo');assert.equal((await act(()=>page.click('#run'))).route_cost_feet,25);
await page.click('[data-tool="erase_stairs"]');await clickTile(1,1,0);
assert.equal((await act(()=>page.click('#run'))).route.length,0);
await page.click('#undo');assert.equal((await act(()=>page.click('#run'))).route_cost_feet,25);
const saved=page.waitForEvent('download');await page.click('#save');await(await saved).saveAs(out+'saved-stairs.json');
const exported=JSON.parse(await readFile(out+'saved-stairs.json','utf8'));assert.equal(exported.links.length,2);assert.equal(exported.links[0].cost_feet,25);
await act(()=>page.setInputFiles('#file',out+'saved-stairs.json'));assert.equal((await act(()=>page.selectOption('#destination','1'))).route_cost_feet,25);
// Picking a route destination must not replace the observer or mutate the scene.
await page.click('#pickDestination');const picked=await act(()=>clickTile(1,3,0));assert.deepEqual(picked.route[0],[0,3,0]);assert.deepEqual(picked.route.at(-1),[1,3,0]);
await act(()=>page.click('#stairsPreset'));await page.selectOption('#view','all');await page.uncheck('#hideWalls');
assert.deepEqual(errors,[]);await writeFile(out+'stair-check.json',JSON.stringify({passed:true,errors,rows},null,2));console.log(JSON.stringify({passed:true,rows},null,2));await browser.close();
