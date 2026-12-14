# 06 – Navigation and Nav2

## Map and Location Configuration

The navigation map (`cafeflow_navigation/maps/restaurant_map.yaml` and `restaurant_map.pgm`) is generated deterministically by `cafeflow_navigation/scripts/generate_map.py` from the exact wall and furniture dimensions in `cafeflow_gazebo/worlds/restaurant.sdf`:

- **Dimensions:** 256 × 216 pixels at `0.05 m/pixel` (12.8 m × 10.8 m).
- **Origin:** `[-6.4, -5.4, 0.0]`.
- **Mode:** `trinary` (`occupied_thresh: 0.65`, `free_thresh: 0.25`, `negate: 0`).
- **Clearance Validation:** `generate_map.py` verifies every pose in `cafeflow_gazebo/config/locations.yaml` (`home`, `kitchen`, `table_1`, `table_2`, `table_3`) has ≥ `0.55 m` clearance (`0.850 m`–`1.100 m` actual) from all walls, counters, and tables.

## Localization (AMCL & Odometry)

1. **Odometry:** Gazebo's `ignition::gazebo::systems::DiffDrive` plugin integrates wheel encoder motion (`wheel_separation=0.35 m`, `wheel_radius=0.06 m`) at 30 Hz and publishes `/odom` (`nav_msgs/Odometry`) plus the `odom -> base_footprint` TF transform on `/tf`.
2. **AMCL (`nav2_amcl`):** Configured in `cafeflow_navigation/config/nav2_params.yaml`:
   - `robot_model_type: "nav2_amcl::DifferentialMotionModel"`
   - `laser_model_type: "likelihood_field"`, `max_beams: 90`, `laser_min_range: 0.12`, `laser_max_range: 12.0`
   - `base_frame_id: "base_footprint"`, `odom_frame_id: "odom"`, `global_frame_id: "map"`
   - `set_initial_pose: true` initialized to `home` (`x: -1.0, y: -3.5, yaw: 1.5708`) so `map -> odom` is established automatically upon launch.

## Costmaps

Both costmaps share `robot_radius: 0.23` (matching `cafeflow_bot`'s `0.20 m` chassis radius with margin), `resolution: 0.05`, and `inflation_radius: 0.42` (`cost_scaling_factor: 3.5`):

- **`local_costmap`:** Rolling 4 m × 4 m window in `odom` frame (`update_frequency: 5.0 Hz`), using `obstacle_layer` (`/scan`, `raytrace_max_range: 10.0`, `obstacle_max_range: 8.0`) + `inflation_layer`.
- **`global_costmap`:** Full static map in `map` frame (`update_frequency: 1.0 Hz`), combining `static_layer` (`/map` via transient-local QoS), `obstacle_layer` (`/scan`), and `inflation_layer`.

## Global Planning, Local Control & Recoveries

- **Global Planner (`planner_server`):** `nav2_navfn_planner/NavfnPlanner` with `use_astar: true`, `tolerance: 0.3`, `allow_unknown: false`.
- **Local Controller (`controller_server`):** `dwb_core::DWBLocalPlanner` at `20.0 Hz` (`max_vel_x: 0.45 m/s`, `max_vel_theta: 1.4 rad/s`, `xy_goal_tolerance: 0.22 m`, `yaw_goal_tolerance: 0.28 rad`) followed by `velocity_smoother` publishing `/cmd_vel`.
- **Recovery Behaviors (`behavior_server`):** `spin`, `backup`, `drive_on_heading`, `assisted_teleop`, and `wait`, orchestrated by `bt_navigator` (`navigate_to_pose_w_replanning_and_recovery.xml`).

## Navigation Action Flow in `NavigationManager`

1. `NavigationManager.navigate_to(destination, on_complete)` looks up `(x, y, yaw)` from `RestaurantConfig.get_location(destination)` and converts `yaw` to a quaternion `(0, 0, sin(yaw/2), cos(yaw/2))`.
2. It starts a non-blocking ROS timer (`nav_timeout_sec`, default `90.0 s`) and calls `self._client.send_goal_async(goal)`.
3. A monotonic `self._goal_seq` counter invalidates stale futures if a goal is cancelled or superseded.
4. `_on_goal_response()` attaches `_on_goal_result()` to `goal_handle.get_result_async()`.
5. When Nav2 finishes (`STATUS_SUCCEEDED`, `STATUS_ABORTED`, etc.), `_finish_goal()` cancels the timeout timer and calls `on_complete(destination, success, status, reason)` back into `CafeFlowManagerNode`.
