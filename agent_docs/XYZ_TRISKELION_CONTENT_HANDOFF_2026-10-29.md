# Triskelion content on the XYZ branch

This is the `feature/xyz3d` M6 update, using player schema 25. It supersedes the
old bridge/undercroft limitations only on this branch. Focused content checks pass;
revision `fda91f9ec3` also passes the complete default suite (8,190 passed,
21 expected failures) and both SDK suites. Fixed-allowance timing and client
acceptance remain open. Earlier milestone claims remain provisional under the
29 October audit; passing gameplay checks is not rollout approval.
No Godot or artwork files changed. The human can forward this note to the client
owner; no message has been sent.

## Terrace / platform113

`platform_deck((x,y,z))` in `dnd/content/triskelion_terrain.py` requires sixteen
existing lower receivers and adds sixteen upper Tiles at Z+2. It preserves the
lower Tiles, their identities and actors. Both levels are playable at the same
XY; the deck blocks sight/light between them. This replaces the old recipe's
single-floor height replacement. A duplicate upper support is rejected.

Keep the existing `triskelion.platform113.deck_cell_a/b`, `edge_fascia` and
`corner_fascia` selectors. Draw the complete source bodies at upper Tile Z minus
two steps: post/joist heights are already in the source. A corner replaces its
two fascia strips. The source's narrow posts stay passable under the existing
coarse prop rules; they do not become filled five-foot columns.

This is walking below the execution terrace, not a new carrying or holding
system. Functional physical hatch115 remains unimplemented; its closed-only
artwork and the existing magical Portal hatch are different content.

## Timber and stone bridges42/43

`place_bridge_abutments((x,y,z), material="timber" | "stone", orientation=...)`
in `dnd/content/items/static_architecture.py` composes the source's finite 4×2
crossing. Supply its eight walkable deck supports at Z+2 and four lower bank
receivers first. Banks occupy local X=0/3, Y=0/1 from Z to Z+2; the central
two-column span stays open underneath. Far-bank orientation is opposite the
near bank. Placement rejects missing or occupied receivers, including occupants
on intermediate levels, and rechecks after admission callbacks.

| Role | Identity / selector |
| --- | --- |
| Timber bank item | `triskelion.entrance.timber_abutment` |
| Stone bank item | `triskelion.entrance.stone_abutment` |
| Proposed bank artwork (not registered) | `triskelion.entrance.timber-abutment` / `stone-abutment` |
| Proposed deck artwork (not registered) | `triskelion.entrance.timber-deck-0/1` / `stone-deck` |

The banks are real filled physical profiles. They block lower movement and
sight without blocking movement or sight on their upper deck. The deck is an
opaque floor. Fractional girders/vaults remain composed artwork, not extra solid
tile-sized bodies. No parapet or collapse mechanic is added.

`dnd/maps/xyz_bridge.py::build_xyz_bridge` is a separate native regression
fixture for either material, with above/below probes at identical XY. It is not
a new catalog encounter and does not modify the exact facing-buildings map.

The producer's one-cell render cuts preserve physical owners; do not create
extra gameplay objects for every cut. Existing source is under
`production/entrance-bridges/{SUPPORT_CONTRACT.json,manifest.json,native-fixtures.json}`
and `structures/bridge-onecell-v1/FINAL_DELIVERY.json` in the Triskelion asset
catalog. The files exist in the producer delivery, but these bridge artworks are **not
registered in the client**. The backend omits their unregistered appearance keys
for now. The client owner must follow its ASSETS.md import/registration workflow
before binding these selectors. Native geometry is implemented; bridge rendering
is not qualified by this handoff.

## Other authoring changes

Map, prop, dressing and assembly inputs now use explicit XYZ. Floor-dressing
anchors permit fractional XY but require exact integer Z; decoration offsets
remain XY. Wall mounts select the wall's physical base height even when its
canonical owner Tile is lower. Cut-away wall feet cannot support a web dressing.
Door/cabinet closure and torch drops address the exact receiver floor.

The catalog-load check builds every current battlefield and compares its preview
supports with runtime. Native tests cover bridge rotations and rejected partial
admission, terrace movement/occlusion, upper glass/cabinet/cresset behavior and
the existing magical hatch. Worker tests cover publication, reconnect and cold
objective replay. These are backend checks, not Godot rendering acceptance.
