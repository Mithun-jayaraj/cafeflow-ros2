"""Non-blocking confirmation and timeout manager for CaféFlow."""

from typing import Callable, Optional, Tuple

from rclpy.callback_groups import CallbackGroup
from rclpy.node import Node

from .config_loader import RestaurantConfig

ConfirmResultCallback = Callable[[bool, str], None]


class ConfirmationManager:
    """Manages kitchen and table confirmation windows with configurable timeouts."""

    def __init__(
        self,
        node: Node,
        config: RestaurantConfig,
        callback_group: CallbackGroup,
    ) -> None:
        self._node = node
        self._config = config
        self._cb_group = callback_group

        self._waiting = False
        self._expected_location = ''
        self._expected_order_id = ''
        self._on_result: Optional[ConfirmResultCallback] = None
        self._timer = None

    def is_waiting(self) -> bool:
        """Return True if awaiting confirmation at kitchen or a table."""
        return self._waiting

    def active_context(self) -> Tuple[str, str]:
        """Return (expected_location, expected_order_id)."""
        return self._expected_location, self._expected_order_id

    def start_wait(
        self,
        location: str,
        order_id: str,
        timeout_sec: float,
        on_result: ConfirmResultCallback,
    ) -> None:
        """Start an asynchronous confirmation window."""
        self.cancel_wait()
        self._waiting = True
        self._expected_location = location.strip().lower()
        self._expected_order_id = order_id.strip()
        self._on_result = on_result
        self._timer = self._node.create_timer(
            max(0.2, float(timeout_sec)),
            self._on_timeout,
            callback_group=self._cb_group,
        )

    def submit_confirmation(
        self,
        location: str = '',
        order_id: str = '',
        confirmed: bool = True,
    ) -> Tuple[bool, str]:
        """Process an incoming confirmation or rejection."""
        if not self._waiting:
            return False, 'Robot is not currently waiting for confirmation.'

        norm_loc = self._normalize_location(location)
        if norm_loc and norm_loc != self._expected_location:
            return (
                False,
                f'Location mismatch: waiting at "{self._expected_location}", got "{norm_loc}".',
            )

        if order_id.strip() and self._expected_order_id and order_id.strip() != self._expected_order_id:
            return (
                False,
                f'Order mismatch: waiting for "{self._expected_order_id}", got "{order_id.strip()}".',
            )

        cb = self._on_result
        loc = self._expected_location
        self.cancel_wait()
        msg = f'{"Confirmed" if confirmed else "Rejected"} at {loc}'
        if cb is not None:
            cb(confirmed, msg)
        return True, msg

    def cancel_wait(self) -> None:
        """Cancel any active confirmation wait without firing callbacks."""
        self._waiting = False
        self._expected_location = ''
        self._expected_order_id = ''
        self._on_result = None
        if self._timer is not None:
            self._timer.cancel()
            self._node.destroy_timer(self._timer)
            self._timer = None

    def _on_timeout(self) -> None:
        if not self._waiting:
            return
        cb = self._on_result
        loc = self._expected_location
        self.cancel_wait()
        if cb is not None:
            cb(False, f'Confirmation timeout at {loc}')

    def _normalize_location(self, raw_loc: str) -> str:
        cleaned = raw_loc.strip().lower()
        if not cleaned:
            return ''
        if cleaned == 'kitchen':
            return 'kitchen'
        norm_table = self._config.normalize_table_id(cleaned)
        return norm_table if norm_table else cleaned
