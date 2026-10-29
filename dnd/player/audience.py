"""Player control and recorded sensory evidence, independent of turn ownership.

This module never queries native owners. The display view is composed from
complete recorded observations; it grants no actor additional senses or actions.
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Annotated
from uuid import UUID

from annotated_types import Ge

import numpy as np

from dnd.core.cells import Box, cell_layers, mask_box, mask_union, pack_layers, pack_mask, pack_values, union_box
from dnd.core.sensory_fold import apply_current_senses, prepare_sensory_delta
from dnd.types.cells import EMPTY_CELLS, EMPTY_VALUES, PlaneMask, PlaneValues, cell_in as planar_cell_in
from dnd.core.planes import mask_on_plane, values_on_plane, plane_contains as cell_in, union_planes
from dnd.types.position import WorldPosition
from dnd.types.senses import PerceivedContact, PerceivedLightSource, PerceivedSpatialEffect, SensoryDelta, SensesSnapshot


@dataclass(frozen=True, slots=True)
class PlayerAudience:
    controlled: tuple[UUID, ...]
    observers: tuple[UUID, ...]
    revision: Annotated[int, Ge(0)] = 0
    # Membership views of the two tuples: one hash per check instead of a tuple scan.
    _controlled_set: frozenset[UUID] = field(init=False, repr=False, compare=False)
    _observer_set: frozenset[UUID] = field(init=False, repr=False, compare=False)
    # The same members as the string identities combat logs carry.
    _controlled_ids: frozenset[str] = field(init=False, repr=False, compare=False)
    _observer_ids: frozenset[str] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if (not self.observers or len(set(self.observers)) != len(self.observers)
                or len(set(self.controlled)) != len(self.controlled) or self.revision < 0):
            raise ValueError("Audience requires unique observers/controlled actors and a nonnegative revision")
        object.__setattr__(self, "_controlled_set", frozenset(self.controlled))
        object.__setattr__(self, "_observer_set", frozenset(self.observers))
        object.__setattr__(self, "_controlled_ids", frozenset(map(str, self.controlled)))
        object.__setattr__(self, "_observer_ids", frozenset(map(str, self.observers)))

    @property
    def controlled_ids(self) -> frozenset[str]:
        return self._controlled_ids

    @property
    def observer_ids(self) -> frozenset[str]:
        return self._observer_ids

    def controls(self, identity: UUID | None) -> bool:
        return identity in self._controlled_set

    def observes(self, identity: UUID | None) -> bool:
        return identity in self._observer_set

    def granted(self, observers: Collection[str]) -> bool:
        return not self.observer_ids.isdisjoint(observers)


def assign_control(audience: PlayerAudience, entity_uuid: UUID,
                   previous_external_owner_uuid: UUID | None,
                   new_external_owner_uuid: UUID | None) -> PlayerAudience:
    """Apply a committed summon assignment to this seat, using the actual caster.

    Initial party assignments carry no owner anchor. Other seats' explicit
    observer grants do not expand or disappear with a caster's summons.
    """
    owned = new_external_owner_uuid is not None and audience.controls(new_external_owner_uuid)
    formerly_owned = previous_external_owner_uuid is not None and audience.controls(entity_uuid)
    if not owned and not formerly_owned:
        return audience
    controlled = tuple(identity for identity in audience.controlled if identity != entity_uuid)
    observers = tuple(identity for identity in audience.observers if identity != entity_uuid)
    if owned:
        controlled = audience.controlled if audience.controls(entity_uuid) else (*controlled, entity_uuid)
        if audience.observes(new_external_owner_uuid):
            observers = audience.observers if audience.observes(entity_uuid) else (*observers, entity_uuid)
    if controlled == audience.controlled and observers == audience.observers:
        return audience
    return PlayerAudience(controlled, observers, audience.revision + 1)


def resolve_audience(observer_uuid: UUID, audience: PlayerAudience | None) -> PlayerAudience:
    """Normalize existing single-observer callers at the capture/packet boundary."""
    if audience is None:
        return PlayerAudience((observer_uuid,), (observer_uuid,))
    if observer_uuid not in audience.observers:
        raise ValueError("The stream observer must belong to its audience")
    return audience



@dataclass(frozen=True, slots=True)
class AudiencePerception:
    """Each member's own snapshot: what it perceives now (native perception, its retained effect rows included).

    The seat's composed view is a function of these snapshots alone (`composed_view`); no sighting order or
    remembered footprint enters it (plan §3.2).
    """

    members: dict[UUID, SensesSnapshot] = field(default_factory=dict)


def perceived_entities(audience: PlayerAudience, senses: SensesSnapshot | None) -> frozenset[UUID]:
    """The entities a seat perceives now: its controlled actors and its composed view's entity contacts (every
    member's)."""
    return frozenset(audience.controlled).union(senses.entities if senses is not None else ())


def _effect_signature(value: PerceivedSpatialEffect) -> tuple:
    return (value.duration, value.content_ref, value.name, value.description, value.owner_revision,
        value.apparent_presence, value.trap_state, value.pressed, value.direction, value.energy_type,
        value.presence_mode, value.area_propagation, value.deposit_source)


