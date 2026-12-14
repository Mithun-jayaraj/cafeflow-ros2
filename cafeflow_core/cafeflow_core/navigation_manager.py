"""Asynchronous Nav2 NavigateToPose manager for CaféFlow."""

import math
from typing import Callable, Optional

from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient
from rclpy.callback_groups import CallbackGroup
from rclpy.node import Node

from .config_loader import RestaurantConfig

NavCallback = Callable[[str, bool, int, str], None]
CancelCallback = Callable[[bool], None]


class NavigationManager:
    """Manages non-blocking Nav2 NavigateToPose goals and cancellations."""

    def __init__(
        self,
        node: Node,
        config: RestaurantConfig,
        callback_group: CallbackGroup,
        nav_timeout_sec: float = 90.0,
    ) -> None:
        self._node = node
        self._config = config
        self._cb_group = callback_group
        self._nav_timeout_sec = nav_timeout_sec
        self._client = ActionClient(
            node,
            NavigateToPose,
            'navigate_to_pose',
            callback_group=callback_group,
        )

        self._goal_seq = 0
        self._active_goal_handle = None
        self._result_future = None
        self._active_destination: str = ''
        self._active_callback: Optional[NavCallback] = None
        self._cancel_callback: Optional[CancelCallback] = None
        self._cancelling = False
        self._timeout_timer = None

    def set_nav_timeout(self, timeout_sec: float) -> None:
        """Update navigation timeout in seconds."""
        self._nav_timeout_sec = max(5.0, float(timeout_sec))

    def is_navigating(self) -> bool:
        """Return True if a navigation goal is currently active."""
        return self._active_callback is not None

    def navigate_to(self, destination: str, on_complete: NavCallback) -> None:
        """Dispatch an async Nav2 goal to a named restaurant location."""
        self._cancel_timeout_timer()
        self._goal_seq += 1
        seq = self._goal_seq
        self._active_destination = destination
        self._active_callback = on_complete
        self._active_goal_handle = None
        self._result_future = None
        self._cancelling = False
        self._cancel_callback = None

        if not self._client.wait_for_server(timeout_sec=2.0):
            self._finish_goal(
                seq,
                destination,
                False,
                GoalStatus.STATUS_ABORTED,
                'Nav2 navigate_to_pose action server unavailable',
            )
            return

        loc = self._config.get_location(destination)
        goal = NavigateToPose.Goal()
        pose = PoseStamped()
        pose.header.frame_id = 'map'
        pose.header.stamp = self._node.get_clock().now().to_msg()
        pose.pose.position.x = loc.x
        pose.pose.position.y = loc.y
        pose.pose.position.z = 0.0
        pose.pose.orientation.z = math.sin(loc.yaw / 2.0)
        pose.pose.orientation.w = math.cos(loc.yaw / 2.0)
        goal.pose = pose

        self._timeout_timer = self._node.create_timer(
            self._nav_timeout_sec,
            lambda s=seq: self._on_nav_timeout(s),
            callback_group=self._cb_group,
        )

        send_future = self._client.send_goal_async(goal)
        send_future.add_done_callback(lambda fut, s=seq: self._on_goal_response(fut, s))

    def cancel_navigation(self, on_cancelled: Optional[CancelCallback] = None) -> None:
        """Cancel any active Nav2 goal asynchronously and wait until Nav2 finishes halting."""
        if not self.is_navigating():
            if on_cancelled is not None:
                on_cancelled(True)
            return

        self._cancelling = True
        self._cancel_callback = on_cancelled
        self._cancel_timeout_timer()

        if self._active_goal_handle is not None:
            cancel_future = self._active_goal_handle.cancel_goal_async()
            cancel_future.add_done_callback(
                lambda fut, s=self._goal_seq: self._on_cancel_ack(fut, s)
            )

    def _on_goal_response(self, future, seq: int) -> None:
        if seq != self._goal_seq:
            return
        try:
            goal_handle = future.result()
        except Exception as exc:
            self._finish_goal(
                seq,
                self._active_destination,
                False,
                GoalStatus.STATUS_ABORTED,
                f'Failed to send Nav2 goal: {exc}',
            )
            return

        if goal_handle is None or not goal_handle.accepted:
            self._finish_goal(
                seq,
                self._active_destination,
                False,
                GoalStatus.STATUS_ABORTED,
                f'Nav2 goal to {self._active_destination} rejected',
            )
            return

        self._active_goal_handle = goal_handle
        self._result_future = goal_handle.get_result_async()
        self._result_future.add_done_callback(lambda fut, s=seq: self._on_goal_result(fut, s))

        if self._cancelling:
            cancel_future = goal_handle.cancel_goal_async()
            cancel_future.add_done_callback(lambda fut, s=seq: self._on_cancel_ack(fut, s))

    def _on_cancel_ack(self, future, seq: int) -> None:
        if seq != self._goal_seq or not self._cancelling:
            return
        try:
            resp = future.result()
            # If goal already terminated before cancel took effect and result future is done, finalize now
            if resp is not None and len(resp.goals_canceling) == 0:
                if self._result_future is None or self._result_future.done():
                    self._complete_cancellation(seq, True)
        except Exception:
            if self._result_future is None or self._result_future.done():
                self._complete_cancellation(seq, False)

    def _complete_cancellation(self, seq: int, ok: bool) -> None:
        if seq != self._goal_seq:
            return
        cb = self._cancel_callback
        dest = self._active_destination
        self._cancel_callback = None
        self._active_goal_handle = None
        self._result_future = None
        self._active_callback = None
        self._active_destination = ''
        self._cancelling = False
        self._goal_seq += 1

        self._node.get_logger().info(f'Cancelled Nav2 goal to {dest} (ok={ok})')
        if cb is not None:
            cb(ok)

    def _on_goal_result(self, future, seq: int) -> None:
        if seq != self._goal_seq:
            return
        if self._cancelling:
            self._complete_cancellation(seq, True)
            return
        try:
            result = future.result()
            status = result.status
        except Exception as exc:
            self._finish_goal(
                seq,
                self._active_destination,
                False,
                GoalStatus.STATUS_ABORTED,
                f'Nav2 result exception: {exc}',
            )
            return

        success = status == GoalStatus.STATUS_SUCCEEDED
        reason = 'Reached destination' if success else f'Nav2 finished with status={status}'
        self._finish_goal(seq, self._active_destination, success, status, reason)

    def _on_nav_timeout(self, seq: int) -> None:
        if seq != self._goal_seq or not self.is_navigating():
            return
        dest = self._active_destination
        self._node.get_logger().warning(f'Navigation to {dest} timed out after {self._nav_timeout_sec}s')
        cb = self._active_callback
        if self._active_goal_handle is not None:
            self._active_goal_handle.cancel_goal_async()
        self._cancel_timeout_timer()
        self._active_goal_handle = None
        self._active_callback = None
        self._active_destination = ''
        self._goal_seq += 1
        if cb is not None:
            cb(dest, False, GoalStatus.STATUS_ABORTED, f'Navigation timeout to {dest}')

    def _finish_goal(
        self, seq: int, destination: str, success: bool, status: int, reason: str
    ) -> None:
        if seq != self._goal_seq:
            return
        self._cancel_timeout_timer()
        cb = self._active_callback
        self._active_goal_handle = None
        self._active_callback = None
        self._active_destination = ''
        self._cancelling = False
        if cb is not None:
            cb(destination, success, status, reason)

    def _cancel_timeout_timer(self) -> None:
        if self._timeout_timer is not None:
            self._timeout_timer.cancel()
            self._node.destroy_timer(self._timeout_timer)
            self._timeout_timer = None
