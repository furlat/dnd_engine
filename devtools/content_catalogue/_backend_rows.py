"""Backend-only extraction retained from the catalogue generator; no renderer or asset access.
Executed by refresh_backend_props.py with this file as __file__.
"""
from __future__ import annotations
import ast, copy, dataclasses, enum, json, re, html, collections, subprocess, sys
from math import ceil
from pathlib import Path
from types import MappingProxyType
from dataclasses import dataclass, field
R=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(R))
# Immutable geometry value models only: no map, game item or live registry is constructed.
from dnd.core.presentation_geometry import WallAssemblyPresentationGeometry, WallRing, WallSegment
MAPPING_PATH=R/'agent_docs/handoffs/ENVIRONMENT_CONTENT_ID_RENAMES_2026-10-31.json'
RENAMES=json.loads(MAPPING_PATH.read_text()) if MAPPING_PATH.exists() else {'identifiers':{},'files':{},'embedded_names':{}}
REVERSE_IDS={new:old for old,new in RENAMES['identifiers'].items()}
def current_id(v):
 if v in RENAMES['identifiers']:return RENAMES['identifiers'][v]
 v=v.replace('triskelion.','authored.').replace('authored.additional.triskelion-','authored.additional.environment-')
 v=re.sub(r'(environment\.window\.)triskelion_(\d+)',r'\1decorative_\2',v)
 for old,new in RENAMES['embedded_names'].items():v=v.replace(old,new)
 return v
def migrate_value(v):
 if isinstance(v,str):return current_id(v)
 if isinstance(v,list):return [migrate_value(x) for x in v]
 if isinstance(v,tuple):return tuple(migrate_value(x) for x in v)
 if isinstance(v,dict):return {k:migrate_value(x) for k,x in v.items()}
 return v
def source_file(f):
 if (R/f).exists():return f
 full=str(R/f)
 for old,new in RENAMES['files'].items():
  if old.endswith('/'+f) and '/dnd/' in new:return 'dnd/'+new.split('/dnd/',1)[1]
 return f

Material=enum.Enum('Material',{v.upper():v for v in ('earth','sand','stone','wood','metal','fabric','glass','water','ice','vegetation','bone')})
WorldEdgeChannel=enum.Enum('WorldEdgeChannel',{v.upper():v for v in ('movement','optical','propagation')})
DoorMechanism=enum.Enum('DoorMechanism',{v.upper():v for v in ('single_hinged','double_hinged','lift')})
ContactPassage=enum.Enum('ContactPassage',{v.upper():v for v in ('structural','blocked','hand_and_light_weapons','clear')})
Size=enum.Enum('Size',{v.upper():v for v in ('small','medium','large')})
WorldPlacementKind=enum.Enum('WorldPlacementKind',{'CENTER':'center','BOUNDARY':'boundary'})
EquippedVisualPolicy=enum.Enum('EquippedVisualPolicy',{'VISIBLE':'visible'})
def record(**kw):return kw
ns=dict(WallAssemblyPresentationGeometry=WallAssemblyPresentationGeometry,WallRing=WallRing,WallSegment=WallSegment,dataclass=dataclass,field=field,MappingProxyType=MappingProxyType,Material=Material,WorldEdgeChannel=WorldEdgeChannel,DoorMechanism=DoorMechanism,ContactPassage=ContactPassage,Size=Size,WorldPlacementKind=WorldPlacementKind,EquippedVisualPolicy=EquippedVisualPolicy,WorldPlacementSpec=record,ItemDestructionProfile=record,SurfaceAppearance=record,Literal=dict,Optional=dict)
def extract(file,names):
 file=source_file(file);names=[n.replace('_triskelion_window','_decorative_window') for n in names];tree=ast.parse((R/file).read_text());chosen=[]
 for n in tree.body:
  name=n.name if isinstance(n,(ast.ClassDef,ast.FunctionDef)) else (n.targets[0].id if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) else n.target.id if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) else None)
  if name not in names:continue
  n=copy.deepcopy(n)
  if isinstance(n,ast.ClassDef):
   n.body=[x for x in n.body if isinstance(x,ast.AnnAssign)]
   for x in n.body:x.annotation=ast.Constant(None)
  elif isinstance(n,ast.FunctionDef):
   n.returns=None
   for x in [*n.args.args,*n.args.kwonlyargs]:x.annotation=None
  elif isinstance(n,ast.AnnAssign):n.annotation=ast.Constant(None)
  chosen.append(n)
 exec(compile(ast.fix_missing_locations(ast.Module(body=chosen,type_ignores=[])),str(R/file),'exec'),ns)
 return tree
files={
'dnd/content/items/interactive_props.py':['CAGE_COMPONENTS'],
'dnd/content/items/object_defenses.py':['OBJECT_ARMOR_CLASS_BY_MATERIAL'],
'dnd/content/items/shaped_wall_builders.py':['ShapedWallProfile','_TOPS','_straight','_diagonal','_TOWER_TOP','_ARENA_TOP','_curve','SHAPED_WALL_PROFILES'],
'dnd/content/items/world_prop_builders.py':['WorldPropProfile','WORLD_PROP_PROFILES','OPEN_STORAGE_PROP_IDS'],
'dnd/content/items/door_profiles.py':['DoorProfile','DOOR_PROFILES'],
'dnd/content/items/authored_item_definitions.py':['AuthoredItemDefinition','StaticBlockerDefinition','CHEST_DEFINITIONS','_STATIC_BLOCKERS','STATIC_BLOCKER_DEFINITIONS'],
'dnd/content/items/window_definitions.py':['WindowDefinition','_grilled_window','_triskelion_window','WINDOW_DEFINITIONS'],
'dnd/content/items/passive_architecture_builders.py':['PassiveArchitectureProfile','_PROFILES','PASSIVE_ARCHITECTURE_PROFILES'],
'dnd/content/items/ground_hardware_builders.py':['GroundHardwareProfile','GROUND_HARDWARE_PROFILES'],
'dnd/content/items/trap_hardware_builders.py':['TrapHardwareProfile','TRAP_HARDWARE_PROFILES'],
'dnd/content/items/environment_item_builders.py':['ContainerProfile','CONTAINER_PROFILES','SolidWallProfile','SOLID_WALL_PROFILES'],
'dnd/content/surfaces.py':['FLOOR_FINISHES','FLOOR_COVERINGS','ENTRANCE_LAYERS','FloorDressingProfile','FLOOR_DRESSINGS'],
'dnd/content/items/wall_appearances.py':['WALL_LININGS','WALL_FRIEZES','WallDressingProfile','WALL_DRESSINGS','FITTED_WALL_DRESSINGS'],
'dnd/content/items/supplies.py':['CANISTER_CONTENTS'],
}
for f,names in files.items():extract(f,names)
def clean(v):
 if dataclasses.is_dataclass(v):return {k:clean(x) for k,x in dataclasses.asdict(v).items()}
 if isinstance(v,enum.Enum):return v.value
 if isinstance(v,dict):return {str(clean(k)):clean(x) for k,x in v.items()}
 if isinstance(v,(list,tuple,set,frozenset)):return [clean(x) for x in v]
 return v
