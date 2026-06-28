import io
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

os.environ.setdefault("ROADWATCH_DATA_DIR", "/tmp/ph-roadwatch-test-data")

from fastapi.testclient import TestClient

from backend.app.config import DATA_DIR, ensure_runtime_dirs
from backend.app.db import get_connection, init_db
from backend.app.evaluation import evaluate_video
from backend.app.main import app


client = TestClient(app)


def reset_runtime():
    if DATA_DIR.exists():
        for child in DATA_DIR.iterdir():
            if child.name == ".gitkeep":
                continue
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
    ensure_runtime_dirs()
    init_db()


def make_video(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=640x360:d=4:r=12",
            "-vf",
            (
                "drawbox=x=0:y=210:w=640:h=150:color=0x2f3437@0.92:t=fill,"
                "drawbox=x=305:y=210:w=5:h=150:color=white@0.72:t=fill,"
                "drawbox=x=135+18*t:y=278:w=72:h=38:color=black@0.82:t=fill,"
                "drawbox=x=380-12*t:y=252:w=118:h=14:color=black@0.78:t=fill"
            ),
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
        capture_output=True,
    )


def test_upload_process_review_and_report(tmp_path):
    reset_runtime()
    video_path = tmp_path / "sample.mp4"
    make_video(video_path)

    with video_path.open("rb") as video_file:
        upload_res = client.post(
            "/uploads",
            data={
                "consent_accepted": "true",
                "city": "Manila",
                "road_name": "Example Avenue",
                "route_start_lat": "14.5995",
                "route_start_lon": "120.9842",
                "route_end_lat": "14.6055",
                "route_end_lon": "120.9902",
            },
            files={"video": ("sample.mp4", video_file, "video/mp4")},
        )
    assert upload_res.status_code == 201
    upload_id = upload_res.json()["upload"]["id"]

    process_res = client.post(f"/uploads/{upload_id}/process")
    assert process_res.status_code == 200
    assert process_res.json()["detected_issue_count"] > 0

    status_res = client.get(f"/uploads/{upload_id}/status")
    assert status_res.json()["upload"]["status"] == "processed"

    anomalies_res = client.get("/anomalies")
    anomalies = anomalies_res.json()["anomalies"]
    assert len(anomalies) > 0

    contribution_res = client.get(f"/uploads/{upload_id}/contribution")
    assert contribution_res.status_code == 200
    contribution = contribution_res.json()
    assert contribution["upload"]["id"] == upload_id
    assert contribution["summary"]["total_detections"] == process_res.json()["detected_issue_count"]
    assert contribution["summary"]["unique_mapped_anomalies"] == len(contribution["anomalies"])
    assert contribution["summary"]["damage_class_counts"]
    assert contribution["summary"]["severity_counts"]
    assert contribution["summary"]["model_counts"] == {"demo_detector_v1": contribution["summary"]["total_detections"]}
    assert contribution["summary"]["model_backed"] is False
    assert contribution["summary"]["review_status_counts"]["unreviewed"] == len(contribution["anomalies"])
    assert contribution["summary"]["privacy_status_counts"]["pending"] == len(contribution["anomalies"])
    assert len(contribution["path"]) == contribution["summary"]["total_detections"]
    assert [point["frame_index"] for point in contribution["path"]] == sorted(point["frame_index"] for point in contribution["path"])
    assert all(observation["upload_id"] == upload_id for anomaly in contribution["anomalies"] for observation in anomaly["observations"])
    first_observation = contribution["anomalies"][0]["observations"][0]
    assert first_observation["evidence_url"] == f"/observations/{first_observation['id']}/evidence"

    evidence_res = client.get(first_observation["evidence_url"])
    assert evidence_res.status_code == 200
    assert evidence_res.headers["content-type"] == "image/jpeg"
    assert evidence_res.content.startswith(b"\xff\xd8")

    anomaly_id = anomalies[0]["id"]

    review_res = client.post(
        f"/reviews/{anomaly_id}/decision",
        data={"decision": "approved", "notes": "Good evidence for agency bundle."},
    )
    assert review_res.status_code == 200
    assert review_res.json()["anomaly"]["review_status"] == "approved"
    assert review_res.json()["anomaly"]["report_ready"] == 0

    privacy_res = client.post(
        f"/privacy/{anomaly_id}/clearance",
        data={"status": "cleared", "notes": "No visible faces or plates in selected evidence."},
    )
    assert privacy_res.status_code == 200
    assert privacy_res.json()["anomaly"]["privacy_status"] == "cleared"
    assert privacy_res.json()["anomaly"]["report_ready"] == 1

    rejected_ids = [anomaly["id"] for anomaly in anomalies[1:]]
    for rejected_id in rejected_ids:
        client.post(f"/reviews/{rejected_id}/decision", data={"decision": "rejected"})

    report_res = client.post(
        "/agency-reports",
        json={"city": "Manila", "agency_name": "City Engineering Office", "anomaly_ids": [item["id"] for item in anomalies]},
    )
    assert report_res.status_code == 201
    report = report_res.json()["report"]
    assert report["anomaly_ids"] == [anomaly_id]
    assert report["geojson"]["type"] == "FeatureCollection"
    assert report["detector_model_counts"]["demo_detector_v1"] >= 1

    export_res = client.get(f"/agency-reports/{report['id']}/export")
    assert export_res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(export_res.content)) as bundle:
        assert "anomalies.geojson" in bundle.namelist()
        assert "anomalies.csv" in bundle.namelist()
        assert "summary.json" in bundle.namelist()
        assert "review_manifest.json" in bundle.namelist()
        assert any(name.startswith("evidence/") for name in bundle.namelist())