def _joined_optional(value: PerceivedSpatialEffect) -> dict:
    """The fields one observation may leave unset and another may supply."""
    return {'anchor_position': value.anchor_position, 'anchor_elevation_steps': value.anchor_elevation_steps,
        'anchor_entity_uuid': value.anchor_entity_uuid, 'anchor_item_uuid': value.anchor_item_uuid,
        'sustainer_item_uuid': value.sustainer_item_uuid, 'concentration_slot_uuid': value.concentration_slot_uuid,
        'area_geometry': value.area_geometry}


def _join_effects(first: PerceivedSpatialEffect, rows: Iterable[PerceivedSpatialEffect]) -> PerceivedSpatialEffect:
    """Union compatible, already validated typed observations of one owner, left to right.

    A row whose revision, signature, anchors or protections conflict with the
    union so far is skipped whole; the union is built once at the end.
    """
    if first.owner_revision is None:
        return first
    signature = _effect_signature(first)
    optional = _joined_optional(first)
    positions = set(first.positions)
    volume = set(first.visible_volume_positions)
    upper = {(row.position, row.lower_height_planes): row for row in first.upper_volume_surfaces}
    sections = dict.fromkeys(first.construction_sections)
    # provider -> (the row whose attributes the protection carries, its united positions or None if untouched)
    protections: dict = {row.provider_uuid: (row, None) for row in first.suppressions}
    joined = False
    for second in rows:
        if second.owner_revision != first.owner_revision or _effect_signature(second) != signature:
            continue
        values = {}
        for key, new in _joined_optional(second).items():
            old = optional[key]
            if old is not None and new is not None and old != new:
                break
            values[key] = old if old is not None else new
        else:
            staged = {}
            for row in second.suppressions:
                prior, united = staged.get(row.provider_uuid) or protections.get(row.provider_uuid, (None, None))
                if prior is not None and (
                        prior.provider_content_ref, prior.area_geometry, prior.anchor_elevation_steps
                        ) != (row.provider_content_ref, row.area_geometry, row.anchor_elevation_steps):
                    break
                previous = united if united is not None else set(prior.positions) if prior is not None else set()
                staged[row.provider_uuid] = (row, previous | set(row.positions))
            else:
                joined = True
                optional = values
                protections.update(staged)
                positions.update(second.positions)
                volume.update(second.visible_volume_positions)
                upper.update(((row.position, row.lower_height_planes), row) for row in second.upper_volume_surfaces)
                sections.update(dict.fromkeys(second.construction_sections))
    if not joined:
        return first
    suppressions = tuple(row if united is None else row.model_copy(update={'positions': tuple(sorted(united))})
        for row, united in (protections[key] for key in sorted(protections, key=str)))
    return first.model_copy(update={**optional,
        'positions': tuple(sorted(positions)),
        'visible_volume_positions': tuple(sorted(volume)),
        'upper_volume_surfaces': tuple(upper[key] for key in sorted(upper)),
        'suppressions': suppressions,
        'construction_sections': tuple(sections)})


def update_light_sources(
    perception: AudiencePerception,
    identities: Collection[UUID],
    lights: dict[UUID, PerceivedLightSource],
    removals: dict[UUID, int],
) -> tuple[dict[UUID, PerceivedLightSource], dict[UUID, int]]:
    """Recompose only the named sources; every other source keeps its composed row.

    A source's composed row depends only on the members' rows for that source,
    so this equals the cold composition (`composed_view`) restricted to `identities`.
    """
    lights, removals = dict(lights), dict(removals)
    observers = sorted(perception.members, key=lambda value: value.int)
    for identity in identities:
        revision = -1
        for observer in observers:
            senses = perception.members[observer]
            if identity in senses.light_source_removals:
                revision = max(revision, senses.light_source_removals[identity])
            source = senses.light_sources.get(identity)
            if source is not None:
                revision = max(revision, source.revision)
        rows = [source for observer in observers
                if (source := perception.members[observer].light_sources.get(identity)) is not None
                and source.revision == revision]
        if rows:
            lights[identity] = _merged_light(rows)
            removals.pop(identity, None)
        else:
            lights.pop(identity, None)
            if revision >= 0:
                removals[identity] = revision
            else:
                removals.pop(identity, None)
    return lights, removals


def _member_order(perception: AudiencePerception) -> tuple[UUID, ...]:
    """Members by uuid: equal light goes to the earlier member."""
    return tuple(sorted(perception.members, key=lambda value: value.int))