def title(s):
 s=re.sub('^(triskelion|authored)[._ -]*','',s,flags=re.I)
 return s.replace('_',' ').replace('-',' ').replace('.',' / ').strip().capitalize()
def source(f,key):
 f=source_file(f);key=current_id(key);text=(R/f).read_text();lines=text.splitlines()
 for i,l in enumerate(lines,1):
  if key in l:return {'path':str(R/f),'line':i}
 fallback={'door_profiles.py':'DOOR_PROFILES =','window_definitions.py':'WINDOW_DEFINITIONS:','terraced_keep.py':'def '}.get(Path(f).name)
 if fallback:
  for i,l in enumerate(lines,1):
   if fallback in l:return {'path':str(R/f),'line':i}
 return {'path':str(R/f),'line':1}
rows=[]
def add(id,label,cat,family,f,key=None,**kw):
 id=current_id(id);kw=migrate_value(kw);row=dict(id=id,label=title(current_id(label)),category=cat,family=family,source=source(f,key or id),status='Backend authored',destructibility='No',durability={},physical={},behavior='',aftermath='',variants=[],appearances=[]);row.update(kw)
 rows.append(row);return row
# Primary concrete body profiles: one row per mechanically admitted ID.
f='dnd/content/items/world_prop_builders.py'
for id,p0 in ns['WORLD_PROP_PROFILES'].items():
 p=clean(p0);r=add(id,p['name'],'Props','Furniture & fittings',f,destructibility='Yes',durability={'HP':p['hit_points'],'AC':p['armor_class'] or ns['OBJECT_ARMOR_CLASS_BY_MATERIAL'][p0.material],'immunities':['poison','psychic'],'resistances':[],'vulnerabilities':[]},physical={k:p[k] for k in ['footprint_offsets','material','vertical_extent_steps','blocks_movement','blocks_optics','blocks_propagation','occupies_bands']},variants=p['visual_variants'],aftermath=f"{p['destroyed_name']}: {p['destroyed_description']} Remnant height {p['destroyed_vertical_extent_steps']} step(s); no occupied bands.",behavior=p['description']+f" Shoveable: {p['shoveable']}."+(' Difficult terrain after destruction.' if p['difficult_debris'] else ' Passable after destruction.'))
 if p['water']:r['behavior']+=f" {p['water']} tap profile; water fixture behavior uses its existing tags."
 if id.endswith('monster_nest'):r['behavior']+=' Direct item factory makes a lidless searchable pile (default discovery DC 13), with optional real stock.'
 r['authoring']='build_world_prop; optional build_searchable_prop(dc=13), build_display_prop(capacity=1), or mounting where admitted. Generic wrappers do not imply every appearance has supplied open/empty art.'
f='dnd/content/items/door_profiles.py'
for id,p0 in ns['DOOR_PROFILES'].items():
 p=clean(p0);add(id,p['name'],'Walls','Doors & curtains',f,destructibility='Yes',durability={'HP':p['hit_points'],'AC':p['armor_class'] or ns['OBJECT_ARMOR_CLASS_BY_MATERIAL'][p0.material],'immunities':['poison','psychic'],'resistances':[]},physical={k:p[k] for k in ['material','mechanism','vertical_extent_steps','footprint_offsets','closed_channels','contact_passage']},variants=p['visual_variants'],behavior='Open/Close actions; closed channels are profile-specific. Default closed, outward swing; swing selects presentation, with no swept-leaf collision simulation. Secret stone door can use wall camouflage (default discovery DC 15).',aftermath='Clear remnant; original height and boundary footprint retained.'+(' Optional jammed remnant blocks movement only.' if p['supports_jammed_remnant'] else ' Jammed outcome not admitted.'),authoring='build_authored_door; hit_points override; paired/barred/secret recipes are separate compositions.')
f='dnd/content/items/environment_item_builders.py'
for id,p0 in ns['SOLID_WALL_PROFILES'].items():
 p=clean(p0);m=p0.material
 wall=add(id,p['name'],'Walls','Solid walls',f,destructibility='Yes',durability={'HP':18 if m is Material.WOOD else 27,'AC':ns['OBJECT_ARMOR_CLASS_BY_MATERIAL'][m],'immunities':['poison','psychic'],'resistances':[]},physical={'material':m.value,'height_steps':p['height_steps'],'default_lining':p['default_lining'],'placement':'one boundary','blocks':['movement','optical','propagation']},behavior='Passive wall body with its authored height and default lining. Optional independent lining and face dressing do not change physical material. Full-height secret doors cannot camouflage as a half wall.',aftermath='Clear boundary; passable, nonblocking remnant, height 1 step, no occupied bands.',authoring='build_solid_wall; SolidWallProfile owns native name/material/height/default lining.')
 wall['label']=p['name']
# Finite native shapes use their exact declared geometry, not coarse boundary/body flags.
f='dnd/content/items/shaped_wall_builders.py'
for id,p0 in ns['SHAPED_WALL_PROFILES'].items():
 g=p0.geometry.model_dump(mode='json');m=p0.material;knots=g.get('height_profile',[]);mount=dataclasses.asdict(p0).get('mounting_height_steps',0)
 wall=add(id,p0.name,'Walls','Finite shaped walls',f,key='SHAPED_WALL_PROFILES',status='Backend implemented/tested — client art registration separate',destructibility='Yes',durability={'HP':27 if m is Material.STONE else 18,'AC':ns['OBJECT_ARMOR_CLASS_BY_MATERIAL'][m],'immunities':['poison','psychic'],'resistances':[]},physical={'material':m.value,'placement':'CENTER owner on an actual authored Tile receiver','occupies_bands':False,'vertical_extent_steps':ceil(g['height_feet']/5),'vertical_extent_semantics':'Enclosing five-foot band count, not a uniformly filled cuboid','maximum_declared_height_feet':g['height_feet'],'height_bound_semantics':'geometry.height_feet is an enclosing height bound. height_profile defines the local top (constant or varying) along the path; clip_bounds restricts the selected cell. The bound is not the actual top at every point.','thickness_feet':g['width_feet'],'path':g['path'],'path_coordinate_units':'grid cells; ring radius is feet','height_profile':knots,'height_profile_abscissa_units':'radians along ring' if g['path']['form']=='ring' else 'fraction along segment','height_profile_value_range_feet':[min(h for _,h in knots),max(h for _,h in knots)] if knots else [g['height_feet'],g['height_feet']],'profile_range_scope':'Values over supplied top knots; not a separately computed clipped-cell extremum','maximum_declared_top_above_receiver_feet':mount*5+g['height_feet'],'local_base_height_steps':g['base_height_steps'],'mounting_height_steps_profile_hint':mount,'default_lining':p0.lining,'clip_bounds':g.get('clip_bounds'),'local_wall_geometry':g,'coarse_flags':{'blocks_movement':False,'blocks_optics':False,'blocks_propagation':False},'physical_support':'Needs actual placement receiver floors. Finite solid is indexed across touched cells for world queries; coarse flags do not mean the shape is passable. Geometry does not itself author extra floor Tiles or climbing connectors.','mounting_note':'place_shaped_wall defaults base to position.z + profile mounting_height_steps (arena H3); explicit base override is accepted. Factory construction alone does not perform placement.','wall_base':'optional independent owner-level appearance','cardinal_face_appearances':'nonempty per-face overlays rejected'},behavior='Finite solid wall profile with its declared thickness, path and varying top. Existing world queries consume local_wall_geometry for movement, sight and contact. Preset broken/half-broken profiles are physical wall choices with intact health, not an automatic destruction-art state. Selected native profile/publication/fold/DAG validation passed (85 tests); no client artwork or universal actor-clearance qualification is implied.',aftermath='Cleared remains on the same owner; nonblocking CENTER remnant, height 1 step, no occupied bands or finite wall geometry.',authoring='build_authored_item → build_shaped_wall; place_shaped_wall uses actual Tile receivers and declared default mounting height, with optional explicit base height/orientation. One lining and optional wall_base; cardinal face overlay lists are rejected.')
 wall['label']=p0.name
 wall['geometry_validation']={'status':'implemented_tested','scope':'Selected 26 native profiles and named placement recipes; exact client artwork/registration remains separate.','evidence':['Root-reported final native/publication/fold/DAG batch: 85 passed in 114.99s.','Earlier broad regression: 582 passes and one opening-bay fixture/admission failure subsequently fixed.','TypeScript SDK: 95 passed.']}
