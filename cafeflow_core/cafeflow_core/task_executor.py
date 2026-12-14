"""Event-driven Finite State Machine orchestrating CaféFlow deliveries."""

import threading
from typing import List, Optional, Tuple

from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.node import Node
from rcl_interfaces.msg import SetParametersResult
from std_msgs.msg import String
from std_srvs.srv import Trigger

from cafeflow_interfaces.srv import CancelOrder, ConfirmAction, GetStatus, SubmitOrder

from .config_loader import RestaurantConfig
from .confirmation_manager import ConfirmationManager
from .models import OrderState, RobotState, VALID_ROBOT_TRANSITIONS
from .navigation_manager import NavigationManager
from .order_manager import OrderManager
from .robot_monitor import RobotMonitor


class CafeFlowManagerNode(Node):
    """Main ROS 2 orchestrator node hosting CaféFlow services, FSM, and monitoring."""

    def __init__(self) -> None:
        super().__init__('cafeflow_manager')

        # Configurable ROS parameters
        self.declare_parameter('locations_file', '')
        self.declare_parameter('confirmation_timeout_sec', 10.0)
        self.declare_parameter('nav_timeout_sec', 90.0)
        self.declare_parameter('require_kitchen_confirmation', True)
        self.declare_parameter('require_table_confirmation', True)
        self.declare_parameter('kitchen_auto_collect_delay_sec', 0.4)
        self.declare_parameter('post_task_idle_delay_sec', 0.5)

        locations_file = self.get_parameter('locations_file').get_parameter_value().string_value
        self._confirmation_timeout_sec = float(
            self.get_parameter('confirmation_timeout_sec').value
        )
        self._nav_timeout_sec = float(self.get_parameter('nav_timeout_sec').value)
        self._require_kitchen_confirmation = bool(
            self.get_parameter('require_kitchen_confirmation').value
        )
        self._require_table_confirmation = bool(
            self.get_parameter('require_table_confirmation').value
        )
        self._kitchen_auto_delay = float(
            self.get_parameter('kitchen_auto_collect_delay_sec').value
        )
        self._post_task_idle_delay = float(
            self.get_parameter('post_task_idle_delay_sec').value
        )

        self.add_on_set_parameters_callback(self._on_parameters_changed)

        self._cb_group = ReentrantCallbackGroup()
        self._lock = threading.RLock()

        self._config = RestaurantConfig(locations_file or None)
        self._orders = OrderManager(self._config)
        self._nav = NavigationManager(
            self, self._config, self._cb_group, nav_timeout_sec=self._nav_timeout_sec
        )
        self._confirm = ConfirmationManager(self, self._config, self._cb_group)
        self._monitor = RobotMonitor(self)

        # FSM runtime state
        self._state = RobotState.IDLE
        self._active_destination = 'home'
        self._active_order_id = ''
        self._active_batch_ids: List[str] = []
        self._queued_order_ids: List[str] = []
        self._batch_had_issue = False
        self._auto_timer = None
        self._idle_timer = None

        # ROS 2 Services
        self.create_service(
            SubmitOrder,
            '/cafeflow/submit_order',
            self._srv_submit_order,
            callback_group=self._cb_group,
        )
        self.create_service(
            ConfirmAction,
            '/cafeflow/confirm',
            self._srv_confirm,
            callback_group=self._cb_group,
        )
        self.create_service(
            CancelOrder,
            '/cafeflow/cancel_order',
            self._srv_cancel_order,
            callback_group=self._cb_group,
        )
        self.create_service(
            GetStatus,
            '/cafeflow/get_status',
            self._srv_get_status,
            callback_group=self._cb_group,
        )
        self.create_service(
            Trigger,
            '/cafeflow/reset_state',
            self._srv_reset_state,
            callback_group=self._cb_group,
        )

        # Convenience topic subscribers for terminal/CLI testing
        self.create_subscription(
            String,
            '/cafeflow/confirm_cmd',
            self._on_confirm_topic,
            10,
            callback_group=self._cb_group,
        )

        # Periodic 2 Hz status heartbeat
        self.create_timer(0.5, self._publish_status_snapshot, callback_group=self._cb_group)
        self._monitor.emit_event(
            'SYSTEM_READY',
            self._state,
            destination='home',
            details=f'Loaded {len(self._config.locations)} locations from {self._config.locations_file}',
        )
        self._publish_status_snapshot()

    def _on_parameters_changed(self, params) -> SetParametersResult:
        for param in params:
            if param.name == 'confirmation_timeout_sec':
                self._confirmation_timeout_sec = max(0.5, float(param.value))
            elif param.name == 'nav_timeout_sec':
                self._nav_timeout_sec = max(5.0, float(param.value))
                self._nav.set_nav_timeout(self._nav_timeout_sec)
            elif param.name == 'require_kitchen_confirmation':
                self._require_kitchen_confirmation = bool(param.value)
            elif param.name == 'require_table_confirmation':
                self._require_table_confirmation = bool(param.value)
            elif param.name == 'kitchen_auto_collect_delay_sec':
                self._kitchen_auto_delay = max(0.1, float(param.value))
            elif param.name == 'post_task_idle_delay_sec':
                self._post_task_idle_delay = max(0.1, float(param.value))
        return SetParametersResult(successful=True)

    # --- State transition helpers ---

    def _transition_state(self, new_state: RobotState, details: str = '') -> None:
        if new_state == self._state:
            return
        allowed = VALID_ROBOT_TRANSITIONS.get(self._state, set())
        if new_state not in allowed:
            raise ValueError(
                f'Invalid robot FSM transition: {self._state.value} -> {new_state.value}'
            )
        prev = self._state
        self._state = new_state
        self._monitor.emit_event(
            'STATE_CHANGED',
            self._state,
            order_id=self._active_order_id,
            destination=self._active_destination,
            details=f'{prev.value} -> {new_state.value}' + (f' ({details})' if details else ''),
        )
        self._publish_status_snapshot()

    def _publish_status_snapshot(self) -> None:
        with self._lock:
            tray_ids = self._orders.unreturned_tray_order_ids(self._active_batch_ids)
            self._monitor.publish_state(
                self._state,
                self._active_destination,
                self._active_order_id,
                self._active_batch_ids,
                tray_ids,
                self._orders.all_orders(),
            )

    def _cancel_one_shot(self, timer_attr: str) -> None:
        t = getattr(self, timer_attr, None)
        if t is not None:
            t.cancel()
            self.destroy_timer(t)
            setattr(self, timer_attr, None)

    def _schedule_one_shot(self, timer_attr: str, delay_sec: float, fn) -> None:
        self._cancel_one_shot(timer_attr)

        def _wrapper():
            self._cancel_one_shot(timer_attr)
            fn()

        setattr(
            self,
            timer_attr,
            self.create_timer(max(0.05, delay_sec), _wrapper, callback_group=self._cb_group),
        )

    # --- ROS Service Callbacks ---

    def _srv_submit_order(self, request: SubmitOrder.Request, response: SubmitOrder.Response):
        with self._lock:
            ok, msg, created = self._orders.submit_orders(list(request.tables))
            response.accepted = ok
            response.message = msg
            response.order_ids = [o.order_id for o in created]
            if not ok:
                self._monitor.emit_event('ORDER_REJECTED', self._state, details=msg)
                return response

            new_ids = [o.order_id for o in created]
            for o in created:
                self._monitor.emit_event(
                    'ORDER_RECEIVED',
                    self._state,
                    order_id=o.order_id,
                    table_id=o.table_id,
                    details=f'New order queued for {o.table_id}',
                )

            if self._state in (RobotState.IDLE, RobotState.TASK_COMPLETED, RobotState.TASK_FAILED):
                self._cancel_one_shot('_idle_timer')
                self._start_batch(new_ids)
            elif self._state in (
                RobotState.NAVIGATING_TO_KITCHEN,
                RobotState.WAITING_FOR_KITCHEN_CONFIRMATION,
            ):
                self._active_batch_ids.extend(new_ids)
            else:
                self._queued_order_ids.extend(new_ids)

            self._publish_status_snapshot()
            return response

    def _srv_confirm(self, request: ConfirmAction.Request, response: ConfirmAction.Response):
        with self._lock:
            ok, msg = self._confirm.submit_confirmation(
                location=request.location,
                order_id=request.order_id,
                confirmed=request.confirmed,
            )
            response.accepted = ok
            response.message = msg
            return response

    def _on_confirm_topic(self, msg: String) -> None:
        raw = msg.data.strip()
        if not raw:
            return
        with self._lock:
            confirmed = True
            loc = raw
            if raw.lower().startswith('reject:'):
                confirmed = False
                loc = raw.split(':', 1)[1].strip()
            elif raw.lower() in ('reject', 'false', 'no'):
                confirmed = False
                loc = ''
            elif raw.lower() in ('confirm', 'true', 'yes'):
                confirmed = True
                loc = ''
            self._confirm.submit_confirmation(location=loc, confirmed=confirmed)

    def _srv_cancel_order(self, request: CancelOrder.Request, response: CancelOrder.Response):
        with self._lock:
            ok, msg, cancelled = self._orders.cancel_orders(
                order_id=request.order_id,
                table_id=request.table_id,
                cancel_all=request.cancel_all,
            )
            response.accepted = ok
            response.message = msg
            response.cancelled_order_ids = [o.order_id for o in cancelled]
            if not ok:
                return response

            self._batch_had_issue = True
            cancelled_ids = {o.order_id for o in cancelled}
            for o in cancelled:
                self._monitor.emit_event(
                    'ORDER_CANCELLED',
                    self._state,
                    order_id=o.order_id,
                    table_id=o.table_id,
                    details=f'Cancelled while robot state={self._state.value}',
                )

            # Check whether the active leg must be interrupted immediately
            if self._state == RobotState.NAVIGATING_TO_KITCHEN:
                if self._orders.next_pending_order(self._active_batch_ids) is None:
                    self._nav.cancel_navigation(lambda _ok: self._after_nav_cancel())
            elif self._state == RobotState.WAITING_FOR_KITCHEN_CONFIRMATION:
                if self._orders.next_pending_order(self._active_batch_ids) is None:
                    self._cancel_one_shot('_auto_timer')
                    self._confirm.cancel_wait()
                    self._decide_next_step()
            elif self._state == RobotState.NAVIGATING_TO_TABLE:
                if self._active_order_id in cancelled_ids:
                    self._active_order_id = ''
                    self._nav.cancel_navigation(lambda _ok: self._after_nav_cancel())
            elif self._state == RobotState.WAITING_FOR_TABLE_CONFIRMATION:
                if self._active_order_id in cancelled_ids:
                    self._active_order_id = ''
                    self._cancel_one_shot('_auto_timer')
                    self._confirm.cancel_wait()
                    self._decide_next_step()

            self._publish_status_snapshot()
            return response

    def _srv_get_status(self, _request: GetStatus.Request, response: GetStatus.Response):
        with self._lock:
            orders = self._orders.all_orders()
            tray_ids = self._orders.unreturned_tray_order_ids(self._active_batch_ids)
            response.success = True
            response.status = self._monitor.build_status_msg(
                self._state,
                self._active_destination,
                self._active_order_id,
                self._active_batch_ids,
                tray_ids,
                orders,
            )
            response.orders = self._monitor.to_order_item_msgs(orders)
            response.summary = (
                f'state={self._state.value}, dest={self._active_destination}, '
                f'active_order={self._active_order_id or "-"}, '
                f'pending={response.status.pending_count}, '
                f'delivered={response.status.delivered_count}, '
                f'skipped={response.status.skipped_count}, '
                f'cancelled={response.status.cancelled_count}, '
                f'failed={response.status.failed_count}'
            )
            return response

    def _srv_reset_state(self, _request: Trigger.Request, response: Trigger.Response):
        with self._lock:
            self._cancel_one_shot('_auto_timer')
            self._cancel_one_shot('_idle_timer')
            self._confirm.cancel_wait()
            self._nav.cancel_navigation()
            self._orders.reset_orders()
            self._active_batch_ids = []
            self._queued_order_ids = []
            self._active_order_id = ''
            self._active_destination = 'home'
            self._batch_had_issue = False
            self._state = RobotState.IDLE
            self._monitor.emit_event('SYSTEM_RESET', self._state, destination='home')
            self._publish_status_snapshot()
            response.success = True
            response.message = 'CaféFlow state reset to IDLE.'
            return response

    # --- Core FSM Orchestration ---

    def _start_batch(self, batch_ids: List[str]) -> None:
        self._active_batch_ids = list(batch_ids)
        self._active_order_id = ''
        self._batch_had_issue = False
        self._active_destination = 'kitchen'
        self._transition_state(RobotState.NAVIGATING_TO_KITCHEN, f'batch={batch_ids}')
        self._nav.navigate_to('kitchen', self._on_kitchen_arrived)

    def _after_nav_cancel(self) -> None:
        with self._lock:
            self._monitor.emit_event(
                'NAVIGATION_CANCELLED',
                self._state,
                order_id=self._active_order_id,
                destination=self._active_destination,
                details='Nav2 goal cancelled',
            )
            self._decide_next_step()

    def _on_kitchen_arrived(self, _dest: str, success: bool, status: int, reason: str) -> None:
        with self._lock:
            if self._state != RobotState.NAVIGATING_TO_KITCHEN:
                return
            if not success:
                self._batch_had_issue = True
                self._monitor.emit_event(
                    'NAVIGATION_FAILED',
                    self._state,
                    destination='kitchen',
                    details=f'Failed reaching kitchen (status={status}): {reason}',
                )
                for oid in self._active_batch_ids:
                    order = self._orders.get_order(oid)
                    if order and not order.is_terminal():
                        order.transition_to(OrderState.FAILED, note=reason)
                self._transition_state(RobotState.RECOVERY, 'Kitchen unreachable, returning home')
                self._go_home()
                return

            if self._orders.next_pending_order(self._active_batch_ids) is None:
                self._go_home()
                return

            self._transition_state(
                RobotState.WAITING_FOR_KITCHEN_CONFIRMATION,
                'Arrived at kitchen',
            )
            if self._require_kitchen_confirmation:
                self._monitor.emit_event(
                    'AWAITING_CONFIRMATION',
                    self._state,
                    destination='kitchen',
                    details=f'Waiting up to {self._confirmation_timeout_sec:.1f}s at kitchen',
                )
                self._confirm.start_wait(
                    'kitchen',
                    '',
                    self._confirmation_timeout_sec,
                    self._on_kitchen_confirmation,
                )
            else:
                self._monitor.emit_event(
                    'KITCHEN_AUTO_COLLECT',
                    self._state,
                    destination='kitchen',
                    details='Collecting order(s) without requiring confirmation',
                )
                self._schedule_one_shot(
                    '_auto_timer',
                    self._kitchen_auto_delay,
                    lambda: self._on_kitchen_confirmation(True, 'Collected at kitchen'),
                )

    def _on_kitchen_confirmation(self, confirmed: bool, reason: str) -> None:
        with self._lock:
            if self._state != RobotState.WAITING_FOR_KITCHEN_CONFIRMATION:
                return
            if confirmed:
                self._orders.mark_batch_picked_up(self._active_batch_ids)
                self._monitor.emit_event(
                    'KITCHEN_CONFIRMED',
                    self._state,
                    destination='kitchen',
                    details=reason,
                )
                self._decide_next_step()
            else:
                self._batch_had_issue = True
                for oid in self._active_batch_ids:
                    order = self._orders.get_order(oid)
                    if order and not order.is_terminal():
                        order.transition_to(OrderState.FAILED, note=reason)
                self._monitor.emit_event(
                    'KITCHEN_CONFIRMATION_FAILED',
                    self._state,
                    destination='kitchen',
                    details=reason,
                )
                self._go_home()

    def _decide_next_step(self) -> None:
        """Unified routing decision: next PENDING table -> kitchen return (if tray non-empty) -> home."""
        next_order = self._orders.next_pending_order(self._active_batch_ids)
        if next_order is not None:
            next_order.transition_to(OrderState.IN_PROGRESS, note=f'Navigating to {next_order.table_id}')
            self._active_order_id = next_order.order_id
            self._active_destination = next_order.table_id
            self._transition_state(
                RobotState.NAVIGATING_TO_TABLE,
                f'{next_order.order_id} -> {next_order.table_id}',
            )
            self._nav.navigate_to(
                next_order.table_id,
                lambda d, ok, st, rsn, oid=next_order.order_id: self._on_table_arrived(
                    oid, d, ok, st, rsn
                ),
            )
            return

        # No more pending orders in batch: check whether unreturned food remains on tray
        if self._orders.has_unreturned_tray_items(self._active_batch_ids):
            self._active_order_id = ''
            self._active_destination = 'kitchen'
            self._transition_state(
                RobotState.RETURNING_TO_KITCHEN,
                'Unreturned food on tray; returning to kitchen first',
            )
            self._nav.navigate_to('kitchen', self._on_return_kitchen_arrived)
            return

        self._go_home()

    def _on_table_arrived(
        self, order_id: str, dest: str, success: bool, status: int, reason: str
    ) -> None:
        with self._lock:
            if self._state != RobotState.NAVIGATING_TO_TABLE or self._active_order_id != order_id:
                return
            order = self._orders.get_order(order_id)
            if order is None or order.is_terminal():
                self._active_order_id = ''
                self._decide_next_step()
                return

            if not success:
                self._batch_had_issue = True
                order.transition_to(OrderState.FAILED, note=f'Nav failed ({status}): {reason}')
                self._monitor.emit_event(
                    'TABLE_NAVIGATION_FAILED',
                    self._state,
                    order_id=order.order_id,
                    table_id=order.table_id,
                    destination=dest,
                    details=reason,
                )
                self._active_order_id = ''
                self._transition_state(RobotState.RECOVERY, f'Failed reaching {dest}')
                self._decide_next_step()
                return

            self._transition_state(
                RobotState.WAITING_FOR_TABLE_CONFIRMATION,
                f'Arrived at {order.table_id} for {order.order_id}',
            )
            if self._require_table_confirmation:
                self._monitor.emit_event(
                    'AWAITING_CONFIRMATION',
                    self._state,
                    order_id=order.order_id,
                    table_id=order.table_id,
                    destination=order.table_id,
                    details=f'Waiting up to {self._confirmation_timeout_sec:.1f}s at {order.table_id}',
                )
                self._confirm.start_wait(
                    order.table_id,
                    order.order_id,
                    self._confirmation_timeout_sec,
                    lambda ok, rsn, oid=order.order_id: self._on_table_confirmation(oid, ok, rsn),
                )
            else:
                self._schedule_one_shot(
                    '_auto_timer',
                    0.3,
                    lambda oid=order.order_id: self._on_table_confirmation(
                        oid, True, 'Delivered without confirmation'
                    ),
                )

    def _on_table_confirmation(self, order_id: str, confirmed: bool, reason: str) -> None:
        with self._lock:
            if (
                self._state != RobotState.WAITING_FOR_TABLE_CONFIRMATION
                or self._active_order_id != order_id
            ):
                return
            order = self._orders.get_order(order_id)
            if order is not None and not order.is_terminal():
                if confirmed:
                    order.transition_to(OrderState.DELIVERED, note=reason)
                    order.picked_up = False
                    self._monitor.emit_event(
                        'ORDER_DELIVERED',
                        self._state,
                        order_id=order.order_id,
                        table_id=order.table_id,
                        destination=order.table_id,
                        details=reason,
                    )
                else:
                    self._batch_had_issue = True
                    order.transition_to(OrderState.SKIPPED, note=reason)
                    self._monitor.emit_event(
                        'ORDER_SKIPPED',
                        self._state,
                        order_id=order.order_id,
                        table_id=order.table_id,
                        destination=order.table_id,
                        details=reason,
                    )
            self._active_order_id = ''
            self._decide_next_step()

    def _on_return_kitchen_arrived(
        self, _dest: str, success: bool, status: int, reason: str
    ) -> None:
        with self._lock:
            if self._state != RobotState.RETURNING_TO_KITCHEN:
                return
            if success:
                cleared = self._orders.clear_tray(self._active_batch_ids)
                self._monitor.emit_event(
                    'TRAY_RETURNED_TO_KITCHEN',
                    self._state,
                    destination='kitchen',
                    details=f'Returned un-delivered items to kitchen: {cleared}',
                )
            else:
                self._batch_had_issue = True
                self._monitor.emit_event(
                    'KITCHEN_RETURN_FAILED',
                    self._state,
                    destination='kitchen',
                    details=f'Failed returning to kitchen (status={status}): {reason}',
                )
                self._transition_state(RobotState.RECOVERY, 'Kitchen return failed, going home')
            self._go_home()

    def _go_home(self) -> None:
        self._active_order_id = ''
        self._active_destination = 'home'
        self._transition_state(RobotState.RETURNING_HOME, 'Returning to home dock')
        self._nav.navigate_to('home', self._on_home_arrived)

    def _on_home_arrived(self, _dest: str, success: bool, status: int, reason: str) -> None:
        with self._lock:
            if self._state != RobotState.RETURNING_HOME:
                return
            delivered_any = any(
                (o := self._orders.get_order(oid)) is not None and o.status == OrderState.DELIVERED
                for oid in self._active_batch_ids
            )
            if success and (delivered_any or not self._batch_had_issue):
                self._transition_state(
                    RobotState.TASK_COMPLETED,
                    'Returned home after task completion',
                )
            elif success:
                self._transition_state(
                    RobotState.TASK_FAILED,
                    'Returned home after task timeout/cancellation/failure',
                )
            else:
                self._transition_state(
                    RobotState.TASK_FAILED,
                    f'Failed returning home (status={status}): {reason}',
                )

            self._active_batch_ids = []
            self._schedule_one_shot('_idle_timer', self._post_task_idle_delay, self._enter_idle)

    def _enter_idle(self) -> None:
        with self._lock:
            if self._state not in (RobotState.TASK_COMPLETED, RobotState.TASK_FAILED):
                return
            if self._queued_order_ids:
                next_batch = list(self._queued_order_ids)
                self._queued_order_ids.clear()
                self._start_batch(next_batch)
                return
            self._transition_state(RobotState.IDLE, 'Ready at home')
