# 04 – Package Documentation

## 1. `cafeflow_description` (`ament_cmake`)

Defines the custom differential-drive delivery robot `cafeflow_bot`.

### Key Files
- `urdf/cafeflow_bot.urdf.xacro`:
  - `base_footprint` (ground plane `z=0`) -> fixed `base_joint` (`z=wheel_radius=0.06 m`) -> `base_link` (cylindrical chassis, `chassis_radius=0.20 m`, `chassis_height=0.14 m`, `chassis_mass=8.0 kg`) with a teal front bumper accent.
  - `drive_wheel` macro creating `left_wheel_link` and `right_wheel_link` (`wheel_radius=0.06 m`, `wheel_width=0.032 m`, `wheel_separation=0.35 m`, continuous joints on `0 1 0`, `mu1=1.2, mu2=1.2`).
  - `caster_wheel` macro creating `front_caster_link` and `rear_caster_link` at `x=±0.135 m`, `caster_radius=0.0298 m`, low friction `mu1=0.001, mu2=0.001` for pitch stability.
  - `tray_column_link` (`x=-0.08 m`, `height=0.24 m`) supporting `tray_link` (`tray_radius=0.20 m`) above the chassis. Mounting the column behind center keeps the forward LiDAR field of view unobstructed.
  - `lidar_link` (`x=0.12 m, z=chassis_height + 0.03 = 0.17 m` relative to `base_link`, i.e., `0.23 m` above ground) hosting Gazebo Fortress `<sensor name="lidar" type="gpu_lidar">` (`360` samples across `[-2.35619, +2.35619]` rad = 270°, range `0.12–12.0 m`, `10 Hz`, `ignition_frame_id=lidar_link`, topic `/scan`).
  - Gazebo plugins: `ignition::gazebo::systems::DiffDrive` (`topic=/cmd_vel`, `odom_topic=/odom`, `tf_topic=/tf`, `frame_id=odom`, `child_frame_id=base_footprint`, `30 Hz`) and `ignition::gazebo::systems::JointStatePublisher` (`left_wheel_joint`, `right_wheel_joint` -> `/joint_states`).
- `urdf/materials.xacro`: Named RViz/URDF material colors (`cafeflow_white`, `cafeflow_teal`, `cafeflow_amber`, `cafeflow_dark_grey`, `cafeflow_rubber`, `cafeflow_metal`).
- `worlds/test_arena.sdf` & `launch/display_robot.launch.py`: Standalone test arena with a `test_box` at `(2.0, 0.0)` for validating URDF spawning, LiDAR ranges, odometry, and drive response before introducing the restaurant world.

### Dependencies
`robot_state_publisher`, `joint_state_publisher`, `xacro`, `ros_gz_sim`, `ros_gz_bridge`, `rviz2`.

---

## 2. `cafeflow_gazebo` (`ament_cmake`)

Provides the custom restaurant world, location coordinates, and simulation spawn launch.

### Key Files
- `worlds/restaurant.sdf`: World `cafeflow_restaurant` loading `Physics`, `UserCommands`, `SceneBroadcaster`, and `Sensors` (`<render_engine>ogre2</render_engine>`). Models a 12 m × 10 m interior (`x ∈ [-6, 6]`, `y ∈ [-5, 5]`), kitchen partition along `x=-2.2` with a `2.2 m` doorway (`y ∈ [-1.1, 1.1]`), kitchen counter (`-5.1, 0.0`), three cylindrical-pedestal dining tables (`table_1` at `(0.8, 2.8)`, `table_2` at `(4.0, 2.5)`, `table_3` at `(3.5, -2.5)`), east sideboard, south waiter station, corner planter, and visual floor zones (`home_pad`, `kitchen_floor_zone`).
- `config/locations.yaml`: Single source of truth for `home`, `kitchen`, `table_1`, `table_2`, and `table_3` coordinates `(x, y, z, yaw)`.
- `launch/restaurant_sim.launch.py`: Reads `home` from `locations.yaml` to spawn `cafeflow_bot`, launches `ign gazebo` inside a `GroupAction` setting `LIBGL_ALWAYS_SOFTWARE=1` (for WSLg Mesa D3D12 `ogre2` compatibility), starts `robot_state_publisher`, and configures `ros_gz_bridge` `parameter_bridge` for `/clock`, `/cmd_vel`, `/odom`, `/tf`, `/scan`, and `/joint_states`.