f='dnd/content/items/environment_item_builders.py'
for id,p0 in ns['CONTAINER_PROFILES'].items():
 p=clean(p0);add(id,p['name'],'Props','Containers',f,destructibility='Yes',durability={'HP':p['hit_points'],'AC':ns['OBJECT_ARMOR_CLASS_BY_MATERIAL'][p0.material],'immunities':['poison','psychic'],'resistances':[]},physical={'material':p['material'],'footprint':p['footprint_offsets'],'height_steps':1,'occupies_bands':False},behavior='Open/Close and Loot All; authored empty. Caller supplies actual contents and optional lock.',aftermath='Broken '+p['name']+'; retained passable body.',authoring='build_container → build_storage_chest')
for id,d in ns['CHEST_DEFINITIONS'].items():
 add(id,d.name,'Props','Containers','dnd/content/items/authored_item_definitions.py',key='CHEST_DEFINITIONS',destructibility='Yes',durability={'HP':18,'AC':15,'immunities':['poison','psychic']},physical={'material':'wood','footprint':[[0,0]],'height_steps':1,'occupies_bands':False},behavior='Open/Close and Loot All; no stock added by builder.',aftermath='Broken '+d.name+'; retained passable body.',authoring='Direct item factory chest definition')
for id,d0 in ns['STATIC_BLOCKER_DEFINITIONS'].items():
 d=clean(d0);add(id,d['name'],'Props','Blockers','dnd/content/items/authored_item_definitions.py',destructibility='Yes',durability={'HP':d['hit_points'],'AC':10,'immunities':['poison','psychic']},physical={k:d[k] for k in ['placement_spec','blocks_movement','blocks_optics','blocks_propagation']},behavior=d['description'],aftermath=json.dumps(d['destruction_profile']))
f='dnd/content/items/window_definitions.py'
for family,p0 in ns['WINDOW_DEFINITIONS'].items():
 p=clean(p0)
 for part in ['wall','insert']:
  if p[part] is None:continue
  d=p[part];m=p0.insert_material if part=='insert' else p0.wall_material
  add(d['item_id'],d['name'],'Walls','Window '+part+'s',f,key=family,destructibility='Yes',durability={'HP':p[part+'_hit_points'],'AC':p[part+'_armor_class'] or ns['OBJECT_ARMOR_CLASS_BY_MATERIAL'][m],'immunities':['poison','psychic'],'resistances':[]},physical={'family':family,'material':m.value,'height_steps':p['height_steps'],'boundary':True,'occupies_bands':part=='wall','blocked_channels':p['insert_blocked_channels'] if part=='insert' else ['movement'],'maximum_passage_size':p['maximum_size'],'traversable':p['traversable'],'contact_height_feet':p['insert_contact_height_feet'] if part=='insert' else 0},variants=p[part+'_visual_variants'],behavior=d['description']+(' Open/Close hinged sash.' if part=='insert' and p['hinged'] else ' Separate attackable target.')+' Passage needs an intact frame, a cleared/open insert, admitted actor size, and actual adjacent support. Frame destruction also breaks its supported insert.',aftermath='Broken fragments; clear contact and all blocked channels removed, height 1, no occupied bands. Floor shards are a separate authored deposit for selected broken-window families.',authoring='build_window_component / place_window; no insert in empty G7 family.')
f='dnd/content/items/passive_architecture_builders.py'
for id,p0 in ns['PASSIVE_ARCHITECTURE_PROFILES'].items():
 p=clean(p0);add(id,p['name'],'Assemblies','Passive architecture owners',f,destructibility='No',physical=p,behavior='Passive, non-targetable finite visual/physical owner; use its actual assembly recipe to validate receivers and establish support/traversal. '+('Solid bands with explicit removed opening bands.' if p['solid'] else 'Walking-only flight body.' if p['walking_only'] else 'Nonblocking presentation owner.'),aftermath='No authored HP or destruction lifecycle.',appearances=[p['visual_item_name']] if p['visual_item_name'] else [])
for id,p0 in ns['GROUND_HARDWARE_PROFILES'].items():
 p=clean(p0);add(id,p['name'],'Props','Ground trap hardware','dnd/content/items/ground_hardware_builders.py',destructibility='Yes',durability={'HP':p['hit_points'],'AC':10,'immunities':['poison','psychic']},physical={'blocks_movement':False,'placement':'ground, caller-authored footprint'},behavior=p['description']+' Body alone is passive; materialize_ground_hardware attaches an existing spatial mechanism with caller-supplied payload, control and concealment.',aftermath='Broken hardware; attached mechanism is cleaned up.'+(' This is magical portal hardware; no physical platform-hatch115 traversal.' if id.endswith('portal_hatch') else ''))
for id,p0 in ns['TRAP_HARDWARE_PROFILES'].items():
 p=clean(p0);add(id,p['style']+' '+p['mechanism'],'Props','Blade & crusher hardware','dnd/content/items/trap_hardware_builders.py',key='TRAP_HARDWARE_PROFILES',destructibility='Yes',durability={'HP':p['hit_points'],'AC':p['armor_class'] or ns['OBJECT_ARMOR_CLASS_BY_MATERIAL'][p0.material],'immunities':['poison','psychic']},physical={'material':p['material'],'blocks_movement':False},behavior='Physical body is passive until materialized. Default finite '+p['mechanism']+' mechanism: READY; no auto-rearm; default avoidance allows retreat on success; default 1d6 '+('slashing' if p['mechanism']=='swinging_blade' else 'bludgeoning')+'. Payload/save/concealment/direction are caller-overridable.',aftermath='Broken nonblocking remnant; bound mechanism removed.')
