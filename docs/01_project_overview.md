# 01 – Project Overview

## Project Objective

**CaféFlow** is an autonomous restaurant delivery robot system built on **ROS 2 Humble**, **Gazebo Fortress**, and **Nav2**. The robot operates as an indoor restaurant butler responsible for collecting food orders from a kitchen counter and delivering them autonomously to requested dining tables (`table_1`, `table_2`, `table_3`), handling confirmations, timeouts, cancellations, multi-table batches, and return-to-kitchen recovery routes before returning to its `home` charging dock.

## Problem Being Solved

Autonomous indoor service robots cannot rely on naive point-to-point scripts. Real restaurant delivery workflows must handle:

- **Asynchronously arriving orders** (single-table or multi-table batches) with table validation.
- **Unconfirmed pickups or deliveries** where a kitchen or customer fails to confirm within a bounded wait time.
- **In-flight cancellations** both before food pickup (en route to the kitchen) and after food pickup (en route to a customer table or mid-batch).
- **Physical tray consistency**: undelivered food loaded onto the robot's tray must be returned to the kitchen before the robot docks at `home`.
- **Real autonomous navigation** using sensor feedback (2D LiDAR + odometry + AMCL + costmaps + planners/controllers) rather than hard-coded velocity commands or teleportation.

## Key Capabilities & Features

1. **Custom Differential-Drive Robot (`cafeflow_bot`)** defined from scratch in Xacro/URDF (`cafeflow_description`) with two drive wheels, front/rear low-friction casters, a rear-column delivery tray, and a 270° front-mounted 2D `gpu_lidar`.
2. **Custom Restaurant Simulation (`cafeflow_gazebo`)** featuring a 12 m × 10 m floorplan, kitchen room with a 2.2 m doorway, kitchen counter, three customer dining tables, furniture landmarks, and externalized location coordinates in `locations.yaml`.
3. **Full Nav2 Navigation Stack (`cafeflow_navigation`)** using a pixel-matched 256 × 216 occupancy map (`0.05 m/px`), AMCL localization, `NavfnPlanner` (A*), `DWBLocalPlanner`, global/local costmaps, `behavior_server` recoveries, and `velocity_smoother`.
4. **Event-Driven Finite State Machine (`cafeflow_core`)** built on `rclpy` with `MultiThreadedExecutor` and `ReentrantCallbackGroup`, supporting non-blocking async `NavigateToPose` goals, timer-driven confirmation timeouts, and explicit state transition validation.
5. **Custom ROS 2 Interfaces (`cafeflow_interfaces`)** defining `OrderItem`, `RobotStatus`, `DeliveryEvent`, `SubmitOrder`, `ConfirmAction`, `CancelOrder`, and `GetStatus`.
6. **Terminal CLI (`cafeflow_cli`)** for submitting orders, confirming arrivals, cancelling active orders/tables, and inspecting live robot/order status.

## Technology Stack

| Layer | Technology |
|---|---|
| Operating System | Ubuntu 22.04 LTS (Jammy Jellyfish) |
| Middleware | ROS 2 Humble Hawksbill (`rclpy`, `ament_cmake`, `ament_python`) |
| Simulation | Gazebo Fortress (`ign-gazebo6` 6.18.0) + `ros_gz_sim` / `ros_gz_bridge` |
| Navigation | Nav2 (`nav2_bringup`, AMCL, `NavfnPlanner`, `DWBLocalPlanner`, Costmap2D) |
| Robot Modeling | URDF / Xacro, `robot_state_publisher`, `tf2_ros` |
| Visualization | RViz2 |
| Language & Testing | Python 3.10, `pytest`, CMake |
