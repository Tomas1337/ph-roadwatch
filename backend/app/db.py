import json
import sqlite3
from pathlib import Path
from typing import Any, Optional

from .config import DB_PATH, ensure_runtime_dirs


def dict_factory(cursor: sqlite3.Cursor, row: tuple) -> dict:
    return {column[0]: row[index] for index, column in enumerate(cursor.description)}


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    ensure_runtime_dirs()
    conn = sqlite3.connect(db_path)
    conn.row_factory = dict_factory
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def dumps(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"))


def loads(value: Optional[str], fallback: Any = None) -> Any:
    if value is None:
        return fallback
    return json.loads(value)


def init_db(db_path: Path = DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS uploads (
                id TEXT PRIMARY KEY,
                original_filename TEXT NOT NULL,
                video_path TEXT NOT NULL,
                consent_accepted INTEGER NOT NULL,
                city TEXT NOT NULL,
                road_name TEXT,
                source_url TEXT,
                route_start_lat REAL,
                route_start_lon REAL,
                route_end_lat REAL,
                route_end_lon REAL,
                status TEXT NOT NULL,
                detected_issue_count INTEGER NOT NULL DEFAULT 0,
                processing_error TEXT,
                created_at TEXT NOT NULL,
                processed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS frames (
                id TEXT PRIMARY KEY,
                upload_id TEXT NOT NULL REFERENCES uploads(id) ON DELETE CASCADE,
                frame_index INTEGER NOT NULL,
                timestamp_ms INTEGER NOT NULL,
                image_path TEXT NOT NULL,
                lat REAL NOT NULL,
                lon REAL NOT NULL,
                location_confidence TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(upload_id, frame_index)
            );

            CREATE TABLE IF NOT EXISTS detections (
                id TEXT PRIMARY KEY,
                upload_id TEXT NOT NULL REFERENCES uploads(id) ON DELETE CASCADE,
                frame_id TEXT NOT NULL REFERENCES frames(id) ON DELETE CASCADE,
                damage_class TEXT NOT NULL,
                confidence REAL NOT NULL,
                severity TEXT NOT NULL,
                bbox_json TEXT NOT NULL,
                model_name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS anomalies (
                id TEXT PRIMARY KEY,
                damage_class TEXT NOT NULL,
                severity TEXT NOT NULL,
                confidence REAL NOT NULL,
                review_status TEXT NOT NULL,
                city TEXT NOT NULL,
                road_name TEXT,
                lat REAL NOT NULL,
                lon REAL NOT NULL,
                location_confidence TEXT NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                observation_count INTEGER NOT NULL,
                independent_upload_count INTEGER NOT NULL,
                privacy_status TEXT NOT NULL DEFAULT 'pending',
                privacy_notes TEXT,
                report_ready INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS observations (
                id TEXT PRIMARY KEY,
                anomaly_id TEXT NOT NULL REFERENCES anomalies(id) ON DELETE CASCADE,
                detection_id TEXT NOT NULL REFERENCES detections(id) ON DELETE CASCADE,
                upload_id TEXT NOT NULL REFERENCES uploads(id) ON DELETE CASCADE,
                frame_id TEXT NOT NULL REFERENCES frames(id) ON DELETE CASCADE,
                evidence_path TEXT NOT NULL,
                lat REAL NOT NULL,
                lon REAL NOT NULL,
                location_confidence TEXT NOT NULL,
                observed_at TEXT NOT NULL,
                UNIQUE(anomaly_id, detection_id)
            );

            CREATE TABLE IF NOT EXISTS review_actions (
                id TEXT PRIMARY KEY,
                anomaly_id TEXT NOT NULL REFERENCES anomalies(id) ON DELETE CASCADE,
                decision TEXT NOT NULL,
                notes TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                city TEXT NOT NULL,
                agency_name TEXT,
                status TEXT NOT NULL,
                anomaly_ids_json TEXT NOT NULL,
                report_zip_path TEXT NOT NULL,
                geojson_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(anomalies)").fetchall()
        }
        if "privacy_status" not in columns:
            conn.execute("ALTER TABLE anomalies ADD COLUMN privacy_status TEXT NOT NULL DEFAULT 'pending'")
        if "privacy_notes" not in columns:
            conn.execute("ALTER TABLE anomalies ADD COLUMN privacy_notes TEXT")
