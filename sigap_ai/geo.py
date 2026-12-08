"""Jarak di permukaan bumi (tanpa PostGIS, cukup untuk skala satu kota)."""

import math

RADIUS_BUMI_M = 6_371_008.8


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Jarak lingkaran besar dua titik dalam meter."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * RADIUS_BUMI_M * math.asin(math.sqrt(a))
