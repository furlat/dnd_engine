# Client handoff: schema 32, every face's look and roof composition data (2 November)

> Read `BACKEND_TO_CLIENT_2026-11-02.md` first: it gathers this file and the rest of the day in one place.

- **Branch:** `features/astra-terrain` (dnd engine folder).
- **Answers:** `NDClientGodot/agent_docs/CLIENT_TO_BACKEND_REQUESTS_2026-11-02.md` items 2.1, 1.1 and 1.2.
- **Protocol:** player schema **32**, digest `a62205d9d7863073a9ef2ae855e00dd3d245832a0a9aceca87ca8c4df6ed0c86`.
  Regenerate from `sdk/protocol/player-api-v1.schema.json`; both SDKs are regenerated in this commit.
- **Shaped walls:** see `SHAPED_WALLS_FIT_CLIENT_HANDOFF_2026-11-02.md` (schema 31, unchanged by this one).

## 1. Every face's authored look (request 2.1)

- **The change.** `ObjectState.face_appearances` now carries every authored face of a wall, door or window whenever
  the seat receives the object, seen or not. Before, it carried only the faces the seat had observed.
- **Folding.** Each object row's appearances replace the held ones whole. There is no per-face memory any more.
- **Camouflage still applies.** An unfound secret door sends its disguise's faces (all of them), never its real ones.
- **Unchanged:**
  - `observed_faces` on the row still names the faces the seat sees;
  - surface residues stay per observed face (they are sightings, not looks).
- **For you:**
  - `presentation/wall_appearances.gd` `unobservable_faces` (the lining fallback) can go for every wall you receive;
  - the bare base art on Saltstep's house faces should disappear.

## 2. Joinery (request 2.2): nothing new on the wire

The human's rule: the backend says which door (or window) variant it is, and the client infers how to draw the
joinery from the neighbouring walls' variants. Both are already published:
- **The opening:** its `ObjectLook` carries `item_id` (which door or window), `visual_variant_id`, and for a door
  `door_mechanism` and `door_swing`.
- **Its placement:** `position`, `boundary_direction`, `base_height_steps` and `top_height_steps` give its edge and
  the band it fills.
- **The neighbouring walls:** their looks arrive on every face since this schema (section 1).

There is no host field: the backend has no host object. A window's frame is itself the wall on its edge, and a door
is its own boundary object. An unfound secret door is published as the wall it is disguised as.

## 3. Roof composition data (requests 1.1, 1.2)

`TileSurface.roof` (`RoofDefinition`) gains three optional fields, omitted when absent:

| Field | Values | Meaning |
|---|---|---|
| `covering` | `thatch`, `clay`, `slate`, `plank`, `shingle` | the roof kit to compose; absent: fall back to the material |
| `gable_finish` | `timber`, `lining` | a gable's finish |
| `features` | `[{kind: chimney or dormer, cell: [x, y], side: east, north, west or south}]` | authored chimneys and dormers |

- A feature's cell is always a covered cell of the footprint: in the footprint, not an opening.
- The backend checks no other combination. A `gable_finish` on a hip roof, for example, arrives as authored.
- **1.3, eave datum:** answered in the shaped-walls handoff. `eave_z` is the Z of the slab tiles.
- **No map on this branch authors a roof yet.** Saltstep is on `opus/vertical-map`, not merged here. Its coverings
  arrive when that branch carries this schema: house B clay (earth), temple and belfry slate (stone).

## Acceptance

1. A ground seat beside Saltstep's houses gets both faces' looks on every lined wall it receives; no face draws
   bare base art.
2. A roof authored with `covering='slate'` arrives with that value. One without a covering arrives without the field.
3. A secret door you have not found shows its disguise on both faces.

## 4. Roof construction (`CLIENT_TO_BACKEND_ROOF_CONSTRUCTION_2026-11-02.md`)

- **Saltstep is on this branch** (merge of `opus/vertical-map`). Its roofs match your table:
  - house B: clay gable, ridge x, eave 8;
  - temple and belfry: slate hips, eave 10;
  - house A: keeps its terrace, a deck with no roof layout.
- **One roof path:** `dnd.content.roofs.roof_slabs`. Every covered cell gets one slab tile carrying the identical
  layout. `place_roof` writes the slabs live; the opus map kit's `Site.roof` writes them in its cold build, with no
  events.
- **Walkability:** pitched slabs have walking and flying cost 0, so they are not standable. Flat terraces keep
  cost 1.
- **Footprint rules, refused at authoring:**
  - cells not connected along edges (corner-touching cells are two roofs);
  - a gable that is not a rectangle.
- **The even-width rule for joins (§2.1) is not a backend rule:** it is the art kit's limit and the Factory may lift
  it. Map authors check joined outlines with `tools/plan_roof.mjs`.
- **House lab:**
  - **§7 rows:** A1, A2, A4, B1, the stone room and the wood room are as in the table, except **A4, eave 4**. Its
    timber upper storey tops at 4, and the eave is the wall top. A3 stays the flat terrace control.
  - **L:** 22–25 × 18–19 plus 22–23 × 20–21.
  - **T:** a 2 × 6 bar at 34–35 × 7–12 plus a 4 × 2 stem at 30–33 × 9–10.
  - Both are slate hips at eave 2, with every arm 2 cells wide. The Factory planner reports `supported: true` for
    both.

## 5. Stairs (request 3.3)

The human: "for game purpose" a stair costs **10 feet**.
- **Broad timber flights and spiral stairs:** every stair climbing one storey has `movement_cost_feet` 10 on its
  connectors. Before, flights were 25 and spirals 20.
- **Unchanged:** ladders, ropes and lifts.
- **For you:** no field changes, only values. A character with 10 feet left can take a flight from its foot, so the
  "walk to the foot first" case comes up less often.

## 6. Ready for the Factory's pending roof art (house lab row C)

Four 4 × 4 one-storey houses at y 18–21 in `dnd/maps/opus/house_lab.py`, one case each. The data is already on the
wire; draw each case once the Factory's pieces exist.

| House | Roof | Pending element | Factory planner today |
|---|---|---|---|
| C1 (x 1–4) | clay gable, ridge x | chimney at (4, 19), side east | OPERATION_UNQUALIFIED |
| C2 (x 6–9) | slate hip | dormer at (7, 18), side south | OPERATION_UNQUALIFIED |
| C3 (x 11–14) | clay gable over an ochre lined house | `gable_finish: lining` | UNKNOWN_FIELD |
| C4 (x 16–19) | clay gable | hatch (`openings`) at (17, 19); no way up, since a pitched roof is not standable | OPENING_UNQUALIFIED |

- Without its element, each roof plans `supported: true`.
- Saltstep has no hearths, so it has no chimneys.

## 7. Maps stand on rock (map surroundings, first step)

The human asked for no "suspended world": every opus-kit map with a rim (Saltstep, the Hanging Shrine, the terrain,
cliff and stack maps) now faces every ground edge over the void down to one base. The base is 2 steps under the
map's lowest ground (Z −2 on Saltstep).
- **The faces:** ordinary cliff faces, stacked in pieces of at most 4 steps (4 + 2, 4 + 4 + 2…), the method of
  `stack_test.py`. Nothing new on the wire.
- **Ground at Z 0 on the map edge** now has a 2-step face. Before, it had none.
- **Labs** built with `rim=False` are unchanged: the doors, finite walls, house, props and walls labs.
- **A ring of scenery beyond the edge** (§3.4: hills, trees, water) is not authored yet.
