"""Terminal CLI for interacting with CaféFlow services."""

import argparse
import sys

import rclpy
from rclpy.node import Node

from cafeflow_interfaces.srv import CancelOrder, ConfirmAction, GetStatus, SubmitOrder


def _call_service(node: Node, srv_type, srv_name: str, req):
    client = node.create_client(srv_type, srv_name)
    if not client.wait_for_service(timeout_sec=5.0):
        print(f'ERROR: Service {srv_name} unavailable.', file=sys.stderr)
        return None
    fut = client.call_async(req)
    rclpy.spin_until_future_complete(node, fut, timeout_sec=5.0)
    return fut.result()


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog='cafeflow_cli', description='CaféFlow control CLI')
    sub = parser.add_subparsers(dest='cmd', required=True)

    p_order = sub.add_parser('order', help='Submit one or more table orders')
    p_order.add_argument('tables', nargs='+', help='Table IDs (e.g. table_1 table_2 or 1 2)')

    p_confirm = sub.add_parser('confirm', help='Confirm or reject at current location')
    p_confirm.add_argument('location', nargs='?', default='', help='kitchen or table_1..3')
    p_confirm.add_argument('--order-id', default='')
    p_confirm.add_argument('--reject', action='store_true')

    p_cancel = sub.add_parser('cancel', help='Cancel active order(s)')
    p_cancel.add_argument('--order-id', default='')
    p_cancel.add_argument('--table', default='')
    p_cancel.add_argument('--all', action='store_true')

    sub.add_parser('status', help='Print live robot and order status')

    args = parser.parse_args(argv)
    rclpy.init()
    node = Node('cafeflow_cli')
    try:
        if args.cmd == 'order':
            req = SubmitOrder.Request()
            req.tables = args.tables
            res = _call_service(node, SubmitOrder, '/cafeflow/submit_order', req)
            if res:
                print(f'accepted={res.accepted} order_ids={list(res.order_ids)} msg="{res.message}"')
                sys.exit(0 if res.accepted else 1)
        elif args.cmd == 'confirm':
            req = ConfirmAction.Request()
            req.location = args.location
            req.order_id = args.order_id
            req.confirmed = not args.reject
            res = _call_service(node, ConfirmAction, '/cafeflow/confirm', req)
            if res:
                print(f'accepted={res.accepted} msg="{res.message}"')
                sys.exit(0 if res.accepted else 1)
        elif args.cmd == 'cancel':
            req = CancelOrder.Request()
            req.order_id = args.order_id
            req.table_id = args.table
            req.cancel_all = args.all
            res = _call_service(node, CancelOrder, '/cafeflow/cancel_order', req)
            if res:
                print(f'accepted={res.accepted} cancelled={list(res.cancelled_order_ids)} msg="{res.message}"')
                sys.exit(0 if res.accepted else 1)
        elif args.cmd == 'status':
            res = _call_service(node, GetStatus, '/cafeflow/get_status', GetStatus.Request())
            if res:
                print(res.summary)
                for o in res.orders:
                    print(f'  {o.order_id} | {o.table_id} | {o.status} | {o.note}')
                sys.exit(0 if res.success else 1)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
