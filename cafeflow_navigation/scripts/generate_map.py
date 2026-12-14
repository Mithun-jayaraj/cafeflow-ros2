#!/usr/bin/env python3
"""Generate occupancy map (PGM + YAML) matching cafeflow_gazebo/worlds/restaurant.sdf."""

import math
import os
import yaml


RESOLUTION = 0.05
ORIGIN_X = -6.4
ORIGIN_Y = -5.4
WIDTH_M = 12.8
HEIGHT_M = 10.8

WIDTH_PX = int(round(WIDTH_M / RESOLUTION))   # 256
HEIGHT_PX = int(round(HEIGHT_M / RESOLUTION)) # 216

# Static box obstacles: (cx, cy, size_x, size_y) matching restaurant.sdf
BOX_OBSTACLES = [
    # Outer walls
    (0.0, 5.0, 12.2, 0.2),
    (0.0, -5.0, 12.2, 0.2),
    (-6.0, 0.0, 0.2, 10.0),
    (6.0, 0.0, 0.2, 10.0),
    # Kitchen partition walls
    (-2.2, 3.0, 0.2, 3.8),
    (-2.2, -3.0, 0.2, 3.8),
    # Kitchen counter
    (-5.1, 0.0, 0.8, 4.0),
    # East sideboard & South waiter station
    (5.5, 0.0, 0.5, 2.0),
    (0.8, -4.4, 1.2, 0.6),
]

# Static cylinder obstacles: (cx, cy, radius) matching restaurant.sdf
CIRCLE_OBSTACLES = [
    (0.8, 2.8, 0.40),   # Table 1 pedestal
    (4.0, 2.5, 0.40),   # Table 2 pedestal
    (3.5, -2.5, 0.40),  # Table 3 pedestal
    (5.2, 4.2, 0.30),   # Corner planter
]


def is_occupied(x: float, y: float) -> bool:
    for cx, cy, sx, sy in BOX_OBSTACLES:
        if abs(x - cx) <= sx / 2.0 and abs(y - cy) <= sy / 2.0:
            return True
    for cx, cy, r in CIRCLE_OBSTACLES:
        if math.hypot(x - cx, y - cy) <= r:
            return True
    return False


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    maps_dir = os.path.normpath(os.path.join(script_dir, '..', 'maps'))
    os.makedirs(maps_dir, exist_ok=True)

    pgm_path = os.path.join(maps_dir, 'restaurant_map.pgm')
    yaml_path = os.path.join(maps_dir, 'restaurant_map.yaml')

    # PGM row 0 is top (highest world Y), row HEIGHT_PX-1 is bottom (ORIGIN_Y)
    pixels = bytearray(WIDTH_PX * HEIGHT_PX)
    for row in range(HEIGHT_PX):
        wy = ORIGIN_Y + (HEIGHT_PX - 1 - row + 0.5) * RESOLUTION
        for col in range(WIDTH_PX):
            wx = ORIGIN_X + (col + 0.5) * RESOLUTION
            # Outside outer perimeter -> unknown (205), inside -> free (254) or occupied (0)
            if is_occupied(wx, wy):
                val = 0
            elif wx < -6.1 or wx > 6.1 or wy < -5.1 or wy > 5.1:
                val = 205
            else:
                val = 254
            pixels[row * WIDTH_PX + col] = val

    with open(pgm_path, 'wb') as f:
        header = f"P5\n{WIDTH_PX} {HEIGHT_PX}\n255\n".encode('ascii')
        f.write(header)
        f.write(pixels)

    map_meta = {
        'image': 'restaurant_map.pgm',
        'mode': 'trinary',
        'resolution': RESOLUTION,
        'origin': [ORIGIN_X, ORIGIN_Y, 0.0],
        'negate': 0,
        'occupied_thresh': 0.65,
        'free_thresh': 0.25,
    }
    with open(yaml_path, 'w', encoding='utf-8') as f:
        yaml.safe_dump(map_meta, f, sort_keys=False)

    # Verify all locations.yaml waypoints have safe clearance
    loc_file = os.path.normpath(os.path.join(
        script_dir, '..', '..', 'cafeflow_gazebo', 'config', 'locations.yaml'
    ))
    with open(loc_file, 'r', encoding='utf-8') as f:
        locs = yaml.safe_load(f)['locations']

    for name, pose in locs.items():
        lx, ly = pose['x'], pose['y']
        assert not is_occupied(lx, ly), f"Location {name} ({lx}, {ly}) is inside obstacle!"
        min_d = 999.0
        for cx, cy, sx, sy in BOX_OBSTACLES:
            dx = max(abs(lx - cx) - sx / 2.0, 0.0)
            dy = max(abs(ly - cy) - sy / 2.0, 0.0)
            min_d = min(min_d, math.hypot(dx, dy))
        for cx, cy, r in CIRCLE_OBSTACLES:
            min_d = min(min_d, max(math.hypot(lx - cx, ly - cy) - r, 0.0))
        print(f"Location {name}: ({lx}, {ly}) min obstacle clearance = {min_d:.3f} m")
        assert min_d >= 0.55, f"Location {name} clearance {min_d:.3f}m too tight!"

    print(f"Generated {pgm_path} ({WIDTH_PX}x{HEIGHT_PX}) and {yaml_path}")


if __name__ == '__main__':
    main()
