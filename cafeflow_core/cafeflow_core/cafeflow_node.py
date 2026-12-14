"""Entrypoint for the CaféFlow ROS 2 manager node."""

import rclpy
from rclpy.executors import MultiThreadedExecutor

from .task_executor import CafeFlowManagerNode


def main(args=None) -> None:
    rclpy.init(args=args)
    node = CafeFlowManagerNode()
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        executor.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
