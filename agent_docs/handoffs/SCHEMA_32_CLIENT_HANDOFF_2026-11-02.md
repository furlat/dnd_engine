# Client handoff: schema 32, every face's look and roof composition data (2 November)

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

## 2. Roof composition data (requests 1.1, 1.2)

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