# Passive wall/floor authoring selections are rows, never extra physical entities.
f='dnd/content/surfaces.py'
for id,m in ns['FLOOR_FINISHES'].items():add(id,id,'Tiles','Floor finishes',f,physical={'material':m.value,'cell':'one support','rotation':'0–3 quarter turns'},behavior='Passive finish. Does not assign movement cost or install a condition.',aftermath='No attackable item / destruction profile.')
for id in sorted(ns['FLOOR_COVERINGS']):add(id,'Carpet '+id.rsplit('.',1)[1],'Tiles','Carpet layers',f,key='FLOOR_COVERINGS',physical={'material':'fabric','coverage':['full','narrow_strip','threshold'],'rotation':'0–3 quarter turns'},behavior='Ordered covering on an existing support. Full opaque covering changes optical transparency of otherwise transparent support; no active terrain hazard.',aftermath='No independent HP or destruction profile.')
for id,m in ns['ENTRANCE_LAYERS'].items():add(id,id,'Tiles','Entrance layers',f,physical={'material':m.value,'coverage':'full','rotation':'0–3 quarter turns'},behavior='Passive surface layer; preserves the underlying support/material and authored movement costs.',aftermath='No independent HP or destruction profile.')
for id,p in ns['FLOOR_DRESSINGS'].items():add(id,id,'Tiles','Finite floor dressings',f,physical={k:v for k,v in clean(p).items() if k!='description'},behavior=p.description+' One finite anchored patch clipped across all actual coplanar receivers, before occupants. Required finishes/contact points are in the profile. Old webs require actual wall feet; matching fungal joints require exact ceramic finish/cell/rotation. Decoration alone creates no damage, Wet, restraint or loot.',aftermath='No independent HP or destruction profile.')
f='dnd/content/items/wall_appearances.py'
for id in ns['WALL_LININGS']:
 add(id,id,'Walls','Friezes' if id in ns['WALL_FRIEZES'] else 'Wall linings',f,key='WALL_LININGS',physical={'role':'passive face selection'},behavior='Independent visual design; does not change wall material, height, blocking or HP. Friezes may overlay another lining.',aftermath='No independent HP. Parent wall lifecycle still applies.')
for id,p in sorted(ns['WALL_DRESSINGS'].items()):
 add(id,id,'Walls','Wall dressings',f,key=id,physical={'role':'passive face decoration','fixed_transform':p.fixed_transform,'anchor_offset':[0,0] if p.fixed_transform else 'world-planar authored offset','quarter_turns':0 if p.fixed_transform else '0–3','containing_appearance_quarter_turns':0 if p.fixed_transform else '0–3','fitted_receiver':clean(ns['FITTED_WALL_DRESSINGS'].get(id))},behavior=p.description+' Clipped to the selected actual wall face; no active hazard.'+(' This fitted film requires zero offset and zero quarter-turn on its decoration, and zero quarter-turn on the containing face appearance.' if p.fixed_transform else '')+(' Requires exact fantasy_f8 wall and painted-red-wood lining.' if id.endswith('.heavy_cobweb') else ''),aftermath='No independent HP. Parent wall lifecycle still applies.')
# Supplemental direct constructors and source-defined composition choices.
def manual(id,label,cat,family,file,fn,physical,behavior,destroy='No',hp=None,ac=None,aftermath='',variants=None,appearances=None,status='Backend authored'):
 return add(id,label,cat,family,file,key='def '+fn+'(',physical=physical,behavior=behavior,destructibility=destroy,durability={'HP':hp,'AC':ac,'immunities':['poison','psychic'],'resistances':[]} if hp else {},aftermath=aftermath,variants=variants or [],appearances=appearances or [],status=status,authoring=fn)
f='dnd/content/items/environment_item_builders.py'
manual('environment.directional_wall','Directional wall','Walls','Generic boundaries',f,'build_directional_wall',{'material':'stone default; caller selects','height_steps':2,'placement':'boundary','channels':'caller-selected; movement,optical,propagation default'},'Optional independent wall linings/faces.','Yes',27,17,'Clear nonblocking one-step remnant; wood selection uses HP 18 and AC 15.')
manual('environment.directional_door','Directional door','Walls','Generic boundaries',f,'build_directional_door',{'material':'wood','height_steps':2,'placement':'boundary'},'Open/Close; caller selects channels and initial open state.','Yes',18,15,'Clear retained boundary remnant.')
manual('environment.wood_fence','Wood fence','Walls','Fences',f,'build_wood_fence',{'material':'wood','height_steps':1,'blocks':['movement']},'Bodies blocked; sight and effects pass.','Yes',18,15,'Clear one-step nonblocking remnant.',variants=['rail','picket'])
manual('environment.cliff_face','Cliff face','Walls','Terrain faces',f,'build_cliff_face',{'material':'stone default','height_steps':'any positive integral height; default 2','step_height_feet':5,'height_specific_client_presentations':[1,2,3,4],'blocks':['movement','optical','propagation']},'Non-targetable opaque cliff. build_cliff_face(height_steps=...) accepts positive integral heights and the XYZ scene builder forwards authored edge height. Boundary base/top heights bound its occupied span. Client resources for 1, 2, 3 and 4 steps are presentation selections; arbitrary backend heights do not establish matching qualified artwork.','No',aftermath='No HP or destruction authored.')
manual('environment.embankment','Earth embankment','Walls','Terrain faces',f,'build_embankment',{'material':'earth','height_steps':[1,2],'blocks':['movement','optical','propagation']},'Non-targetable bank. Explicit 1- or 2-step authoring parameter.','No',aftermath='No HP or destruction authored.')
for id,label,hp in [('environment.wall_torch','Wall torch',5),('environment.standing_torch','Standing torch',5)]:manual(id,label,'Props','Lighting',f,'build_'+id.rsplit('.',1)[1],{'material':'wood'},'Fixed light source with its existing ignition/dousing controls.','Yes',hp,15,'Broken '+label.lower()+'; flame extinguished through existing item cleanup.')
manual('environment.hearth_fire','Hearth fire','Props','Lighting',f,'build_hearth_fire',{'flame_height_feet':1},'Fixed exposed fireplace flame. Bright radius 20 ft, additional dim radius 20 ft; non-targetable.')
manual('environment.campfire','Campfire','Props','Rest & devices',f,'build_campfire',{},'Fixed Rest and Cook actions. No HP/destruction profile authored.')
manual('environment.arcane_device','Arcane healing device','Props','Rest & devices',f,'build_arcane_device',{'material':'stone','targetable':True},'Arcana-gated activation; default heal amount 5, override nonnegative. Healing is unavailable after destruction.','Yes',27,17,'Broken healing dispenser: a shattered stone font; its healing sockets no longer function.')
manual('environment.arcane_machine_gun','Arcane sleep device','Props','Rest & devices',f,'build_arcane_machine_gun',{'concentration_capacity':2},'Default Sleep grant, level 1, 45-degree sector, charges −1 (unlimited); alternate grants supported.','Yes',32,19,'Broken Arcane Machine Gun; use actions cease.')
manual('environment.fireball_cannon','Fireball cannon','Props','Rest & devices',f,'build_fireball_cannon',{'concentration_capacity':2},'Default 3 charges, Fireball level 3, range 225 ft, 45-degree sector; custom grants supported.','Yes',32,19,'Broken Fireball Cannon; use actions cease.')
manual('environment.trap_lever','Trap lever','Props','Controls',f,'build_trap_lever',{'material':'metal'},'Pull action only when linked to actual trap condition; default one charge, activation false; optional reversible behavior.','Yes',10,19,'Broken Trap Lever; use actions cease.')
manual('environment.control_lever','Control lever','Props','Controls',f,'build_control_lever',{'material':'metal'},'Reusable lever linked to an actual door or light; initial engaged state optional.','Yes',10,19,'Broken Control Lever; use actions cease.')
manual('environment.storage_chest','Generic storage chest','Props','Containers',f,'build_storage_chest',{'material':'wood default','footprint':[[0,0]],'height_steps':1,'occupies_bands':False},'Open/Close; Loot All is optional and false in direct item factory; caller owns contents, fill looks, material, HP, footprint and pickability.','Yes',18,15,'Broken retained passable chest.')
for content in ['oil','water','grease','blood','poison','dread_blood']:
 manual('environment.blocker.'+content+'_barrel',title(content)+' barrel','Props','Liquid barrels',f,'build_liquid_barrel',{'material':'wood','blocks_movement':True,'blocks_optics':False,'blocks_propagation':False,'spill_radius_cells':1},'Spills '+content.replace('_',' ')+' via existing surface/residue owner onto actual ground receivers; radius may be overridden. Oil destroyed by fire additionally asks the existing ignition reaction. Incompatible ground owners are left untouched.','Yes',12,15,'Shattered barrel plus independent permanent spill; blood amount 5, other residue amount 1.')
