# 03 – Workspace Structure

## Repository Layout

The `cafeflow-ros2` repository contains the six ROS 2 packages together with the root `README.md`, `docs/`, `.gitignore`, and `.gitattributes`:

```text
cafeflow-ros2/
├── .gitattributes
├── .gitignore
├── README.md
├── docs/
│   ├── 01_project_overview.md
│   ├── 02_system_architecture.md
│   ├── 03_workspace_structure.md
│   ├── 04_package_documentation.md
│   ├── 05_ros2_communication.md
│   ├── 06_navigation_and_nav2.md
│   ├── 07_state_machine_and_workflow.md
│   ├── 08_order_management.md
│   ├── 09_confirmation_and_timeout.md
│   ├── 10_cancellation_and_recovery.md
│   ├── 11_installation_and_setup.md
│   ├── 12_build_and_execution.md
│   ├── 13_testing_and_assessment_scenarios.md
│   ├── 14_troubleshooting.md
│   └── 15_interview_preparation.md
├── cafeflow_description/
│   ├── CMakeLists.txt
│   ├── package.xml
│   ├── launch/
│   │   └── display_robot.launch.py
│   ├── rviz/
│   │   └── robot_view.rviz
│   ├── urdf/
│   │   ├── cafeflow_bot.urdf.xacro
│   │   └── materials.xacro
│   └── worlds/
│       └── test_arena.sdf
├── cafeflow_gazebo/
│   ├── CMakeLists.txt
│   ├── package.xml
│   ├── config/
│   │   └── locations.yaml
│   ├── launch/
│   │   └── restaurant_sim.launch.py
│   └── worlds/
│       └── restaurant.sdf
├── cafeflow_navigation/
│   ├── CMakeLists.txt
│   ├── package.xml
│   ├── config/
│   │   └── nav2_params.yaml
│   ├── launch/
│   │   └── navigation.launch.py
│   ├── maps/
│   │   ├── restaurant_map.pgm
│   │   └── restaurant_map.yaml
│   ├── rviz/
│   │   └── README.md
│   └── scripts/
│       └── generate_map.py
├── cafeflow_interfaces/
│   ├── CMakeLists.txt
│   ├── package.xml
│   ├── msg/
│   │   ├── DeliveryEvent.msg
│   │   ├── OrderItem.msg
│   │   └── RobotStatus.msg
│   └── srv/
│       ├── CancelOrder.srv
│       ├── ConfirmAction.srv
│       ├── GetStatus.srv
│       └── SubmitOrder.srv
├── cafeflow_core/
│   ├── package.xml
│   ├── setup.cfg
│   ├── setup.py
│   ├── resource/
│   │   └── cafeflow_core
│   ├── cafeflow_core/
│   │   ├── __init__.py
│   │   ├── cafeflow_node.py
│   │   ├── cli.py
│   │   ├── config_loader.py
│   │   ├── confirmation_manager.py
│   │   ├── models.py
│   │   ├── navigation_manager.py
│   │   ├── order_manager.py
│   │   ├── robot_monitor.py
│   │   └── task_executor.py
│   └── test/
│       └── test_order_and_config.py
└── cafeflow_bringup/
    ├── CMakeLists.txt
    ├── package.xml
    └── launch/
        └── cafeflow_sim.launch.py
```

## Rationale for Package Separation

| Package | Why It Exists Independently |
|---|---|
| `cafeflow_description` | Isolates robot kinematics, visual/collision geometry, and sensor simulation plugins so the robot can be spawned and verified standalone (`display_robot.launch.py`) or swapped into other worlds. |
| `cafeflow_gazebo` | Separates the restaurant environment (`restaurant.sdf`) and location coordinates (`locations.yaml`) from navigation and control logic. |
| `cafeflow_navigation` | Decouples occupancy maps and Nav2 tuning (`nav2_params.yaml`) from simulation world definitions and task orchestration. |
| `cafeflow_interfaces` | Isolates `.msg` and `.srv` IDL generation (`rosidl_default_generators`) in an `ament_cmake` package so Python/C++ nodes can depend on interfaces cleanly without circular dependencies. |
| `cafeflow_core` | Houses the pure `ament_python` application logic (FSM, order management, async Nav2 client, confirmations, monitoring, CLI, and `pytest` unit tests). |
| `cafeflow_bringup` | Provides the single top-level entry point (`cafeflow_sim.launch.py`) coordinating simulation, Nav2, RViz2, and `cafeflow_manager`. |
