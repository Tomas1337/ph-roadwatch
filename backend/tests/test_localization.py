import pytest

from backend.app.localization import is_usable_visual_match, parse_visual_locations
from cv_service.app.localization import confidence_bucket, result_from_gps_predictions, smooth_results


def test_parse_visual_locations_keeps_only_usable_matches():
    locations = parse_visual_locations(
        [
            {
                "frame_index": 1,
                "lat": 14.5547,
                "lon": 121.0244,
                "confidence": 0.94,
                "location_confidence": "visual_match_high",
                "method": "visual_retrieval",
                "provider": "local_gallery",
                "reference_id": "edsa_001",
                "needs_review": False,
            },
            {
                "frame_index": 2,
                "lat": 14.6,
                "lon": 121.0,
                "confidence": 0.62,
                "location_confidence": "visual_match_low",
                "needs_review": True,
            },
        ]
    )

    assert locations == {
        1: {
            "lat": 14.5547,
            "lon": 121.0244,
            "location_confidence": "visual_match_high",
            "localization": {
                "method": "visual_retrieval",
                "provider": "local_gallery",
                "reference_id": "edsa_001",
                "confidence": 0.94,
            },
        }
    }


def test_parse_visual_locations_accepts_direct_gps_model_matches():
    locations = parse_visual_locations(
        [
            {
                "frame_index": 1,
                "lat": 14.5325,
                "lon": 120.98,
                "confidence": 0.54,
                "location_confidence": "gps_model_medium",
                "method": "direct_geoclip_metro_manila_grid",
                "provider": "geoclip",
                "needs_review": False,
            }
        ]
    )

    assert locations[1]["lat"] == 14.5325
    assert locations[1]["lon"] == 120.98
    assert locations[1]["location_confidence"] == "gps_model_medium"
    assert locations[1]["localization"]["method"] == "direct_geoclip_metro_manila_grid"


def test_low_confidence_visual_match_requires_fallback():
    assert not is_usable_visual_match(
        {
            "frame_index": 1,
            "lat": 14.5547,
            "lon": 121.0244,
            "location_confidence": "visual_match_low",
            "needs_review": True,
        }
    )


def test_direct_gps_predictions_return_gps_confidence_bucket():
    result = result_from_gps_predictions(
        [
            {"lat": 14.5325, "lon": 120.98, "score": 0.003},
            {"lat": 14.535, "lon": 120.9825, "score": 0.002},
            {"lat": 14.53, "lon": 120.98, "score": 0.001},
        ],
        method="direct_geoclip_metro_manila_grid",
        provider="geoclip",
    )

    assert result["lat"] == 14.5325
    assert result["lon"] == 120.98
    assert result["location_confidence"] == "gps_model_medium"
    assert result["needs_review"] is False


def test_confidence_bucket_thresholds():
    assert confidence_bucket(0.95) == "visual_match_high"
    assert confidence_bucket(0.85) == "visual_match_medium"
    assert confidence_bucket(0.4) == "visual_match_low"


def test_smooth_results_blends_medium_confidence_jump():
    results = smooth_results(
        [
            {"frame_index": 1, "lat": 14.5, "lon": 121.0, "confidence": 0.95, "method": "visual_retrieval"},
            {"frame_index": 2, "lat": 14.7, "lon": 121.2, "confidence": 0.86, "method": "visual_retrieval"},
        ]
    )

    assert results[1]["lat"] == pytest.approx(14.63)
    assert results[1]["lon"] == pytest.approx(121.13)
    assert results[1]["method"] == "visual_retrieval_temporal_smoothing"
