# 07 – State Machine and Workflow

## Robot FSM States (`RobotState` in `cafeflow_core/models.py`)

| State | Meaning |
|---|---|
| `IDLE` | Robot is parked at `home` waiting for orders. |
| `NAVIGATING_TO_KITCHEN` | Executing Nav2 `NavigateToPose` toward `kitchen`. |
| `WAITING_FOR_KITCHEN_CONFIRMATION` | Arrived at `kitchen`; waiting for pickup confirmation or auto-collect delay. |
| `NAVIGATING_TO_TABLE` | Executing Nav2 `NavigateToPose` toward the active order's `table_id`. |
| `WAITING_FOR_TABLE_CONFIRMATION` | Arrived at customer table; waiting for delivery confirmation or timeout. |
| `RETURNING_TO_KITCHEN` | Returning un-delivered/cancelled/skipped food items on the tray back to `kitchen`. |
| `RETURNING_HOME` | Returning to the `home` charging dock. |
| `TASK_COMPLETED` | Returned `home` after completing delivery (briefly held before `IDLE`). |
| `TASK_FAILED` | Returned `home` after kitchen timeout, full cancellation, or navigation failure (briefly held before `IDLE`). |
| `RECOVERY` | Entered briefly on unexpected navigation failures before routing to `kitchen` or `home`. |

## Explicit Transition Validation

Every robot state transition goes through `CafeFlowManagerNode._transition_state()` and is checked against `VALID_ROBOT_TRANSITIONS` in `cafeflow_core/models.py`; invalid transitions raise `ValueError`. Every order state transition goes through `Order.transition_to()` and is validated against `VALID_ORDER_TRANSITIONS`.

## State Diagram

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> NAVIGATING_TO_KITCHEN: submit_order()

    NAVIGATING_TO_KITCHEN --> WAITING_FOR_KITCHEN_CONFIRMATION: Arrived at kitchen
    NAVIGATING_TO_KITCHEN --> RETURNING_HOME: All orders cancelled
    NAVIGATING_TO_KITCHEN --> RECOVERY: Kitchen nav failed

    WAITING_FOR_KITCHEN_CONFIRMATION --> NAVIGATING_TO_TABLE: Kitchen confirmed / auto-collected
    WAITING_FOR_KITCHEN_CONFIRMATION --> RETURNING_HOME: Kitchen timeout / rejected / cancelled

    NAVIGATING_TO_TABLE --> WAITING_FOR_TABLE_CONFIRMATION: Arrived at table
    NAVIGATING_TO_TABLE --> NAVIGATING_TO_TABLE: Active order cancelled & pending order left
    NAVIGATING_TO_TABLE --> RETURNING_TO_KITCHEN: Active order cancelled & tray non-empty
    NAVIGATING_TO_TABLE --> RECOVERY: Table nav failed

    WAITING_FOR_TABLE_CONFIRMATION --> NAVIGATING_TO_TABLE: Delivered/Skipped & pending order left
    WAITING_FOR_TABLE_CONFIRMATION --> RETURNING_TO_KITCHEN: Batch done & tray non-empty
    WAITING_FOR_TABLE_CONFIRMATION --> RETURNING_HOME: Batch done & tray empty

    RECOVERY --> NAVIGATING_TO_TABLE: Pending order remains
    RECOVERY --> RETURNING_TO_KITCHEN: Tray non-empty
    RECOVERY --> RETURNING_HOME: Fallback home

    RETURNING_TO_KITCHEN --> RETURNING_HOME: Tray unloaded at kitchen
    RETURNING_TO_KITCHEN --> RECOVERY: Kitchen return nav failed

    RETURNING_HOME --> TASK_COMPLETED: Arrived home cleanly
    RETURNING_HOME --> TASK_FAILED: Arrived home after failure/cancel/timeout

    TASK_COMPLETED --> IDLE: post_task_idle_delay_sec
    TASK_FAILED --> IDLE: post_task_idle_delay_sec
    TASK_COMPLETED --> NAVIGATING_TO_KITCHEN: Queued batch ready
    TASK_FAILED --> NAVIGATING_TO_KITCHEN: Queued batch ready
```

## Complete Order & Routing Lifecycle

1. Orders arrive via `/cafeflow/submit_order` and are stored as `PENDING`.
   - If `IDLE` (or `TASK_COMPLETED`/`TASK_FAILED`), `_start_batch()` immediately sends the robot to `kitchen`.
   - If already `NAVIGATING_TO_KITCHEN` or `WAITING_FOR_KITCHEN_CONFIRMATION`, new orders append to `_active_batch_ids` for the same kitchen pickup.
   - If already out delivering or returning, new orders append to `_queued_order_ids` and start automatically once `IDLE` is reached (`_enter_idle()`).
2. At `kitchen`, on confirmation (`_on_kitchen_confirmation(True, ...)`), `OrderManager.mark_batch_picked_up()` sets `picked_up = True` on every non-terminal order in `_active_batch_ids`.
3. `_decide_next_step()` selects the next `PENDING` order (`OrderManager.next_pending_order`), transitions it to `IN_PROGRESS`, and navigates to its table.
4. When no `PENDING` orders remain in `_active_batch_ids`, `_decide_next_step()` calls `OrderManager.has_unreturned_tray_items()`:
   - `True` -> `RETURNING_TO_KITCHEN` -> unload tray (`clear_tray()`) -> `RETURNING_HOME`.
   - `False` -> `RETURNING_HOME` directly.
