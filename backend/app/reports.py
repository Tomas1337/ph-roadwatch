import csv
import json
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from .config import REPORTS_DIR
from .db import dumps, get_connection


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def anomaly_feature(anomaly: dict) -> dict:
    return {
        "type": "Feature",
        "geometry": {
            "type": "Point",
            "coordinates": [anomaly["lon"], anomaly["lat"]],
        },
        "properties": {
            "id": anomaly["id"],
            "damage_class": anomaly["damage_class"],
            "severity": anomaly["severity"],
            "confidence": anomaly["confidence"],
            "city": anomaly["city"],
            "road_name": anomaly["road_name"],
            "location_confidence": anomaly["location_confidence"],
            "privacy_status": anomaly["privacy_status"],
            "observation_count": anomaly["observation_count"],
            "first_seen_at": anomaly["first_seen_at"],
            "last_seen_at": anomaly["last_seen_at"],
        },
    }


def create_report(anomaly_ids: List[str], city: str, agency_name: Optional[str] = None) -> dict:
    if not anomaly_ids:
        raise ValueError("At least one anomaly id is required")

    placeholders = ",".join("?" for _ in anomaly_ids)
    with get_connection() as conn:
        anomalies = conn.execute(
            f"""
            SELECT * FROM anomalies
            WHERE id IN ({placeholders})
              AND review_status = 'approved'
              AND privacy_status = 'cleared'
            """,
            anomaly_ids,
        ).fetchall()

        if not anomalies:
            raise ValueError("No approved and privacy-cleared anomalies found for report")
        report_anomaly_ids = [anomaly["id"] for anomaly in anomalies]
        report_placeholders = ",".join("?" for _ in report_anomaly_ids)

        report_id = str(uuid.uuid4())
        report_dir = REPORTS_DIR / report_id
        report_dir.mkdir(parents=True, exist_ok=True)

        geojson = {
            "type": "FeatureCollection",
            "features": [anomaly_feature(anomaly) for anomaly in anomalies],
        }
        geojson_path = report_dir / "anomalies.geojson"
        geojson_path.write_text(json.dumps(geojson, indent=2), encoding="utf-8")

        csv_path = report_dir / "anomalies.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
            writer = csv.DictWriter(
                csv_file,
                fieldnames=[
                    "id",
                    "damage_class",
                    "severity",
                    "confidence",
                    "city",
                    "road_name",
                    "lat",
                    "lon",
                    "location_confidence",
                    "privacy_status",
                    "observation_count",
                    "first_seen_at",
                    "last_seen_at",
                ],
            )
            writer.writeheader()
            for anomaly in anomalies:
                writer.writerow({key: anomaly[key] for key in writer.fieldnames})

        summary = {
            "report_id": report_id,
            "city": city,
            "agency_name": agency_name,
            "created_at": utc_now(),
            "anomaly_count": len(anomalies),
            "status": "generated",
        }
        summary_path = report_dir / "summary.json"
        summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

        observations = conn.execute(
            f"""
            SELECT observations.*, anomalies.id AS anomaly_id,
                   detections.damage_class, detections.confidence,
                   detections.severity, detections.model_name
            FROM observations
            JOIN anomalies ON anomalies.id = observations.anomaly_id
            JOIN detections ON detections.id = observations.detection_id
            WHERE anomalies.id IN ({report_placeholders})
            """,
            report_anomaly_ids,
        ).fetchall()

        detector_model_counts = {}
        review_manifest = []
        anomalies_by_id = {anomaly["id"]: anomaly for anomaly in anomalies}
        for observation in observations:
            model_name = observation["model_name"]
            detector_model_counts[model_name] = detector_model_counts.get(model_name, 0) + 1
            anomaly = anomalies_by_id[observation["anomaly_id"]]
            review_manifest.append(
                {
                    "anomaly_id": observation["anomaly_id"],
                    "observation_id": observation["id"],
                    "frame_id": observation["frame_id"],
                    "damage_class": observation["damage_class"],
                    "confidence": observation["confidence"],
                    "severity": observation["severity"],
                    "model_name": model_name,
                    "privacy_status": anomaly["privacy_status"],
                    "privacy_notes": anomaly["privacy_notes"],
                    "evidence_file": f"evidence/{observation['anomaly_id']}_{Path(observation['evidence_path']).name}",
                }
            )
        manifest_path = report_dir / "review_manifest.json"
        manifest_path.write_text(json.dumps(review_manifest, indent=2), encoding="utf-8")
        summary["detector_model_counts"] = detector_model_counts
        summary["privacy_requirement"] = "approved_and_privacy_cleared"
        summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

        zip_path = report_dir / "agency_report.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as bundle:
            bundle.write(geojson_path, "anomalies.geojson")
            bundle.write(csv_path, "anomalies.csv")
            bundle.write(summary_path, "summary.json")
            bundle.write(manifest_path, "review_manifest.json")
            for observation in observations:
                evidence_path = Path(observation["evidence_path"])
                if evidence_path.exists():
                    bundle.write(evidence_path, f"evidence/{observation['anomaly_id']}_{evidence_path.name}")

        conn.execute(
            """
            INSERT INTO reports (
                id, city, agency_name, status, anomaly_ids_json, report_zip_path,
                geojson_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                report_id,
                city,
                agency_name,
                "generated",
                dumps([anomaly["id"] for anomaly in anomalies]),
                str(zip_path),
                dumps(geojson),
                utc_now(),
            ),
        )

    return {
        "id": report_id,
        "city": city,
        "agency_name": agency_name,
        "status": "generated",
        "anomaly_ids": [anomaly["id"] for anomaly in anomalies],
        "report_zip_path": str(zip_path),
        "geojson": geojson,
        "created_at": summary["created_at"],
        "detector_model_counts": detector_model_counts,
    }
