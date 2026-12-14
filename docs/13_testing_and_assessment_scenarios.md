# 13 – Testing and Assessment Scenarios

All seven mandatory assessment scenarios run through the single reusable `CafeFlowManagerNode` FSM in `cafeflow_core/task_executor.py`.

## Prerequisite Before Each Manual Scenario

Verify the robot is `IDLE` at `home` (`ros2 run cafeflow_core cafeflow_cli status`), and optionally clear previous order history:

```bash
ros2 service call /cafeflow/reset_state std_srvs/srv/Trigger "{}"
```

Monitor `/cafeflow/events` in a separate terminal:

```bash
ros2 topic echo /cafeflow/events
```

---

## Scenario 1 – Normal Single Order

- **Initial Condition:** Robot `IDLE` at `home`; `require_kitchen_confirmation:=false`, `require_table_confirmation:=true`.
- **Commands:**
  ```bash
  ros2 param set /cafeflow_manager require_kitchen_confirmation false
  ros2 run cafeflow_core cafeflow_cli order table_1
  # Wait for WAITING_FOR_TABLE_CONFIRMATION at table_1
  ros2 run cafeflow_core cafeflow_cli confirm table_1
  ```
- **Expected Workflow & Transitions:** `IDLE` -> `NAVIGATING_TO_KITCHEN` -> `WAITING_FOR_KITCHEN_CONFIRMATION` (auto-collect) -> `NAVIGATING_TO_TABLE` -> `WAITING_FOR_TABLE_CONFIRMATION` -> `RETURNING_HOME` -> `TASK_COMPLETED` -> `IDLE`.
- **Relevant Events:** `ORDER_RECEIVED`, `KITCHEN_AUTO_COLLECT`, `KITCHEN_CONFIRMED`, `ORDER_DELIVERED`.
- **Verification:** `cafeflow_cli status` shows `ORD-0001 | table_1 | DELIVERED`, `RETURNING_TO_KITCHEN` is never entered, and robot parks at `home`.

## Scenario 2 – Missing Confirmation

- **Initial Condition:** Robot `IDLE` at `home`; `require_kitchen_confirmation:=true`, `confirmation_timeout_sec:=4.0` (or `5.0`).
- **Commands:**
  ```bash
  ros2 param set /cafeflow_manager require_kitchen_confirmation true
  ros2 param set /cafeflow_manager confirmation_timeout_sec 5.0
  ros2 run cafeflow_core cafeflow_cli order table_2
  # Do NOT send confirmation
  ```
- **Expected Transitions:** `IDLE` -> `NAVIGATING_TO_KITCHEN` -> `WAITING_FOR_KITCHEN_CONFIRMATION` -> `RETURNING_HOME` -> `TASK_FAILED` -> `IDLE`.
- **Relevant Events:** `AWAITING_CONFIRMATION`, `KITCHEN_CONFIRMATION_FAILED`.
- **Verification:** Robot waits for the configured timeout, never visits `table_2`, and returns directly `home` (`ORD-0001` marked `FAILED`).

## Scenario 3 – Confirmation Failure and Recovery

### Scenario 3A (Kitchen Timeout)
- **Commands:** Submit `order table_1` with `require_kitchen_confirmation:=true` and do not confirm at `kitchen`.
- **Expected Result:** Same as Scenario 2: timeout at `kitchen` -> `RETURNING_HOME` -> `TASK_FAILED` -> `IDLE`.

### Scenario 3B (Table Timeout -> Kitchen -> Home)
- **Commands:**
  ```bash
  ros2 run cafeflow_core cafeflow_cli order table_3
  # At kitchen:
  ros2 run cafeflow_core cafeflow_cli confirm kitchen
  # At table_3: do NOT confirm; wait for timeout
  ```
- **Expected Transitions:** `NAVIGATING_TO_KITCHEN` -> `WAITING_FOR_KITCHEN_CONFIRMATION` -> `NAVIGATING_TO_TABLE` -> `WAITING_FOR_TABLE_CONFIRMATION` -> `RETURNING_TO_KITCHEN` -> `RETURNING_HOME` -> `TASK_FAILED` -> `IDLE`.
- **Relevant Events:** `KITCHEN_CONFIRMED`, `AWAITING_CONFIRMATION`, `ORDER_SKIPPED`, `TRAY_RETURNED_TO_KITCHEN`.
- **Verification:** `ORD-0001` becomes `SKIPPED`; robot physically navigates back to `kitchen` first before returning `home`.

## Scenario 4 – Order Cancellation

### Scenario 4A (Cancel En Route to Kitchen)
- **Commands:**
  ```bash
  ros2 run cafeflow_core cafeflow_cli order table_2
  # While NAVIGATING_TO_KITCHEN:
  ros2 run cafeflow_core cafeflow_cli cancel --all
  ```
- **Expected Transitions:** `NAVIGATING_TO_KITCHEN` -> `RETURNING_HOME` -> `TASK_FAILED` -> `IDLE`.
- **Relevant Events:** `ORDER_CANCELLED`, `NAVIGATION_CANCELLED`.
- **Verification:** Nav2 goal cancels (`cancel_goal_async()`), robot returns directly `home` without visiting `kitchen` or `table_2`.

