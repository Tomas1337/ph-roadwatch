import shutil
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .config import DEFAULT_CITY, UPLOADS_DIR, ensure_runtime_dirs
from .db import get_connection, init_db, loads
from .processor import process_upload
from .reports import create_report


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_runtime_dirs()
    init_db()
    yield


app = FastAPI(title="PH Roadwatch API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@app.get("/health")
def health() -> dict:
    return {"ok": True}


def row_to_upload(row: dict) -> dict:
    return {
        "id": row["id"],
        "original_filename": row["original_filename"],
        "city": row["city"],
        "road_name": row["road_name"],
        "source_url": row["source_url"],
        "status": row["status"],
        "detected_issue_count": row["detected_issue_count"],
        "processing_error": row["processing_error"],
        "created_at": row["created_at"],
        "processed_at": row["processed_at"],
    }


@app.post("/uploads", status_code=201)
async def create_upload(
    video: Annotated[UploadFile, File()],
    consent_accepted: Annotated[bool, Form()],
    city: Annotated[str, Form()] = DEFAULT_CITY,
    road_name: Annotated[Optional[str], Form()] = None,
    source_url: Annotated[Optional[str], Form()] = None,
    route_start_lat: Annotated[Optional[float], Form()] = None,
    route_start_lon: Annotated[Optional[float], Form()] = None,
    route_end_lat: Annotated[Optional[float], Form()] = None,
    route_end_lon: Annotated[Optional[float], Form()] = None,
) -> dict:
    if not consent_accepted:
        raise HTTPException(status_code=400, detail="Consent is required before uploading road footage.")
    if not video.filename:
        raise HTTPException(status_code=400, detail="Video filename is required.")

    upload_id = str(uuid.uuid4())
    suffix = Path(video.filename).suffix or ".mp4"
    upload_dir = UPLOADS_DIR / upload_id
    upload_dir.mkdir(parents=True, exist_ok=True)
    video_path = upload_dir / f"original{suffix}"

    with video_path.open("wb") as out_file:
        shutil.copyfileobj(video.file, out_file)

    now = utc_now()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO uploads (
                id, original_filename, video_path, consent_accepted, city, road_name,
                source_url, route_start_lat, route_start_lon, route_end_lat, route_end_lon,
                status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                upload_id,
                video.filename,
                str(video_path),
                1,
                city or DEFAULT_CITY,
                road_name,
                source_url,
                route_start_lat,
                route_start_lon,
                route_end_lat,
                route_end_lon,
                "uploaded",
                now,
            ),
        )
        upload = conn.execute("SELECT * FROM uploads WHERE id = ?", (upload_id,)).fetchone()

    return {"upload": row_to_upload(upload)}


@app.post("/uploads/{upload_id}/process")
def process_upload_endpoint(upload_id: str) -> dict:
    try:
        result = process_upload(upload_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return result


@app.get("/uploads/{upload_id}/status")
def get_upload_status(upload_id: str) -> dict:
    with get_connection() as conn:
        upload = conn.execute("SELECT * FROM uploads WHERE id = ?", (upload_id,)).fetchone()
    if not upload:
        raise HTTPException(status_code=404, detail="Upload not found")
    return {"upload": row_to_upload(upload)}


@app.get("/uploads")
def list_uploads() -> dict:
    with get_connection() as conn:
        uploads = conn.execute("SELECT * FROM uploads ORDER BY created_at DESC").fetchall()
    return {"uploads": [row_to_upload(upload) for upload in uploads]}


@app.get("/anomalies")
def list_anomalies(
    status: Optional[str] = None,
    damage_class: Optional[str] = None,
    severity: Optional[str] = None,
    city: Optional[str] = None,
) -> dict:
    clauses = []
    params: List[str] = []
    if status:
        clauses.append("review_status = ?")
        params.append(status)
    if damage_class:
        clauses.append("damage_class = ?")
        params.append(damage_class)
    if severity:
        clauses.append("severity = ?")
        params.append(severity)
    if city:
        clauses.append("city = ?")
        params.append(city)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_connection() as conn:
        anomalies = conn.execute(
            f"SELECT * FROM anomalies {where} ORDER BY last_seen_at DESC",
            params,
        ).fetchall()
    return {"anomalies": anomalies}


@app.get("/anomalies/{anomaly_id}")
def get_anomaly(anomaly_id: str) -> dict:
    with get_connection() as conn:
        anomaly = conn.execute("SELECT * FROM anomalies WHERE id = ?", (anomaly_id,)).fetchone()
        if not anomaly:
            raise HTTPException(status_code=404, detail="Anomaly not found")
        observations = conn.execute(
            """
            SELECT observations.*, detections.damage_class, detections.confidence,
                   detections.severity, detections.bbox_json, frames.frame_index,
                   frames.timestamp_ms, frames.image_path
            FROM observations
            JOIN detections ON detections.id = observations.detection_id
            JOIN frames ON frames.id = observations.frame_id
            WHERE observations.anomaly_id = ?
            ORDER BY observations.observed_at DESC
            """,
            (anomaly_id,),
        ).fetchall()

    for observation in observations:
        observation["bbox"] = loads(observation.pop("bbox_json"), {})
    return {"anomaly": anomaly, "observations": observations}


@app.post("/reviews/{anomaly_id}/decision")
def review_decision(anomaly_id: str, decision: str = Form(...), notes: Optional[str] = Form(None)) -> dict:
    if decision not in {"approved", "rejected", "needs_more_data", "resolved"}:
        raise HTTPException(status_code=400, detail="Invalid review decision")

    with get_connection() as conn:
        anomaly = conn.execute("SELECT * FROM anomalies WHERE id = ?", (anomaly_id,)).fetchone()
        if not anomaly:
            raise HTTPException(status_code=404, detail="Anomaly not found")
        conn.execute(
            "INSERT INTO review_actions (id, anomaly_id, decision, notes, created_at) VALUES (?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), anomaly_id, decision, notes, utc_now()),
        )
        conn.execute(
            """
            UPDATE anomalies
            SET review_status = ?, report_ready = ?, updated_at = ?
            WHERE id = ?
            """,
            (decision, 1 if decision == "approved" else 0, utc_now(), anomaly_id),
        )
        updated = conn.execute("SELECT * FROM anomalies WHERE id = ?", (anomaly_id,)).fetchone()
    return {"anomaly": updated}


@app.post("/agency-reports", status_code=201)
def create_agency_report(payload: dict) -> dict:
    anomaly_ids = payload.get("anomaly_ids") or []
    city = payload.get("city") or DEFAULT_CITY
    agency_name = payload.get("agency_name")
    try:
        report = create_report(anomaly_ids, city, agency_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"report": report}


@app.get("/agency-reports/{report_id}/export")
def export_agency_report(report_id: str):
    with get_connection() as conn:
        report = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    zip_path = Path(report["report_zip_path"])
    if not zip_path.exists():
        raise HTTPException(status_code=404, detail="Report file not found")
    return FileResponse(zip_path, media_type="application/zip", filename=f"roadwatch_report_{report_id}.zip")
