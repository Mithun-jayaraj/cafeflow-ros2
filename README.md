# CaféFlow – Autonomous Restaurant Delivery Robot (ROS 2 Humble)

**CaféFlow** is a ROS 2 Humble autonomous mobile robot system for indoor restaurant delivery. Built from scratch using **Xacro/URDF**, **Gazebo Fortress**, **Nav2**, and a modular event-driven **`rclpy`** Finite State Machine, the robot (`cafeflow_bot`) navigates autonomously between a `home` dock, a `kitchen` pickup counter, and three customer tables (`table_1`, `table_2`, `table_3`)—handling confirmations, configurable timeouts, mid-route cancellations, multi-order batches, and return-to-kitchen recovery routes.

---

## Project Objective

Demonstrate a production-structured ROS 2 service robotics architecture where a single reusable, non-blocking task execution engine coordinates real autonomous Nav2 navigation and physical tray state invariants across normal deliveries, timeouts, cancellations, and multi-table workflows without teleportation or scenario-hardcoded scripts.

---

## Key Features

- **Custom Differential-Drive Robot (`cafeflow_bot`)**: Xacro/URDF model with dual drive wheels, front/rear casters, rear-mounted tray column, food delivery tray, and an unobstructed 270° front 2D `gpu_lidar`.
- **Custom Gazebo Restaurant World**: 12 m × 10 m floorplan with kitchen partition, 2.2 m doorway, counter, three dining tables, furniture landmarks, and externalized pose configuration (`locations.yaml`).
- **Real Autonomous Navigation (Nav2)**: 256 × 216 occupancy map (`0.05 m/px`), AMCL localization, `NavfnPlanner` (A*), `DWBLocalPlanner`, costmaps, recovery behaviors, and `velocity_smoother`.
- **Event-Driven Finite State Machine**: Explicit validated transitions (`IDLE`, `NAVIGATING_TO_KITCHEN`, `WAITING_FOR_KITCHEN_CONFIRMATION`, `NAVIGATING_TO_TABLE`, `WAITING_FOR_TABLE_CONFIRMATION`, `RETURNING_TO_KITCHEN`, `RETURNING_HOME`, `TASK_COMPLETED`, `TASK_FAILED`, `RECOVERY`).
- **Multi-Order & Tray Invariant Engine**: Tracks each order independently (`PENDING`, `IN_PROGRESS`, `DELIVERED`, `SKIPPED`, `CANCELLED`, `FAILED`) and routes back to `kitchen` before `home` whenever unreturned food remains on the tray.
- **Cancellation-Aware Execution**: Uses `MultiThreadedExecutor` (`ReentrantCallbackGroup`) and waits for full Nav2 `NavigateToPose` cancellation handshakes before dispatching recovery goals.
- **Custom ROS 2 Interfaces & CLI**: Typed `.msg`/`.srv` contracts (`cafeflow_interfaces`) and `cafeflow_cli` for terminal operations.

---

## Technology Stack

- **OS:** Ubuntu 22.04 LTS (native or Windows 11 WSL2 with WSLg)
- **ROS 2:** Humble Hawksbill (`rclpy`, `ament_cmake`, `ament_python`, `robot_state_publisher`, `tf2_ros`)
- **Simulator:** Gazebo Fortress (`ign-gazebo6` 6.18.0, `ros_gz_sim`, `ros_gz_bridge`)
- **Navigation:** Nav2 (`nav2_bringup`, AMCL, `NavfnPlanner`, `DWBLocalPlanner`, `behavior_server`)
- **Visualization & Testing:** RViz2, `pytest`

---

## System Architecture

```mermaid
flowchart LR
    CLI["cafeflow_cli / Services"] --> TE["cafeflow_manager (FSM + Order/Confirm/Monitor)"]
    CFG["locations.yaml"] --> TE
    TE <-->|"NavigateToPose Action"| NAV2["Nav2 (AMCL + Navfn + DWB + Costmaps)"]
    NAV2 -->|"/cmd_vel"| BR["ros_gz_bridge"]
    BR <--> GZ["Gazebo Fortress (cafeflow_bot + restaurant.sdf)"]
    GZ -->|"/scan, /odom, /tf, /clock, /joint_states"| BR
    BR --> NAV2
```

