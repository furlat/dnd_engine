"""Reference consumers retain one batch while still rejecting gaps and duplicates."""
from uuid import uuid4

import pytest

from dnd.core.combat_log import CombatLogEntryType, EmptyLogData
from dnd.player.facts import CombatLogAppend, PlayerLogEntry, PlayerState, PlayerUpdate, PlayerWorld
from dnd.player.reduction import reduce_operation


def packet(state, indices):
    entry = PlayerLogEntry(entry_type=CombatLogEntryType.ACTION, source_name='', source_uuid='',
        target_name=None, target_uuid=None, compact='message', verbose='message', detailed='message',
        data=EmptyLogData(), success=None)
    return PlayerUpdate(generation=state.generation, observer_uuid=state.observer_uuid, lineages=(),
        hud=None, content_additions=(), combat_log_appends=tuple(CombatLogAppend(
            generation=state.generation, observer_uuid=state.observer_uuid,
            encounter_log_index=index, operation_end_cursor=state.reducer_cursor, entry=entry)
            for index in indices))


def test_reference_fold_keeps_latest_batch_and_rejects_history_gaps():
    state = PlayerState(generation=uuid4(), observer_uuid=uuid4(), world=PlayerWorld(
        battlefield_id='test', battlefield_name='Test', bounds=(0, 0, 2, 2), width=2, height=2))
    for start in range(0, 200, 2):
        previous = state
        update = packet(state, (start, start + 1))
        state = reduce_operation(state, update)
        assert state.combat_log_appends == update.combat_log_appends
        assert state.next_log_index == start + 2
        assert previous.next_log_index == start
    for bad_indices in ((199,), (201,), (200, 202)):
        with pytest.raises(ValueError, match='out of order'):
            reduce_operation(state, packet(state, bad_indices))
    state = reduce_operation(state, packet(state, ()))
    assert state.combat_log_appends == ()
    assert state.next_log_index == 200
    state = reduce_operation(state, packet(state, (200,)))
    assert state.next_log_index == 201