for p in ['human','golem']:
 manual('environment.wall_chains.'+p,title(p)+' wall chains','Props','Mounted restraints','dnd/content/items/chain_builders.py','build_chain_body',{'material':'metal','height_steps':2,'occupies_bands':False,'allowed_sizes':['small','medium'] if p=='human' else ['large']},'Bind/Release one prisoner via existing ChainFixture; actual wall/receiver mounting required for placed recipe.','Yes — terminal',10,19,'No persistent destruction_profile: terminal breakage, bound prisoner cleanup.',variants=[p+'_matching_idle'])
for contents in ns['CANISTER_CONTENTS']:
 manual('environment.container.glass_canister_'+contents,'Glass canister of '+contents.replace('_',' '),'Props','Containers','dnd/content/items/supplies.py','build_glass_canister',{'material':'glass','weight_lb':0.25,'pickable':True,'height_steps':1,'occupies_bands':False},'Open/Close; Loot All; real '+contents.replace('_',' ')+' stock. Filled and partly filled share one visual look; empty separate. Cotton may conceal a moonstone (discovery DC 13).','Yes',2,13,'Broken passable vessel.',variants=[contents,'empty'])
# Assembly/recipe rows point to existing body rows. Their count is not an entity/profile count.
manual('environment.spell_object.heroes_feast',"Heroes’ feast",'Props','Spell-created scenery','dnd/spells/conjuration.py','build_heroes_feast_object',{'charges':13,'pickable':False},'Real environmental feast object admitted by direct item factory. Eat action once per creature; caster plus up to twelve other diners. Spell-created lifetime is 10 rounds via existing world owner; benefit details belong to existing spell.',aftermath='No authored HP/destruction profile; expires through its existing spell lifetime.')
recipes=[
('assembly.open_arch.one','Open stone arch, one-cell passage','dnd/content/items/static_architecture.py','place_opening',{'span':1,'footprint':'3 cells across','height_steps':2},'Two solid piers, open center through both occupied bands; real walking receivers; no header floor.'),
('assembly.open_arch.two','Open stone arch, two-cell passage','dnd/content/items/static_architecture.py','place_opening',{'span':2,'footprint':'4 cells across','height_steps':2},'Two solid piers, two clear opening cells; no header floor.'),
('assembly.empty_doorway','Empty doorway, two-cell passage','dnd/content/items/static_architecture.py','place_opening',{'span':2,'design':'empty_doorway89'},'Fixed open masonry passage; separate from a moving door leaf.'),
('assembly.overhead_beam','Overhead timber beam','dnd/content/items/static_architecture.py','place_overhead_beam',{'footprint':'5 cells long','base_height_steps':2},'Needs two distinct intact fantasy_f8 terminal bearings with damp-dressed-stone lining, matching wall tops; clean or singed appearance.'),
('assembly.spiral_stairs.up','Spiral stairs, up presentation','dnd/content/items/static_architecture.py','place_spiral_stairs',{'body':'2 × 2','rise_steps':2},'Explicit lower/upper walking landings, open shaft, quarter-turn orientation. Bidirectional route; movement_cost_feet is required from author.'),
('assembly.spiral_stairs.down','Spiral stairs, down presentation','dnd/content/items/static_architecture.py','place_spiral_stairs',{'body':'2 × 2','rise_steps':2},'Same connector mechanics; down selects reverse endpoint order/art, not a second movement system.'),
('assembly.river_arch','Stone river arch','dnd/content/items/static_architecture.py','place_river_arch',{'span':'2 swimming receivers','piers':'2 walking receivers'},'Solid stone piers flank clear coplanar water supports.'),
('assembly.timber_stairs','Timber stair flight','dnd/content/items/static_architecture.py','place_timber_stairs',{'body':'2 × 3','rise_steps':2,'lanes':2,'traversal_cost_ft':25},'Two whole-flight connectors; real lower and upper landings. No intermediate standing supports.'),
('assembly.skylight','Open skylight and shaft','dnd/content/items/static_architecture.py','place_skylight',{'outer':'6 × 6','open_center':'4 × 4','ceiling_height_steps':'2 default'},'Static perimeter and visual shaft only; no roof supports, new light source, obstruction or route.'),
('assembly.waterfall','Waterfall ribbon','dnd/content/items/static_architecture.py','place_waterfall_ribbon',{'height_steps':3,'base':'lip height − 3'},'Decorative nonblocking curtain hangs below an actual lip support. No receiving floor, water current, falling rule or depth requirement.'),
('assembly.bridge.timber','Timber bridge','dnd/content/items/static_architecture.py','place_bridge_abutments',{'span':'4 × 2','rise_steps':2,'banks':4,'upper_supports':8},'Four solid lower abutments and authored upper deck supports; central two-cell span hollow beneath. Caller supplies actual supports; deck art includes girder. No parapets.'),
('assembly.bridge.stone','Stone bridge','dnd/content/items/static_architecture.py','place_bridge_abutments',{'span':'4 × 2','rise_steps':2,'banks':4,'upper_supports':8},'Stone bank cuts selected for four ends; eight upper deck cells. Coarse occupied bands; decorative vault geometry adds no supports.'),
('assembly.cabinet_passage','Secret cabinet passage','dnd/content/items/cabinet_builders.py','place_cabinet_passage',{'receivers':'3 coplanar cells','components':['cabinet body','back door','hook','jug'],'discovery_dc':13},'White-mermaid body; hidden back and two actuators. Front lid gates hook access; closure checks real clearance. Body/front/back opening states are independent.'),
('assembly.wardrobe_passage','Secret wardrobe passage','dnd/content/items/cabinet_builders.py','place_wardrobe_passage',{'receivers':'3 clear walking cells','maximum_size':'small','components':['wardrobe','back door','hook'],'discovery_dc':13},'Both fronts and hidden back must open; 0-ft passage connector with Small coarse aperture. Threshold fractions stay artwork, not playable supports.'),
('assembly.cresset','Mounted cresset with removable torch','dnd/content/items/cresset_builders.py','place_cresset',{'components':['holder','real torch'],'very_bright_ft':10,'bright_ft':20,'dim_ft':20},'Real wall receiver; torch removable, lit optional. Holder has ordinary furniture durability; torch builder in this recipe adds no HP/destruction profile.'),
('assembly.floorboard_cache','Loose floorboard cache','dnd/content/items/floorboard_cache.py','build_floorboard_cache',{'components':['searchable floorboards','retrievable chest'],'discovery_dc':13},'Opening cover permits taking chest; covered chest has no direct world contact; breaking boards spills chest without destroying contents.'),
('assembly.door91','Paired elegant door and masonry frame','dnd/content/items/paired_doors.py','place_door91',{'leaves':2,'frame':'door91 fixed masonry'},'Two ordinary hinged leaves plus passive frame, actual multi-cell admission and paired Open/Close.'),
('assembly.door92','Large paired double-door assembly','dnd/content/items/paired_doors.py','place_door92',{'door_family':'environment.door.triskelion_92'},'Authored multi-edge door footprint and paired-leaf state; requires recipe receivers.'),
('assembly.barred_door','Barred wooden door','dnd/content/items/barred_doors.py','place_barred_door',{},'Existing shabby-plain door with actual bar condition and authored receiver; independent bar/unbar actions.'),
('assembly.chewed_door','Chewed wooden door with hand gap','dnd/content/items/damaged_openings.py','place_door95',{},'Existing 10-HP door; closed blocks movement only and admits hands/light weapons; mounted physical passage recipe.'),
('assembly.river','River swimming support','dnd/content/terrain.py','river_surface',{'material':'water','walking_cost':0,'swimming_cost':1},'One explicit support; quarter-turn appearance; source points −X; no current or deeper floor.'),
('assembly.dry_trench','Dry trench','dnd/content/terrain.py','dry_trench',{'patch':'4 × 2','material':'earth','depth_steps':'2 default; any positive integer'},'Lowers eight empty coplanar receivers. Rotation selects direction; no occupants allowed during authoring.'),
('assembly.platform','Raised wooden platform','dnd/content/terrain.py','platform_deck',{'patch':'4 × 4','rise_steps':2,'material':'wood'},'Creates sixteen upper supports above retained floor, alternating deck art plus edge/corner fascia. Narrow posts remain passable under coarse rules; no functional hatch.'),
]
for id,label,f,fn,phy,behavior in recipes:
 manual(id,label,'Assemblies','Reusable recipes',f,fn,phy,behavior,'Component-dependent' if any(x in id for x in ['cabinet','wardrobe','cresset','floorboard','door']) else 'No',aftermath='Consult component rows; recipe has no additional shared HP pool.' if any(x in id for x in ['cabinet','wardrobe','cresset','floorboard','door']) else 'No additional attackable body or destructible terrain profile.')
