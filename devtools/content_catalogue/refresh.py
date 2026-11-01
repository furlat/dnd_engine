"""Read-only source ingestion; writes only the catalogue HTML/JSON snapshots."""
import collections,datetime,json,os,re,sys,subprocess
from pathlib import Path
os.environ['PYTHONDONTWRITEBYTECODE']='1'
sys.dont_write_bytecode=True
R=Path(__file__).resolve().parents[2];P=R/'agent_docs/handoffs/TERRAIN_CONTENT_INDEX_2026-10-31.json';L=R/'agent_docs/handoffs/PROP_BACKEND_IMPLEMENTATION_LEDGER_2026-11-01.json';S=R/'agent_docs/asset_semantics/props.json'
sys.path.insert(0,str(S.parent))
from models import Catalogue
from quality_models import QualityCatalogue
from ground_models import GroundCatalogue

def pick(value,keys):return {k:value[k] for k in keys if k in value}
def project(raw):
 out=pick(raw,['schema_version','methodology','props','source_families','unassigned_secondary_artwork_ids','stencils_and_dressings']);out['artwork_records']=[]
 for art in raw['artwork_records']:
  a=pick(art,['id','search_name','aliases','backend_ids','library_ids','family','source_references','inspection_status','inspection_evidence','geometry','tags','lore_is_creative','lore_descriptions','affordances','destruction_availability','destruction_reason','animation_availability','animation_reason','notes','counterpart_status','record_role']);a['states']=[]
  for state in art['states']:
   v=pick(state,['id','kind','label','availability','availability_reason','inspection_status','source_references','represented_frames','visual_description','descriptions','notes','counterpart_status']);v['sample_count']=len(state.get('samples',[]));v['backend_counterparts']=[pick(c,['backend_id','name','appearance_selector','variant_selector','relationship','spawnability','assignment_status','evidence']) for c in state.get('backend_counterparts',[])]
   pixels=state.get('pixels');v['pixels']=pick(pixels,['denominator','exact_top10','palette','alpha_rule','duplicate_rule','quantization_rule']) if pixels else None;a['states'].append(v)
  out['artwork_records'].append(a)
 return out
def checked_prop_audit(raw):
 if raw.get('schema_version')!=1 or not isinstance(raw.get('entries'),list):raise ValueError('Incomplete prop counterpart audit')
 entries=raw['entries'];ids=[r['library_id'] for r in entries]
 if len(ids)!=len(set(ids)):raise ValueError('Duplicate prop audit source identities')
 for row in entries:
  if row['classification'] not in ('prop','prop_state_component','non_prop','needs_check') or row['counterpart_status'] not in ('matched','missing','non_prop','needs_check'):raise ValueError('Unknown audit classification/status')
  if row['counterpart_status']=='matched' and not row.get('counterparts'):raise ValueError('Matched audit record lacks counterpart')
  if row['counterpart_status']=='missing' and (not row.get('missing_reason') or row.get('counterparts')):raise ValueError('Missing audit record lacks checked reason')
  for c in row.get('counterparts',[]):
   if not c.get('backend_id') or not c.get('evidence'):raise ValueError('Audit counterpart lacks native identity/evidence')
 if raw.get('counts',{}).get('census_entries')!=len(entries):raise ValueError('Audit census total mismatch')
 return {'schema_version':1,'status':raw['status'],'source_catalogue':raw['source_catalogue'],'methodology':raw['methodology'],'counts':raw['counts'],'entries':entries,'aggregate_source_coverage_reference':raw.get('aggregate_source_coverage_reference'),'native_prop_links':[pick(r,['backend_id','name','source','artwork_record_ids'])|{'art_ids':[a['id'] for a in r.get('art_records',[])]} for r in raw.get('native_prop_links',[])]}

# Validate all source feeds before updating either published catalogue snapshot.
source=S.read_text();Catalogue.model_validate_json(source);raw=json.loads(source)
quality_path=S.with_name('quality.json');quality_source=quality_path.read_text();QualityCatalogue.model_validate_json(quality_source);quality=json.loads(quality_source)
ground_path=S.with_name('ground_transitions.json');ground_source=ground_path.read_text();GroundCatalogue.model_validate_json(ground_source);ground=json.loads(ground_source)
audit_path=S.with_name('prop_counterpart_audit.json');audit=checked_prop_audit(json.loads(audit_path.read_text())) if audit_path.is_file() else None
subprocess.run([sys.executable,str(Path(__file__).with_name('refresh_backend_props.py'))],check=True)
now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds');d=json.loads(P.read_text());ledger=json.loads(L.read_text());compact=project(raw)
d['implementation_pipeline']={'source_ledger':str(L),'relative_source_ledger':L.name,'authoritative':True,'snapshot_at':now,'scope':ledger.get('scope',''),'plan':ledger.get('plan',''),'rows':ledger['rows'],'status_counts':dict(collections.Counter(r.get('status','unspecified') for r in ledger['rows'])),'denominator':'Source-family work units, not missing props, native objects or artwork states.','refresh_command':'uv run python devtools/content_catalogue/refresh.py','hosted_refresh':'Reads the same source ledger on page load, manual refresh and visible-page periodic checks; offline mode uses this snapshot.'}
d['semantic_snapshot']={'source':str(S),'relative_source':'/asset_semantics/props.json','snapshot_at':now,'validation':'Read-only Catalogue.model_validate_json against coordinator-owned contract; pixel recomputation remains with its source validation.','scope':'Concise display/search projection; full source records remain authoritative. No object rows or counts are added.','data':compact}
d['visual_quality']={'source':str(quality_path),'relative_source':'/asset_semantics/quality.json','snapshot_at':now,'validation':'Read-only QualityCatalogue validation against coordinator-owned contract','data':quality,'scope':'Our produced/modified source artwork only; quality is independent of backend support. Unreviewed is not defect-free; PNG dimensions alone do not establish scale.'}

