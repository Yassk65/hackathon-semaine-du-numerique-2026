"""Zone de travail configurée (rectangle ou polygone) pour le drapeau `hors_zone`."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Zone:
    name: str
    bbox: tuple[float, float, float, float] | None = None  # minLon, minLat, maxLon, maxLat
    polygon: tuple[tuple[float, float], ...] | None = None  # (lon, lat)

    def contains(self, lat: float, lon: float) -> bool:
        if self.bbox:
            min_lon, min_lat, max_lon, max_lat = self.bbox
            return min_lon <= lon <= max_lon and min_lat <= lat <= max_lat
        if self.polygon:
            return _point_in_polygon(lon, lat, self.polygon)
        return True


def _point_in_polygon(x: float, y: float, ring: tuple[tuple[float, float], ...]) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def load_zone(path: Path | None) -> Zone | None:
    if not path or not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    kind = data.get("type", "bbox")
    if kind == "bbox":
        b = data["bbox"]
        return Zone(name=data.get("name", "zone"), bbox=(float(b[0]), float(b[1]), float(b[2]), float(b[3])))
    if kind == "polygon":
        coords = tuple((float(p[0]), float(p[1])) for p in data["coordinates"])
        if len(coords) < 3:
            raise ValueError("polygone de zone invalide (3 points minimum)")
        return Zone(name=data.get("name", "zone"), polygon=coords)
    raise ValueError(f"type de zone inconnu : {kind}")


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
