from math import asin, cos, radians, sin, sqrt


def interpolate_route_point(start: dict, end: dict, progress: float) -> dict:
    clamped = max(0.0, min(1.0, progress))
    return {
        "lat": start["lat"] + ((end["lat"] - start["lat"]) * clamped),
        "lon": start["lon"] + ((end["lon"] - start["lon"]) * clamped),
    }


def haversine_meters(a: dict, b: dict) -> float:
    radius = 6_371_000
    d_lat = radians(b["lat"] - a["lat"])
    d_lon = radians(b["lon"] - a["lon"])
    lat1 = radians(a["lat"])
    lat2 = radians(b["lat"])
    h = sin(d_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(d_lon / 2) ** 2
    return 2 * radius * asin(sqrt(h))

