# 14 – Troubleshooting

## 1. Build Failures (`colcon build`)

- **Spaces/parentheses in workspace path:** CMake and `ament_cmake` reject paths with spaces or parentheses (e.g. `New folder (3)`). Always keep or build the workspace in a clean Linux path such as `~/cafeflow_ws`.
- **Missing `rosidl_default_generators` or `PyYAML`:**
  Run `rosdep install --from-paths src --ignore-src -r -y` after sourcing `/opt/ros/humble/setup.bash`.
- **`cafeflow_interfaces` not found when building `cafeflow_core`:**
  Build the full workspace (`colcon build`) rather than `--packages-select cafeflow_core` on a fresh build so `cafeflow_interfaces` is generated first.

## 2. Package Discovery Failures

- **Symptom:** `Package 'cafeflow_bringup' not found` or `cafeflow_cli` not found.
- **Fix:** Ensure both ROS 2 Humble and your workspace overlay are sourced in every terminal:
  ```bash
  source /opt/ros/humble/setup.bash
  source ~/cafeflow_ws/install/setup.bash
  ```

## 3. Topic Communication & Gazebo Bridge Issues

- **No `/scan` or `/odom` messages:**
  Check that `ros_gz_bridge` `parameter_bridge` started cleanly and `/clock` is publishing (`ros2 topic hz /clock`).
- **`Ogre::UnimplementedException: GL3PlusTextureGpu::copyTo` under WSL2:**
  Gazebo Fortress `ogre2` requires `LIBGL_ALWAYS_SOFTWARE=1` on Mesa D3D12. This is already configured inside `cafeflow_gazebo/launch/restaurant_sim.launch.py` and `cafeflow_description/launch/display_robot.launch.py`.
- **`Unable to open display :0` in WSL2:**
  WSLg's X11 socket stopped. Run `wsl --shutdown` from Windows PowerShell, wait 2 seconds, and restart `wsl -d Ubuntu-22.04`.

## 4. Navigation & TF Errors

- **Goal rejected immediately after launch:**
  Nav2 lifecycle nodes take ~10–15 seconds to configure and activate. Wait until `lifecycle_manager_navigation` prints `Managed nodes are active` (or check `ros2 lifecycle get /bt_navigator` returns `active [3]`).
- **TF lookup errors (`map -> base_footprint` missing):**
  Verify `amcl` is active, `/scan` is publishing, and `set_initial_pose: true` is enabled in `cafeflow_navigation/config/nav2_params.yaml`.
- **Robot fails to plan through doorway or near tables:**
  Ensure `restaurant_map.pgm` matches `restaurant.sdf` (regenerate via `cafeflow_navigation/scripts/generate_map.py` if world geometry changed) and check `robot_radius: 0.23` / `inflation_radius: 0.42` in `nav2_params.yaml`.

## 5. Confirmation Timeouts & Stuck State

- **Confirmations rejected (`Location mismatch`):**
  Verify which state/destination the robot is currently waiting at with `ros2 run cafeflow_core cafeflow_cli status` before calling `confirm`.
- **Timeout happens too fast/slow:**
  Adjust dynamically: `ros2 param set /cafeflow_manager confirmation_timeout_sec 15.0`.
- **Resetting between test runs:**
  ```bash
  ros2 service call /cafeflow/reset_state std_srvs/srv/Trigger "{}"
  ```
