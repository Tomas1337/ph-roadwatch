from backend.app.geo import haversine_meters, interpolate_route_point
from backend.app.severity import derive_severity


def test_large_confident_pothole_is_critical():
    assert derive_severity("pothole", 50_000, 0.92) == "critical"


def test_low_confidence_crack_stays_minor():
    assert derive_severity("transverse_crack", 10_000, 0.41) == "minor"


def test_route_interpolation_midpoint():
    point = interpolate_route_point({"lat": 14.5, "lon": 120.9}, {"lat": 14.7, "lon": 121.1}, 0.5)
    assert point == {"lat": 14.6, "lon": 121.0}


def test_haversine_nearby_threshold_shape():
    near = haversine_meters({"lat": 14.5995, "lon": 120.9842}, {"lat": 14.5997, "lon": 120.9844})
    far = haversine_meters({"lat": 14.5995, "lon": 120.9842}, {"lat": 14.62, "lon": 121.01})
    assert near < 45
    assert far > 3000

