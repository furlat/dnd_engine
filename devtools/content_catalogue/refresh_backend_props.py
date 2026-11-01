"""Refresh current backend completion profiles without replacing catalogue UI/annotations."""
import collections,copy,json,re,subprocess
from pathlib import Path
R=Path(__file__).resolve().parents[2];P=R/'agent_docs/handoffs/TERRAIN_CONTENT_INDEX_2026-10-31.json';H=P.with_suffix('.html');L=R/'agent_docs/handoffs/PROP_BACKEND_IMPLEMENTATION_LEDGER_2026-11-01.json';HAND=R/'agent_docs/handoffs/PROP_BACKEND_COMPLETION_CLIENT_HANDOFF_2026-11-01.md'
d=json.loads(P.read_text());ledger=json.loads(L.read_text());before={r['id']:r for r in d['rows']};baseline_ids=set(d.get('backend_completion',{}).get('baseline_prop_ids',[r['id'] for r in d['rows'] if r['category']=='Props' and r['row_type']=='Physical profile']))
# Reuse only the existing generator's backend extraction/construction stage. Never run its old renderer.
backend_rows=Path(__file__).with_name('_backend_rows.py');ns={'__file__':str(backend_rows)};exec(compile(backend_rows.read_text(),str(backend_rows),'exec'),ns)
ns['manual']('environment.wall_candle','Wall candle','Props','Lighting','dnd/content/items/environment_item_builders.py','build_wall_candle',{'material':'metal','very_bright_radius_feet':0,'bright_radius_feet':5,'dim_radius_feet':5,'flame_height_feet':6},'Fixed candle using existing ignite/extinguish/destruction lifecycle. place_wall_candle(wall_uuid, lit=...) requires an actual supporting wall and receiving floor. Existing action labels say Wall Torch.','Yes',3,19,'Broken candle holder; existing light cleanup extinguishes flame.')
current={r['id']:r for r in ns['rows']};completed=[r for r in ledger['rows'] if r['status'] not in ['assessment_pending','needs_implementation'] and r.get('backend_ids')]
# The source-to-content handoff identifies this batch; existing-counterpart rows are not new props.
completed=[r for r in completed if r['status']!='existing_counterpart'];byid=collections.defaultdict(list)
for row in completed:
 for id in row['backend_ids']:byid[id].append(row)
