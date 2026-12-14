# 08 – Order Management

Implemented in `cafeflow_core/order_manager.py` (`OrderManager`) and `cafeflow_core/models.py` (`Order`, `OrderState`).

## Order Creation & Validation

1. `OrderManager.submit_orders(raw_tables)` receives a list of table strings (e.g. `["table_1", "2", "Table 3"]`).
2. Each entry is normalized via `RestaurantConfig.normalize_table_id()` using case-insensitive matching and regex `r'(?:table_?)?(\d+)'`:
   - `"1"`, `"table 1"`, `"Table_1"`, `"table-1"` -> `"table_1"`.
3. If any table is not present in `locations.yaml`, the entire `SubmitOrder` request is rejected (`accepted=False`) with an explicit error listing valid tables (`table_1, table_2, table_3`).
4. Valid orders receive sequential unique identifiers (`ORD-0001`, `ORD-0002`, ...) and are initialized in `OrderState.PENDING` with UTC ISO-8601 `created_at` and `updated_at` timestamps.

## Order States & Allowed Transitions

| Order State | Terminal? | Valid Next States | When Entered |
|---|---|---|---|
| `PENDING` | No | `IN_PROGRESS`, `CANCELLED`, `FAILED` | Created by `submit_orders()`. |
| `IN_PROGRESS` | No | `DELIVERED`, `SKIPPED`, `CANCELLED`, `FAILED` | Robot begins navigating to this order's table. |
| `DELIVERED` | Yes | *(none)* | Table delivery confirmed (`picked_up` cleared to `False`). |
| `SKIPPED` | Yes | *(none)* | Table confirmation timed out or rejected (`picked_up` stays `True`). |
| `CANCELLED` | Yes | *(none)* | Cancelled via `/cafeflow/cancel_order` (`picked_up` stays as-is). |
| `FAILED` | Yes | *(none)* | Kitchen failed/timed out or Nav2 aborted reaching the table. |

## Multiple-Order & Tray Tracking Logic

Every `Order` tracks a boolean `picked_up` flag independently from `status`:

- Before kitchen confirmation, `picked_up` is `False`. Cancelling an order before pickup leaves `picked_up == False`.
- `mark_batch_picked_up(batch_ids)` sets `picked_up = True` on all non-terminal orders loaded at the kitchen.
- `next_pending_order(batch_ids)` returns the first order still in `OrderState.PENDING`, automatically bypassing any orders already marked `CANCELLED` mid-batch (Test Case 7).
- Upon delivery confirmation at a table, `order.picked_up = False` because the food has left the tray.
- `has_unreturned_tray_items(batch_ids)` returns `True` if any order in the batch still satisfies `order.picked_up and order.status != OrderState.DELIVERED` (covering `SKIPPED` in Test 3B/6 and post-pickup `CANCELLED` in Test 4B/7).
- `clear_tray(batch_ids)` clears `picked_up = False` when the robot returns to `kitchen`.