### Scenario 4B (Cancel En Route to Table)
- **Commands:**
  ```bash
  ros2 run cafeflow_core cafeflow_cli order table_2
  ros2 run cafeflow_core cafeflow_cli confirm kitchen
  # While NAVIGATING_TO_TABLE:
  ros2 run cafeflow_core cafeflow_cli cancel --all
  ```
- **Expected Transitions:** `NAVIGATING_TO_KITCHEN` -> `WAITING_FOR_KITCHEN_CONFIRMATION` -> `NAVIGATING_TO_TABLE` -> `RETURNING_TO_KITCHEN` -> `RETURNING_HOME` -> `TASK_FAILED` -> `IDLE`.
- **Relevant Events:** `ORDER_CANCELLED`, `NAVIGATION_CANCELLED`, `TRAY_RETURNED_TO_KITCHEN`.
- **Verification:** Robot cancels the `table_2` Nav2 goal, returns to `kitchen` first to return picked-up food, then returns `home`.

## Scenario 5 – Multiple Orders

- **Commands:**
  ```bash
  ros2 run cafeflow_core cafeflow_cli order table_1 table_2 table_3
  ros2 run cafeflow_core cafeflow_cli confirm kitchen
  ros2 run cafeflow_core cafeflow_cli confirm table_1
  ros2 run cafeflow_core cafeflow_cli confirm table_2
  ros2 run cafeflow_core cafeflow_cli confirm table_3
  ```
- **Expected Transitions:** `NAVIGATING_TO_KITCHEN` -> `WAITING_FOR_KITCHEN_CONFIRMATION` -> (`NAVIGATING_TO_TABLE` -> `WAITING_FOR_TABLE_CONFIRMATION`) × 3 -> `RETURNING_HOME` -> `TASK_COMPLETED` -> `IDLE`.
- **Verification:** `delivered=3`, no `RETURNING_TO_KITCHEN`, robot returns directly `home`.

## Scenario 6 – Missing Confirmation in Multiple Orders

- **Commands:**
  ```bash
  ros2 run cafeflow_core cafeflow_cli order table_1 table_2 table_3
  ros2 run cafeflow_core cafeflow_cli confirm kitchen
  # At table_1: do NOT confirm -> wait for timeout
  # Then confirm table_2 and table_3 on arrival:
  ros2 run cafeflow_core cafeflow_cli confirm table_2
  ros2 run cafeflow_core cafeflow_cli confirm table_3
  ```
- **Expected Transitions:** Visits `table_1` (`ORDER_SKIPPED`), continues to `table_2` (`ORDER_DELIVERED`) and `table_3` (`ORDER_DELIVERED`), then `RETURNING_TO_KITCHEN` -> `RETURNING_HOME` -> `TASK_COMPLETED` -> `IDLE`.
- **Verification:** `table_1=SKIPPED`, `table_2=DELIVERED`, `table_3=DELIVERED`; `TRAY_RETURNED_TO_KITCHEN` emitted before `RETURNING_HOME`.

## Scenario 7 – Cancellation in Multiple Orders

- **Commands:**
  ```bash
  ros2 run cafeflow_core cafeflow_cli order table_1 table_2 table_3
  ros2 run cafeflow_core cafeflow_cli confirm kitchen
  # Once deliveries begin:
  ros2 run cafeflow_core cafeflow_cli cancel --table table_2
  ros2 run cafeflow_core cafeflow_cli confirm table_1
  ros2 run cafeflow_core cafeflow_cli confirm table_3
  ```
- **Expected Workflow:** Robot delivers `table_1`, skips `table_2` completely (never enters `WAITING_FOR_TABLE_CONFIRMATION` at `table_2`), delivers `table_3`, enters `RETURNING_TO_KITCHEN`, and returns `home`.
- **Verification:** `table_1=DELIVERED`, `table_2=CANCELLED`, `table_3=DELIVERED`; `TRAY_RETURNED_TO_KITCHEN` emitted.

---

## Observed Live Simulation Verification Results

All 7 scenarios (9 live Gazebo + Nav2 sub-runs with `confirmation_timeout_sec=4.0`) were executed end-to-end against `cafeflow_sim.launch.py`:

| Run | Result | Duration | Final Home Error |
|---|---|---|---|
| `TEST_1_NORMAL_SINGLE_ORDER` | PASS | 64.3 s | 0.238 m |
| `TEST_2_MISSING_CONFIRMATION` | PASS | 39.3 s | 0.190 m |
| `TEST_3A_KITCHEN_TIMEOUT` | PASS | 34.3 s | 0.221 m |
| `TEST_3B_TABLE_TIMEOUT_RECOVERY` | PASS | 84.4 s | 0.164 m |
| `TEST_4A_CANCEL_TO_KITCHEN` | PASS | 9.1 s | 0.160 m |
| `TEST_4B_CANCEL_TO_TABLE` | PASS | 48.4 s | 0.204 m |
| `TEST_5_MULTIPLE_ORDERS` | PASS | 62.5 s | 0.203 m |
| `TEST_6_MULTI_MISSING_CONFIRM` | PASS | 96.3 s | 0.180 m |
| `TEST_7_MULTI_CANCEL` | PASS | 86.4 s | 0.190 m |

*(Note: after that 9-case suite, `restaurant_sim.launch.py` was updated to scope `LIBGL_ALWAYS_SOFTWARE=1` strictly to Gazebo, after which Test 5, clean build, unit tests, and launch/CLI checks were re-verified.)*
