"""An existing chest body follows one exact false-back door's real state."""

from uuid import UUID

from pydantic import Field, PrivateAttr

from dnd.blocks.base_item import BaseItem, PreparedItemRetirement
from dnd.core.base_block import BaseBlock
from dnd.core.base_conditions import BaseCondition, Duration
from dnd.core.condition_types import ConditionCategory, DurationType
from dnd.core.events import Event, EventHandler, EventPhase, EventType, SpatialChangeEvent, Trigger
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemLocation
from dnd.items.environment import DirectionalDoor
from dnd.items.environment_interactables import StorageChest
from dnd.types.physical_access import ContactPassage


class CabinetPassage(BaseCondition):
    """Private assembly references; lid, back, and actuators retain their owners."""

    name: str = "Cabinet false back"
    condition_category: ConditionCategory = ConditionCategory.INTERNAL
    requires_intact_item: bool = False
    duration: Duration = Field(default_factory=lambda: Duration(duration=None, duration_type=DurationType.PERMANENT))
    back_uuid: UUID
    actuator_uuids: tuple[UUID, ...]
    front_required: bool = False
    closed_look: str = "white_mermaid"
    passage_look: str = "white_mermaid_secret_open"
    removed_look: str | None = None
    _retirements: list[PreparedItemRetirement] = PrivateAttr(default_factory=list)

    def _body(self) -> StorageChest | None:
        body = BaseBlock.get(self.target_entity_uuid) if self.target_entity_uuid is not None else None
        return body if isinstance(body, StorageChest) else None

    def _back(self) -> DirectionalDoor | None:
        back = BaseBlock.get(self.back_uuid)
        return back if isinstance(back, DirectionalDoor) else None

    def _back_removed(self, body: StorageChest, back: DirectionalDoor | None) -> bool:
        return (back is None or not back.is_active
            or (get_map().get_object_placement(body.uuid) is not None
                and get_map().get_object_placement(back.uuid) is None))

    def snapshot_item_visual_variant(self) -> str | None:
        body, back = self._body(), self._back()
        if body is None or not body.is_active:
            return None
        if self._back_removed(body, back):
            return self.removed_look or self.passage_look
        return self.passage_look if back.is_open else self.closed_look

    def _apply(self, event: Event):
        body, back = self._body(), self._back()
        if body is None or back is None:
            return [], [], [], [], event.cancel(status_message="Cabinet needs its body and back")
        handlers = [EventHandler(name="Occupied cabinet stays open", source_entity_uuid=body.uuid,
            trigger_conditions=[Trigger(event_type=EventType.SPATIAL_OBJECT_CHANGED, event_phase=phase,
                event_source_entity_uuid=back.uuid)], event_processor=self._admit_back)
            for phase in (EventPhase.DECLARATION, EventPhase.EXECUTION)]
        handlers.append(EventHandler(name="Cabinet passage follows its back", source_entity_uuid=body.uuid,
            trigger_conditions=[Trigger(event_type=EventType.SPATIAL_OBJECT_CHANGED, event_phase=EventPhase.EFFECT,
                event_source_entity_uuid=back.uuid)], event_processor=self._back_changed))
        for handler in handlers:
            body.add_event_handler(handler)
        return [], [handler.uuid for handler in handlers], [], [], event.phase_to(EventPhase.EFFECT)

    def _admit_back(self, event: SpatialChangeEvent, source_entity_uuid: UUID) -> Event:
        back = self._back()
        if (back is not None and back.is_active and event.object_is_open is False
                and not back.closure_is_clear()):
            return event.cancel(status_message="Cabinet passage is occupied")
        return event

    def _synchronize(self, event: Event) -> None:
        # Component retirement is already committing the whole body removal.
        if any(token.committed for token in self._retirements):
            return
        body, back = self._body(), self._back()
        if body is None or not body.is_active:
            return
        opened = (not self.front_required or body.is_open) and (self._back_removed(body, back) or back.is_open)
        previous = body.to_item_presentation_state()
        removed = ((0, 0, 0),) if opened else ()
        physical_change = (body.blocks_movement == opened or body.blocks_optics_field == opened
            or body.blocks_propagation_field == opened or body.removed_local_bands != removed)
        body.blocks_movement = body.blocks_optics_field = body.blocks_propagation_field = not opened
        body.removed_local_bands = removed
        body.contact_passage = (ContactPassage.CLEAR if opened else
            ContactPassage.HAND_AND_LIGHT_WEAPONS if body.is_open else ContactPassage.BLOCKED)
        if physical_change and get_map().get_object_placement(body.uuid) is not None:
            get_map().refresh_object_state(previous, body.to_item_presentation_state(), parent_event=event.uuid)

    def owner_open_error(self, opened: bool) -> str | None:
        if not self.front_required:
            return None
        body, back = self._body(), self._back()
        grid = get_map()
        if not opened and body is not None and body.position is not None and grid.get_entities_at(body.position):
            return "Wardrobe passage is occupied"
        if not opened and back is not None and not back.closure_is_clear():
            return "Wardrobe passage is occupied"
        return None

    def on_owner_open_changed(self, event: Event) -> None:
        if self.front_required:
            self._synchronize(event)

    def on_owner_placement_committed(self, event: Event) -> None:
        body, back = self._body(), self._back()
        if body is not None and not body.is_active and back is not None and back.is_active:
            back.destroy(parent_event=event)
        self._synchronize(event)

    def _back_changed(self, event: Event, source_entity_uuid: UUID) -> Event:
        self._synchronize(event)
        body = self._body()
        if body is not None and body.is_active and get_map().get_object_placement(body.uuid) is not None:
            body.publish_location_state(ItemLocation.FLOOR, parent_event=event)
        return event

    def prepare_removal_state(self, event: Event) -> Event:
        for identity in (self.back_uuid, *self.actuator_uuids):
            item = BaseBlock.get(identity)
            if isinstance(item, BaseItem):
                prepared = item.prepare_retirement(event)
                if prepared is None:
                    self.cancel_prepared_removal("Cabinet component retirement was refused")
                    return event.cancel(status_message="Cabinet component retirement was refused")
                self._retirements.append(prepared)
        return event

    def validate_prepared_removal(self) -> bool:
        return all(BaseBlock.get(token.item.uuid) is token.item
            and all(get_map().get_object_placement(item.uuid) == previous
                for item, previous, _ in token.floor_removals)
            and BaseBlock.validate_prepared_condition_removals(token.conditions.entries) for token in self._retirements)

    def cancel_prepared_removal(self, reason: str) -> None:
        for token in self._retirements:
            token.item.cancel_retirement(token)
        self._retirements.clear()

    def _release_owned_runtime_state(self, *, parent_event: Event | None = None) -> None:
        errors: list[BaseException] = []
        for token in self._retirements:
            try:
                token.item.commit_retirement(token)
            except BaseException as error:
                errors.append(error)
        self._retirements.clear()
        if errors:
            raise BaseExceptionGroup("Cabinet component retirement publication failed", errors)
