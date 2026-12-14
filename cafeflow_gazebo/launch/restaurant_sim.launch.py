import os
import yaml

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription, SetEnvironmentVariable
from launch.conditions import IfCondition, UnlessCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    pkg_desc = get_package_share_directory('cafeflow_description')
    pkg_gazebo = get_package_share_directory('cafeflow_gazebo')
    pkg_ros_gz_sim = get_package_share_directory('ros_gz_sim')

    headless = LaunchConfiguration('headless')

    xacro_file = os.path.join(pkg_desc, 'urdf', 'cafeflow_bot.urdf.xacro')
    world_file = os.path.join(pkg_gazebo, 'worlds', 'restaurant.sdf')
    locations_file = os.path.join(pkg_gazebo, 'config', 'locations.yaml')

    with open(locations_file, 'r', encoding='utf-8') as f:
        locations = yaml.safe_load(f)['locations']
    home = locations['home']

    robot_description = ParameterValue(Command(['xacro ', xacro_file]), value_type=str)

    gz_sim_headless = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_ros_gz_sim, 'launch', 'gz_sim.launch.py')
        ),
        launch_arguments={'gz_args': f'-r -s {world_file}'}.items(),
        condition=IfCondition(headless),
    )

    gz_sim_gui = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_ros_gz_sim, 'launch', 'gz_sim.launch.py')
        ),
        launch_arguments={'gz_args': f'-r {world_file}'}.items(),
        condition=UnlessCondition(headless),
    )

    gz_sim_group = GroupAction(
        actions=[
            SetEnvironmentVariable(name='LIBGL_ALWAYS_SOFTWARE', value='1'),
            gz_sim_headless,
            gz_sim_gui,
        ]
    )

    robot_state_publisher = Node(
        package='robot_state_publisher',
        executable='robot_state_publisher',
        output='screen',
        parameters=[{
            'use_sim_time': True,
            'robot_description': robot_description,
        }],
    )

    spawn_robot = Node(
        package='ros_gz_sim',
        executable='create',
        arguments=[
            '-name', 'cafeflow_bot',
            '-x', str(home['x']),
            '-y', str(home['y']),
            '-z', str(home['z']),
            '-Y', str(home['yaw']),
            '-topic', '/robot_description',
        ],
        output='screen',
    )

    bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        arguments=[
            '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock',
            '/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist',
            '/odom@nav_msgs/msg/Odometry[gz.msgs.Odometry',
            '/tf@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V',
            '/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan',
            '/joint_states@sensor_msgs/msg/JointState[gz.msgs.Model',
        ],
        output='screen',
    )

    return LaunchDescription([
        DeclareLaunchArgument('headless', default_value='false', description='Run Gazebo headless'),
        gz_sim_group,
        robot_state_publisher,
        spawn_robot,
        bridge,
    ])
