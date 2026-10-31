# Terrain and ground content authoring inventory

Branch: `features/astra-terrain`, created from `feature/opus-ishatmyself` at `b42e0d754`.

This pass concerns authored content: ground designs, surface patches, terrain faces, assemblies and their existing gameplay profiles. The human explicitly excluded new systems. Solver changes, a terrain framework, fluid simulation and map-editor APIs are outside this pass. The entries below describe existing code and bounded content work; they are not a new implementation plan.

The starting request is the client's [31 October handoff](/mnt/c/Users/tommaso/Documents/Dev/NDClientGodot/agent_docs/HANDOFF_TO_BACKEND_2026-10-31.md). It requests real cliff heights and an owner-relative meaning for door swing. Device destruction and a mounted captured banner are optional.

## Existing ground designs

The reusable floor catalogue is [surfaces.py](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/surfaces.py). It contains **29 floor-finish keys, 5 carpet palettes, 4 entrance-layer keys and 17 finite dressing profiles**. These counts describe entries in that file, not every surface appearance used elsewhere in the game.

| Content | Existing selections | Authoring entry point |
| --- | --- | --- |
| Carved stone | Crying, laughing and scowling faces | `build_floor_surface` |
| Stone and tile floors | Damp dressed stone, gray marble, drain tiles, red/black and red/white checker, chipped white tile, black/red marble, clean white tile, gray painted stone, slate | `build_floor_surface`; most designs have two variants |
| Wooden floors | Red wood panelling, painted red panelling, yellow wood with metal channels | `build_floor_surface` |
| Carpets | Blue, light blue, light gray, lush red, red runner | `with_floor_layer`; full coverage, narrow strip or threshold; quarter-turn rotation |
| Entrance coverings | Cobbles, leaves, pebbles, timber trash | `with_floor_layer`; full-cell layers |
| Finite floor dressing | Pump puddle, damp mould, old web edge/corner, two ceramic fungal-joint designs, two dried-gore designs, scattered/soaked blood, tracked mud, bones, tableware, coins/tokens, droppings, slime trail, dog accessories | `floor_dressing_surfaces` |
| Outdoor ground | The XYZ map uses `fantasy.ground.a1` on earth | Explicit `TileSurface`; this key is outside `FLOOR_FINISHES` |

A finite dressing is anchored once and clipped across its actual receiving tiles. It is not repeated as a complete image on every tile. Damp mould and old webs constrain their receiving finish; old webs also require real wall-foot contacts. Fungal joints require their matching ceramic design. These constraints belong to those authored profiles, not to every new decoration.

An appearance key or permanent decoration does not itself add damage, difficult terrain, Wet, restraint or inventory loot. A decorative pump puddle is therefore different from an active Wet surface, and decorative gore is different from a deposited blood residue.

## Physical profiles available to authors

[TileSurface](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/types/materials.py) supplies base material, ordered layers and appearance. Available material values are earth, sand, stone, wood, metal, fabric, glass, water, ice, vegetation and bone. A material value is not evidence that a matching authored artwork selection already exists.

Existing support tiles can carry walking, swimming, flying and burrowing costs. Normal walking is 1, difficult ground is 2, and 0 disallows that movement mode. The selected material does not automatically choose these costs or install an environmental condition. [Tile fields and factories](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/base_tiles.py:60)

For new content, author the intended combination explicitly:

| Intended content | Existing composition |
| --- | --- |
| Ordinary earth, sand, stone or wood | Support tile with the chosen material, finish and normal movement cost |
| Passive rough ground | Support tile with walking cost 2 and the chosen appearance |
| Swimming water | Water material with walking cost 0 and swimming cost 1; `river_surface` already does this |
| Glass floor | Glass material; existing optics see through the support, while physical propagation still meets the floor |
| Slippery ice | Existing `IceSurface` on receiving supports; an ice material alone does not install slip saves |
| Breakage rubble | Existing prop destruction profile, including its footprint, height and difficult-debris behavior |

Full opaque material layers close the optical transparency of a glass or water support. Appearance keys and rotations alone do not. This matters when authoring a fully carpeted glass floor. [Support opacity](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/types/materials.py)

One existing content inconsistency is worth retaining in the inventory: the old `water_factory` sets swimming/walking costs and a sprite name but leaves the default stone `TileSurface`. New water content should use the explicit water composition above. This scan does not change the legacy helper or its callers. [Legacy water helper](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/base_tiles.py:560)