prior=d.get('backend_completion',{});retired=set(prior.get('new_native_ids',[]))-set(current)
d['rows']=[r for r in d['rows'] if r['id'] not in retired]
for lib in d['library']:lib['backend_counterparts']=[c for c in lib['backend_counterparts'] if c['id'] not in retired and 'prop-completion-ledger' not in c.get('evidence',[])]
prior_selectors=collections.defaultdict(set)
for v in prior.get('new_selectors',[]):prior_selectors[v['id']].add(v['selector'])
baseline_variants=prior.get('baseline_variants',{id:sorted(set(r.get('variants',[]))-prior_selectors[id]) for id,r in before.items() if id in baseline_ids})
newids=[];selectors=[]
for id,assignments in byid.items():
 assert id in current,id
 generated=copy.deepcopy(current[id]);existing=before.get(id);old_variants=set(baseline_variants.get(id,[]))
 selectors += [{'id':id,'selector':v} for v in generated['variants'] if v not in old_variants]
 if existing is None:
  r=generated;r['category']='Props';r['row_type']='Physical profile';r.update(client_extra_resources=[],client_resource=None,client_status=['pending'],client_notes=['Backend source-to-content assignment exists. Exact client artwork selection remains pending.'],client_selections=[],presentation_selectors=[],art_records=[],provenance='Unresolved mapping',provenance_reason='See explicit source assignments; exact client art association is pending.',renamed_reference=False)
  r['backend_identity']={'id':id,'name':r['label'],'kind':'Native passive architecture' if id.startswith('environment.architecture.') else 'Native item/profile','native_item':True}
  evidence_key='native-completion:'+id; d['counterpart_evidence'][evidence_key]={'kind':'Current native profile/constructor','path':r['source']['path'],'line':r['source']['line']}
  r['backend_counterparts']=[{**r['backend_identity'],'relations':['native_identity'],'verification':['Verified current backend profile/constructor'],'selectors':[],'evidence':[evidence_key]}]
  d['rows'].append(r);before[id]=r;newids.append(id)
 else:
  r=existing
  if existing.get('backend_completion') or any(a['status']=='implemented' for a in assignments):
   for key in ['label','source','destructibility','durability','physical','behavior','aftermath','variants','authoring','status','geometry_validation']:
    if key in generated:r[key]=generated[key]
  r['variants']=generated['variants']
  r['backend_identity']['name']=r['label']
  r['backend_identity']['kind']='Native passive architecture' if id.startswith('environment.architecture.') else 'Native item/profile'
  if generated['family']=='Doors & curtains':r['family']='Cage gates / enclosure owners'
 if id not in baseline_ids and id not in newids:newids.append(id)
 source_ids=list(dict.fromkeys(a for arow in assignments for a in arow.get('artwork_ids',[])))
 r['backend_completion']={'source_ledger':str(L),'handoff':str(HAND),'artwork_ids':source_ids,'assignments':[{'source_family':a['source_family'],'visual_variant_id':a.get('visual_variant_id'),'status':a['status'],'client_followup':a.get('client_followup',[]),'limitations':a.get('limitations',[]),'affordances':a.get('affordances',[]),'authoring_route':a.get('authoring_route'),'initial_is_open':a.get('initial_is_open'),'component_ids':a.get('component_ids',[])} for a in assignments],'relationship':'Documented source-to-native assignment; exact client/state rendering remains pending.'}
 r['authoring']=r.get('authoring','')+('; build_authored_item; source-to-content mapping in prop completion handoff' if 'prop completion handoff' not in r.get('authoring','') else '')
 if any(a.get('authoring_route') for a in assignments):
  r['authoring']='; '.join(dict.fromkeys(a['authoring_route'] for a in assignments if a.get('authoring_route')))
  r['behavior']+=' Functional recipe: '+' '.join(dict.fromkeys(v for a in assignments for v in a.get('affordances',[])))
  r['physical']['authored_recipe_states']=[{'source_family':a['source_family'],'initial_is_open':a.get('initial_is_open'),'components':a.get('component_ids',[])} for a in assignments if a.get('component_ids') or a.get('initial_is_open') is not None]
 evidence_key='native-completion:'+id;d['counterpart_evidence'][evidence_key]={'kind':'Current native profile/constructor','path':r['source']['path'],'line':r['source']['line']}
 for c in r.get('backend_counterparts',[]):
  if c['id']==id and 'native_identity' in c.get('relations',[]):c.update(name=r['label'],kind=r['backend_identity']['kind'],evidence=[evidence_key])
 r['artwork_qualification']='Backend profile and admitted selectors are implemented. Source artwork is documented below; this does not certify client selection, render scale, wreck or animation integration.'
 if id in ['environment.furniture.hanging_shop_sign','environment.furniture.hanging_banner','environment.furniture.wall_rack']:
  r['authoring']+='; place_wall_prop(item_id, wall_uuid, variant=...) requires actual wall/receiving floor' if 'place_wall_prop' not in r['authoring'] else ''
 if id in {'environment.furniture.iron_cage','environment.furniture.wooden_cage'}:
  r['behavior']='A placed enclosure has a real interior floor, three barred boundaries, a real XYZ roof support and this working gate. Open/Close controls the exit; an optional key installs the existing lock and must start closed. Breaking the gate opens a usable exit while the frame remains. Whole-cage art follows gate is_open and integrity; collision components are not extra artwork families.'
  r['backend_identity']['kind']='Native gate / enclosure owner'
 if any('place_wall_prop' in a.get('affordances',[]) for a in assignments):r['authoring']+='; place_wall_prop(item_id, exact supporting wall_uuid)'
 if id=='environment.furniture.wall_shelves':r['behavior']+=' Its mounted lidless inventory supports ordinary loot; actual authored stock spills on destruction.'
 if id in {'environment.furniture.papers_and_ink','environment.furniture.tableware','environment.furniture.wash_basin'}:
  r['physical']['pickable']=True;r['authoring']='build_authored_item; floor placement or ordinary inventory pickup';r['behavior']+=' Floor/inventory placement only; no tabletop attachment is supplied.'
 if id=='environment.furniture.open_stone_well':r['behavior']+=' Work Pump fills a carried empty waterskin with clean water.'
 if id=='environment.furniture.crossbow_turret':
  r['authoring']='build_authored_item creates the stationary body; place_crossbow_turret(position, direction=EAST, shots=3) composes the existing FiniteTrap and rear TrapLever'
  r['behavior']+=' The placed turret recipe supplies a 30-foot cardinal firing lane, default 3 finite shots at one action each, DC 12 Dexterity avoidance and 1d8 piercing, stopping at the first recipient or barrier. Body destruction removes its anchored mechanism and disables the rear control. No autonomous aiming, rotation or reload system is added.'
  r['physical']['placement_recipe']='dnd/content/items/interactive_props.py:place_crossbow_turret'
 if id=='environment.furniture.windmill':r['behavior']+=' Destructible stationary body; no milling engine, automatic targeting or reload/ammunition system.'
 if id in {'environment.vegetation.broadleaf_tree','environment.vegetation.conifer','environment.vegetation.bare_tree'}:r['behavior']+=' Shadow and destruction artwork belong to this tree owner; they are not independently spawned props.'
 if id=='environment.furniture.wall_rack':r['behavior']+=' The compact_tools appearance is static and rejected by build_display_prop; use build_world_prop or place_wall_prop.' if 'compact_tools appearance' not in r['behavior'] else ''
 if id=='environment.furniture.roofed_well':r['behavior']+=' Work Pump fills a carried empty waterskin with clean water.' if 'Work Pump fills' not in r['behavior'] else ''
 if id=='environment.furniture.washstand':r['behavior']+=' No water-supply action.' if 'No water-supply action' not in r['behavior'] else ''
 if not existing:
  art_rows=[a for a in d['library'] if 'library:'+a['id'] in source_ids];provenance=set(a['provenance'] for a in art_rows)
  r['provenance']=next(iter(provenance)) if len(provenance)==1 else 'Mixed' if provenance else 'Unresolved mapping';r['provenance_reason']='Provenance of explicitly assigned source library records; runtime art selection is pending.'