# Finite terrain selectors outside FLOOR_FINISHES.
for material in ['timber','stone']:
 for i in range(8):add(f'triskelion.entrance.{material}-bridge-cell-{i}',f'{material} bridge deck cell {i}','Tiles','Bridge deck cuts','dnd/content/items/static_architecture.py',key='def bridge_deck_surface(',physical={'material':'wood' if material=='timber' else 'stone','local_cell_index':i,'index_formula':'2*x + y','rotation':'0–3'},behavior='Finite 4 × 2 bridge composition. Deck is real native slab; visual girder/vault offsets add no supports.',aftermath='No independent HP or support breakage.')
for id in ['triskelion.river310.surface','triskelion.trench312.dry_lower_bed','triskelion.platform113.deck_cell_a','triskelion.platform113.deck_cell_b','triskelion.platform113.edge_fascia','triskelion.platform113.corner_fascia']:
 add(id,id,'Tiles','Terrain recipe appearances','dnd/content/terrain.py',physical={'role':'deck decoration' if 'fascia' in id else 'support finish'},behavior='Selection used by corresponding river, dry-trench or platform recipe; physical behavior comes from recipe.',aftermath='No independent HP.')
# Raw support factory choices / material capability remain separate from finished artwork.
for mat in Material:
 add('capability.material.'+mat.value,mat.value+' support material','Tiles','Material capability','dnd/types/materials.py',key='class Material',status='Authoring capability',physical={'base_material':mat.value},behavior='Available TileSurface material, not proof of matching authored finished art. Caller independently authors movement costs, elevation, surface kind, slope axis, light and active effects.',aftermath='Support tiles are not attackable item profiles.')
for fn,label,cost in [('floor_factory','Bright floor',1),('dark_floor_factory','Dark floor',1),('wall_factory','Legacy wall tile',0),('water_factory','Legacy swimming water helper',0),('difficult_terrain_factory','Rough ground',2)]:
 manual('factory.'+fn,label,'Tiles','Legacy support factories','dnd/core/base_tiles.py',fn,{'walking_cost':cost,'surface':'default stone'},'Tile helper. '+('Swimming cost 1 and water.png sprite, but leaves default stone TileSurface; explicit river_surface is distinct.' if fn=='water_factory' else 'Wall helper also blocks flying, optics and propagation.' if fn=='wall_factory' else 'Darkness default.' if fn=='dark_floor_factory' else 'Normal authored support.'),aftermath='No item HP/destruction profile.')
# Persistent active environmental ground owners and residue profiles (not all spells).
effects=[
('spatial_effect.material.water_surface','Wet surface','WetSurface','Persistent water patch; source-owned Wet membership; freeze/electrify/vaporize existing interactions.'),
('spatial_effect.material.ice','Ice surface','IceSurface','Difficult terrain with Dexterity slip saves; drying/vaporization reactions.'),
('spatial_effect.material.fire','Burning ground','FireSurface','2d4 fire; bright light; default 3 rounds; dousing existing interaction.'),
('spatial_effect.material.electrified_water','Electrified water','ElectrifiedWater','Wet membership and triggered lightning damage; source-owned trigger limits.'),
('spatial_effect.material.oil','Oil surface','OilSurface','Permanent difficult ground; existing ignition transitions to fire.'),
('spatial_effect.material.steam','Steam cloud','SteamCloud','Short-lived Wet cloud, heavy obscurement; not a support tile.'),
('spatial_effect.environment.electric_floor','Electric floor','ElectricFloor','Entry Dexterity save and lightning damage; authored equipment adjustments.'),
('spatial_effect.environment.gray_mold','Gray mold','GrayMold','Entry Constitution save against coughing spores; exposure per continuous stay.'),
]
for id,label,cls,behavior in effects:add(id,label,'Tiles','Active environmental effects','dnd/spatial/environmental_conditions.py',key='class '+cls+'(',destructibility='Interaction-dependent',behavior=behavior+' Exact footprint/duration/trigger fields belong to existing condition; passive matching art does not install this effect.',aftermath='Transformation/dismissal through existing condition reactions; no item HP.')
for key,label,terrain in [('glass293','Broken-glass floor patch',[[0,0],[1,0]]),('window103','Stained-glass floor patch',[[1,0]])]:
 add('glass.patch.'+key,label,'Tiles','Active environmental effects','dnd/content/glass.py',key='"'+key+'"',physical={'terrain_offsets':terrain,'rotation':'0–3','duration':'permanent'},behavior='Visible difficult terrain only; no injury trigger. Actual asymmetric artwork bounds require all coplanar walking receivers; terrain cells differ from full image receivers.',aftermath='No HP. Independent deposit persists after its source item retires.',appearances=[f'spatial_effect.environment.{"glass_shards" if key=="glass293" else "window103_shards"}.q{i}' for i in range(4)])
