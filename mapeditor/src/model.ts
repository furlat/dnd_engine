export type XYZ = [number, number, number];
export type Floor = {x:number;y:number;z:number;material:string};
export type Edge = {x:number;y:number;z:number;side:'east'|'south';kind:'wall'|'window'|'door'|'cliff';open:boolean;height:number;flipped?:boolean};
export type Prop = {x:number;y:number;z:number;asset:string;rotation:number;connector?:string|null};
export type Probe = {name:string;point:XYZ};
export type Scene = {version:1;name:string;floors:Floor[];edges:Edge[];props:Prop[];links:{a:XYZ;b:XYZ;cost_feet?:number|null;connector?:string|null}[];probes:Probe[]};
export type Frame = {url:string;rect:[number,number,number,number];pivot:[number,number];scale:number};
export type Catalog = Record<string,Record<string,Frame[]>>;
export type Result = {solver:string;query:string;evaluated:XYZ[];reached:XYZ[];bright:XYZ[];route:XYZ[];route_cost_feet:number|null;comparison:null|{solver:string;solve_ms:number;mismatches:XYZ[];approximate?:boolean};timing:{prepare_ms:number;preparation_reused?:boolean;solve_ms:number;total_ms:number;cpu_ms:number;samples_ms:number[]};counts:{tiles:number;unique_xy:number;levels:number;wall_planes:number;faces:number}};
export const key = (p:XYZ) => p.join(',');
export const floorKey = (p:Floor) => key([p.x,p.y,p.z]);
export const edgeKey = (p:Edge) => `${p.x},${p.y},${p.z},${p.side}`;
export const same = (a:XYZ,b:XYZ) => key(a)===key(b);
export function putFloor(s:Scene,p:Floor) {s.floors=s.floors.filter(f=>floorKey(f)!==floorKey(p));s.floors.push(p);}
export function putEdge(s:Scene,p:Edge) {s.edges=s.edges.filter(e=>edgeKey(e)!==edgeKey(p));s.edges.push(p);}
// Collision keys always use east/south; artwork retains the side it was painted from.
export function boundarySprites(edges:Edge[]):Prop[] {
  const groups=new Map<string,{edge:Edge;sprite:Prop}[]>();
  for(const edge of edges) {
    const {x,y,z,side,flipped=false}=edge;
    const sprite={x:x+(flipped&&side==='east'?1:0),y:y+(flipped&&side==='south'?1:0),z,
      asset:edge.kind==='door'&&edge.open?'door_open':edge.kind,
      rotation:(side==='east'?0:1)+(flipped?2:0)};
    const groupKey=`${sprite.x},${sprite.y},${z}`;
    const members=groups.get(groupKey)??[];members.push({edge,sprite});groups.set(groupKey,members);
  }
  const sprites:Prop[]=[];
  // D2's four source views: ES, SW, WN, NE. Camera rotation is added by the renderer.
  const cornerRotation:Record<string,number>={'0,1':0,'1,2':1,'2,3':2,'0,3':3};
  for(const members of groups.values()) {
    const pair=members.map(m=>m.sprite.rotation).sort().join(',');
    if(members.length===2&&members.every(m=>m.edge.kind==='wall')&&
      members[0].edge.height===members[1].edge.height&&pair in cornerRotation) {
      sprites.push({...members[0].sprite,asset:'wall_corner',rotation:cornerRotation[pair]});
    } else sprites.push(...members.map(m=>m.sprite));
  }
  return sprites;
}
export function buildings(stories=3):Scene {
  const s:Scene={version:1,name:'Facing buildings',floors:[],edges:[],props:[],links:[],probes:[]};
  // Grow away from the facing façades so the ten-tile courtyard stays put.
  const width=9, nearY=-1, farY=5;
  for(let x=-10;x<=27;x++)for(let y=-6;y<=10;y++)putFloor(s,{x,y,z:0,material:'ground'});
  for(const left of [-5,14])for(let storey=0;storey<stories;storey++) {
    const z=storey*2;
    const isA=left<0;
    for(let x=left;x<left+width;x++)for(let y=nearY;y<=farY;y++)putFloor(s,{x,y,z,material:'wood'});
    const wall=(x:number,y:number,side:'east'|'south',flipped=false)=>putEdge(s,{x,y,z,side,flipped,kind:'wall',open:false,height:2});
    for(let x=left;x<left+width;x++){wall(x,nearY-1,'south',true);wall(x,farY,'south');}
    for(let y=nearY;y<=farY;y++)wall(isA?left-1:left+width-1,y,'east',isA);
    s.probes.push({name:`${isA?'A':'B'} · floor ${storey+1} · centre`,point:[left+(width-1)/2,2,z]});
  }
  s.probes.push({name:'Courtyard',point:[8,2,0]});
  s.probes.push({name:'Behind A',point:[-7,2,0]},{name:'Behind B',point:[24,2,0]},
    {name:'Courtyard · north end',point:[8,-5,0]},{name:'Courtyard · south end',point:[8,9,0]});
  for(const [name,x] of [['A',3],['B',14]] as const)for(let storey=0;storey<stories;storey++)
    s.probes.push({name:`${name} · floor ${storey+1} · front edge`,point:[x,2,storey*2]});
  // Four walkable tiles outside every basin edge, all at the cliff top.
  const basin={minX:-10,maxX:27,minY:-6,maxY:10},margin=4,rimZ=2;
  for(let x=basin.minX-margin;x<=basin.maxX+margin;x++)for(let y=basin.minY-margin;y<=basin.maxY+margin;y++)
    if(x<basin.minX||x>basin.maxX||y<basin.minY||y>basin.maxY)putFloor(s,{x,y,z:rimZ,material:'ground'});
  const cliff=(x:number,y:number,side:'east'|'south',flipped=false)=>putEdge(s,{x,y,z:0,side,flipped,kind:'cliff',open:false,height:rimZ});
  for(let y=basin.minY;y<=basin.maxY;y++){cliff(basin.minX-1,y,'east');cliff(basin.maxX,y,'east',true);}
  for(let x=basin.minX;x<=basin.maxX;x++){cliff(x,basin.minY-1,'south');cliff(x,basin.maxY,'south',true);}
  const midX=Math.floor((basin.minX+basin.maxX)/2),midY=(basin.minY+basin.maxY)/2;
  s.probes.push({name:'Rim border · west',point:[basin.minX-margin,midY,rimZ]},
    {name:'Rim border · east',point:[basin.maxX+margin,midY,rimZ]},
    {name:'Rim border · north',point:[midX,basin.minY-margin,rimZ]},
    {name:'Rim border · south',point:[midX,basin.maxY+margin,rimZ]});
  s.probes.push({name:'Cliff edge · west',point:[basin.minX-1,midY,rimZ]},
    {name:'Cliff edge · east',point:[basin.maxX+1,midY,rimZ]},
    {name:'Cliff edge · north',point:[midX,basin.minY-1,rimZ]},
    {name:'Cliff edge · south',point:[midX,basin.maxY+1,rimZ]});
  return s;
}
export function bridgeScene():Scene {
  const s:Scene={version:1,name:'Above & below',floors:[],edges:[],props:[],links:[],probes:[]};
  for(let x=-2;x<=7;x++)for(let y=-3;y<=5;y++)putFloor(s,{x,y,z:0,material:'ground'});
  stampBridge(s,0,0,0,0,false);
  s.probes=[{name:'Below deck',point:[1,0,0]},{name:'On deck',point:[1,0,2]},{name:'Outside',point:[5,0,0]}];
  return s;
}
export function rotate(x:number,y:number,r:number):[number,number] {return r===0?[x,y]:r===1?[-y,x]:r===2?[-x,-y]:[y,-x];}
export function stampBridge(s:Scene,x:number,y:number,z:number,r:number,stone:boolean) {
  const pos=(dx:number,dy:number,dz:number)=>{const [rx,ry]=rotate(dx,dy,r);return {x:x+rx,y:y+ry,z:z+dz};};
  // Source native fixture: 4x2 crossing, H2 deck, banks at x=0 and x=3.
  for(let dx=0;dx<4;dx++)for(let dy=0;dy<2;dy++)putFloor(s,{...pos(dx,dy,2),material:stone?'ground':'wood'});
  if(stone)s.props.push({...pos(1,0,2),asset:'stone_bridge',rotation:r});
  else {
    for(const dx of [0,3])for(let dy=0;dy<2;dy++)s.props.push({...pos(dx,dy,0),asset:'bridge_bank',rotation:(r+(dx===3?2:0))%4});
    s.props.push({...pos(1.5,.5,1.6),asset:'bridge_girders',rotation:r});
    for(const dx of [1,2])for(let dy=0;dy<2;dy++)s.props.push({...pos(dx,dy,2),asset:(dx+dy)%2?'bridge_deck_alt':'bridge_deck',rotation:r});
  }
}

