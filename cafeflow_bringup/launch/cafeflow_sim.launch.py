import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    pkg_gazebo = get_package_share_directory('cafeflow_gazebo')
    pkg_nav = get_package_share_directory('cafeflow_navigation')

    headless = LaunchConfiguration('headless')
    rviz = LaunchConfiguration('rviz')
    confirmation_timeout = LaunchConfiguration('confirmation_timeout_sec')
    require_kitchen_confirmation = LaunchConfiguration('require_kitchen_confirmation')
    require_table_confirmation = LaunchConfiguration('require_table_confirmation')

    sim_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_gazebo, 'launch', 'restaurant_sim.launch.py')
        ),
        launch_arguments={'headless': headless}.items(),
    )

    nav_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_nav, 'launch', 'navigation.launch.py')
        ),
        launch_arguments={
            'use_sim_time': 'true',
            'rviz': rviz,
        }.items(),
    )

    cafeflow_node = Node(
        package='cafeflow_core',
        executable='cafeflow_node',
        name='cafeflow_manager',
        output='screen',
        parameters=[{
            'use_sim_time': True,
            'confirmation_timeout_sec': ParameterValue(confirmation_timeout, value_type=float),
            'require_kitchen_confirmation': ParameterValue(
                require_kitchen_confirmation, value_type=bool
            ),
            'require_table_confirmation': ParameterValue(
                require_table_confirmation, value_type=bool
            ),
        }],
    )

    return LaunchDescription([
        DeclareLaunchArgument('headless', default_value='false'),
        DeclareLaunchArgument('rviz', default_value='true'),
        DeclareLaunchArgument('confirmation_timeout_sec', default_value='10.0'),
        DeclareLaunchArgument('require_kitchen_confirmation', default_value='true'),
        DeclareLaunchArgument('require_table_confirmation', default_value='true'),
        sim_launch,
        nav_launch,
        cafeflow_node,
    ])
