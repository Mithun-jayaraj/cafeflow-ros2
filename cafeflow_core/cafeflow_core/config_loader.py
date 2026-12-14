"""Configuration loader for restaurant locations and CaféFlow parameters."""

from dataclasses import dataclass
import os
import re
from typing import Dict, List, Optional
import yaml

from ament_index_python.packages import get_package_share_directory


@dataclass(frozen=True)
class LocationPose:
    """2D map pose for a named restaurant waypoint."""

    name: str
    x: float
    y: float
    z: float
    yaw: float
    description: str = ''


class RestaurantConfig:
    """Loads and validates named locations from locations.yaml."""

    def __init__(self, locations_file: Optional[str] = None) -> None:
        if not locations_file:
            pkg_gazebo = get_package_share_directory('cafeflow_gazebo')
            locations_file = os.path.join(pkg_gazebo, 'config', 'locations.yaml')

        self.locations_file = locations_file
        with open(locations_file, 'r', encoding='utf-8') as f:
            raw = yaml.safe_load(f) or {}

        locs = raw.get('locations', {})
        if not locs:
            raise ValueError(f'No locations found in {locations_file}')

        self.locations: Dict[str, LocationPose] = {}
        for name, data in locs.items():
            key = name.strip().lower()
            self.locations[key] = LocationPose(
                name=key,
                x=float(data['x']),
                y=float(data['y']),
                z=float(data.get('z', 0.0)),
                yaw=float(data.get('yaw', 0.0)),
                description=str(data.get('description', '')),
            )

        for required in ('home', 'kitchen'):
            if required not in self.locations:
                raise ValueError(f'Missing required location "{required}" in {locations_file}')

    def valid_tables(self) -> List[str]:
        """Return sorted list of configured delivery table location keys."""
        return sorted(k for k in self.locations if k.startswith('table_'))

    def normalize_table_id(self, raw_table: str) -> Optional[str]:
        """Normalize inputs like '1', 'Table 1', 'table_1' into a valid table key."""
        cleaned = raw_table.strip().lower().replace('-', '_').replace(' ', '_')
        if cleaned in self.locations and cleaned.startswith('table_'):
            return cleaned
        m = re.fullmatch(r'(?:table_?)?(\d+)', cleaned)
        if m:
            candidate = f'table_{m.group(1)}'
            if candidate in self.locations:
                return candidate
        return None

    def get_location(self, name: str) -> LocationPose:
        """Return LocationPose for a named location."""
        key = name.strip().lower()
        if key not in self.locations:
            raise KeyError(f'Unknown restaurant location: {name}')
        return self.locations[key]