def test_detector_status_explains_demo_mode():
    reset_runtime()
    status_res = client.get("/detector/status")
    assert status_res.status_code == 200
    detector = status_res.json()["detector"]
    assert detector["active"] == "demo"
    assert detector["model_name"] == "demo_detector_v1"
    assert detector["model_backed"] is False
    assert "pothole" in detector["supported_classes"]


def test_evaluate_video_writes_inspection_json(tmp_path):
    reset_runtime()
    video_path = tmp_path / "sample.mp4"
    make_video(video_path)

    result = evaluate_video(video_path, output_dir=tmp_path / "evaluation", max_frames=2)

    assert result["summary"]["frames_evaluated"] == 2
    assert result["summary"]["detections"] == 2
    assert result["active_detector"]["model_name"] == "demo_detector_v1"
    assert result["active_detector"]["model_backed"] is False
    assert Path(result["result_path"]).exists()


def test_report_requires_privacy_clearance(tmp_path):
    reset_runtime()
    video_path = tmp_path / "sample.mp4"
    make_video(video_path)

    with video_path.open("rb") as video_file:
        upload_res = client.post(
            "/uploads",
            data={
                "consent_accepted": "true",
                "city": "Manila",
                "road_name": "Privacy Road",
            },
            files={"video": ("sample.mp4", video_file, "video/mp4")},
        )
    upload_id = upload_res.json()["upload"]["id"]
    client.post(f"/uploads/{upload_id}/process")

    anomalies = client.get("/anomalies").json()["anomalies"]
    anomaly_id = anomalies[0]["id"]
    client.post(f"/reviews/{anomaly_id}/decision", data={"decision": "approved"})

    blocked = client.post(
        "/agency-reports",
        json={"city": "Manila", "agency_name": "City Engineering Office", "anomaly_ids": [anomaly_id]},
    )
    assert blocked.status_code == 400
    assert "privacy-cleared" in blocked.json()["detail"]

    clearance = client.post(f"/privacy/{anomaly_id}/clearance", data={"status": "redaction_needed"})
    assert clearance.status_code == 200
    assert clearance.json()["anomaly"]["report_ready"] == 0


def test_corrupt_video_fails_with_visible_status(tmp_path):
    reset_runtime()
    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"not a real video")

    with corrupt.open("rb") as video_file:
        upload_res = client.post(
            "/uploads",
            data={"consent_accepted": "true", "city": "Manila"},
            files={"video": ("corrupt.mp4", video_file, "video/mp4")},
        )
    assert upload_res.status_code == 201
    upload_id = upload_res.json()["upload"]["id"]

    process_res = client.post(f"/uploads/{upload_id}/process")
    assert process_res.status_code == 500

    status_res = client.get(f"/uploads/{upload_id}/status")
    upload = status_res.json()["upload"]
    assert upload["status"] == "failed"
    assert upload["processing_error"]


