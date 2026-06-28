from fastapi.testclient import TestClient

from cv_service.app.main import app


def test_cv_service_indexes_gallery_and_localizes_batch(tmp_path):
    reference = tmp_path / "edsa_frame.jpg"
    reference.write_bytes(b"fake-jpeg-frame-edsa-ortigas")

    with TestClient(app) as client:
        index_res = client.post(
            "/gallery/index",
            json={
                "records": [
                    {
                        "id": "edsa_ortigas_001",
                        "image_path": str(reference),
                        "lat": 14.5869,
                        "lon": 121.0565,
                        "provider": "local_fixture",
                        "road_name": "EDSA",
                        "city": "Manila",
                    }
                ]
            },
        )
        assert index_res.status_code == 200
        assert index_res.json()["indexed_count"] == 1

        localize_res = client.post(
            "/localize/batch",
            json={
                "frame_paths": [str(reference)],
                "hints": {"city": "Manila", "road_name": "EDSA"},
                "model_provider": "local_gallery",
                "smooth": True,
            },
        )

    assert localize_res.status_code == 200
    result = localize_res.json()["results"][0]
    assert result["lat"] == 14.5869
    assert result["lon"] == 121.0565
    assert result["location_confidence"] == "visual_match_high"
    assert result["reference_id"] == "edsa_ortigas_001"
    assert result["needs_review"] is False


def test_cv_service_uses_direct_gps_provider_by_default(tmp_path, monkeypatch):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"fake-jpeg-frame")

    class FakeGeoClipPredictor:
        def predict_path(self, image_path, top_k=5, hints=None):
            assert image_path == frame
            return [
                {"lat": 14.5325, "lon": 120.98, "score": 0.003},
                {"lat": 14.535, "lon": 120.9825, "score": 0.002},
                {"lat": 14.53, "lon": 120.98, "score": 0.001},
            ]

    monkeypatch.setattr("cv_service.app.main.gps_predictor", FakeGeoClipPredictor())

    with TestClient(app) as client:
        response = client.post("/localize/batch", json={"frame_paths": [str(frame)], "smooth": False})

    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["lat"] == 14.5325
    assert result["lon"] == 120.98
    assert result["method"] == "direct_geoclip_metro_manila_grid"
    assert result["provider"] == "geoclip"
    assert result["location_confidence"] == "gps_model_medium"