residue_details=[('blood','Blood stain','BLOOD_RESIDUE','Inert stain.'),('bone_fragments','Bone fragments','BONE_RESIDUE','Inert debris appearance.'),('ashen','Ash residue','ASHEN_RESIDUE','Inert ash.'),('corrosive_demonic_blood','Corrosive demonic blood','CORROSIVE_RESIDUE','Entry acid damage.'),('poison','Poison pool','POISON_RESIDUE','Entry poison damage.'),('dread_blood','Dread blood','DREAD_RESIDUE','Entry fear.')]
for key,label,const,b in residue_details:add('residue.'+key,label,'Tiles','Persistent residues','dnd/residues.py',key=const+' =',behavior=b+' Deposits retain source/shape, coexist with support surface; exact damage/fear values remain source profile.',aftermath='No item HP; ordinary residue owner lifetime/interactions.')
# Known availability gaps explicitly stay outside backend-authored counts.
manual('availability.platform_hatch115','Physical platform hatch','Assemblies','Known artwork without recipe','dnd/content/terrain.py','platform_deck',{},'Platform recipe explicitly creates no functional hatch. Magical portal-hatch hardware is a separate feature.',status='Artwork / backend gap')
# Trap mechanisms and triggers: state owners are distinct from destructible hardware.
for r in rows:
 if r['family'] in ('Ground trap hardware','Blade & crusher hardware') or r['id']=='environment.trap_lever':r['category']='Traps'
 if r['id'] in ('spatial_effect.environment.electric_floor','spatial_effect.environment.gray_mold'):
  r['category']='Traps';r['family']='Floor hazards'
  r['behavior']+=(' Default DC 13 Dexterity; 1d4 lightning on failure; metal body armor −4 and footwear +2 to save.' if 'electric' in r['id'] else ' Default DC 13 Constitution; failure gives 1d6 rounds coughing, once per continuous stay.')
traprows=[
('spatial_effect.environment.spike_trap','Retractable spikes','dnd/spatial/environmental_conditions.py','class SpikeTrap(', 'Ground entry raises READY spikes; ACTIVATED spikes remain hazardous; DEACTIVATED retracts and disables. Default 2d4 piercing; no avoidance save on plain payload. Existing controls may raise/reset/disable.','Ground entry','ready / activated / deactivated','No generic disarm action; authored control or hardware destruction.'),
('spatial_effect.environment.spike_trap.poison_damage','Poison-damage spikes','dnd/spatial/environmental_conditions.py','POISON_DAMAGE_SPIKE_PAYLOAD =','Plain 2d4 piercing plus 1d4 poison damage; same retractable spike state/entry mechanics.','Ground entry','ready / activated / deactivated','Authored control or hardware destruction.'),
('spatial_effect.environment.spike_trap.poisoned','Poisoned-condition spikes','dnd/spatial/environmental_conditions.py','SICKENING_SPIKE_PAYLOAD =','Plain 2d4 piercing plus DC 12 Constitution save or Poisoned for 2 rounds.','Ground entry','ready / activated / deactivated','Authored control or hardware destruction.'),
('spatial_effect.environment.dart_launcher','Dart launcher pulse','dnd/spatial/mechanisms.py','class FiniteTrap(', 'Finite physical pulse; default 1d6 piercing, Dexterity DC 12 avoids; half-damage and retreat are independent authored flags. Lane default 30 ft stops at first barrier/eligible creature; explicit area offsets also supported. Materializer auto-rearms by default.','Authored ActivationLink / fire request','ready / activated / deactivated','State control; no generic toolkit disarm for finite mechanisms.'),
('spatial_effect.environment.swinging_blade','Swinging blade pulse','dnd/spatial/mechanisms.py','SWINGING_BLADE_CONTENT_REF =','FiniteTrap data identity. Hardware materializer defaults to one-cell area, 1d6 slashing, Dexterity DC 12, retreat on success, no auto-rearm; standalone finite-trap author can choose different payload.','Authored control pulse','ready / activated / deactivated','State control; destroying attached hardware removes mechanism.'),
('spatial_effect.environment.crusher','Crusher pulse','dnd/spatial/mechanisms.py','CRUSHER_CONTENT_REF =','FiniteTrap data identity. Hardware materializer defaults to one-cell area, 1d6 bludgeoning, Dexterity DC 12, retreat on success, no auto-rearm.','Authored control pulse','ready / activated / deactivated','State control; destroying attached hardware removes mechanism.'),
('spatial_effect.environment.jaw_trap','Spring jaw trap','dnd/spatial/jaws.py','class JawTrap(', 'Ground contact closes once; default 1d6 piercing, Dexterity DC 12; failed contact restrains through exact jaw source. Escape DC 12 via Force Jaw Open / Slip Free. Reset/removal releases that source.','Ground contact','ready / activated / deactivated','Escape actions release prisoner; state reset/disable controls mechanism; body destruction cleans up attachment.'),
('spatial_effect.environment.gas_vent','Poison gas vent','dnd/spatial/gas_traps.py','class GasVent(', 'Emits independent stationary gas; default auto-rearm. Cloud radius 10 ft, lifetime 3 rounds, Constitution DC 12, 1d6 poison with half on success; Poisoned 1 round on failure. Values are GasCloudSpec overrides.','Authored control pulse','ready / activated / deactivated','Disable state or destroy attached vent; released cloud has independent lifetime.'),
('spatial_effect.environment.poison_gas','Released poison gas cloud','dnd/spatial/gas_traps.py','class GasCloud(', 'Exposure on appearance, entry and turn start with authored first-per-turn limits; default Constitution DC 12, 1d6 poison, half on success, Poisoned 1 round on failure; 3-round lifetime; moderate dispersal removes affected cells.','Appear / enter / turn start','Independent cloud lifetime','Disperse through existing interaction; vent destruction does not retroactively erase released cloud.'),
('spatial_effect.environment.pressure_plate','Pressure plate trigger','dnd/spatial/triggers.py','class PressurePlate(', 'Grounded occupancy publishes pressed/released edges. ControlLink mirrors pressure to door/light; ActivationLink or tuple pulses on actual press. No payload of its own.','Grounded occupancy edge','pressed / released','No generic toolkit disarm; destroy attached plate hardware or author its links.'),
('spatial_effect.environment.tripwire','Tripwire trigger','dnd/spatial/triggers.py','class Tripwire(', 'One grounded crossing of an authored adjacent grid boundary emits a pulse to one ActivationLink; no damage payload in wire itself.','Grounded edge crossing','Installed trigger','No generic toolkit disarm; destroy attached wire hardware.'),
('spatial_effect.environment.container_needle','Container poison needle','dnd/items/container_traps.py','class ContainerTrap(', 'Springs once on container committed open; default detect/disarm/save DC 13; Constitution save or paralysis up to 10 rounds, repeat saves via NeedleParalysis. Container TrapMount owns cleanup.','Committed container open','ready / activated / deactivated','Known ready trap plus Trap Disarm Toolkit: Sleight of Hand vs disarm DC; failed disarm consumes one toolkit and springs trap.'),
('recipe.container_darts','Container dart trap installation','dnd/items/container_traps.py','def install_container_trap(', 'Install existing dart content identity on container with supplied TrapSave and TrapPayload; springs at opener on committed open. Container needle and dart payloads are alternatives.','Committed container open','ready / activated / deactivated','Same container toolkit disarm; container destruction ends its mounted trap.'),
('spatial_effect.environment.portal','Ground-entry portal','dnd/spatial/portals.py','class Portal(', 'Magical same-map transfer to explicit exit outside entrance footprint. Ground entry; default activated; ready opens on contact, deactivated inert. Existing portal transfer rules, no physical floor shaft.','Ground entry','ready / activated / deactivated','Authored state control; bare portal has no item HP.'),
('spatial_effect.environment.portal_hatch','Magical portal hatch','dnd/spatial/portals.py','PORTAL_HATCH_CONTENT_REF =','Portal gameplay with hatch presentation/physical hardware. Closed armed/open/disabled state; distinct from unfinished physical platform hatch.','Ground entry','ready / activated / deactivated','State control; attached portal-hatch hardware can be destroyed.'),
]
for id,label,f,key,behavior,trigger,states,disarm in traprows:
 r=add(id,label,'Traps','Mechanisms & triggers',f,key=key,destructibility='Hardware-dependent',behavior=behavior,physical={'trigger':trigger,'states':states,'disarm_or_disable':disarm},aftermath='Mechanism has no independent item HP. Consult linked hardware/container row; destruction only applies when an actual item attachment is authored.')
 r['row_type']='Effect / residue'