// Authored 2H layouts: broad flight 2x3, spiral body 2x2. Both source-E poses
// ascend toward -Y; callers rotate both data and artwork together.
export function stairBody(p:Prop):XYZ[] {
  const count=p.asset==='broad_stairs'?6:p.asset==='spiral_stairs'?4:1;
  return Array.from({length:count},(_,i)=>{
    const [dx,dy]=rotate(i%2,Math.floor(i/2),p.rotation);return [p.x+dx,p.y+dy,p.z];
  });
}
export function stampStairs(s:Scene,x:number,y:number,z:number,r:number,asset:string):boolean {
  const pos=(dx:number,dy:number,dz:number):XYZ=>{const [rx,ry]=rotate(dx,dy,r);return [x+rx,y+ry,z+dz];};
  const broad=asset==='broad_stairs',spiral=asset==='spiral_stairs';
  const body=stairBody({x,y,z,rotation:r,asset});
  const endpoints:{a:XYZ;b:XYZ;cost_feet:number}[]=broad
    ?[0,1].map(lane=>({a:pos(lane,3,0),b:pos(lane,-1,2),cost_feet:25}))
    :spiral?[{a:pos(1,0,0),b:pos(1,-1,2),cost_feet:20}]
    :[{a:pos(0,0,0),b:pos(2,0,2),cost_feet:Math.hypot(2,2)*5}]; // Earlier illustrative stamps.
  const all=[...body,...endpoints.flatMap(l=>[l.a,l.b])];
  if(all.some(([px,py,pz])=>Math.abs(px)>64||Math.abs(py)>64||pz<0||pz>24))return false;
  const id=`${asset}:${x},${y},${z},${r}`;
  s.props=s.props.filter(p=>p.connector!==id);s.links=s.links.filter(l=>l.connector!==id);
  const existing=new Set(s.floors.map(floorKey));
  for(const p of all)if(!existing.has(key(p))) {putFloor(s,{x:p[0],y:p[1],z:p[2],material:'wood'});existing.add(key(p));}
  if(broad||spiral) {
    const shafts=new Set(body.map(([px,py,pz])=>key([px,py,pz+2])));
    s.floors=s.floors.filter(f=>!shafts.has(floorKey(f)));
    s.probes=s.probes.filter(p=>!shafts.has(key(p.point)));
    // Replace only cliff faces across this flight's entrance. Walls and doors
    // remain and can block the connector in the movement solver.
    s.edges=s.edges.filter(e=>e.kind!=='cliff'||!endpoints.some(({a,b})=>{
      const axis=e.side==='east'?0:1,delta=b[axis]-a[axis];if(!delta)return false;
      const t=((axis===0?e.x:e.y)+.5-a[axis])/delta;
      const across=a[1-axis]+t*(b[1-axis]-a[1-axis]);
      return t>0&&t<1&&Math.abs(across-(axis===0?e.y:e.x))<=.5&&e.z<z+2&&e.z+e.height>z;
    }));
  }
  s.props.push({x,y,z,asset,rotation:r,connector:id});
  s.links.push(...endpoints.map(link=>({...link,connector:id})));
  return true;
}
export function eraseStairs(s:Scene,p:XYZ) {
  const ids=new Set<string>();
  for(const prop of s.props)if(prop.connector&&stairBody(prop).some(cell=>same(cell,p)))ids.add(prop.connector);
  for(const link of s.links)if(link.connector&&(same(link.a,p)||same(link.b,p)))ids.add(link.connector);
  s.props=s.props.filter(v=>!v.connector||!ids.has(v.connector));
  s.links=s.links.filter(l=>!l.connector||!ids.has(l.connector));
}
export function connectedBuildings(stories=3):Scene {
  const s=buildings(stories);s.name='Buildings + stairs';
  for(let floor=0;floor<stories-1;floor++) {
    stampStairs(s,floor%2===0?-4:0,0,floor*2,0,'broad_stairs');
    stampStairs(s,floor%2===0?16:20,floor%2===0?0:3,floor*2,0,'spiral_stairs');
  }
  stampStairs(s,7,-6,0,0,'broad_stairs');
  stampStairs(s,10,10,0,2,'broad_stairs');
  s.probes.push({name:'North stairs · bottom',point:[7,-3,0]},
    {name:'North stairs · top',point:[7,-7,2]},
    {name:'South stairs · bottom',point:[10,7,0]},
    {name:'South stairs · top',point:[10,11,2]});
  return s;
}