### Dependencies
`cafeflow_description`, `robot_state_publisher`, `ros_gz_sim`, `ros_gz_bridge`, `xacro`.

---

## 3. `cafeflow_navigation` (`ament_cmake`)

Provides the static occupancy map and Nav2 stack configuration.

### Key Files
- `scripts/generate_map.py`: Generates `maps/restaurant_map.pgm` (`256 × 216`, `0.05 m/px`, origin `[-6.4, -5.4, 0.0]`) and `maps/restaurant_map.yaml` directly from the exact wall/table coordinates of `restaurant.sdf`, asserting ≥ `0.55 m` obstacle clearance at every waypoint in `locations.yaml`.
- `config/nav2_params.yaml`: Configures `amcl`, `bt_navigator`, `controller_server` (`DWBLocalPlanner`), `local_costmap`, `global_costmap`, `map_server`, `planner_server` (`NavfnPlanner` with `use_astar: true`), `smoother_server`, `behavior_server`, `waypoint_follower`, and `velocity_smoother`.
- `launch/navigation.launch.py`: Includes `nav2_bringup/launch/bringup_launch.py` with `use_sim_time`, `map`, `params_file`, `autostart=True`, and optional `rviz2`.

### Dependencies
`nav2_bringup`, `navigation2`, `cafeflow_gazebo`, `rviz2`.

---

## 4. `cafeflow_interfaces` (`ament_cmake` / `rosidl_default_generators`)

Defines custom ROS 2 messages and services:
- Messages: `msg/OrderItem.msg`, `msg/RobotStatus.msg`, `msg/DeliveryEvent.msg`.
- Services: `srv/SubmitOrder.srv`, `srv/ConfirmAction.srv`, `srv/CancelOrder.srv`, `srv/GetStatus.srv`.

---

## 5. `cafeflow_core` (`ament_python`)

Implements the modular task orchestration engine and CLI.

### Source Modules (`cafeflow_core/`)
- `models.py`: `OrderState`, `RobotState`, `VALID_ORDER_TRANSITIONS`, `VALID_ROBOT_TRANSITIONS`, `Order` dataclass, `utc_iso_now()`.
- `config_loader.py`: `LocationPose` dataclass and `RestaurantConfig` (loads `locations.yaml`, normalizes table identifiers).
- `order_manager.py`: `OrderManager` (order creation, validation, batch pickup tracking, tray item inspection, cancellations).
- `navigation_manager.py`: `NavigationManager` (async `NavigateToPose` client, goal-sequence IDs, nav timeout timer, full cancel-result synchronization).
- `confirmation_manager.py`: `ConfirmationManager` (non-blocking timer-based kitchen/table confirmation windows).
- `robot_monitor.py`: `RobotMonitor` (publishes `/cafeflow/status`, `/cafeflow/events`, `/cafeflow/orders`, builds `OrderItem[]`).
- `task_executor.py`: `CafeFlowManagerNode` (unified FSM, ROS 2 service callbacks, dynamic parameter callback, heartbeat timer).
- `cafeflow_node.py`: Entry point `cafeflow_node` running `CafeFlowManagerNode` in `MultiThreadedExecutor(num_threads=4)`.
- `cli.py`: Entry point `cafeflow_cli` implementing `order`, `confirm`, `cancel`, and `status` subcommands.
- `test/test_order_and_config.py`: `pytest` unit tests for config normalization, order lifecycle, tray tracking, invalid transition guards, and FSM transition maps.

---

## 6. `cafeflow_bringup` (`ament_cmake`)

Master simulation bringup package.
- `launch/cafeflow_sim.launch.py`: Includes `restaurant_sim.launch.py` and `navigation.launch.py`, and launches `cafeflow_core/cafeflow_node` (`name='cafeflow_manager'`) with configurable launch arguments `headless`, `rviz`, `confirmation_timeout_sec`, `require_kitchen_confirmation`, and `require_table_confirmation`.
