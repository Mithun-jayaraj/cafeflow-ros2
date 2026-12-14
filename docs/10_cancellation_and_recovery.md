# 10 – Cancellation and Recovery

Implemented across `OrderManager.cancel_orders()`, `NavigationManager.cancel_navigation()`, and `CafeFlowManagerNode._srv_cancel_order()`.

## Single-Order & Batch Cancellation

The `/cafeflow/cancel_order` service (`CancelOrder.srv`) supports three targeting modes:
- **By `order_id`:** cancels a specific order (e.g. `ORD-0002`).
- **By `table_id`:** normalizes the table name (`"2"` or `"table_2"`) and cancels matching non-terminal order(s).
- **By `cancel_all: true`:** cancels every non-terminal order.

All matching orders are immediately transitioned to `OrderState.CANCELLED`, and `ORDER_CANCELLED` events are emitted.

## State-Aware Cancellation Handling

Depending on the current `RobotState` when `_srv_cancel_order()` runs:

1. **While `NAVIGATING_TO_KITCHEN` (Test Case 4A):**
   - If no `PENDING` orders remain in `_active_batch_ids`, `_nav.cancel_navigation()` cancels the Nav2 goal. Once halted, `_after_nav_cancel()` -> `_decide_next_step()` finds `has_unreturned_tray_items() == False` and transitions directly to `RETURNING_HOME`.
2. **While `WAITING_FOR_KITCHEN_CONFIRMATION`:**
   - If no `PENDING` orders remain, the confirmation timer is cancelled and the robot goes directly to `RETURNING_HOME`.
3. **While `NAVIGATING_TO_TABLE`:**
   - **Active order cancelled (Test Case 4B):** `_active_order_id` is cleared and `_nav.cancel_navigation()` cancels the in-flight Nav2 goal. `_decide_next_step()` then either moves to the next `PENDING` table or, if none remain, enters `RETURNING_TO_KITCHEN` -> `RETURNING_HOME`.
   - **Queued future order cancelled (Test Case 7):** If `table_2` is cancelled while the robot is heading to `table_1`, `table_2`'s order transitions to `CANCELLED` without interrupting navigation to `table_1`. Later, `next_pending_order()` skips `table_2` and sends the robot directly from `table_1` to `table_3`; afterwards `has_unreturned_tray_items()` triggers `RETURNING_TO_KITCHEN` -> `RETURNING_HOME`.
4. **While `WAITING_FOR_TABLE_CONFIRMATION`:**
   - If the active table's order is cancelled, the confirmation timer is stopped and `_decide_next_step()` advances immediately.

## Asynchronous Nav2 Cancellation Handshake

In Nav2's `bt_navigator`, `goal_handle.cancel_goal_async()` returns as soon as the cancel request is acknowledged — slightly *before* the behavior tree finishes halting the active action. Sending a new `NavigateToPose` goal immediately upon cancel acknowledgment causes `bt_navigator` to abort the new goal.

To avoid this race condition, `NavigationManager.cancel_navigation()` sets `self._cancelling = True`, calls `cancel_goal_async()`, and waits for `self._result_future` (`get_result_async()`) to finish (`_on_goal_result` -> `_complete_cancellation`) before incrementing `_goal_seq` and invoking `on_cancelled`. This guarantees `bt_navigator` has completely exited the cancelled goal before `_decide_next_step()` dispatches `RETURNING_TO_KITCHEN` or `RETURNING_HOME`.

## Navigation Failure & Recovery

- If `NavigateToPose` aborts or hits `nav_timeout_sec` while heading to `kitchen`, remaining orders transition to `FAILED`, the robot enters `RECOVERY`, and returns `home`.
- If `NavigateToPose` fails heading to a table, that order transitions to `FAILED` (staying `picked_up = True`), the robot enters `RECOVERY`, and `_decide_next_step()` continues to remaining `PENDING` orders or returns leftover food to `kitchen` before going `home`.