def _stack(members: Iterable[SensesSnapshot], box: Box, z: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Each member's visible cells, light and hazard over a box, one layer per member."""
    rows = [(seen, *layers) for seen, layers in (cell_layers(mask_on_plane(senses.visible, z), (values_on_plane(senses.effective_light_levels, z),
        values_on_plane(senses.hazardous_cells, z)), box) for senses in members)]
    seen, lights, hazards = (np.stack(layer) for layer in zip(*rows))
    return seen, lights, hazards


def _ranked(seen: np.ndarray, lights: np.ndarray, hazards: np.ndarray
            ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """The composed visible cells, light, hazard and owner (member index) of member layers in uuid order.

    Each visible cell shows one member's complete observation: the member
    seeing it in the brightest light, ties to the smaller observer uuid.
    """
    count = seen.shape[0]
    order = np.arange(count - 1, -1, -1, dtype=np.int32)[:, None, None]
    rank = np.where(seen, lights.astype(np.int32) * count + order, -1)
    owner = rank.argmax(axis=0)[None]
    visible = np.take_along_axis(rank, owner, axis=0)[0] >= 0
    return (visible, np.take_along_axis(lights, owner, axis=0)[0] * visible,
            np.take_along_axis(hazards, owner, axis=0)[0] * visible, owner[0].astype(np.uint16))


def _composed_view_cells(perception: AudiencePerception) -> tuple[tuple[PlaneMask, ...], tuple[PlaneValues, ...], tuple[PlaneValues, ...]]:
    masks, lights, hazards = [], [], []
    members = [perception.members[identity] for identity in _member_order(perception)]
    for z in sorted({plane.z for member in members for plane in member.visible}):
        box = union_box(*(mask_box(mask_on_plane(member.visible, z)) for member in members))
        if box is None:
            continue
        visible, light, hazard, _ = _ranked(*_stack(members, box, z))
        cells, (light_values, hazard_values) = pack_layers(box[0], box[1], visible, light, hazard)
        if cells.width:
            masks.append(PlaneMask(z, cells))
            lights.append(PlaneValues(z, light_values))
            hazards.append(PlaneValues(z, hazard_values))
    return tuple(masks), tuple(lights), tuple(hazards)


def _cover(current: "AudienceCellPlane", box: Box, count: int) -> None:
    """Grow the member layers' window to cover a box; cells outside every member's view are unseen."""
    window = current.window
    grown = union_box(window, box)
    assert grown is not None
    if grown == window:
        return
    shape = (count, grown[2] - grown[0] + 1, grown[3] - grown[1] + 1)
    seen, lights, hazards = np.zeros(shape, dtype=bool), np.zeros(shape, dtype=np.uint8), np.zeros(shape, dtype=np.uint8)
    shown, shown_light, shown_hazard, shown_owner = (np.zeros(shape[1:], dtype=bool), np.zeros(shape[1:], dtype=np.uint8),
                                                     np.zeros(shape[1:], dtype=np.uint8), np.zeros(shape[1:], dtype=np.uint16))
    if window is not None:
        part = (slice(window[0] - grown[0], window[2] - grown[0] + 1), slice(window[1] - grown[1], window[3] - grown[1] + 1))
        seen[:, part[0], part[1]], lights[:, part[0], part[1]], hazards[:, part[0], part[1]] = (
            current.seen, current.lights, current.hazards)
        shown[part], shown_light[part], shown_hazard[part], shown_owner[part] = (
            current.shown, current.shown_light, current.shown_hazard, current.shown_owner)
    current.window, current.seen, current.lights, current.hazards = grown, seen, lights, hazards
    current.shown, current.shown_light, current.shown_hazard, current.shown_owner = shown, shown_light, shown_hazard, shown_owner


def _restack(current: "AudienceComposition") -> None:
    current.order = _member_order(current.perception)
    members = [current.perception.members[identity] for identity in current.order]
    current.planes = {}
    for z in sorted({plane.z for member in members for plane in member.visible}):
        box = union_box(*(mask_box(mask_on_plane(member.visible, z)) for member in members))
        if box is None:
            continue
        plane = AudienceCellPlane(window=box)
        plane.seen, plane.lights, plane.hazards = _stack(members, box, z)
        plane.shown, plane.shown_light, plane.shown_hazard, plane.shown_owner = _ranked(
            plane.seen, plane.lights, plane.hazards)
        current.planes[z] = plane


def _packed_view(current: "AudienceComposition", changed: set[int]) -> None:
    view = current.view
    assert view is not None
    masks = {plane.z: plane.cells for plane in view.visible}
    lights = {plane.z: plane.values for plane in view.effective_light_levels}
    hazards = {plane.z: plane.values for plane in view.hazardous_cells}
    for z in changed:
        plane = current.planes.get(z)
        if plane is None or plane.window is None:
            masks.pop(z, None); lights.pop(z, None); hazards.pop(z, None)
            continue
        cells, (light, hazard) = pack_layers(plane.window[0], plane.window[1],
            plane.shown, plane.shown_light, plane.shown_hazard)
        if cells.width:
            masks[z], lights[z], hazards[z] = cells, light, hazard
        else:
            masks.pop(z, None); lights.pop(z, None); hazards.pop(z, None)
    current.view = replace(view, visible=tuple(PlaneMask(z, masks[z]) for z in sorted(masks)),
        effective_light_levels=tuple(PlaneValues(z, lights[z]) for z in sorted(lights)),
        hazardous_cells=tuple(PlaneValues(z, hazards[z]) for z in sorted(hazards)))


def _settle_member_cells(current: "AudienceComposition", updates: dict[UUID, dict[int, Box]],
                         rerank: set[int]) -> set[int]:
    """Patch final member rows, then compose each touched plane window once."""
    boxes: dict[int, Box] = {}
    for observer, windows in updates.items():
        index = current.order.index(observer)
        member = current.perception.members[observer]
        for z, box in windows.items():
            plane = current.planes.setdefault(z, AudienceCellPlane())
            _cover(plane, box, len(current.order))
            window = plane.window
            assert window is not None
            part = (slice(box[0] - window[0], box[2] - window[0] + 1),
                    slice(box[1] - window[1], box[3] - window[1] + 1))
            plane.seen[index][part], (plane.lights[index][part], plane.hazards[index][part]) = cell_layers(
                mask_on_plane(member.visible, z), (values_on_plane(member.effective_light_levels, z),
                values_on_plane(member.hazardous_cells, z)), box)
            boxes[z] = union_box(boxes.get(z), box)
    changed: set[int] = set()
    for z, box in boxes.items():
        plane = current.planes[z]
        window = plane.window
        assert window is not None
        part = (slice(box[0] - window[0], box[2] - window[0] + 1),
                slice(box[1] - window[1], box[3] - window[1] + 1))
        if z not in rerank:
            hazard = np.take_along_axis(plane.hazards[:, part[0], part[1]],
                plane.shown_owner[part][None], axis=0)[0] * plane.shown[part]
            if np.array_equal(plane.shown_hazard[part], hazard):
                continue
            plane.shown_hazard[part] = hazard
        else:
            composed = _ranked(plane.seen[:, part[0], part[1]], plane.lights[:, part[0], part[1]],
                               plane.hazards[:, part[0], part[1]])
            # Ownership can change without changing any published value.
            plane.shown_owner[part] = composed[3]
            held = (plane.shown[part], plane.shown_light[part], plane.shown_hazard[part])
            if all(np.array_equal(old, new) for old, new in zip(held, composed[:3])):
                continue
            plane.shown[part], plane.shown_light[part], plane.shown_hazard[part] = composed[:3]
        changed.add(z)
    return changed


def _visible_part(row: PerceivedSpatialEffect, senses: SensesSnapshot) -> PerceivedSpatialEffect | None:
    """A member's effect row as the member perceives it now (plan §3.2): its cells the member sees and its seen
    volume cells; None when nothing of it is perceived."""
    volume = row.visible_volume_positions
    visible = {plane.z: plane.cells for plane in senses.visible}
    positions = tuple(position for position in row.positions
                      if planar_cell_in(visible.get(position[2], EMPTY_CELLS), position[:2]) or position in volume)
    if not positions and not row.upper_volume_surfaces:
        return None
    return row if len(positions) == len(row.positions) else row.model_copy(update={"positions": positions})


def _composed_effect(perception: AudiencePerception, identity: UUID, holders: Iterable[UUID]
                     ) -> "ComposedEffect | None":
    """An effect as the seat perceives it, and the members perceiving it: the members' visible parts joined,
    led by the newest revision (ties: the smaller member uuid)."""
    parts = {}
    for member in holders:
        senses = perception.members[member]
        row = senses.spatial_effects.get(identity)
        if row is not None and (part := _visible_part(row, senses)) is not None:
            parts[member] = part
    if not parts:
        return None
    newest = max(parts, key=lambda member: (parts[member].owner_revision if parts[member].owner_revision is not None
                                            else -1, -member.int))
    joined = _join_effects(parts[newest], (parts[member] for member in sorted(parts, key=lambda value: value.int)))
    return ComposedEffect(joined, frozenset(parts))


def _composed_contact(perception: AudiencePerception, identity: UUID, holders: Iterable[UUID], *,
                      objects: bool) -> "ComposedContact | None":
    """A contact as the seat perceives it, and the members holding it: a visual holder's first, then the smaller
    member uuid's."""
    members: set[UUID] = set()
    selected: PerceivedContact | None = None
    best_key: tuple[bool, int] | None = None
    for member in holders:
        senses = perception.members[member]
        contact = (senses.objects if objects else senses.entities).get(identity)
        if contact is None:
            continue
        members.add(member)
        key = (contact.visual, -member.int)
        if best_key is None or key > best_key:
            selected, best_key = contact, key
    return ComposedContact(selected, frozenset(members)) if selected is not None else None


def _before_contact(perception: AudiencePerception, view: SensesSnapshot | None,
                    identity: UUID, holders: Iterable[UUID], *, objects: bool) -> "ComposedContact | None":
    """Read the settled contact and freeze its holders before their first change.

    A composition without a prior view retains the original member-fold behavior.
    """
    if view is None:
        return _composed_contact(perception, identity, holders, objects=objects)
    contact = (view.objects if objects else view.entities).get(identity)
    return ComposedContact(contact, frozenset(holders)) if contact is not None else None


def _merged_light(rows: list[PerceivedLightSource]) -> PerceivedLightSource:
    """The first member's row with the first anchors any member discloses."""
    first = rows[0]
    if len(rows) == 1:
        return first
    entity = next((row.anchor_entity_uuid for row in rows if row.anchor_entity_uuid), None)
    item = next((row.anchor_item_uuid for row in rows if row.anchor_item_uuid), None)
    if entity == first.anchor_entity_uuid and item == first.anchor_item_uuid:
        return first
    return first.model_copy(update={"anchor_entity_uuid": entity, "anchor_item_uuid": item})


def _holders(perception: AudiencePerception) -> tuple[dict[UUID, set[UUID]], dict[UUID, set[UUID]], dict[UUID, set[UUID]]]:
    """Which members hold each entity contact, object contact and effect row."""
    entities: dict[UUID, set[UUID]] = {}
    objects: dict[UUID, set[UUID]] = {}
    effects: dict[UUID, set[UUID]] = {}
    for member, senses in perception.members.items():
        for identity in senses.entities:
            entities.setdefault(identity, set()).add(member)
        for identity in senses.objects:
            objects.setdefault(identity, set()).add(member)
        for identity in senses.spatial_effects:
            effects.setdefault(identity, set()).add(member)
    return entities, objects, effects


def composed_view(perception: AudiencePerception, observer_uuid: UUID) -> SensesSnapshot | None:
    """The seat's composed view of its members' snapshots (plan §3.1, §3.2), a function of those snapshots alone.

    Each visible cell shows the observation of the member seeing it in the brightest light (ties: the smaller
    uuid); each contact, its visual holder's (ties: the smaller uuid); each effect, its members' visible parts
    (`_composed_effect`); each light source, its newest rows. The view keeps no seen cells and no path flag (the
    client folds seen; a settlement's `paths_dirty` travels on its change); the scalar capabilities stay the stream observer's (the first member's before it perceives). It grants no actor
    additional senses or actions. `apply_settlement` keeps it incrementally.
    """
    if not perception.members:
        return None
    members = perception.members
    anchor = members.get(observer_uuid) or next(iter(members.values()))
    visible, light, hazards = _composed_view_cells(perception)
    entity_holders, object_holders, effect_holders = _holders(perception)
    entities = {identity: composed.contact for identity, owners in entity_holders.items()
                if (composed := _composed_contact(perception, identity, owners, objects=False)) is not None}
    objects = {identity: composed.contact for identity, owners in object_holders.items()
               if (composed := _composed_contact(perception, identity, owners, objects=True)) is not None}
    effects = {identity: composed.effect for identity, owners in effect_holders.items()
               if (composed := _composed_effect(perception, identity, owners)) is not None}
    names = {identity for senses in members.values() for identity in (*senses.light_sources, *senses.light_source_removals)}
    lights, removals = update_light_sources(perception, names, {}, {})
    return replace(anchor, light_sources=lights, light_source_removals=removals, visible=visible,
        seen=(), paths_dirty=False, entities=entities, objects=objects,
        effective_light_levels=light, hazardous_cells=hazards, spatial_effects=effects)


@dataclass(slots=True)
class AudienceCellPlane:
    """Existing member/composed arrays for one explicit Z plane."""

    # Every member's cells as layers over one window that only grows: members in
    # uuid order; seen, light and hazard per cell (the composition's working arrays).
    window: Box | None = None
    seen: np.ndarray = field(default_factory=lambda: np.zeros((0, 0, 0), dtype=bool))
    lights: np.ndarray = field(default_factory=lambda: np.zeros((0, 0, 0), dtype=np.uint8))
    hazards: np.ndarray = field(default_factory=lambda: np.zeros((0, 0, 0), dtype=np.uint8))
    # The view's cells over the same window: their composition, kept as each fold changes it.
    shown: np.ndarray = field(default_factory=lambda: np.zeros((0, 0), dtype=bool))
    shown_light: np.ndarray = field(default_factory=lambda: np.zeros((0, 0), dtype=np.uint8))
    shown_hazard: np.ndarray = field(default_factory=lambda: np.zeros((0, 0), dtype=np.uint8))
    shown_owner: np.ndarray = field(default_factory=lambda: np.zeros((0, 0), dtype=np.uint16))


@dataclass(slots=True)
class AudienceComposition:
    """One seat's composition: its members' snapshots, the composed view and the indexes that keep it."""

    perception: AudiencePerception = field(default_factory=AudiencePerception)
    view: SensesSnapshot | None = None
    order: tuple[UUID, ...] = ()
    planes: dict[int, AudienceCellPlane] = field(default_factory=dict)
    # The members holding each entity contact, object contact and effect row.
    entity_members: dict[UUID, set[UUID]] = field(default_factory=dict)
    object_members: dict[UUID, set[UUID]] = field(default_factory=dict)
    effect_members: dict[UUID, set[UUID]] = field(default_factory=dict)


def _membership(index: dict, key, identity: UUID, present: bool) -> None:
    if present:
        index.setdefault(key, set()).add(identity)
    elif (members := index.get(key)) is not None:
        members.discard(identity)
        if not members:
            del index[key]


@dataclass(frozen=True, slots=True)
class ComposedContact:
    """A contact as the seat perceives it, and the members holding it."""

    contact: PerceivedContact
    members: frozenset[UUID]


@dataclass(frozen=True, slots=True)
class ComposedEffect:
    """An effect as the seat perceives it (its visible part, with its native duration and revision), and the
    members perceiving it."""

    effect: PerceivedSpatialEffect
    members: frozenset[UUID]


Position = WorldPosition


@dataclass(frozen=True, slots=True)
class ComposedChange:
    """One settlement's change of a seat's composed view: the composed before and after of every record it
    changed (None: absent), the cells, and which anchor scalars changed. Built from `apply_settlement`'s locals.

    `retired` are the cells that left a member's own effect row in the settlement: that member saw the effect
    leave them (a row loses a cell only when its member observes the cell again).
    """

    initial: bool
    visible_added: tuple[PlaneMask, ...]
    visible_removed: tuple[PlaneMask, ...]
    light_changed: tuple[PlaneValues, ...]
    hazards_changed: tuple[PlaneValues, ...]
    entities: Mapping[UUID, tuple[ComposedContact | None, ComposedContact | None]]
    objects: Mapping[UUID, tuple[ComposedContact | None, ComposedContact | None]]
    effects: Mapping[UUID, tuple[ComposedEffect | None, ComposedEffect | None]]
    retired: Mapping[UUID, frozenset[Position]]
    lights: Mapping[UUID, tuple[PerceivedLightSource | None, PerceivedLightSource | None]]
    position_changed: bool
    passive_perception_changed: bool
    sense_modes_changed: bool
    visual_access_changed: bool
    paths_dirty: bool


def _cells_change(before: SensesSnapshot | None, after: SensesSnapshot
                  ) -> tuple[tuple[PlaneMask, ...], tuple[PlaneMask, ...], tuple[PlaneValues, ...], tuple[PlaneValues, ...]]:
    if (before is not None and before.visible is after.visible and before.effective_light_levels
            is after.effective_light_levels and before.hazardous_cells is after.hazardous_cells):
        return (), (), (), ()
    added, removed, lights, hazards = [], [], [], []
    held = before.visible if before is not None else ()
    for z in sorted({plane.z for plane in (*held, *after.visible)}):
        old_mask, new_mask = mask_on_plane(held, z), mask_on_plane(after.visible, z)
        box = union_box(mask_box(old_mask), mask_box(new_mask))
        if box is None:
            continue
        old, (old_light, old_hazard) = cell_layers(old_mask,
            (values_on_plane(before.effective_light_levels, z), values_on_plane(before.hazardous_cells, z))
            if before is not None else (EMPTY_VALUES, EMPTY_VALUES), box)
        new, (new_light, new_hazard) = cell_layers(new_mask,
            (values_on_plane(after.effective_light_levels, z), values_on_plane(after.hazardous_cells, z)), box)
        add, remove = pack_mask(box[0], box[1], new & ~old), pack_mask(box[0], box[1], old & ~new)
        light = pack_values(box[0], box[1], new & (~old | (old_light != new_light)), new_light)
        hazard = pack_values(box[0], box[1], new & (~old | (old_hazard != new_hazard)), new_hazard)
        if add.width: added.append(PlaneMask(z, add))
        if remove.width: removed.append(PlaneMask(z, remove))
        if light.cells.width: lights.append(PlaneValues(z, light))
        if hazard.cells.width: hazards.append(PlaneValues(z, hazard))
    return tuple(added), tuple(removed), tuple(lights), tuple(hazards)


def apply_settlement(current: AudienceComposition, audience: PlayerAudience, observer_uuid: UUID,
                     events: Sequence[SensoryDelta], *, removed: Sequence[UUID] = ()) -> ComposedChange:
    """Fold one settlement's member observations (`events`, in order) into an exclusively owned composition and
    return the change of the composed view (plan §3.1): one composition per settlement, never member by member.

    Each member's snapshot advances by the shared native reducer and its cell layer over the cells it changed;
    the records its observation names (and its effect rows on cells its sight changed) are composed again once,
    from the members' snapshots after the settlement, so the view always equals `composed_view`.
    """
    perception = current.perception
    before_view = current.view
    entity_names: dict[UUID, ComposedContact | None] = {}
    object_names: dict[UUID, ComposedContact | None] = {}
    effect_names: dict[UUID, ComposedEffect | None] = {}
    light_names: set[UUID] = set()
    reset_lights: set[UUID] = set()
    retired: dict[UUID, set[Position]] = {}
    cell_updates: dict[UUID, dict[int, Box]] = {}
    rerank: set[int] = set()
    restack = False
    initial = any(event.initial for event in events)
    for observer in removed:
        member = perception.members.get(observer)
        if member is None:
            continue
        for identity in member.entities.keys() - entity_names.keys():
            entity_names[identity] = _before_contact(perception, before_view, identity,
                current.entity_members.get(identity, ()), objects=False)
        for identity in member.objects.keys() - object_names.keys():
            object_names[identity] = _before_contact(perception, before_view, identity,
                current.object_members.get(identity, ()), objects=True)
        for identity in member.spatial_effects.keys() - effect_names.keys():
            effect_names[identity] = _composed_effect(perception, identity, current.effect_members.get(identity, ()))
        light_names.update(member.light_sources)
        light_names.update(member.light_source_removals)
        for identities, index in ((member.entities, current.entity_members), (member.objects, current.object_members),
                                  (member.spatial_effects, current.effect_members)):
            for identity in identities:
                _membership(index, identity, observer, False)
        del perception.members[observer]
        restack = True
    for event in events:
        if not audience.observes(event.observer_uuid):
            raise ValueError("Sensory observation does not belong to this audience")
        observer = event.observer_uuid
        before = perception.members.get(observer)
        restack |= before is None or observer not in current.order
        if event.initial and before is not None:
            reset_lights.update(before.light_sources, before.light_source_removals)
        prepared = prepare_sensory_delta(observer, before, event)
        added, lost = event.visible_cells_added, event.visible_cells_removed
        # The box of the cells this observation can change for its own member, and so in the view.
        cells = {}
        for masks in (added, lost, before.visible if event.initial and before is not None else ()):
            for plane in masks:
                box = union_box(cells.get(plane.z), mask_box(plane.cells))
                if box is not None:
                    cells[plane.z] = box
        for values in (event.effective_light_levels_changed, event.hazardous_cells_changed):
            for plane in values:
                box = union_box(cells.get(plane.z), mask_box(plane.values.cells))
                if box is not None:
                    cells[plane.z] = box
        entities = {*event.entity_contacts_changed, *event.entity_contacts_removed}
        objects = {*event.object_contacts_changed, *event.object_contacts_removed}
        effects = {*event.spatial_effects_changed, *event.spatial_effects_removed}
        if before is not None:
            if event.initial:
                entities.update(before.entities)
                objects.update(before.objects)
                # A full refresh can repeat current contacts. Only a changed
                # member contribution requires recomposing the seat's contact.
                if before_view is not None:
                    entities = {identity for identity in entities
                        if before.entities.get(identity) != event.entity_contacts_changed.get(identity)}
                    objects = {identity for identity in objects
                        if before.objects.get(identity) != event.object_contacts_changed.get(identity)}
                effects.update(before.spatial_effects)
            elif added or lost:
                # A member's changed sight changes its rows' visible parts on those cells.
                sight = union_planes(added, lost)
                effects.update(identity for identity, row in before.spatial_effects.items()
                               if any(cell_in(sight, position) for position in row.positions))
        # A first touch still has its previous holder index: only members naming this identity change it.
        # The prior view already stores the selected contact; freeze its holders before the fold mutates them.
        for identity in entities - entity_names.keys():
            entity_names[identity] = _before_contact(perception, before_view, identity,
                current.entity_members.get(identity, ()), objects=False)
        for identity in objects - object_names.keys():
            object_names[identity] = _before_contact(perception, before_view, identity,
                current.object_members.get(identity, ()), objects=True)
        for identity in effects - effect_names.keys():
            effect_names[identity] = _composed_effect(perception, identity, current.effect_members.get(identity, ()))
        prior = {identity: before.spatial_effects.get(identity) for identity in effects} if before is not None else {}

        member = apply_current_senses(before, event, prepared)
        perception.members[observer] = member
        for identity in entities:
            _membership(current.entity_members, identity, observer, identity in member.entities)
        for identity in objects:
            _membership(current.object_members, identity, observer, identity in member.objects)
        for identity in effects:
            _membership(current.effect_members, identity, observer, identity in member.spatial_effects)
            row = prior.get(identity)
            if row is not None:
                now = member.spatial_effects.get(identity)
                gone = set(row.positions).difference(now.positions if now is not None else ())
                if gone:
                    retired.setdefault(identity, set()).update(gone)
        light_names.update(event.light_sources_changed, event.light_sources_removed)
        if current.view is None:
            current.view = replace(member, visible=(), seen=(), paths_dirty=False, entities={}, objects={},
                effective_light_levels=(), hazardous_cells=(), spatial_effects={},
                light_sources={}, light_source_removals={})
        if not restack and cells:
            pending = cell_updates.setdefault(observer, {})
            for z, box in cells.items():
                pending[z] = union_box(pending.get(z), box)
            if event.initial or added or lost or event.effective_light_levels_changed:
                rerank.update(cells)

    # A settlement publishes only its final view. Membership changes rebuild
    # once from final snapshots; otherwise keep the existing rows and windows.
    if restack:
        changed_planes = set(current.planes)
        _restack(current)
        changed_planes.update(current.planes)
    else:
        changed_planes = _settle_member_cells(current, cell_updates, rerank)
    if changed_planes:
        _packed_view(current, changed_planes)
    view = current.view
    assert view is not None
    entities_after, objects_after, effects_after = dict(view.entities), dict(view.objects), dict(view.spatial_effects)
    entity_changes: dict[UUID, tuple[ComposedContact | None, ComposedContact | None]] = {}
    object_changes: dict[UUID, tuple[ComposedContact | None, ComposedContact | None]] = {}
    effect_changes: dict[UUID, tuple[ComposedEffect | None, ComposedEffect | None]] = {}
    for names, index, destination, changes, objects_kind in (
            (entity_names, current.entity_members, entities_after, entity_changes, False),
            (object_names, current.object_members, objects_after, object_changes, True)):
        for identity in sorted(names, key=str):
            after = _composed_contact(perception, identity, index.get(identity, ()), objects=objects_kind)
            if after is None:
                destination.pop(identity, None)
            else:
                destination[identity] = after.contact
            if after != names[identity]:
                changes[identity] = names[identity], after
    for identity in sorted(effect_names, key=str):
        after_effect = _composed_effect(perception, identity, current.effect_members.get(identity, ()))
        if after_effect is None:
            effects_after.pop(identity, None)
        else:
            effects_after[identity] = after_effect.effect
        if after_effect != effect_names[identity]:
            effect_changes[identity] = effect_names[identity], after_effect
    if initial:
        initial_lights = {identity for senses in perception.members.values()
                          for identity in (*senses.light_sources, *senses.light_source_removals)}
        initial_lights.update(view.light_sources)
        # Preserve the original sweep's coverage, including removal revisions;
        # unchanged members do not require the same source to be merged again.
        light_names.update(initial_lights if before_view is None else initial_lights & reset_lights)
    lights, removals = (update_light_sources(perception, light_names, view.light_sources, view.light_source_removals)
                        if light_names else (view.light_sources, view.light_source_removals))
    light_changes = {identity: (held, lights.get(identity)) for identity in sorted(light_names, key=str)
                     if (held := view.light_sources.get(identity)) != lights.get(identity)}
    anchor = perception.members.get(observer_uuid) or next(iter(perception.members.values()), view)
    current.view = replace(view, entities=entities_after, objects=objects_after, spatial_effects=effects_after,
        light_sources=lights, light_source_removals=removals,
        position=anchor.position, passive_perception=anchor.passive_perception,
        sense_modes_key=anchor.sense_modes_key, sense_modes=anchor.sense_modes,
        visual_access=anchor.visual_access)
    after_view = current.view
    added_cells, removed_cells, light_values, hazard_values = _cells_change(before_view, after_view)
    entered = before_view is None
    return ComposedChange(initial=entered, visible_added=added_cells, visible_removed=removed_cells,
        light_changed=light_values, hazards_changed=hazard_values,
        entities=entity_changes, objects=object_changes, effects=effect_changes,
        retired={identity: frozenset(cells) for identity, cells in retired.items()}, lights=light_changes,
        position_changed=entered or before_view.position != after_view.position,
        passive_perception_changed=entered or before_view.passive_perception != after_view.passive_perception,
        sense_modes_changed=entered or before_view.sense_modes_key != after_view.sense_modes_key,
        visual_access_changed=entered or before_view.visual_access != after_view.visual_access,
        paths_dirty=any(event.paths_dirty for event in events))


def depart_contact(current: AudienceComposition, identity: UUID) -> None:
    """A witnessed terminal departure ends the entity's contact for every member and in the view: the departed
    entity is no member's contact (as the capture fold's terminal release), so no composition shows it again."""
    for senses in current.perception.members.values():
        senses.entities.pop(identity, None)
    current.entity_members.pop(identity, None)
    if current.view is not None:
        current.view.entities.pop(identity, None)



@dataclass(frozen=True, slots=True)
class SeatAssignment:
    """Private assignment using existing authored roster/member addresses."""

    seat_id: str
    controlled: tuple[tuple[str, str], ...]
    observers: tuple[tuple[str, str], ...] | None = None


def audience_light_revisions(compositions: tuple[AudienceComposition, ...]) -> tuple[set[UUID], set[UUID]]:
    """Emitter rows and removal revisions held by member snapshots and composed views."""
    held: set[UUID] = set()
    removed: set[UUID] = set()
    for composition in compositions:
        snapshots = (*composition.perception.members.values(), *((composition.view,) if composition.view else ()))
        for senses in snapshots:
            held.update(senses.light_sources)
            removed.update(senses.light_source_removals)
    return held, removed


def prune_audience_light_revisions(compositions: tuple[AudienceComposition, ...], retired: frozenset[UUID]) -> None:
    """Release globally settled removal markers from the seat-owned snapshots."""
    for composition in compositions:
        snapshots = (*composition.perception.members.values(), *((composition.view,) if composition.view else ()))
        for senses in snapshots:
            for identity in retired:
                senses.light_source_removals.pop(identity, None)
