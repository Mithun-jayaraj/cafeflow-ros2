"""Live robot status and timestamped event monitoring for CaféFlow."""

import json
from typing import List

from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from std_msgs.msg import String

from cafeflow_interfaces.msg import DeliveryEvent, OrderItem, RobotStatus

from .models import Order, OrderState, RobotState, utc_iso_now


class RobotMonitor:
    """Publishes live status, timestamped events, and order snapshots."""

    def __init__(self, node: Node, max_events: int = 500) -> None:
        self._node = node
        self._max_events = max_events
        self._events: List[DeliveryEvent] = []

        latched_qos = QoSProfile(
            depth=1,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )
        self._status_pub = node.create_publisher(RobotStatus, '/cafeflow/status', latched_qos)
        self._event_pub = node.create_publisher(DeliveryEvent, '/cafeflow/events', 50)
        self._orders_pub = node.create_publisher(String, '/cafeflow/orders', latched_qos)

    def emit_event(
        self,
        event_type: str,
        robot_state: RobotState,
        order_id: str = '',
        table_id: str = '',
        destination: str = '',
        details: str = '',
    ) -> None:
        """Publish and store a timestamped DeliveryEvent."""
        ev = DeliveryEvent()
        ev.timestamp = utc_iso_now()
        ev.event_type = event_type
        ev.robot_state = robot_state.value
        ev.order_id = order_id
        ev.table_id = table_id
        ev.destination = destination
        ev.details = details

        self._events.append(ev)
        if len(self._events) > self._max_events:
            self._events = self._events[-self._max_events:]

        self._event_pub.publish(ev)
        self._node.get_logger().info(
            f'[{ev.event_type}] state={ev.robot_state} order={order_id or "-"} '
            f'dest={destination or "-"} | {details}'
        )

    def build_status_msg(
        self,
        robot_state: RobotState,
        active_destination: str,
        active_order_id: str,
        active_batch_ids: List[str],
        tray_order_ids: List[str],
        orders: List[Order],
    ) -> RobotStatus:
        """Build a RobotStatus message from current state and orders."""
        msg = RobotStatus()
        msg.robot_state = robot_state.value
        msg.active_destination = active_destination
        msg.active_order_id = active_order_id
        msg.active_batch_ids = list(active_batch_ids)
        msg.tray_order_ids = list(tray_order_ids)
        msg.pending_count = sum(1 for o in orders if o.status == OrderState.PENDING)
        msg.delivered_count = sum(1 for o in orders if o.status == OrderState.DELIVERED)
        msg.skipped_count = sum(1 for o in orders if o.status == OrderState.SKIPPED)
        msg.cancelled_count = sum(1 for o in orders if o.status == OrderState.CANCELLED)
        msg.failed_count = sum(1 for o in orders if o.status == OrderState.FAILED)
        msg.timestamp = utc_iso_now()
        return msg

    def publish_state(
        self,
        robot_state: RobotState,
        active_destination: str,
        active_order_id: str,
        active_batch_ids: List[str],
        tray_order_ids: List[str],
        orders: List[Order],
    ) -> RobotStatus:
        """Publish RobotStatus and JSON orders snapshot."""
        status_msg = self.build_status_msg(
            robot_state,
            active_destination,
            active_order_id,
            active_batch_ids,
            tray_order_ids,
            orders,
        )
        self._status_pub.publish(status_msg)

        orders_payload = [
            {
                'order_id': o.order_id,
                'table_id': o.table_id,
                'status': o.status.value,
                'picked_up': o.picked_up,
                'created_at': o.created_at,
                'updated_at': o.updated_at,
                'note': o.note,
            }
            for o in orders
        ]
        orders_msg = String()
        orders_msg.data = json.dumps(orders_payload)
        self._orders_pub.publish(orders_msg)
        return status_msg

    @staticmethod
    def to_order_item_msgs(orders: List[Order]) -> List[OrderItem]:
        """Convert domain Order objects into ROS OrderItem messages."""
        items: List[OrderItem] = []
        for o in orders:
            item = OrderItem()
            item.order_id = o.order_id
            item.table_id = o.table_id
            item.status = o.status.value
            item.created_at = o.created_at
            item.updated_at = o.updated_at
            item.note = o.note
            items.append(item)
        return items

    def event_history(self) -> List[DeliveryEvent]:
        """Return stored delivery events."""
        return list(self._events)
