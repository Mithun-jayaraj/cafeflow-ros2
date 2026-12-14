"""Unit tests for CaféFlow config loader, models, and order manager."""

import pytest

from cafeflow_core.config_loader import RestaurantConfig
from cafeflow_core.models import OrderState, RobotState, VALID_ROBOT_TRANSITIONS
from cafeflow_core.order_manager import OrderManager


def test_config_and_table_normalization():
    cfg = RestaurantConfig()
    assert cfg.valid_tables() == ['table_1', 'table_2', 'table_3']
    assert cfg.normalize_table_id('1') == 'table_1'
    assert cfg.normalize_table_id('Table 2') == 'table_2'
    assert cfg.normalize_table_id('table_3') == 'table_3'
    assert cfg.normalize_table_id('table_99') is None


def test_order_lifecycle_and_tray_tracking():
    cfg = RestaurantConfig()
    mgr = OrderManager(cfg)
    ok, _, orders = mgr.submit_orders(['1', 'table_2', 'Table 3'])
    assert ok
    assert len(orders) == 3
    ids = [o.order_id for o in orders]

    mgr.mark_batch_picked_up(ids)
    assert mgr.has_unreturned_tray_items(ids)

    orders[0].transition_to(OrderState.IN_PROGRESS)
    orders[0].transition_to(OrderState.DELIVERED)
    orders[0].picked_up = False

    orders[1].transition_to(OrderState.IN_PROGRESS)
    orders[1].transition_to(OrderState.SKIPPED)

    ok_c, _, cancelled = mgr.cancel_orders(table_id='table_3')
    assert ok_c and len(cancelled) == 1
    assert cancelled[0].status == OrderState.CANCELLED

    assert mgr.next_pending_order(ids) is None
    assert set(mgr.unreturned_tray_order_ids(ids)) == {ids[1], ids[2]}

    cleared = mgr.clear_tray(ids)
    assert set(cleared) == {ids[1], ids[2]}
    assert not mgr.has_unreturned_tray_items(ids)


def test_invalid_order_transition_raises():
    cfg = RestaurantConfig()
    mgr = OrderManager(cfg)
    _, _, orders = mgr.submit_orders(['table_1'])
    orders[0].transition_to(OrderState.CANCELLED)
    with pytest.raises(ValueError):
        orders[0].transition_to(OrderState.DELIVERED)


def test_robot_fsm_transition_map():
    assert RobotState.NAVIGATING_TO_KITCHEN in VALID_ROBOT_TRANSITIONS[RobotState.IDLE]
    assert RobotState.RETURNING_TO_KITCHEN in VALID_ROBOT_TRANSITIONS[RobotState.NAVIGATING_TO_TABLE]
    assert RobotState.RETURNING_HOME in VALID_ROBOT_TRANSITIONS[RobotState.RETURNING_TO_KITCHEN]