# Explicit outdoor finish and slopes actually used by current maps.
add('fantasy.ground.a1','Outdoor earth ground A1','Tiles','Map-authored finishes','dnd/maps/xyz_buildings.py',key='fantasy.ground.a1',physical={'material':'earth'},behavior='Explicit TileSurface appearance used outside reusable FLOOR_FINISHES. No active hazard installed.')
for kind in ['stairs','ramp']:
 add('capability.surface_kind.'+kind,title(kind)+' support surface kind','Tiles','Material capability','dnd/maps/terraced_keep.py',key=kind,status='Authoring capability',physical={'surface_kind':kind,'slope_axis':'explicit authored axis'},behavior='Progressive support elevation/slope used by terraced keep. Separate from whole-flight connectors. Client earth stair art is workshop-only / partial and ramp has no art per current terrain resource; no appearance inferred.')

# One owner-level option, not a new physical item or surface-material layer.
wall_base_tree=ast.parse((R/'dnd/types/surface_appearance.py').read_text())
wall_base_node=next(n for n in wall_base_tree.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='WallBase')
wall_base_values=list(ast.literal_eval(wall_base_node.value.slice))
add('capability.wall_base','Optional wall base','Walls','Optional wall bases','dnd/types/surface_appearance.py',key='WallBase =',status='Backend authored · client composition pending',physical={'owner_level':True,'wall_base_values':wall_base_values,'omitted_or_null':'preserve legacy rendering behavior','none':'suppress optional trim','independent_of':'per-face finish choices','physical_effect':'none'},behavior='Choose one optional base per supported boundary owner. Solid/directional walls, authored/directional doors, secret-door camouflage and window parent frames forward this value through item/look publication. Separate window inserts, wood-fence variants and unrelated prop variants reject it. This does not change material, HP, collision, support or movement. Client base composition and source qualification remain pending.',aftermath='No independent health, collision owner or destruction simulation; renderer follows the existing parent lifecycle.')
legacy_floor_dressings=['authored.entrance.bone-scatter', 'authored.floor_dressing.coins_and_tokens', 'authored.floor_dressing.damp_mould', 'authored.floor_dressing.dog_accessories', 'authored.floor_dressing.droppings', 'authored.floor_dressing.metal_tableware', 'authored.floor_dressing.old_web_corner', 'authored.floor_dressing.old_web_edge', 'authored.floor_dressing.slime_trail', 'authored.fungal_joints.ceramic_bound.purple-fungus-joints-0', 'authored.fungal_joints.ceramic_bound.purple-fungus-joints-1', 'authored.ground_gore.dried-gore-0', 'authored.ground_gore.dried-gore-1', 'authored.stencil.blood_scattered', 'authored.stencil.blood_soak', 'authored.stencil.mud_tracked', 'authored.water313.pump_puddle']
new_appearance_ids={k for k,p in ns['WALL_DRESSINGS'].items() if p.fixed_transform}|(set(ns['FLOOR_DRESSINGS'])-set(legacy_floor_dressings))|{'authored.wall_lining.gray_painted_stone_faceted'}
for row in rows:
 if row['id'] in new_appearance_ids or row['id']=='capability.wall_base':
  row['status']='Backend authored · client adoption pending'
  row['artwork_qualification']='Client composition/runtime adoption and exact receiver qualification remain separate. Matching-source film retargeting is required where noted by the producer; backend registration does not approve artwork or receiver pairing.'
  if row['id']=='capability.wall_base':row['artwork_qualification']='The 1 November addendum marks the documented wall/base source repairs as independently reviewed within scope. Client composition/runtime adoption and exact receiver pairing remain separate.'
  elif row['id']=='authored.wall_lining.gray_painted_stone_faceted':row['artwork_qualification']='The documented wall/base source repairs are reviewed within the 1 November addendum scope. Backend registration does not certify this faceted family artwork or its exact receiver mappings; client composition/runtime adoption remain pending.'
  row['authoring_input']={'path':str(R/'agent_docs/TRISKELION_AESTHETICS_BASES_WALLS_STENCILS_HANDOFF_2026-11-01.md'),'label':'Producer authoring input; backend fields are verified in current source'}
 if row['id']=='authored.wall_lining.gray_painted_stone_faceted':row['behavior']='Separate passive faceted gray stone finish. The existing gray_painted_stone coursed treatment remains a distinct selection. Neither finish changes wall physical material, dimensions, blocking or HP. Artwork qualification and client composition remain pending.'
 base_supported=row['family'] in ['Solid walls','Doors & curtains','Window walls'] or row['id'] in ['environment.directional_wall','environment.directional_door']
 if base_supported:
  row['physical']['wall_base']='optional owner-level selection: omitted/null, none, dark-timber, redwood, gray-stone, pale-stone'
  row['authoring']=(row.get('authoring','')+' Optional wall_base is independent of per-face finish; no physical-material change.').strip()
 if row['family']=='Window inserts':row['physical']['wall_base']='not admitted on a separate insert component'
 if row['family'] in ['Doors & curtains','Generic boundaries'] and ('door' in row['id']):row['behavior']+=' DoorSwing outward opens toward the neighbor in placement.boundary_direction; inward opens toward the owning support cell. No swept-leaf collision is simulated.'