---

## Package Overview

| Package | Build Type | Description |
|---|---|---|
| [`cafeflow_description`](cafeflow_description/) | `ament_cmake` | Custom `cafeflow_bot` Xacro/URDF, materials, RViz view, and standalone test world. |
| [`cafeflow_gazebo`](cafeflow_gazebo/) | `ament_cmake` | Custom restaurant SDF world, `locations.yaml` poses, and Gazebo + bridge spawn launch. |
| [`cafeflow_navigation`](cafeflow_navigation/) | `ament_cmake` | Occupancy grid map (`restaurant_map.yaml`/`.pgm`), map generator, and Nav2 parameters/launch. |
| [`cafeflow_interfaces`](cafeflow_interfaces/) | `ament_cmake` | Custom `.msg` (`OrderItem`, `RobotStatus`, `DeliveryEvent`) and `.srv` (`SubmitOrder`, `ConfirmAction`, `CancelOrder`, `GetStatus`). |
| [`cafeflow_core`](cafeflow_core/) | `ament_python` | FSM orchestrator, order/navigation/confirmation/monitor modules, `cafeflow_cli`, and unit tests. |
| [`cafeflow_bringup`](cafeflow_bringup/) | `ament_cmake` | Top-level bringup (`cafeflow_sim.launch.py`) launching Gazebo, Nav2, RViz2, and `cafeflow_manager`. |

---

## Installation Prerequisites

On **Ubuntu 22.04 LTS** with ROS 2 Humble installed:

```bash
sudo apt-get update && sudo apt-get install -y \
  ros-humble-desktop \
  ros-humble-navigation2 \
  ros-humble-nav2-bringup \
  ros-humble-slam-toolbox \
  ros-humble-robot-localization \
  ros-humble-tf2-tools \
  ros-humble-robot-state-publisher \
  ros-humble-joint-state-publisher \
  ros-humble-xacro \
  ros-humble-ros-gz \
  python3-colcon-common-extensions \
  python3-rosdep \
  python3-pytest \
  python3-yaml
```

See [docs/11_installation_and_setup.md](docs/11_installation_and_setup.md) for full repository setup steps.

---

## Build Instructions

```bash
mkdir -p ~/cafeflow_ws/src
cd ~/cafeflow_ws/src
git clone https://github.com/Mithun-jayaraj/cafeflow-ros2.git

cd ~/cafeflow_ws
source /opt/ros/humble/setup.bash
rosdep install --from-paths src --ignore-src -r -y
colcon build --symlink-install
source install/setup.bash
```

Run unit tests:

```bash
python3 -m pytest src/cafeflow-ros2/cafeflow_core/test/test_order_and_config.py -v
```

---

## Launch Instructions

Launch the full simulation (Gazebo Fortress + Robot + Nav2 + `cafeflow_manager` + RViz2):

```bash
ros2 launch cafeflow_bringup cafeflow_sim.launch.py
```

Optional launch arguments:

```bash
# Headless simulation (no Gazebo/RViz GUI)
ros2 launch cafeflow_bringup cafeflow_sim.launch.py headless:=true rviz:=false

# Custom confirmation timeout & kitchen auto-collection
ros2 launch cafeflow_bringup cafeflow_sim.launch.py confirmation_timeout_sec:=5.0 require_kitchen_confirmation:=false
```

---

## CLI Usage

```bash
# Submit single or multiple orders
ros2 run cafeflow_core cafeflow_cli order table_1
ros2 run cafeflow_core cafeflow_cli order table_1 table_2 table_3

# Confirm arrival at kitchen or a table
ros2 run cafeflow_core cafeflow_cli confirm kitchen
ros2 run cafeflow_core cafeflow_cli confirm table_1

# Cancel a specific table, order ID, or all active orders
ros2 run cafeflow_core cafeflow_cli cancel --table table_2
ros2 run cafeflow_core cafeflow_cli cancel --order-id ORD-0002
ros2 run cafeflow_core cafeflow_cli cancel --all

# Check current robot state and order list
ros2 run cafeflow_core cafeflow_cli status
```

