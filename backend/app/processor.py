import shutil
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from .config import (
    CLUSTER_DISTANCE_METERS,
    DEFAULT_CITY,
    DEFAULT_ROUTE_END,
    DEFAULT_ROUTE_START,
    FRAMES_DIR,
)
from .db import dumps, get_connection
from .detectors import get_detector
from .geo import haversine_meters, interpolate_route_point
from .localization import localize_frames
from .severity import max_severity


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def extract_frames(video_path: Path, output_dir: Path) -> List[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    for existing in output_dir.glob("*.jpg"):
        existing.unlink()

    command = [
        "ffmpeg",
        "-y",
        "-i",
        str(video_path),
        "-vf",
        "fps=1",
        str(output_dir / "frame_%06d.jpg"),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "ffmpeg failed to extract frames")

    frames = sorted(output_dir.glob("frame_*.jpg"))
    if not frames:
        raise RuntimeError("No frames were extracted from the video")
    return frames


def route_for_upload(upload: dict) -> tuple[dict, dict, str]:
    has_manual_route = all(
        upload.get(key) is not None
        for key in ["route_start_lat", "route_start_lon", "route_end_lat", "route_end_lon"]
    )
    if has_manual_route:
        return (
            {"lat": float(upload["route_start_lat"]), "lon": float(upload["route_start_lon"])},
            {"lat": float(upload["route_end_lat"]), "lon": float(upload["route_end_lon"])},
            "manual_route_estimate",
        )
    return (DEFAULT_ROUTE_START, DEFAULT_ROUTE_END, "interpolated")


def find_nearby_anomaly(conn, detection: dict, upload: dict) -> Optional[dict]:
    rows = conn.execute(
        """
        SELECT * FROM anomalies
        WHERE damage_class = ?
          AND city = ?
          AND COALESCE(road_name, '') = COALESCE(?, '')
        """,
        (detection["damage_class"], upload["city"], upload.get("road_name")),
    ).fetchall()

    for row in rows:
        distance = haversine_meters(
            {"lat": row["lat"], "lon": row["lon"]},
            {"lat": detection["lat"], "lon": detection["lon"]},
        )
        if distance <= CLUSTER_DISTANCE_METERS:
            return row
    return None


def process_upload(upload_id: str) -> dict:
    detector = get_detector()
    now = utc_now()

    with get_connection() as conn:
        upload = conn.execute("SELECT * FROM uploads WHERE id = ?", (upload_id,)).fetchone()
        if not upload:
            raise ValueError("Upload not found")

        conn.execute(
            "UPDATE uploads SET status = ?, processing_error = NULL WHERE id = ?",
            ("processing", upload_id),
        )

    try:
        frame_paths = extract_frames(Path(upload["video_path"]), FRAMES_DIR / upload_id)
        start, end, location_confidence = route_for_upload(upload)
        visual_locations = localize_frames(frame_paths, upload)
        detected_count = 0

        with get_connection() as conn:
            for index, frame_path in enumerate(frame_paths, start=1):
                point = interpolate_route_point(start, end, index / (len(frame_paths) + 1))
                visual_location = visual_locations.get(index)
                if visual_location:
                    point = {"lat": visual_location["lat"], "lon": visual_location["lon"]}
                    frame_location_confidence = visual_location["location_confidence"]
                else:
                    frame_location_confidence = location_confidence
                frame_id = str(uuid.uuid4())
                conn.execute(
                    """
                    INSERT INTO frames (
                        id, upload_id, frame_index, timestamp_ms, image_path, lat, lon,
                        location_confidence, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        frame_id,
                        upload_id,
                        index,
                        index * 1000,
                        str(frame_path),
                        point["lat"],
                        point["lon"],
                        frame_location_confidence,
                        utc_now(),
                    ),
                )

                for candidate in detector.detect(frame_path, index):
                    detection_id = str(uuid.uuid4())
                    detection = {
                        "damage_class": candidate.damage_class,
                        "confidence": candidate.confidence,
                        "severity": candidate.severity,
                        "lat": point["lat"],
                        "lon": point["lon"],
                    }
                    conn.execute(
                        """
                        INSERT INTO detections (
                            id, upload_id, frame_id, damage_class, confidence, severity,
                            bbox_json, model_name, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            detection_id,
                            upload_id,
                            frame_id,
                            candidate.damage_class,
                            candidate.confidence,
                            candidate.severity,
                            dumps(candidate.bbox),
                            detector.model_name,
                            utc_now(),
                        ),
                    )

                    anomaly = find_nearby_anomaly(conn, detection, upload)
                    if anomaly:
                        anomaly_id = anomaly["id"]
                        next_severity = max_severity(anomaly["severity"], candidate.severity)
                        next_confidence = min(0.99, max(anomaly["confidence"], candidate.confidence) + 0.02)
                        next_observation_count = anomaly["observation_count"] + 1
                        next_upload_count = anomaly["independent_upload_count"] + 1
                        report_ready = anomaly["review_status"] == "approved" and anomaly.get("privacy_status") == "cleared"
                        conn.execute(
                            """
                            UPDATE anomalies
                            SET severity = ?, confidence = ?, observation_count = ?,
                                independent_upload_count = ?, last_seen_at = ?,
                                report_ready = ?, updated_at = ?
                            WHERE id = ?
                            """,
                            (
                                next_severity,
                                round(next_confidence, 3),
                                next_observation_count,
                                next_upload_count,
                                utc_now(),
                                1 if report_ready else 0,
                                utc_now(),
                                anomaly_id,
                            ),
                        )
                    else:
                        anomaly_id = str(uuid.uuid4())
                        conn.execute(
                            """
                            INSERT INTO anomalies (
                                id, damage_class, severity, confidence, review_status, city,
                                road_name, lat, lon, location_confidence, first_seen_at,
                                last_seen_at, observation_count, independent_upload_count,
                                privacy_status, privacy_notes, report_ready, created_at, updated_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                anomaly_id,
                                candidate.damage_class,
                                candidate.severity,
                                candidate.confidence,
                                "unreviewed",
                                upload["city"],
                                upload.get("road_name"),
                                point["lat"],
                                point["lon"],
                                frame_location_confidence,
                                utc_now(),
                                utc_now(),
                                1,
                                1,
                                "pending",
                                None,
                                0,
                                utc_now(),
                                utc_now(),
                            ),
                        )

                    evidence_path = FRAMES_DIR / upload_id / f"evidence_{detection_id}.jpg"
                    shutil.copyfile(frame_path, evidence_path)
                    conn.execute(
                        """
                        INSERT INTO observations (
                            id, anomaly_id, detection_id, upload_id, frame_id, evidence_path,
                            lat, lon, location_confidence, observed_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            str(uuid.uuid4()),
                            anomaly_id,
                            detection_id,
                            upload_id,
                            frame_id,
                            str(evidence_path),
                            point["lat"],
                            point["lon"],
                            frame_location_confidence,
                            utc_now(),
                        ),
                    )
                    detected_count += 1

            conn.execute(
                """
                UPDATE uploads
                SET status = ?, detected_issue_count = ?, processed_at = ?
                WHERE id = ?
                """,
                ("processed", detected_count, utc_now(), upload_id),
            )

        return {"upload_id": upload_id, "detected_issue_count": detected_count}
    except Exception as exc:
        with get_connection() as conn:
            conn.execute(
                "UPDATE uploads SET status = ?, processing_error = ? WHERE id = ?",
                ("failed", str(exc), upload_id),
            )
        raise