## Terrain faces and reusable assemblies

Each position is an exact XYZ support address, with one Z step equal to five feet. Authors can place an upper deck and a lower passage at the same XY. The existing content recipes already use that capability.

| Content | What exists now | Authoring constraints |
| --- | --- | --- |
| Cliff face | Nonbreakable opaque boundary, currently fixed to the wall default of 2 steps | Builder needs to accept the desired existing height field; map import must pass it through |
| Earth embankment | `build_embankment(height_steps=1 or 2)` | Has actual earth material and the selected physical height |
| River | `river_surface` with the Triskelion river310 appearance | One explicit swimming support; rotation selects its appearance direction |
| Dry trench | `dry_trench`, a rotated 4 by 2 patch with an authored positive depth | Lowers eight clear coplanar receivers; depth is a recipe parameter |
| Raised wooden platform | `platform_deck`, 4 by 4 at two steps above the retained floor | Alternating deck cells and edge/corner fascia; lower passage remains |
| Timber and stone bridges | Fixed 4 by 2 composition, four solid banks and eight upper deck supports | Two-cell span is hollow beneath; deck and bank art selections already exist |
| Timber stair flight | Two lanes across a 2 by 3 body, rising two steps | Real lower/upper landings; 25-foot whole-flight traversal, no intermediate standing positions |
| Spiral stairs | Rotatable two-step connection with up/down presentation keys | Existing walkable landings and an open shaft through the upper floor |
| Progressive stairs and ramps | Existing tile surface kind and slope-axis fields | Used by the terraced-keep map; distinct authoring from a whole-flight connector |
| Waterfall | A three-step ribbon hanging below an existing lip support | Decorative, nonblocking backdrop; does not create a receiving floor |
| Skylight | Six by six perimeter with an open four by four center | Frame and visual shaft only; recipe does not create roof supports or a light source |
| Platform hatch115 | Remains an unimplemented physical through-floor opening/traversal | A separate magical hatch already exists; it does not complete this artwork's physical recipe |

Sources: [terrain recipes](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/terrain.py), [architecture recipes](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/static_architecture.py), [passive architecture profiles](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/passive_architecture_builders.py), [terraced keep](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/maps/terraced_keep.py).

Bridge deck appearances include their matching visual girders or stone cuts. They do not require an extra blocking prop for every decorative piece. Platform posts likewise remain the existing coarse authored representation. The established recipes are the starting point for additional content of these families.

## Existing active ground content

These are existing effects available to reuse when an asset needs gameplay. Their current behavior should be selected deliberately; assigning the same-looking passive material does not install them.

| Existing effect | Current authored behavior |
| --- | --- |
| Wet surface | Persistent water patch with source-owned Wet membership; supports freezing, electrification and vaporization |
| Ice surface | Difficult ground and Dexterity slip saves; explicit drying/vaporization reactions |
| Fire surface | Burning ground, bright light and 2d4 fire damage; default three-round lifetime; can be doused |
| Electrified water | Wet membership and lightning damage, with authored trigger limits |
| Oil | Persistent difficult ground with ignition into fire |
| Steam | Short-lived Wet cloud with heavy obscurement; not a ground tile |
| Grease | Difficult ground and slip behavior, owned by its existing spell zone |
| Web and Entangle | Existing restraining ground zones; passive old-web artwork does not imply either |
| Spike Growth | Difficult terrain and movement damage |
| Plant Growth | Strongest walking cost of four, with partial removal by ignition |
| Glass shards | Permanent visible difficult-ground patch, with no injury trigger; authored receivers and asymmetric artwork footprints |
| Electric floor | Entered plates ask a Dexterity save against lightning; existing equipment adjustments |
| Gray mold | Spores on entry, Constitution save and coughing; tracks exposure during a continuous stay |
| Spell acid patch | Nonstacking minus-two Armor Class while inside; distinct from damaging corrosive residue |
| Simple toxin patch | Save-gated exposure followed by one delayed poison tick |

Sources: [environmental effects](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spatial/environmental_conditions.py), [glass content](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/glass.py), [conjuration zones](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spells/conjuration.py), [transmutation zones](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spells/transmutation.py), [spell surface content](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spells/surfaces.py).

Ground effects already support explicit footprints, duration, triggers and overlapping or transforming occupancy. The existing difficult-terrain contribution establishes a minimum walking cost instead of multiplying every overlapping patch. Content additions should use those existing behaviors where they match the intended asset. [Terrain contribution](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/spatial/area_conditions.py:1422)