# Add concise declared source assignments to the actual raw artwork rows, preserving any verified current client associations.
added=0
for lib in d['library']:
 matches=[a for a in completed if 'library:'+lib['id'] in a.get('artwork_ids',[])]
 if not matches:continue
 for a in matches:
  for id in a['backend_ids']:
   c={'id':id,'name':before[id]['label'],'kind':before[id]['backend_identity']['kind'],'native_item':True,'relations':['declared_for'],'verification':['Verified backend profile; documented source assignment, client artwork mapping pending'],'selectors':[{'visual_variant_id':a.get('visual_variant_id'),'source_family':a['source_family'],**({'is_open':a['initial_is_open']} if a.get('initial_is_open') is not None else {})}],'evidence':['prop-completion-handoff','prop-completion-ledger']}
   if c not in lib['backend_counterparts']:lib['backend_counterparts'].append(c);added+=1
 lib['backend_completion_art_assignment']={'source':str(L),'source_families':list(dict.fromkeys(a['source_family'] for a in matches)),'status':'Backend exists; exact client artwork assignment pending'}
 if lib['counterpart_status'].startswith('Unresolved'):lib['counterpart_status']='Declared counterpart; exact art assignment unresolved';lib['mapping']='Declared backend source assignment; client art pending'
d['counterpart_evidence']['prop-completion-handoff']={'kind':'Explicit source/native/selector handoff','path':str(HAND)};d['counterpart_evidence']['prop-completion-ledger']={'kind':'Authoritative implementation ledger','path':str(L)}
standing=before['environment.standing_torch'];standing['authoring']+='; build_authored_item now admits this existing ID' if 'build_authored_item now' not in standing['authoring'] else '';standing['backend_completion_factory_route']={'source':str(R/'dnd/content/items/authored_item_builders.py'),'route':'build_authored_item','new_identity':False}
# Components are reachable native keys, but do not inflate the object-family headline.
component_owners=collections.defaultdict(set)
for a in completed:
 for cid in a.get('component_ids',[]):component_owners[cid].update(a['backend_ids'])
