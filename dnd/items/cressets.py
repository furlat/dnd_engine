"""A cresset composes one exact removable torch and its accepted floor receiver."""

from dnd.types.position import WorldPosition
from uuid import UUID

from pydantic import Field, PrivateAttr

from dnd.blocks.base_item import BaseItem, PreparedItemRetirement
from dnd.core.base_block import BaseBlock
from dnd.core.base_conditions import BaseCondition, Duration
from dnd.core.condition_types import ConditionCategory, DurationType
from dnd.core.events import Event, EventPhase, EventQueue, ItemDestructionEvent
from dnd.core.gridmap import get_map
from dnd.core.item_types import ItemIntegrity
from dnd.items.torches import Torch, WallTorch


class CressetTorch(BaseCondition):
    """Lifecycle composition; presence and light remain owned by the actual torch."""

    creates = (Torch,)
    name: str = "Installed cresset torch"
    condition_category: ConditionCategory = ConditionCategory.INTERNAL
    requires_intact_item: bool = False
    duration: Duration = Field(default_factory=lambda: Duration(duration=None, duration_type=DurationType.PERMANENT))
    torch_uuid: UUID
    receiving_floor: WorldPosition
    _fixture_retirement: PreparedItemRetirement | None = PrivateAttr(default=None)

    def _torch(self) -> WallTorch | None:
        item = BaseBlock.get(self.torch_uuid)
        return item if isinstance(item, WallTorch) else None

    def _holder(self) -> BaseItem | None:
        item = BaseBlock.get(self.target_entity_uuid) if self.target_entity_uuid is not None else None
        return item if isinstance(item, BaseItem) else None

    def snapshot_item_visual_variant(self) -> str | None:
        holder = self._holder()
        if holder is None or not holder.is_active:
            return None
        torch = self._torch()
        if torch is None or not torch.is_active or get_map().get_object_position(torch.uuid) != self.receiving_floor:
            return "empty"
        return "holding_lit" if torch.is_lit else "holding_unlit"

    def _apply(self, event: Event):
        holder, torch = self._holder(), self._torch()
        if (holder is None or torch is None or get_map().get_tile(*self.receiving_floor) is None
                or any(get_map().get_object_position(item.uuid) not in (None, self.receiving_floor)
                    for item in (holder, torch))):
            return [], [], [], [], event.cancel(status_message="A cresset needs its placed torch and receiving floor")
        return [], [], [], [], event.phase_to(EventPhase.EFFECT)

    def on_owner_placement_committed(self, event: Event) -> None:
        holder, torch = self._holder(), self._torch()
        if holder is None or holder.integrity is not ItemIntegrity.DESTROYED or torch is None:
            return
        cause = EventQueue.get_event_by_uuid(event.parent_event) if event.parent_event is not None else None
        if not isinstance(cause, ItemDestructionEvent) or cause.item_uuid != holder.uuid:
            raise RuntimeError("Cresset drop requires its accepted holder destruction")
        released = torch.release_torch(position=self.receiving_floor, parent_event=cause, destroyed_holder=cause)
        if released is None:
            raise RuntimeError("Cresset torch changed during committed drop admission")

    def prepare_removal_state(self, event: Event) -> Event:
        """Retiring the assembly admits exact fixture cleanup before committing."""
        torch = self._torch()
        if torch is not None:
            self._fixture_retirement = torch.prepare_retirement(event)
            if self._fixture_retirement is None:
                return event.cancel(status_message="Installed torch retirement was refused")
        return event

    def validate_prepared_removal(self) -> bool:
        prepared = self._fixture_retirement
        return prepared is None or (BaseBlock.get(prepared.item.uuid) is prepared.item
            and all(get_map().get_object_placement(item.uuid) == previous
                for item, previous, _ in prepared.floor_removals)
            and BaseBlock.validate_prepared_condition_removals(prepared.conditions.entries))

    def cancel_prepared_removal(self, reason: str) -> None:
        prepared = self._fixture_retirement
        if prepared is not None:
            prepared.item.cancel_retirement(prepared)
            self._fixture_retirement = None

    def _release_owned_runtime_state(self, *, parent_event: Event | None = None) -> None:
        prepared = self._fixture_retirement
        if prepared is not None:
            prepared.item.commit_retirement(prepared)
            self._fixture_retirement = None