def test_clustering_merges_repeat_uploads_on_same_route(tmp_path):
    reset_runtime()
    for index in range(2):
        video_path = tmp_path / f"sample_{index}.mp4"
        make_video(video_path)
        with video_path.open("rb") as video_file:
            upload_res = client.post(
                "/uploads",
                data={
                    "consent_accepted": "true",
                    "city": "Manila",
                    "road_name": "Same Street",
                    "route_start_lat": "14.5995",
                    "route_start_lon": "120.9842",
                    "route_end_lat": "14.6055",
                    "route_end_lon": "120.9902",
                },
                files={"video": (video_path.name, video_file, "video/mp4")},
            )
        client.post(f"/uploads/{upload_res.json()['upload']['id']}/process")

    with get_connection() as conn:
        anomalies = conn.execute("SELECT * FROM anomalies").fetchall()
    assert any(anomaly["observation_count"] >= 2 for anomaly in anomalies)


def test_process_upload_uses_visual_locations_when_available(tmp_path, monkeypatch):
    reset_runtime()
    video_path = tmp_path / "sample.mp4"
    make_video(video_path)

    def fake_localize_frames(frame_paths, upload):
        return {
            index: {
                "lat": 14.5869 + (index * 0.0001),
                "lon": 121.0565 + (index * 0.0001),
                "location_confidence": "visual_match_high",
            }
            for index, _frame_path in enumerate(frame_paths, start=1)
        }

    monkeypatch.setattr("backend.app.processor.localize_frames", fake_localize_frames)

    with video_path.open("rb") as video_file:
        upload_res = client.post(
            "/uploads",
            data={
                "consent_accepted": "true",
                "city": "Manila",
                "road_name": "EDSA",
                "route_start_lat": "14.0",
                "route_start_lon": "120.0",
                "route_end_lat": "14.1",
                "route_end_lon": "120.1",
            },
            files={"video": ("sample.mp4", video_file, "video/mp4")},
        )
    upload_id = upload_res.json()["upload"]["id"]

    process_res = client.post(f"/uploads/{upload_id}/process")
    assert process_res.status_code == 200

    with get_connection() as conn:
        frame = conn.execute("SELECT * FROM frames WHERE upload_id = ? ORDER BY frame_index LIMIT 1", (upload_id,)).fetchone()
        anomaly = conn.execute("SELECT * FROM anomalies ORDER BY created_at LIMIT 1").fetchone()

    assert frame["lat"] == 14.587
    assert frame["lon"] == 121.0566
    assert frame["location_confidence"] == "visual_match_high"
    assert anomaly["location_confidence"] == "visual_match_high"


def test_process_upload_falls_back_when_visual_locations_absent(tmp_path, monkeypatch):
    reset_runtime()
    video_path = tmp_path / "sample.mp4"
    make_video(video_path)
    monkeypatch.setattr("backend.app.processor.localize_frames", lambda _frame_paths, _upload: {})

    with video_path.open("rb") as video_file:
        upload_res = client.post(
            "/uploads",
            data={
                "consent_accepted": "true",
                "city": "Manila",
                "road_name": "Fallback Road",
                "route_start_lat": "14.0",
                "route_start_lon": "120.0",
                "route_end_lat": "14.1",
                "route_end_lon": "120.1",
            },
            files={"video": ("sample.mp4", video_file, "video/mp4")},
        )
    upload_id = upload_res.json()["upload"]["id"]

    process_res = client.post(f"/uploads/{upload_id}/process")
    assert process_res.status_code == 200

    with get_connection() as conn:
        frame = conn.execute("SELECT * FROM frames WHERE upload_id = ? ORDER BY frame_index LIMIT 1", (upload_id,)).fetchone()

    assert frame["location_confidence"] == "manual_route_estimate"
    assert 14.0 < frame["lat"] < 14.1
    assert 120.0 < frame["lon"] < 120.1