removed_components=set(prior.get('component_ids',[]))-set(component_owners)
d['rows']=[r for r in d['rows'] if r['id'] not in removed_components]
for cid,owners in component_owners.items():
 material=ns['ns']['CAGE_COMPONENTS'][cid];roof=False;profile=ns['ns']['DOOR_PROFILES'][f'environment.furniture.{material}_cage']
 physical={'material':profile.material.value,'role':'roof' if roof else 'barred boundary','targetable':False,'placement':'center' if roof else 'boundary','occupies_bands':True,'base_height':'interior floor + 2 steps' if roof else 'interior floor','height_steps':1 if roof else profile.vertical_extent_steps,'blocks_movement':True,'blocks_optics':roof and material=='wooden','blocks_propagation':roof and material=='wooden'}
 if cid not in before:
  template=copy.deepcopy(before[next(iter(owners))]);template.update(id=cid,label=f'{material.title()} cage '+('roof' if roof else 'bars'),row_type='Component profile',family='Cage collision components',art_records=[],appearances=[],backend_completion=None);d['rows'].append(template);before[cid]=template
 r=before[cid];r.update(provenance='No independent art',provenance_reason='Cage collision component; the enclosing owner carries the composite artwork.',client_notes=['Collision geometry only; whole-cage artwork follows the gate owner.'],physical=physical,destructibility='No',durability={},behavior='Fixed non-targetable cage collision component. A gate opens the exit independently; this component is not another prop family.',aftermath='No separate damage/destruction action.',variants=[],authoring='build_cage_component; place_cage',source=ns['source']('dnd/content/items/interactive_props.py',cid),component_owner_ids=sorted(owners))
 r['backend_identity']={'id':cid,'name':r['label'],'kind':'Non-targetable collision component','native_item':True};r['backend_counterparts']=[{**r['backend_identity'],'relations':['component_only'],'verification':['Verified current cage component declaration'],'selectors':[],'evidence':['prop-completion-ledger']}]

# Explicit current client-follow-up profiles, independent of the original implementation batch.
recent_ids=['environment.furniture.captured_wall_banner','environment.arcane_device']+[id for id in ns['ns']['SOLID_WALL_PROFILES']]+list(ns['ns']['SHAPED_WALL_PROFILES'])
for id in recent_ids:
 generated=copy.deepcopy(current[id]);r=before.get(id)
 if r is None:
  r=generated;r.update(row_type='Physical profile',client_extra_resources=[],client_resource=None,client_status=['pending'],client_notes=['Exact current client artwork selection is not established by this backend profile update.'],client_selections=[],presentation_selectors=[],art_records=[],provenance='Unresolved mapping',provenance_reason='Backend definition is verified; art/provenance association remains unresolved in this indexed snapshot.',renamed_reference=False,backend_completion=None)
  r['backend_identity']={'id':id,'name':r['label'],'kind':'Native item/profile','native_item':True};r['backend_counterparts']=[];d['rows'].append(r);before[id]=r
 for key in ['label','source','category','family','destructibility','durability','physical','behavior','aftermath','variants','authoring','status','geometry_validation']:
  if key in generated:r[key]=generated[key]
 r['backend_identity']['name']=r['label'];r['recent_backend_profile_update']={'source':r['source'],'scope':'Current native definition; independent of the earlier 132-source implementation batch. Client mapping remains separate.'}
 evidence_key='current-profile:'+id;d['counterpart_evidence'][evidence_key]={'kind':'Current native profile/constructor','path':r['source']['path'],'line':r['source']['line']}
 native={'id':id,'name':r['label'],'kind':r['backend_identity']['kind'],'native_item':True,'relations':['native_identity'],'verification':['Verified current backend profile/constructor'],'selectors':[],'evidence':[evidence_key]}
 r['backend_counterparts']=[c for c in r['backend_counterparts'] if 'native_identity' not in c.get('relations',[])]+[native]
 if id=='environment.furniture.captured_wall_banner':
  r['authoring']='build_authored_item; place_wall_prop(item_id, exact supporting wall_uuid)'
  r['physical']['support']='exact active published boundary wall; receiving floor retains remnant'
  r['behavior']+=' Nonblocking wall mounting uses the existing attachment cascade; destroying its parent follows the normal mounted-item lifecycle.'
 if r['family']=='Solid walls':r['physical']['wall_base']='optional independent owner-level base selection; no material/height change'

