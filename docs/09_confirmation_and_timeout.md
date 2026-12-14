# 09 – Confirmation and Timeout

Implemented in `cafeflow_core/confirmation_manager.py` (`ConfirmationManager`) and orchestrated in `cafeflow_core/task_executor.py`.

## Kitchen Confirmation

When `NAVIGATING_TO_KITCHEN` succeeds:
1. If all orders in `_active_batch_ids` were cancelled prior to arrival, the robot goes straight to `RETURNING_HOME`.
2. Otherwise, the robot transitions to `WAITING_FOR_KITCHEN_CONFIRMATION`.
3. Depending on the `require_kitchen_confirmation` ROS parameter:
   - **`true` (default):** `ConfirmationManager.start_wait('kitchen', '', confirmation_timeout_sec, self._on_kitchen_confirmation)` creates a non-blocking ROS timer and publishes an `AWAITING_CONFIRMATION` event. Confirmation can be sent via `/cafeflow/confirm` (`location: "kitchen"`, `confirmed: true`), `/cafeflow/confirm_cmd` (`"kitchen"` or `"confirm"`), or `cafeflow_cli confirm kitchen`.
   - **`false` (Test Case 1 mode):** `CafeFlowManagerNode` logs `KITCHEN_AUTO_COLLECT` and schedules a short one-shot timer (`kitchen_auto_collect_delay_sec`, default `0.4 s`) that invokes `_on_kitchen_confirmation(True, 'Collected at kitchen')` without requiring external confirmation.

### Kitchen Failure / Timeout Behavior
If the timer expires (`_on_timeout`) or `confirmed=false` is received:
- All remaining non-terminal orders in `_active_batch_ids` transition to `OrderState.FAILED`.
- `KITCHEN_CONFIRMATION_FAILED` is emitted.
- Because `picked_up` is still `False` (no food on tray), the robot transitions directly to `RETURNING_HOME` and finishes in `TASK_FAILED` -> `IDLE` (Test Case 2 & Test Case 3A).

## Table Confirmation

When `NAVIGATING_TO_TABLE` succeeds for `order_id`:
1. The robot transitions to `WAITING_FOR_TABLE_CONFIRMATION`.
2. If `require_table_confirmation` is `true`, `ConfirmationManager.start_wait(order.table_id, order.order_id, confirmation_timeout_sec, ...)` starts the non-blocking wait window and emits `AWAITING_CONFIRMATION`.
3. `ConfirmationManager.submit_confirmation()` validates both:
   - **Location match** (if non-empty `location` is passed, normalized `"1"` / `"table_1"` must match the active table).
   - **Order ID match** (if non-empty `order_id` is passed, it must match `_expected_order_id`).

### Table Delivery vs. Table Timeout Recovery
- **Confirmed:** `order` -> `OrderState.DELIVERED`, `order.picked_up = False`, emits `ORDER_DELIVERED`, and calls `_decide_next_step()`.
- **Timeout or Rejected:** `order` -> `OrderState.SKIPPED`, `order.picked_up` remains `True`, emits `ORDER_SKIPPED`, and calls `_decide_next_step()`:
  - If more `PENDING` orders exist in the batch (e.g., `table_2` and `table_3` in Test Case 6), the robot continues delivering them immediately.
  - Once all `PENDING` orders are done, `has_unreturned_tray_items()` sees the skipped order's food on the tray and routes the robot through `RETURNING_TO_KITCHEN` before `RETURNING_HOME` (Test Case 3B & Test Case 6).
