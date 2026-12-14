# 05 – ROS 2 Communication

## Topics

### CaféFlow Application Topics (`RobotMonitor` & `CafeFlowManagerNode`)

| Topic | Message Type | QoS | Publisher / Subscriber | Purpose |
|---|---|---|---|---|
| `/cafeflow/status` | `cafeflow_interfaces/msg/RobotStatus` | `RELIABLE`, `TRANSIENT_LOCAL`, depth 1 | Pub: `cafeflow_manager` | Current robot FSM state, active destination, active order ID, batch IDs, tray order IDs, order status counts, and UTC timestamp (published at 2 Hz + on transitions). |
| `/cafeflow/events` | `cafeflow_interfaces/msg/DeliveryEvent` | Default, depth 50 | Pub: `cafeflow_manager` | Timestamped audit stream (`SYSTEM_READY`, `ORDER_RECEIVED`, `STATE_CHANGED`, `KITCHEN_CONFIRMED`, `ORDER_DELIVERED`, `ORDER_SKIPPED`, `ORDER_CANCELLED`, `NAVIGATION_CANCELLED`, `TRAY_RETURNED_TO_KITCHEN`, etc.). |
| `/cafeflow/orders` | `std_msgs/msg/String` | `RELIABLE`, `TRANSIENT_LOCAL`, depth 1 | Pub: `cafeflow_manager` | JSON-serialized array of all orders with ID, table, status, `picked_up`, timestamps, and notes. |
| `/cafeflow/confirm_cmd` | `std_msgs/msg/String` | Default, depth 10 | Sub: `cafeflow_manager` | Convenience string topic for confirmations/rejections (`"kitchen"`, `"table_1"`, `"confirm"`, `"reject"`, `"reject:table_1"`). |

### Simulation & Navigation Topics

| Topic | Message Type | Direction (`ros_gz_bridge`) | Purpose |
|---|---|---|---|
| `/clock` | `rosgraph_msgs/msg/Clock` | GZ -> ROS (`[`) | Simulation clock for `use_sim_time: true` across all nodes. |
| `/cmd_vel` | `geometry_msgs/msg/Twist` | ROS -> GZ (`]`) | Velocity commands from `velocity_smoother` to Gazebo `DiffDrive`. |
| `/odom` | `nav_msgs/msg/Odometry` | GZ -> ROS (`[`) | Wheel odometry (`odom -> base_footprint`) used by Nav2 and `bt_navigator`. |
| `/tf` | `tf2_msgs/msg/TFMessage` | GZ -> ROS (`[`) + `amcl` + `robot_state_publisher` | Dynamic transforms (`map -> odom -> base_footprint -> wheel links`). |
| `/tf_static` | `tf2_msgs/msg/TFMessage` | `robot_state_publisher` | Static URDF transforms (`base_footprint -> base_link -> lidar_link / tray_link / casters`). |
| `/scan` | `sensor_msgs/msg/LaserScan` | GZ -> ROS (`[`) | 270° 2D laser scan (`frame_id: lidar_link`) used by AMCL and local/global costmaps. |
| `/joint_states` | `sensor_msgs/msg/JointState` | GZ -> ROS (`[`) | Wheel joint positions/velocities for `robot_state_publisher`. |

---

## Services (`cafeflow_manager`)

| Service | Type | Request Fields | Response Fields | Behavior |
|---|---|---|---|---|
| `/cafeflow/submit_order` | `cafeflow_interfaces/srv/SubmitOrder` | `string[] tables` | `bool accepted`, `string message`, `string[] order_ids` | Validates all table IDs via `RestaurantConfig.normalize_table_id()`. Creates `PENDING` orders and starts or queues the batch. |
| `/cafeflow/confirm` | `cafeflow_interfaces/srv/ConfirmAction` | `string location`, `string order_id`, `bool confirmed` | `bool accepted`, `string message` | Validates location/order against active wait context in `ConfirmationManager`; confirms or rejects immediately. |
| `/cafeflow/cancel_order` | `cafeflow_interfaces/srv/CancelOrder` | `string order_id`, `string table_id`, `bool cancel_all` | `bool accepted`, `string message`, `string[] cancelled_order_ids` | Cancels matching non-terminal order(s) and interrupts active Nav2 goal or confirmation timer if the active leg was cancelled. |
| `/cafeflow/get_status` | `cafeflow_interfaces/srv/GetStatus` | *(empty)* | `bool success`, `string summary`, `RobotStatus status`, `OrderItem[] orders` | Returns full current state snapshot and all tracked orders. |
| `/cafeflow/reset_state` | `std_srvs/srv/Trigger` | *(empty)* | `bool success`, `string message` | Cancels any active navigation/timers, clears orders, and resets FSM to `IDLE`. |

---

## Actions

| Action | Type | Client / Server | Usage in CaféFlow |
|---|---|---|---|
| `/navigate_to_pose` | `nav2_msgs/action/NavigateToPose` | Client: `NavigationManager` (`cafeflow_manager`)<br>Server: `bt_navigator` | Sends `PoseStamped` goals in `map` frame looked up from `locations.yaml`. Supports asynchronous feedback/result callbacks and goal cancellation (`cancel_goal_async()`). |

---

## Configurable Parameters on `/cafeflow_manager`

| Parameter | Type | Default | Description |
|---|---|---|---|
| `locations_file` | `string` | `""` | Optional override path for `locations.yaml` (defaults to `cafeflow_gazebo/config/locations.yaml`). |
| `confirmation_timeout_sec` | `double` | `10.0` | Timeout duration (min `0.5s`) when waiting for kitchen or table confirmation. |
| `nav_timeout_sec` | `double` | `90.0` | Maximum duration (min `5.0s`) allowed for a single `NavigateToPose` leg before aborting. |
| `require_kitchen_confirmation` | `bool` | `true` | If `false`, robot collects food at kitchen after `kitchen_auto_collect_delay_sec` without requiring confirmation (Test Case 1). |
| `require_table_confirmation` | `bool` | `true` | If `false`, robot auto-completes delivery after arrival at each table. |
| `kitchen_auto_collect_delay_sec` | `double` | `0.4` | Short pause at kitchen when `require_kitchen_confirmation` is `false`. |
| `post_task_idle_delay_sec` | `double` | `0.5` | Delay in `TASK_COMPLETED` / `TASK_FAILED` before transitioning to `IDLE` or dispatching queued orders. |

All numeric and boolean parameters above are registered with `add_on_set_parameters_callback(self._on_parameters_changed)` and can be modified live with `ros2 param set /cafeflow_manager <name> <value>`.

---

## Custom Interfaces (`cafeflow_interfaces`)

- **`OrderItem.msg`**: `order_id`, `table_id`, `status`, `created_at`, `updated_at`, `note`
- **`RobotStatus.msg`**: `robot_state`, `active_destination`, `active_order_id`, `active_batch_ids[]`, `tray_order_ids[]`, `pending_count`, `delivered_count`, `skipped_count`, `cancelled_count`, `failed_count`, `timestamp`
- **`DeliveryEvent.msg`**: `timestamp`, `event_type`, `robot_state`, `order_id`, `table_id`, `destination`, `details`
