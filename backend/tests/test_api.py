import io
import shutil
import subprocess
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.config import DATA_DIR, ensure_runtime_dirs
from backend.app.db import get_connection, init_db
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
            "color=c=0x5d6670:s=640x360:d=4:r=12",
            "-vf",
            "drawbox=x=0:y=210:w=640:h=150:color=0x2f3437:t=fill,drawbox=x=210:y=270:w=90:h=42:color=black@0.85:t=fill",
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
    anomaly_id = anomalies[0]["id"]

    review_res = client.post(
        f"/reviews/{anomaly_id}/decision",
        data={"decision": "approved", "notes": "Good evidence for agency bundle."},
    )
    assert review_res.status_code == 200
    assert review_res.json()["anomaly"]["review_status"] == "approved"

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

    export_res = client.get(f"/agency-reports/{report['id']}/export")
    assert export_res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(export_res.content)) as bundle:
        assert "anomalies.geojson" in bundle.namelist()
        assert "anomalies.csv" in bundle.namelist()
        assert "summary.json" in bundle.namelist()
        assert any(name.startswith("evidence/") for name in bundle.namelist())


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
