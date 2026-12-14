# 15 – Interview Preparation

## 30-Second Elevator Pitch

> "CaféFlow is an autonomous restaurant delivery robot system built on ROS 2 Humble, Gazebo Fortress, and Nav2. I modeled a custom differential-drive robot in Xacro with 2D LiDAR and wheel odometry, built a 12 m × 10 m restaurant world with a matching occupancy map, tuned the Nav2 navigation stack, and engineered a modular, non-blocking `rclpy` task orchestration engine using an explicit Finite State Machine. The single state machine handles normal deliveries, configurable kitchen/table confirmation timeouts, mid-route Nav2 goal cancellations, multi-table batches, and automatic return-to-kitchen recovery whenever undelivered food remains on the tray."

---

## Package & Component Summary for Interviews

| Question | Concise Answer |
|---|---|
| **Why 6 packages?** | Separation of concerns: robot hardware model (`cafeflow_description`), world & coordinates (`cafeflow_gazebo`), map & Nav2 tuning (`cafeflow_navigation`), IDL contracts (`cafeflow_interfaces`), business logic (`cafeflow_core`), and system launch (`cafeflow_bringup`). |
| **Role of `CafeFlowManagerNode`?** | Hosts ROS 2 services/parameters and runs the validated FSM (`IDLE`, `NAVIGATING_TO_KITCHEN`, `WAITING_FOR_KITCHEN_CONFIRMATION`, `NAVIGATING_TO_TABLE`, `WAITING_FOR_TABLE_CONFIRMATION`, `RETURNING_TO_KITCHEN`, `RETURNING_HOME`, `TASK_COMPLETED`, `TASK_FAILED`, `RECOVERY`). |
| **Role of `NavigationManager`?** | Wraps Nav2 `NavigateToPose` asynchronously, prevents blocking the ROS executor, enforces `nav_timeout_sec`, and handles goal cancellation handshakes cleanly. |
| **Role of `OrderManager`?** | Normalizes/validates tables, assigns IDs (`ORD-0001`), enforces valid `OrderState` transitions, and tracks `picked_up` tray state per order. |
| **Role of `ConfirmationManager`?** | Runs non-blocking ROS timers for kitchen/table confirmation windows and validates incoming location/order confirmations. |
| **Role of `RobotMonitor`?** | Publishes `/cafeflow/status` (latched + 2 Hz), timestamped `/cafeflow/events`, and `/cafeflow/orders` JSON snapshots. |

---

## Technical Interview Questions & Answers

**Q1: How did you avoid blocking ROS 2 callbacks while waiting for Nav2 or confirmations?**  
`cafeflow_node.py` uses `MultiThreadedExecutor(num_threads=4)` and a `ReentrantCallbackGroup`, guarded by `threading.RLock()`. `NavigationManager` sends `NavigateToPose` goals via `send_goal_async()` and `add_done_callback()`, and `ConfirmationManager` uses ROS timers instead of `time.sleep()`. As a result, `/cafeflow/cancel_order` and `/cafeflow/get_status` remain responsive mid-navigation.

**Q2: What subtle bug did you solve with Nav2 goal cancellation?**  
In Nav2, `goal_handle.cancel_goal_async()` resolves as soon as `bt_navigator` acknowledges the cancel request—before the behavior tree finishes halting. Immediately sending a return-home goal upon cancel ack caused `bt_navigator` to abort the new goal. In `NavigationManager.cancel_navigation()`, I fixed this by waiting for `get_result_async()` (`_on_goal_result` -> `_complete_cancellation`) before invoking the cancellation callback to dispatch the recovery route.

**Q3: How does one FSM support all 7 scenarios without scenario-specific branches?**  
By tracking `picked_up` per order alongside `OrderState`: picking up at the kitchen sets `picked_up = True`, delivering clears `picked_up = False`, and skipping/cancelling after pickup leaves `picked_up = True`. Whenever no `PENDING` orders remain in the batch, `_decide_next_step()` checks `OrderManager.has_unreturned_tray_items()`. If `True`, it transitions to `RETURNING_TO_KITCHEN` before `RETURNING_HOME`; otherwise it goes straight to `RETURNING_HOME`.

**Q4: How did you guarantee the Gazebo world and Nav2 map align?**  
`cafeflow_navigation/scripts/generate_map.py` generates `restaurant_map.pgm` and `restaurant_map.yaml` directly from the exact wall, counter, and table coordinates in `restaurant.sdf`, and validates ≥ `0.55 m` obstacle clearance for every waypoint in `locations.yaml`.

**Q5: Why is `base_footprint` separated from `base_link`, and why is the LiDAR front-mounted?**  
`base_footprint` lies on the ground plane (`z=0`) for 2D navigation and AMCL/costmap projection, while `base_link` is offset by `wheel_radius` (`0.06 m`). Mounting the tray support column behind center (`x=-0.08 m`) and the `gpu_lidar` forward (`x=+0.12 m`) with a 270° scan arc prevents self-occlusions from the column.

---

## Scenario-Based Questions

- **"What happens if the customer cancels Table 2 while the robot is already driving to Table 1 in a `[T1, T2, T3]` batch?"**  
  `OrderManager.cancel_orders()` marks `table_2` as `CANCELLED`. Because `_active_order_id` is `ORD-0001` (`table_1`), navigation to `table_1` continues uninterrupted. After `table_1` is delivered, `next_pending_order()` skips `table_2` and sends the robot straight to `table_3`. After `table_3` is delivered, `has_unreturned_tray_items()` sees `table_2` is still `picked_up=True`, so the robot returns to `kitchen` first and then `home`.
- **"What happens if nobody confirms at the kitchen vs. nobody confirms at a table?"**  
  At the kitchen, `picked_up` is still `False`, so timeout marks remaining orders `FAILED` and routes directly `RETURNING_HOME`. At a table, `picked_up` is `True`, so timeout marks that order `SKIPPED`, finishes any remaining `PENDING` tables, returns leftover food via `RETURNING_TO_KITCHEN`, and then goes `RETURNING_HOME`.