Persistent residues are another existing content family: blood, bone fragments, ash, corrosive demonic blood, poison pools and dread blood. Their profiles already distinguish inert stains, entry damage and entry fear. Deposited residue retains source/shape facts and can coexist with the tile's ordinary surface. [Residue profiles](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/residues.py)

## Concrete requests from the client handoff

### Cliff heights

The handoff's diagnosis is correct. `build_cliff_face` does not expose a height and inherits `DirectionalWall.vertical_extent_steps=2`. The XYZ document loader reads an edge's requested height to find its upper anchor, but still calls `build_cliff_face()` without that height. The result can have the correct upper support identity and the wrong occupied span.

The bounded content change is to expose the existing height field in the cliff builder and use the authored height at its call sites. Publication already carries `base_height_steps` and `top_height_steps`; adding a second height mechanism is unnecessary. Preserve the upper-support owner and downward-facing placement convention. The client reports artwork for one-, three- and four-step cliffs in addition to the existing two-step face.

Sources: [cliff builder](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/environment_item_builders.py:251), [XYZ authoring adapter](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/maps/xyz_buildings.py:105), [placement facts](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/types/world_placement.py).

### Door swing meaning

The current enum names `inward` and `outward` without defining them relative to the owner cell. The value is published, including on remnants. Opening changes the boundary's blocking state; the backend does not simulate a swept door leaf or choose collision from swing direction.

A concrete convention to adopt during authoring is: outward opens toward the adjacent cell in `placement.boundary_direction`; inward opens toward the owning support cell. For an east boundary on `(x,y,z)`, outward is toward `(x+1,y,z)`. This is a proposed contract clarification, not a change already made by this scan. Documenting the convention lets the client and Factory map their existing artwork consistently without adding another door action or physical system.

Sources: [DoorSwing](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/core/item_types.py:104), [door state](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/items/environment.py:277), [published object appearance](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/player/facts.py:1103).

### Optional device wreck and captured banner

The healing dispenser's builder supplies its use action but does not author a destruction profile. Completing that content means choosing its ordinary durability and remnant profile and ensuring its action disappears on destruction. The handoff reports bound wreck artwork. [Device builder](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/environment_item_builders.py:388)

The captured banner is currently `tattered_captured` on the tall freestanding red-banner profile. A wall version needs an authored mounted profile using the existing wall/receiver placement helpers, with matching intact and wreck appearances. It should not silently replace the existing freestanding prop. [Banner profiles](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/world_prop_builders.py:470), [mounting helpers](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/content/items/mounted_props.py).

## Authoring details to retain for the next content batch

For each new asset, record its appearance key and rotation, receiving support or wall face, occupied footprint/height, and whether it is passive, difficult ground, an existing hazard, or a breakable prop. Add connector or remnant selections only when the content needs them. Those values fit the current builders and profiles.

Use exact XYZ receivers. Compose floor finishes before occupants, fixtures and active conditions are placed: `set_world_tile` adds or replaces a support and validates detachment; it is not an unrestricted live repaint. When retaining an existing tile's physical profile, preserve its authored costs, light and surface-kind values rather than resetting them through helper defaults. [World tile authoring](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/dnd/world_authoring.py:533)

The existing client contract already carries tile surface appearances, layers, decorations, movement costs, terrain conditions, residues, object spans and traversal presentations. A new look does not by itself require a protocol feature. Artwork registration follows [ASSETS.md](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/ASSETS.md); this pass imports no artwork.

Relevant existing checks for a later implementation batch are [surface appearance publication](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/tests/player/test_surface_appearances.py), [terrain and assembly behavior](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/tests/engine/test_triskelion_extra_assemblies.py), [stacked content](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/tests/engine/test_xyz_content.py), [glass patches](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/tests/engine/test_glass_shards.py), [liquid deposits](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/tests/engine/test_material_deposit_source.py), and [client recordings](/mnt/c/Users/tommaso/Documents/Dev/dnd_engine/tests/player/test_xyz_client_followups.py). This is a source inventory, not a new test result.

The later human-requested naming pass removes the adventure name from visible names and published selectors. The HTML index and rename mapping in `agent_docs/handoffs/` cover that change; mechanics remain as authored. The completed XYZ optimization track stays closed.