d['ground_transition_snapshot']={'source':str(ground_path),'relative_source':'/asset_semantics/ground_transitions.json','contact_sheets_index':'/ground-contact-sheets/','contact_sheets_samples':'/ground-contact-sheets/index.json','snapshot_at':now,'validation':'Read-only GroundCatalogue validation against source-owner contract','data':ground}
if audit is not None:
 d['prop_counterpart_audit_snapshot']={'source':str(audit_path),'relative_source':'/asset_semantics/prop_counterpart_audit.json','snapshot_at':now,'scope':'Last published complete-source census; missing source records are not a unique-object count and later code changes require recheck.','data':audit}
 overrides=[]
 for row in ledger['rows']:
  if row['status'] not in ('implemented','implemented_pending_validation','implemented_tested','tested','client_followup') or not row.get('backend_ids'):continue
  for aid in row.get('artwork_ids',[]):
   if aid.startswith('library:'):overrides.append({'library_id':aid[len('library:'):],'backend_ids':row['backend_ids'],'visual_variant_id':row.get('visual_variant_id'),'status':row['status'],'authoring_route':row.get('authoring_route'),'affordances':row.get('affordances',[]),'validation':row.get('validation',[]),'client_followup':row.get('client_followup',[]),'source':str(L)})
 d['prop_counterpart_audit_snapshot']['implementation_overrides']=overrides
 d['prop_counterpart_audit_snapshot']['presentation_recheck_source_ids']=[r['library_id'] for r in audit['entries'] if r['counterpart_status']=='missing' and r['classification']=='prop_state_component' and r['library_id'] in {'fantasy.tree.shadow','vendor-package.animations-destructible-tiles-tree-green-explosion','vendor-package.animations-destructible-tiles-tree-yellow-explosion'}]
 d['prop_counterpart_audit_snapshot']['presentation_recheck_scope']='Tree owners are supplied by the implementation ledger; exact state-to-owner artwork assignment remains unresolved. These are components, not missing standalone objects.'
 if 'full_prop_coverage_notice' in d:
  notice=d['full_prop_coverage_notice'];notice['published_audit_status']=audit['status'];lookup={r['library_id']:r for r in audit['entries']}
  notice.setdefault('previous_unreviewed_category_records',notice['unreviewed_category_records'])
  notice['unreviewed_category_records']={cat:[id for id in ids if id not in lookup or lookup[id]['counterpart_status']=='needs_check' or lookup[id]['classification']=='needs_check'] for cat,ids in notice['previous_unreviewed_category_records'].items()}
  notice['classification']='Source census is published. Implementation-ledger updates are shown separately from source findings; client/artwork qualification remains separate.'
hpath=P.with_suffix('.html');h=hpath.read_text();payload=json.dumps(d,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c');h,n=re.subn(r'(<script id="data" type="application/json">).*?(</script>)',lambda m:m.group(1)+payload+m.group(2),h,count=1,flags=re.S);assert n==1
display=dict(d); compact_fields={}
for field in ['semantic_snapshot','visual_quality','ground_transition_snapshot']+(['prop_counterpart_audit_snapshot'] if 'prop_counterpart_audit_snapshot' in d else []):
 display[field]=dict(d[field]); marker='__CATALOGUE_COMPACT_'+field+'__'; compact_fields[marker]=json.dumps(display[field]['data'],ensure_ascii=False,separators=(',',':')); display[field]['data']=marker
serialized=json.dumps(display,ensure_ascii=False,indent=2)
for marker,value in compact_fields.items():serialized=serialized.replace(json.dumps(marker),value)
P.write_text(serialized);hpath.write_text(h);print(json.dumps({'pipeline_rows':len(ledger['rows']),'pipeline_statuses':d['implementation_pipeline']['status_counts'],'semantic_native_ids':len(compact['props']),'semantic_artwork_records':len(compact['artwork_records']),'semantic_inspection':dict(collections.Counter(a['inspection_status'] for a in compact['artwork_records'])),'snapshot_at':now,'source_files':'read-only'}))