---

## Monitoring & Debugging Commands

```bash
# Stream timestamped FSM and order events
ros2 topic echo /cafeflow/events

# Stream latched/periodic RobotStatus messages
ros2 topic echo /cafeflow/status

# Tune confirmation timeout dynamically without restarting
ros2 param set /cafeflow_manager confirmation_timeout_sec 5.0

# Reset FSM & order history cleanly between runs
ros2 service call /cafeflow/reset_state std_srvs/srv/Trigger "{}"
```

---

## Seven Assessment Scenarios

| # | Scenario | Workflow |
|---|---|---|
| **1** | Normal Single Order | `Home -> Kitchen (auto-collect, no confirmation) -> Table -> Home` |
| **2** | Missing Confirmation | `Home -> Kitchen -> Configurable Timeout -> Home` |
| **3** | Confirmation Failure & Recovery | **3A:** Kitchen timeout -> `Home`. **3B:** Table timeout -> `Kitchen` -> `Home` |
| **4** | Order Cancellation | **4A:** Cancel en route to kitchen -> `Home`. **4B:** Cancel en route to table -> `Kitchen` -> `Home` |
| **5** | Multiple Orders | `Home -> Kitchen -> Table 1 -> Table 2 -> Table 3 -> Home` |
| **6** | Missing Confirmation in Batch | `Home -> Kitchen -> Table 1 (timeout/skip) -> Table 2 -> Table 3 -> Kitchen -> Home` |
| **7** | Cancellation in Batch | `Home -> Kitchen -> Table 1 -> Skip cancelled Table 2 -> Table 3 -> Kitchen -> Home` |

Detailed commands, expected transitions, and verification steps for every scenario are documented in [docs/13_testing_and_assessment_scenarios.md](docs/13_testing_and_assessment_scenarios.md).

---

## Documentation

- [01 – Project Overview](docs/01_project_overview.md)
- [02 – System Architecture](docs/02_system_architecture.md)
- [03 – Workspace Structure](docs/03_workspace_structure.md)
- [04 – Package Documentation](docs/04_package_documentation.md)
- [05 – ROS 2 Communication](docs/05_ros2_communication.md)
- [06 – Navigation and Nav2](docs/06_navigation_and_nav2.md)
- [07 – State Machine and Workflow](docs/07_state_machine_and_workflow.md)
- [08 – Order Management](docs/08_order_management.md)
- [09 – Confirmation and Timeout](docs/09_confirmation_and_timeout.md)
- [10 – Cancellation and Recovery](docs/10_cancellation_and_recovery.md)
- [11 – Installation and Setup](docs/11_installation_and_setup.md)
- [12 – Build and Execution](docs/12_build_and_execution.md)
- [13 – Testing and Assessment Scenarios](docs/13_testing_and_assessment_scenarios.md)
- [14 – Troubleshooting](docs/14_troubleshooting.md)
- [15 – Interview Preparation](docs/15_interview_preparation.md)

---

## Project Limitations

- **WSLg Software OpenGL for Gazebo `gpu_lidar`:** Under Windows 11 WSLg (Mesa D3D12 OpenGL 4.1), Gazebo Fortress `ogre2` `gpu_lidar` requires `LIBGL_ALWAYS_SOFTWARE=1` (scoped to Gazebo inside `restaurant_sim.launch.py` and `display_robot.launch.py`).
- **Static Environment Assumptions:** Navigation uses a static occupancy map matching `restaurant.sdf` alongside live `/scan` obstacle layers; dynamic moving actors (walking waiters/customers) are not spawned in the current world.
- **Single-Robot Fleet:** `cafeflow_manager` operates without ROS namespaces for a single robot (`cafeflow_bot`).

---

## Future Improvements

- Add dynamic moving actors in Gazebo to benchmark Nav2 local replanning under crowd traffic.
- Support route optimization (nearest-table ordering) for large multi-table batches.
- Add multi-robot namespace support (`use_namespace:=true`) and battery docking simulation.
- Add launch-testing integration tests (`launch_testing`) for CI execution.