shaped_ids=sorted(ns['ns']['SHAPED_WALL_PROFILES'])
for id in shaped_ids:
 r=before[id];r['artwork_qualification']='Native finite-wall geometry is implemented/tested in the selected 85-test batch; exact client artwork and physical registration remain separately qualified.'
 r['client_notes']=['Factory artwork availability does not qualify the current client binding; the selected native geometry batch is implemented/tested. The indexed source uses actual native dimensions; do not substitute a rectangular full-height slab.']
 r['authoring_input']={'path':str(R/'agent_docs/handoffs/ASSET_FACTORY_WALL_WORKSHOP_PRODUCTION_HANDOFF_2026-11-01.md'),'label':'Factory source delivery; native profile and gameplay qualification are separate'}
d['shaped_wall_geometry']={'source':str(R/'dnd/content/items/shaped_wall_builders.py'),'native_ids':shaped_ids,'profile_count':len(shaped_ids),'validation':'implemented_tested','validation_evidence':['Final native/publication/fold/DAG batch: 85 passed in 114.99s; earlier opening-bay fixture/admission issue fixed.','TypeScript SDK: 95 passed.'],'scope':'14 straight shape states, 4 diagonal headings and 8 selected curved cell/states; existing two half-wall identities are reused. Geometry parameters are backend authoring data, not source pixels.'}
# Remove only obsolete catalogue IDs previously indexed from this finite table.
obsolete={r['id'] for r in d['rows'] if r.get('family')=='Finite shaped walls' and r['id'] not in shaped_ids}
d['rows']=[r for r in d['rows'] if r['id'] not in obsolete]
# Concrete composition routes; these catalogue keys are recipes, never native spawnable IDs.
recipe_file='dnd/content/items/static_architecture.py'
recipes=[('recipe.place_shaped_wall','Finite wall placement','place_shaped_wall',{'native_profile_choices':shaped_ids,'orientation':'cardinal rotation of the declared local shape','base_height_steps':'explicit override or position.z + profile.mounting_height_steps'},'Places one finite wall owner on a real Tile receiver. Arena stock defaults to H3 relative mounting; no extra floor Tile or climb route is created.'),('recipe.place_workshop_wall_run','Selected three-cell wall run','place_workshop_wall_run',{'family':['dressed_stone','redwood'],'design':['broken','full_to_half'],'independent_wall_owners':3},'Broken run: intact_control, broken_a, intact_control. Transition run: intact_control, full_to_half, half. Rotated offsets and owners are admitted as one placement; each wall keeps its own health/destruction.'),('recipe.place_workshop_opening_bay','Selected wall opening bay','place_workshop_opening_bay',{'design':['stone_window','redwood_door'],'support_cells':3,'opening_owners':['environment.window.decorative_98','environment.door.indoor_door_elegant']},'Two finite intact_control flank walls compose with the existing window frame/insert or working door. Receiver floors and ordinary opening rules remain; this recipe does not create an extra composite gameplay identity.')]
for id,label,fn,physical,behavior in recipes:
 if id not in before:
  r={'id':id,'label':label,'category':'Assemblies','family':'Finite wall recipes','row_type':'Recipe','client_extra_resources':[],'client_resource':None,'client_status':['pending'],'client_notes':['Recipe references actual native owners; exact composite client artwork selection remains pending.'],'client_selections':[],'presentation_selectors':[],'art_records':[],'provenance':'No independent art','provenance_reason':'Composition of existing native owners, not an additional artwork family.','renamed_reference':False,'durability':{},'variants':[],'appearances':[],'backend_completion':None};before[id]=r;d['rows'].append(r)
 r=before[id];r.update(label=label,source=ns['source'](recipe_file,'def '+fn+'('),physical=physical,behavior=behavior,status='Recipe implemented/tested — client art registration separate',destructibility='Per component',aftermath='Each actual component retains its normal destruction lifecycle.',authoring=fn,geometry_validation={'status':'implemented_tested','scope':'Selected placement/run/opening-bay recipes qualified in the final 85-test native/publication/fold/DAG batch; client composition remains separate.'})
 r['backend_identity']={'id':id,'name':label,'kind':'Non-spawnable composition recipe','native_item':False};r['backend_counterparts']=[{**r['backend_identity'],'relations':['recipe_for'],'verification':['Verified current recipe declaration; selected native/publication/fold/DAG validation passed'],'selectors':[],'evidence':['finite-wall-recipes']}]
 d['counterpart_evidence']['finite-wall-recipes']={'kind':'Current finite-wall placement recipes','path':str(R/recipe_file)}
