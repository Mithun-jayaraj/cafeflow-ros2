"""Order management for CaféFlow delivery robot."""

from typing import Dict, List, Optional, Tuple

from .config_loader import RestaurantConfig
from .models import Order, OrderState


class OrderManager:
    """Tracks all orders, validates table targets, and manages batch/cancellation state."""

    def __init__(self, config: RestaurantConfig) -> None:
        self._config = config
        self._orders: Dict[str, Order] = {}
        self._order_sequence: List[str] = []
        self._next_id = 1

    def submit_orders(self, raw_tables: List[str]) -> Tuple[bool, str, List[Order]]:
        """Validate requested tables and create new PENDING orders."""
        if not raw_tables:
            return False, 'No table numbers supplied.', []

        normalized_tables: List[str] = []
        invalid_tables: List[str] = []
        for raw in raw_tables:
            norm = self._config.normalize_table_id(raw)
            if norm is None:
                invalid_tables.append(raw)
            else:
                normalized_tables.append(norm)

        if invalid_tables:
            valid = ', '.join(self._config.valid_tables())
            return (
                False,
                f'Invalid table(s): {invalid_tables}. Valid tables: [{valid}]',
                [],
            )

        created: List[Order] = []
        for table_id in normalized_tables:
            order_id = f'ORD-{self._next_id:04d}'
            self._next_id += 1
            order = Order(order_id=order_id, table_id=table_id, status=OrderState.PENDING)
            self._orders[order_id] = order
            self._order_sequence.append(order_id)
            created.append(order)

        ids_str = ', '.join(o.order_id for o in created)
        return True, f'Accepted {len(created)} order(s): {ids_str}', created

    def get_order(self, order_id: str) -> Optional[Order]:
        """Return order by ID if present."""
        return self._orders.get(order_id)

    def all_orders(self) -> List[Order]:
        """Return all orders in creation order."""
        return [self._orders[oid] for oid in self._order_sequence]

    def get_orders_by_ids(self, order_ids: List[str]) -> List[Order]:
        """Return orders corresponding to a list of IDs."""
        return [self._orders[oid] for oid in order_ids if oid in self._orders]

    def mark_batch_picked_up(self, order_ids: List[str]) -> None:
        """Mark all non-terminal orders in the batch as physically loaded onto the tray."""
        for oid in order_ids:
            order = self._orders.get(oid)
            if order is not None and not order.is_terminal():
                order.picked_up = True

    def next_pending_order(self, batch_ids: List[str]) -> Optional[Order]:
        """Return the next PENDING order in the active batch."""
        for oid in batch_ids:
            order = self._orders.get(oid)
            if order is not None and order.status == OrderState.PENDING:
                return order
        return None

    def has_unreturned_tray_items(self, batch_ids: List[str]) -> bool:
        """Return True if any picked-up order in the batch was not delivered."""
        for oid in batch_ids:
            order = self._orders.get(oid)
            if order is not None and order.picked_up and order.status != OrderState.DELIVERED:
                return True
        return False

    def unreturned_tray_order_ids(self, batch_ids: List[str]) -> List[str]:
        """Return IDs of orders still physically on the robot tray."""
        return [
            oid
            for oid in batch_ids
            if oid in self._orders
            and self._orders[oid].picked_up
            and self._orders[oid].status != OrderState.DELIVERED
        ]

    def clear_tray(self, batch_ids: List[str]) -> List[str]:
        """Unload remaining items when the robot returns to the kitchen."""
        cleared: List[str] = []
        for oid in batch_ids:
            order = self._orders.get(oid)
            if order is not None and order.picked_up and order.status != OrderState.DELIVERED:
                order.picked_up = False
                cleared.append(oid)
        return cleared

    def cancel_orders(
        self,
        order_id: str = '',
        table_id: str = '',
        cancel_all: bool = False,
        candidate_ids: Optional[List[str]] = None,
    ) -> Tuple[bool, str, List[Order]]:
        """Cancel matching non-terminal orders."""
        norm_table = self._config.normalize_table_id(table_id) if table_id.strip() else None
        if table_id.strip() and norm_table is None:
            return False, f'Invalid table_id for cancellation: {table_id}', []

        pool = (
            [self._orders[oid] for oid in candidate_ids if oid in self._orders]
            if candidate_ids is not None
            else self.all_orders()
        )

        matched: List[Order] = []
        for order in pool:
            if order.is_terminal():
                continue
            if cancel_all:
                matched.append(order)
            elif order_id.strip() and order.order_id == order_id.strip():
                matched.append(order)
            elif norm_table and order.table_id == norm_table:
                matched.append(order)

        if not matched:
            return False, 'No active matching order(s) found to cancel.', []

        for order in matched:
            order.transition_to(OrderState.CANCELLED, note='Cancelled by request')

        ids_str = ', '.join(o.order_id for o in matched)
        return True, f'Cancelled order(s): {ids_str}', matched

    def reset_orders(self) -> None:
        """Clear order history (useful between automated test runs)."""
        self._orders.clear()
        self._order_sequence.clear()
        self._next_id = 1
