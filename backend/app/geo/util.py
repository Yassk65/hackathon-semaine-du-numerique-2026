"""Outils géographiques légers (sans dépendance lourde)."""

from __future__ import annotations

import math

RAYON_TERRE_M = 6_371_008.8


def haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * RAYON_TERRE_M * math.asin(math.sqrt(a))


def dans_bbox(lon: float, lat: float, bbox: tuple[float, float, float, float]) -> bool:
    o, s, e, n = bbox
    return o <= lon <= e and s <= lat <= n


def delta_deg(rayon_m: float, lat: float) -> tuple[float, float]:
    """Demi-côtés (dlon, dlat) en degrés d'un carré de rayon `rayon_m` autour de `lat`."""
    dlat = rayon_m / 111_320.0
    dlon = rayon_m / (111_320.0 * max(math.cos(math.radians(lat)), 1e-6))
    return dlon, dlat


class ProjectionLocale:
    """Projection équirectangulaire locale (mètres) — précise à <0,1 % à l'échelle d'une ville."""

    def __init__(self, lon0: float, lat0: float) -> None:
        self.lon0, self.lat0 = lon0, lat0
        self.kx = 111_320.0 * math.cos(math.radians(lat0))
        self.ky = 110_574.0

    def xy(self, lon, lat):
        import numpy as np

        return (np.asarray(lon) - self.lon0) * self.kx, (np.asarray(lat) - self.lat0) * self.ky

    def lonlat(self, x, y):
        import numpy as np

        return np.asarray(x) / self.kx + self.lon0, np.asarray(y) / self.ky + self.lat0
