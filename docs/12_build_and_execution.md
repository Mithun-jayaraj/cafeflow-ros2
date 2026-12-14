# 12 – Build and Execution

## Building the Workspace

```bash
cd ~/cafeflow_ws
source /opt/ros/humble/setup.bash
colcon build --symlink-install
source install/setup.bash
```

Expected packages built (`6 packages finished`):
1. `cafeflow_description`
2. `cafeflow_interfaces`
3. `cafeflow_gazebo`
4. `cafeflow_navigation`
5. `cafeflow_core`
6. `cafeflow_bringup`

Verify package registration and unit tests:

```bash
ros2 pkg list | grep cafeflow
python3 -m pytest src/cafeflow-ros2/cafeflow_core/test/test_order_and_config.py -v
```

*(Adjust path to `src/cafeflow_core/test/test_order_and_config.py` if cloned directly as `src/`.)*

## Launch Commands

### 1. Full Simulation (Gazebo + Robot + Nav2 + CaféFlow + RViz2)

```bash
ros2 launch cafeflow_bringup cafeflow_sim.launch.py
```

Launch arguments supported by `cafeflow_sim.launch.py`:

| Argument | Default | Description |
|---|---|---|
| `headless` | `false` | Set `true` to run Gazebo server-only (`-s`). |
| `rviz` | `true` | Set `false` to skip RViz2. |
| `confirmation_timeout_sec` | `10.0` | Timeout in seconds for kitchen/table confirmations. |
| `require_kitchen_confirmation` | `true` | Set `false` to auto-collect at kitchen without confirmation. |
| `require_table_confirmation` | `true` | Set `false` to auto-complete delivery upon table arrival. |

### 2. Standalone Component Launches

```bash
# Phase 3: Standalone robot in test arena
ros2 launch cafeflow_description display_robot.launch.py

# Phase 4: Restaurant world + robot spawn + ros_gz_bridge only
ros2 launch cafeflow_gazebo restaurant_sim.launch.py

# Phase 5: Nav2 stack only (requires simulation running)
ros2 launch cafeflow_navigation navigation.launch.py rviz:=true
```

## CLI Commands (`cafeflow_cli`)

```bash
# Submit single or multiple orders
ros2 run cafeflow_core cafeflow_cli order table_1
ros2 run cafeflow_core cafeflow_cli order table_1 table_2 table_3

# Confirm or reject at kitchen or table
ros2 run cafeflow_core cafeflow_cli confirm kitchen
ros2 run cafeflow_core cafeflow_cli confirm table_1
ros2 run cafeflow_core cafeflow_cli confirm table_1 --reject

# Cancel orders
ros2 run cafeflow_core cafeflow_cli cancel --table table_2
ros2 run cafeflow_core cafeflow_cli cancel --order-id ORD-0002
ros2 run cafeflow_core cafeflow_cli cancel --all

# Check status summary and per-order statuses
ros2 run cafeflow_core cafeflow_cli status
```

## Monitoring & Debugging Commands

```bash
# Watch live timestamped FSM and order events
ros2 topic echo /cafeflow/events

# Watch live robot status snapshots
ros2 topic echo /cafeflow/status

# Watch JSON order list
ros2 topic echo /cafeflow/orders

# Reset FSM & order history cleanly between runs
ros2 service call /cafeflow/reset_state std_srvs/srv/Trigger "{}"

# Tune confirmation timeout live
ros2 param set /cafeflow_manager confirmation_timeout_sec 5.0
```
