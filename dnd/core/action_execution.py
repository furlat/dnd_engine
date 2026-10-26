"""Authoritative movement outcomes shared by action and log consumers."""

from enum import Enum
from dnd.types.world import MovementProvocationPolicy as MovementProvocationPolicy


class MovementTerminationReason(str, Enum):
    """Reason an authoritative voluntary movement path ended."""

    COMPLETED = "completed"
    COLLISION = "collision"
    INSUFFICIENT_MOVEMENT = "insufficient_movement"
    STEP_CANCELED = "step_canceled"
    INCAPACITATED = "incapacitated"
    DEAD = "dead"
    # Historical log value; no controller guard produces it during play.
    SUBJECTIVE_REVALIDATION = "subjective_revalidation"
    POSITION_DIVERGED = "position_diverged"
    INVALID_PATH = "invalid_path"
    ACTION_DENIED = "action_denied"
    INVALID_COST = "invalid_cost"