d['shaped_wall_geometry']['recipe_catalogue_keys']=[r[0] for r in recipes]
d['recent_backend_profile_updates']=recent_ids
d['backend_completion']={'handoff':str(HAND),'ledger':str(L),'baseline_prop_ids':sorted(baseline_ids),'baseline_variants':baseline_variants,'retired_native_ids':sorted(set(prior.get('retired_native_ids',[]))|retired),'component_ids':sorted(component_owners),'new_native_id_scope':'Native prop/enclosure owner keys; component_ids are separate and do not add object families.','new_native_key_count':len(newids)+len(component_owners),'new_native_ids':sorted(newids),'new_selectors':selectors,'standing_torch_factory_route':'Existing profile now admitted by build_authored_item','annotation_note':'Semantic source coverage may lag current backend identities. New backend rows remain present and use explicit ledger artwork IDs as source context.'}
assert len({r['id'] for r in d['rows']})==len(d['rows'])
d['props_summary']['native_prop_profile_ids']=sum(r['category']=='Props' and r['row_type']=='Physical profile' for r in d['rows'])
for key,col in [('categories','category'),('row_types','row_type'),('provenance','provenance')]:d['counts'][key]=dict(collections.Counter(r[col] for r in d['rows']))
d['counts']['rows']=len(d['rows']);d['backend_head']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip()
d['counterpart_counts']['library_with_counterparts']=sum(bool(r['backend_counterparts']) for r in d['library']);d['counterpart_counts']['library_unresolved']=sum(not r['backend_counterparts'] for r in d['library']);d['counterpart_counts']['library_verified']=sum(r['counterpart_status'].startswith('Verified current') for r in d['library']);d['counterpart_counts']['library_declared_only']=d['counterpart_counts']['library_with_counterparts']-d['counterpart_counts']['library_verified']
P.write_text(json.dumps(d,ensure_ascii=False,indent=2));print(json.dumps({'props':d['props_summary']['native_prop_profile_ids'],'new_native_ids':newids,'new_selectors':len(selectors),'all_authoring_rows':len(d['rows']),'declared_source_links_added':added,'raw_mapping_counts':d['counterpart_counts']}))
