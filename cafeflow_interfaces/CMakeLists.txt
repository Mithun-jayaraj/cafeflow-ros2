cmake_minimum_required(VERSION 3.8)
project(cafeflow_interfaces)

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/OrderItem.msg"
  "msg/RobotStatus.msg"
  "msg/DeliveryEvent.msg"
  "srv/SubmitOrder.srv"
  "srv/ConfirmAction.srv"
  "srv/CancelOrder.srv"
  "srv/GetStatus.srv"
)

ament_export_dependencies(rosidl_default_runtime)
ament_package()
