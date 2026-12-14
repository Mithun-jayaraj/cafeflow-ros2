# 11 – Installation and Setup

## Target Environment

- **Operating System:** Ubuntu 22.04 LTS (Jammy Jellyfish) — native or Windows 11 WSL2 (`Ubuntu-22.04` with WSLg GUI support)
- **ROS 2 Distribution:** ROS 2 Humble Hawksbill (`ros-humble-desktop`)
- **Simulator:** Gazebo Fortress (`ign-gazebo6` 6.18.0) via `ros-humble-ros-gz`
- **Navigation:** Nav2 (`ros-humble-navigation2`, `ros-humble-nav2-bringup`)
- **Python:** Python 3.10 + `PyYAML` + `pytest`

## Prerequisite APT Packages

Install the required ROS 2 Humble, Gazebo Fortress, Nav2, and build packages on Ubuntu 22.04:

```bash
sudo apt-get update
sudo apt-get install -y locales software-properties-common curl gnupg lsb-release
sudo locale-gen en_US en_US.UTF-8
sudo add-apt-repository -y universe

sudo curl -sSL https://raw.githubusercontent.com/ros/rosdistro/master/ros.key \
  -o /usr/share/keyrings/ros-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/ros-archive-keyring.gpg] \
  http://packages.ros.org/ros2/ubuntu jammy main" | sudo tee /etc/apt/sources.list.d/ros2.list > /dev/null

sudo apt-get update
sudo apt-get install -y \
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
  git \
  python3-pip \
  python3-colcon-common-extensions \
  python3-rosdep \
  python3-pytest \
  python3-yaml
```

## Workspace Cloning & Setup

```bash
mkdir -p ~/cafeflow_ws/src
cd ~/cafeflow_ws/src
git clone https://github.com/Mithun-jayaraj/cafeflow-ros2.git

cd ~/cafeflow_ws
source /opt/ros/humble/setup.bash
sudo rosdep init 2>/dev/null || true
rosdep update
rosdep install --from-paths src --ignore-src -r -y
```

## Environment Sourcing

Add ROS 2 Humble sourcing to `~/.bashrc` for convenience:

```bash
echo "source /opt/ros/humble/setup.bash" >> ~/.bashrc
source ~/.bashrc
```

## WSL2 / WSLg Rendering Note

Under Windows 11 WSLg (Mesa D3D12 OpenGL 4.1), Gazebo Fortress `ogre2` `gpu_lidar` raises `Ogre::UnimplementedException` (`GL3PlusTextureGpu::copyTo`) unless software OpenGL is enabled for Gazebo. Both `cafeflow_description/launch/display_robot.launch.py` and `cafeflow_gazebo/launch/restaurant_sim.launch.py` already handle this automatically (`LIBGL_ALWAYS_SOFTWARE=1` scoped to the `gz_sim` `GroupAction` in `restaurant_sim.launch.py`).
