# 02 – System Architecture

## High-Level ROS 2 Architecture

CaféFlow separates simulation, navigation, ROS interface definitions, and business-logic task orchestration across six modular ROS 2 packages. At runtime, Gazebo Fortress simulates physics, differential-drive kinematics, and the 2D LiDAR; `ros_gz_bridge` bridges simulation topics into ROS 2; Nav2 handles localization, path planning, and trajectory tracking; and `cafeflow_manager` (`cafeflow_node`) orchestrates orders, confirmations, cancellations, navigation goals, and status telemetry.

```mermaid
flowchart TB
    subgraph User["Operator / Test Clients"]
        CLI["cafeflow_cli (ros2 run cafeflow_core cafeflow_cli)"]
        SRV["ROS 2 Service / Topic Callers"]
    end

    subgraph Core["cafeflow_core (cafeflow_manager node, MultiThreadedExecutor)"]
        OM["OrderManager\n(order_manager.py)"]
        CM["ConfirmationManager\n(confirmation_manager.py)"]
        TE["CafeFlowManagerNode FSM\n(task_executor.py)"]
        NM["NavigationManager\n(navigation_manager.py)"]
        RM["RobotMonitor\n(robot_monitor.py)"]
        CFG["RestaurantConfig\n(config_loader.py)"]
    end

    subgraph Nav2["cafeflow_navigation (nav2_bringup)"]
        MAP["map_server\n(restaurant_map.yaml)"]
        AMCL["amcl\n(map -> odom TF)"]
        BT["bt_navigator\n(NavigateToPose Server)"]
        PLAN["planner_server\n(NavfnPlanner A*)"]
        CTRL["controller_server\n(DWBLocalPlanner)"]
        VEL["velocity_smoother"]
    end

    subgraph Sim["cafeflow_gazebo + cafeflow_description"]
        GZ["Gazebo Fortress\n(restaurant.sdf + cafeflow_bot)"]
        BR["ros_gz_bridge\n(/clock, /cmd_vel, /odom, /tf, /scan, /joint_states)"]
        RSP["robot_state_publisher\n(URDF static & wheel TF)"]
    end

    CLI -->|"SubmitOrder / ConfirmAction / CancelOrder / GetStatus"| TE
    SRV --> TE
    CFG -->|"locations.yaml"| OM
    CFG -->|"locations.yaml"| NM
    TE --> OM
    TE --> CM
    TE --> NM
    TE --> RM
    RM -->|"/cafeflow/status, /cafeflow/events, /cafeflow/orders"| User
    NM <-->|"NavigateToPose Action"| BT
    BT --> PLAN
    BT --> CTRL
    CTRL --> VEL
    VEL -->|"/cmd_vel"| BR
    BR <--> GZ
    GZ -->|"/scan, /odom, /tf, /joint_states, /clock"| BR
    BR --> AMCL
    BR --> RSP
    MAP --> AMCL
    MAP --> PLAN
```

## Package Dependency Graph

```mermaid
flowchart LR
    DESC["cafeflow_description"] --> GZ["cafeflow_gazebo"]
    GZ --> NAV["cafeflow_navigation"]
    GZ --> CORE["cafeflow_core"]
    IFACE["cafeflow_interfaces"] --> CORE
    DESC --> BRING["cafeflow_bringup"]
    GZ --> BRING
    NAV --> BRING
    IFACE --> BRING
    CORE --> BRING
```

## Runtime Nodes & Responsibilities

| Node / Process | Package | Responsibility |
|---|---|---|
| `ign gazebo` | `ros_gz_sim` | Simulates restaurant physics, `DiffDrive`, `JointStatePublisher`, and `gpu_lidar`. |
| `parameter_bridge` | `ros_gz_bridge` | Bridges `/clock`, `/cmd_vel`, `/odom`, `/tf`, `/scan`, and `/joint_states` between Gazebo and ROS 2. |
| `robot_state_publisher` | `robot_state_publisher` | Publishes `/robot_description` and TF links from `cafeflow_bot.urdf.xacro` + `/joint_states`. |
| `map_server` | `nav2_map_server` | Serves `restaurant_map.yaml` / `restaurant_map.pgm` on `/map`. |
| `amcl` | `nav2_amcl` | Estimates `map -> odom` transform from `/scan` and `/map` using `DifferentialMotionModel`. |
| `planner_server`, `controller_server`, `behavior_server`, `bt_navigator`, `smoother_server`, `velocity_smoother`, `waypoint_follower` | `nav2_bringup` | Executes `NavigateToPose` actions with global/local costmaps and recovery behaviors. |
| `cafeflow_manager` | `cafeflow_core` | Runs `CafeFlowManagerNode` hosting `OrderManager`, `NavigationManager`, `ConfirmationManager`, `RobotMonitor`, and the delivery FSM. |
| `rviz2` (optional) | `rviz2` | Displays robot model, map, costmaps, laser scan, and paths when `rviz:=true`. |

## Concurrency & Non-Blocking Design

`cafeflow_node.py` runs `CafeFlowManagerNode` inside a `MultiThreadedExecutor(num_threads=4)` with a single `ReentrantCallbackGroup` shared across service servers, topic subscribers, timers, and the `NavigateToPose` action client. Shared state mutations in `CafeFlowManagerNode` are guarded by a reentrant lock (`threading.RLock()`), while navigation goals, confirmation timeouts, and post-task idle transitions are driven completely asynchronously via action futures and ROS 2 one-shot timers so callbacks never block the executor.
