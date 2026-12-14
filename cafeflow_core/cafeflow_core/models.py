"""Domain models, state enums, and transition validation for CaféFlow."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Set


class OrderState(str, Enum):
    """Lifecycle states for an individual table order."""

    PENDING = 'PENDING'
    IN_PROGRESS = 'IN_PROGRESS'
    DELIVERED = 'DELIVERED'
    SKIPPED = 'SKIPPED'
    CANCELLED = 'CANCELLED'
    FAILED = 'FAILED'


TERMINAL_ORDER_STATES: Set[OrderState] = {
    OrderState.DELIVERED,
    OrderState.SKIPPED,
    OrderState.CANCELLED,
    OrderState.FAILED,
}

VALID_ORDER_TRANSITIONS: Dict[OrderState, Set[OrderState]] = {
    OrderState.PENDING: {OrderState.IN_PROGRESS, OrderState.CANCELLED, OrderState.FAILED},
    OrderState.IN_PROGRESS: {
        OrderState.DELIVERED,
        OrderState.SKIPPED,
        OrderState.CANCELLED,
        OrderState.FAILED,
    },
    OrderState.DELIVERED: set(),
    OrderState.SKIPPED: set(),
    OrderState.CANCELLED: set(),
    OrderState.FAILED: set(),
}


class RobotState(str, Enum):
    """Finite state machine states for the CaféFlow delivery robot."""

    IDLE = 'IDLE'
    NAVIGATING_TO_KITCHEN = 'NAVIGATING_TO_KITCHEN'
    WAITING_FOR_KITCHEN_CONFIRMATION = 'WAITING_FOR_KITCHEN_CONFIRMATION'
    NAVIGATING_TO_TABLE = 'NAVIGATING_TO_TABLE'
    WAITING_FOR_TABLE_CONFIRMATION = 'WAITING_FOR_TABLE_CONFIRMATION'
    RETURNING_TO_KITCHEN = 'RETURNING_TO_KITCHEN'
    RETURNING_HOME = 'RETURNING_HOME'
    TASK_COMPLETED = 'TASK_COMPLETED'
    TASK_FAILED = 'TASK_FAILED'
    RECOVERY = 'RECOVERY'


VALID_ROBOT_TRANSITIONS: Dict[RobotState, Set[RobotState]] = {
    RobotState.IDLE: {RobotState.NAVIGATING_TO_KITCHEN},
    RobotState.NAVIGATING_TO_KITCHEN: {
        RobotState.WAITING_FOR_KITCHEN_CONFIRMATION,
        RobotState.RETURNING_HOME,
        RobotState.RECOVERY,
        RobotState.TASK_FAILED,
    },
    RobotState.WAITING_FOR_KITCHEN_CONFIRMATION: {
        RobotState.NAVIGATING_TO_TABLE,
        RobotState.RETURNING_HOME,
        RobotState.TASK_FAILED,
    },
    RobotState.NAVIGATING_TO_TABLE: {
        RobotState.WAITING_FOR_TABLE_CONFIRMATION,
        RobotState.NAVIGATING_TO_TABLE,
        RobotState.RETURNING_TO_KITCHEN,
        RobotState.RETURNING_HOME,
        RobotState.RECOVERY,
        RobotState.TASK_FAILED,
    },
    RobotState.WAITING_FOR_TABLE_CONFIRMATION: {
        RobotState.NAVIGATING_TO_TABLE,
        RobotState.RETURNING_TO_KITCHEN,
        RobotState.RETURNING_HOME,
        RobotState.TASK_FAILED,
    },
    RobotState.RETURNING_TO_KITCHEN: {
        RobotState.RETURNING_HOME,
        RobotState.RECOVERY,
        RobotState.TASK_FAILED,
    },
    RobotState.RETURNING_HOME: {
        RobotState.TASK_COMPLETED,
        RobotState.TASK_FAILED,
        RobotState.RECOVERY,
        RobotState.NAVIGATING_TO_KITCHEN,
    },
    RobotState.RECOVERY: {
        RobotState.RETURNING_TO_KITCHEN,
        RobotState.RETURNING_HOME,
        RobotState.TASK_FAILED,
        RobotState.NAVIGATING_TO_TABLE,
    },
    RobotState.TASK_COMPLETED: {RobotState.IDLE, RobotState.NAVIGATING_TO_KITCHEN},
    RobotState.TASK_FAILED: {RobotState.IDLE, RobotState.NAVIGATING_TO_KITCHEN},
}


def utc_iso_now() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


@dataclass
class Order:
    """Represents a single table delivery order."""

    order_id: str
    table_id: str
    status: OrderState = OrderState.PENDING
    picked_up: bool = False
    created_at: str = field(default_factory=utc_iso_now)
    updated_at: str = field(default_factory=utc_iso_now)
    note: str = ''

    def transition_to(self, new_state: OrderState, note: str = '') -> None:
        """Validate and apply an order state transition."""
        if new_state == self.status:
            if note:
                self.note = note
                self.updated_at = utc_iso_now()
            return
        allowed = VALID_ORDER_TRANSITIONS.get(self.status, set())
        if new_state not in allowed:
            raise ValueError(
                f'Invalid order transition {self.order_id}: {self.status.value} -> {new_state.value}'
            )
        self.status = new_state
        self.updated_at = utc_iso_now()
        if note:
            self.note = note

    def is_terminal(self) -> bool:
        """Return True if the order has reached a terminal state."""
        return self.status in TERMINAL_ORDER_STATES
