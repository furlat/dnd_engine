// Real browser acceptance, against the running local editor and sandbox API.
import assert from 'node:assert/strict';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {chromium} from '/mnt/c/Users/tommaso/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright/index.mjs';

const out=fileURLToPath(new URL('../artifacts/',import.meta.url));await mkdir(out,{recursive:true});
const browser=await chromium.launch({headless:true,executablePath:'/home/tommaso/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome',args:['--no-sandbox']});
const page=await browser.newPage({viewport:{width:1600,height:1000}});
const errors=[];page.on('pageerror',e=>errors.push(e.message));page.on('response',r=>{if(r.status()>=400)errors.push(`${r.status()} ${r.url()}`);});
let lastRequest;
page.on('request',r=>{if(r.url().endsWith('/api/probe'))lastRequest=r.postDataJSON();});
const isProbe=r=>r.url().endsWith('/api/probe')&&r.request().method()==='POST';
async function invoke(action){const response=page.waitForResponse(isProbe);await action();const r=await response;assert.equal(r.status(),200,await r.text());const data=await r.json();await page.waitForFunction(()=>document.getElementById('busy').textContent==='');return data;}
function reached(data,p){return data.reached.some(v=>v.join()===p.join());}
await invoke(()=>page.goto('http://127.0.0.1:5178'));
const initial=await invoke(()=>page.click('#preset'));
assert.equal(initial.solver,'floor_gaps');assert(reached(initial,[18,2,4]));assert(!reached(initial,[-1,2,2]));
await invoke(()=>page.check('#compare'));
const first=await invoke(()=>page.selectOption('#solver','shared_xy'));
assert.equal(first.counts.tiles,1402);assert.equal(first.counts.levels,3);assert.equal(first.counts.unique_xy,1150);
assert.deepEqual(first.comparison.mismatches,[]);assert(reached(first,[18,2,2]));assert(!reached(first,[-1,2,2]));
// With deeper rooms, the upper opposite deck hides its room-centre target.
assert(!reached(first,[18,2,4]));
const originalDocument=structuredClone(lastRequest.document);
assert.equal(originalDocument.probes.length,25);
assert.deepEqual(originalDocument.probes[6].point,[8,2,0]);
for(const centre of originalDocument.probes.slice(0,6)){
 const [x,y,z]=centre.point;
 const room=originalDocument.floors.filter(f=>f.material==='wood'&&f.z===z&&(x<4?f.x<4:f.x>13));
 assert.equal(x,(Math.min(...room.map(f=>f.x))+Math.max(...room.map(f=>f.x)))/2);
 assert.equal(y,(Math.min(...room.map(f=>f.y))+Math.max(...room.map(f=>f.y)))/2);
}
assert.deepEqual(originalDocument.probes.slice(11,17).map(p=>p.point),[[3,2,0],[3,2,2],[3,2,4],[14,2,0],[14,2,2],[14,2,4]]);
const basin=originalDocument.floors.filter(f=>f.z===0);
const bounds=fs=>[Math.min(...fs.map(f=>f.x)),Math.max(...fs.map(f=>f.x)),Math.min(...fs.map(f=>f.y)),Math.max(...fs.map(f=>f.y))];
const inner=bounds(basin),outer=bounds(originalDocument.floors);
assert.deepEqual([inner[0]-outer[0],outer[1]-inner[1],inner[2]-outer[2],outer[3]-inner[3]],[4,4,4,4]);
for(const [x,y] of [[outer[0],outer[2]],[outer[0],outer[3]],[outer[1],outer[2]],[outer[1],outer[3]]])assert(originalDocument.floors.some(f=>f.x===x&&f.y===y&&f.z===2));
assert(originalDocument.probes.slice(17).every(p=>p.point[2]===2&&originalDocument.floors.some(f=>[f.x,f.y,f.z].join()===p.point.join())));
assert.deepEqual(originalDocument.probes.slice(17,21).map(p=>p.point),[[-14,2,2],[31,2,2],[8,-10,2],[8,14,2]]);
assert.deepEqual(originalDocument.probes.slice(21).map(p=>p.point),[[-11,2,2],[28,2,2],[8,-7,2],[8,11,2]]);
await page.screenshot({path:out+'facing-buildings.png'});
const wallPixels=await page.locator('canvas').screenshot();
await page.check('#hideWalls');assert(!wallPixels.equals(await page.locator('canvas').screenshot()));
const hidden=await invoke(()=>page.click('#run'));assert.deepEqual(hidden.reached,first.reached);assert.deepEqual(lastRequest.document,originalDocument);
await page.click('[data-view-layer="4"]');assert.equal(await page.locator('#z').inputValue(),'4');assert.equal(await page.isChecked('#followObserver'),false);
await invoke(()=>page.selectOption('#observer','1'));assert.equal(await page.locator('#z').inputValue(),'4');
await page.check('#followObserver');assert.equal(await page.locator('#z').inputValue(),'2');
await page.locator('#ghostOpacity').focus();await page.keyboard.press('Home');assert.equal(await page.locator('#ghostValue').innerText(),'0%');
await page.screenshot({path:out+'layer-focus-walls-hidden.png'});
for(let i=0;i<4;i++)await page.keyboard.press('ArrowRight');
await page.uncheck('#hideWalls');
// Every named observer, including the courtyard, sees all levels evaluated.
const measurements=[];
for(let i=0;i<originalDocument.probes.length;i++) {const data=await invoke(()=>page.selectOption('#observer',String(i)));assert.equal(data.evaluated.length,1402);assert.deepEqual(data.comparison.mismatches,[]);measurements.push({observer:i,...data.timing});}
await page.locator('#run').focus();
await invoke(()=>page.keyboard.press('2'));assert.equal(await page.locator('#observer').inputValue(),'0');
await invoke(()=>page.keyboard.press('1'));assert.equal(await page.locator('#observer').inputValue(),String(originalDocument.probes.length-1));
await invoke(()=>page.keyboard.press('2'));assert.equal(await page.locator('#observer').inputValue(),'0');
const tiny={version:1,name:'Boundary edit check',floors:[{x:0,y:0,z:0,material:'wood'},{x:1,y:0,z:0,material:'wood'},{x:0,y:0,z:2,material:'wood'},{x:1,y:0,z:2,material:'wood'}],edges:[],props:[],links:[],probes:[{name:'Left',point:[0,0,0]},{name:'Right',point:[1,0,0]}]};
const loaded=await invoke(()=>page.setInputFiles('#file',{name:'test-scene.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(tiny))}));assert(reached(loaded,[1,0,0]));
await page.selectOption('#view','solo');
// Known two-tile view: locate the rendered tile by its visible XYZ hover label.
const rect=await page.locator('canvas').boundingBox();
let tile;
for(let dy=60;dy<300&&!tile;dy+=15)for(let dx=-120;dx<=30;dx+=15){
  const p={x:rect.x+rect.width/2+dx,y:rect.y+rect.height/2+dy};await page.mouse.move(p.x,p.y);
  if((await page.locator('#cursor').innerText()).replace(/\s+/g,' ')==='X 0 Y 0 Z 0'){tile=p;break;}
}
assert(tile,'Cannot pick floor 0,0,0');
async function paint(tool){await page.click(`[data-tool="${tool}"]`);await page.mouse.click(tile.x,tile.y);}
async function run(){return invoke(()=>page.click('#run'));}
await paint('wall');assert(!reached(await run(),[1,0,0]));
await paint('window');assert(reached(await run(),[1,0,0]));
await paint('door');assert(!reached(await run(),[1,0,0]));
await paint('toggle');assert(reached(await run(),[1,0,0]));
const downloadPromise=page.waitForEvent('download');await page.click('#save');const download=await downloadPromise;await download.saveAs(out+'saved-scene.json');
const saved=JSON.parse(await readFile(out+'saved-scene.json','utf8'));assert.equal(saved.edges.length,1);assert.equal(saved.edges[0].kind,'door');assert.equal(saved.edges[0].open,true);
await page.click('#undo');assert(!reached(await run(),[1,0,0]));
await paint('erase_edge');assert(reached(await run(),[1,0,0]));
await invoke(()=>page.setInputFiles('#file',out+'saved-scene.json'));assert(reached(await run(),[1,0,0]));
for(let i=0;i<4;i++)await page.click('#camera');
const bridge=await invoke(()=>page.click('#bridgePreset'));assert(!reached(bridge,[1,0,2]));assert.deepEqual(bridge.comparison.mismatches,[]);
await page.selectOption('#view','all');await page.screenshot({path:out+'bridge.png'});
await invoke(()=>page.click('#preset'));await page.selectOption('#view','all');
const timed=await invoke(()=>page.click('#repeat'));assert.equal(timed.timing.samples_ms.length,5);
const lighting=await invoke(()=>page.click('[data-query="light"]'));assert(lighting.bright.length>0);assert.deepEqual(lighting.comparison.mismatches,[]);
const movement=await invoke(()=>page.click('[data-query="movement"]'));assert(!movement.reached.some(p=>p[2]>0));
await invoke(()=>page.click('[data-query="vision"]'));
const flatMeasurements=[];
for(const solver of ['flat_layers','floor_gaps','ledge_near','height_limits','height_corners']){
 await invoke(()=>page.selectOption('#solver',solver));
 for(let i=0;i<originalDocument.probes.length;i++){
  const data=await invoke(()=>page.selectOption('#observer',String(i)));
  assert.equal(data.comparison.approximate,true);
  const origin=originalDocument.probes[i].point;
  if(solver!=='flat_layers')assert(!data.reached.some(p=>p[0]===origin[0]&&p[1]===origin[1]&&p[2]!==origin[2]));
  if(i===21)assert.equal(reached(data,[-10,2,0]),solver!=='height_limits');
  flatMeasurements.push({solver,observer:i,...data.timing});
 }
}
await invoke(()=>page.uncheck('#compare'));
await invoke(()=>page.selectOption('#observer','21'));
const cornerTimed=await invoke(()=>page.click('#repeat'));
assert.equal(cornerTimed.solver,'height_corners');assert(reached(cornerTimed,[-10,2,0]));
assert((await page.locator('#solverRule').innerText()).includes('four corners'));
await page.screenshot({path:out+'height-corners-cliff.png'});
await invoke(()=>page.selectOption('#solver','height_limits'));
const centreTimed=await invoke(()=>page.click('#repeat'));assert(!reached(centreTimed,[-10,2,0]));
await page.screenshot({path:out+'height-centre-cliff.png'});
await invoke(()=>page.selectOption('#solver','floor_gaps'));
await invoke(()=>page.selectOption('#observer','21'));
await page.screenshot({path:out+'flat-cliff-edge.png'});
await invoke(()=>page.selectOption('#observer','6'));
await page.screenshot({path:out+'facing-buildings.png'});
assert.deepEqual(errors,[]);await writeFile(out+'browser-check.json',JSON.stringify({passed:true,errors,measurements,flatMeasurements,cornerTimed:cornerTimed.timing,centreTimed:centreTimed.timing,timed:timed.timing},null,2));
console.log(JSON.stringify({passed:true,checks:'25 observers; exact centres/front counterparts; outer-border/inner-edge cliff pairs; 4-tile cliff rim; view-only opacity/wall hiding; follow-layer; 1/2 cycling; boundary edits; undo; import/export; cameras; bridge; light/movement; timings',cornerTimed:cornerTimed.timing,centreTimed:centreTimed.timing,timed:timed.timing}));
await browser.close();
