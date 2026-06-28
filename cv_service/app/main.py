import json
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from .localization import (
    DEFAULT_METADATA_PATH,
    GeoClipPredictor,
    VisualLocalizer,
    build_gallery_index,
    ensure_localization_dirs,
    result_from_matches,
    result_from_gps_predictions,
    smooth_results,
)


localizer = VisualLocalizer()
gps_predictor = GeoClipPredictor()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_localization_dirs()
    localizer.reload()
    yield


app = FastAPI(title="PH Roadwatch CV Localization API", version="0.1.0", lifespan=lifespan)


class GalleryRecord(BaseModel):
    id: str
    image_path: str
    lat: float
    lon: float
    provider: str = "local_gallery"
    source_url: Optional[str] = None
    road_name: Optional[str] = None
    city: Optional[str] = None


class BuildIndexRequest(BaseModel):
    records: list[GalleryRecord]


class BatchLocalizeRequest(BaseModel):
    frame_paths: list[str] = Field(default_factory=list)
    hints: dict[str, Any] = Field(default_factory=dict)
    top_k: int = 5
    smooth: bool = True
    model_provider: str = "geoclip"


def model_to_dict(model: BaseModel) -> dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "default_provider": "geoclip",
        "supported_providers": ["geoclip", "local_gallery"],
        "reference_count": len(localizer.references),
        "metadata_path": str(DEFAULT_METADATA_PATH),
    }


@app.post("/gallery/index")
def build_index(payload: BuildIndexRequest) -> dict[str, Any]:
    indexed = build_gallery_index([model_to_dict(record) for record in payload.records])
    localizer.reload()
    return {"indexed_count": len(indexed), "metadata_path": str(DEFAULT_METADATA_PATH)}


@app.post("/localize/frame")
async def localize_frame(
    frame: UploadFile = File(...),
    hints_json: Optional[str] = Form(None),
    top_k: int = Form(5),
    model_provider: str = Form("geoclip"),
) -> dict[str, Any]:
    hints = json.loads(hints_json) if hints_json else {}
    content = await frame.read()
    if model_provider == "local_gallery":
        matches = localizer.match_bytes(content, top_k=top_k, hints=hints)
        return result_from_matches(matches)
    if model_provider != "geoclip":
        raise HTTPException(status_code=400, detail=f"Unsupported model_provider: {model_provider}")

    with NamedTemporaryFile(suffix=".jpg") as temp_file:
        temp_file.write(content)
        temp_file.flush()
        try:
            predictions = gps_predictor.predict_path(Path(temp_file.name), top_k=top_k, hints=hints)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    return result_from_gps_predictions(
        predictions,
        method="direct_geoclip_metro_manila_grid",
        provider="geoclip",
        constrained=True,
    )


@app.post("/localize/batch")
def localize_batch(payload: BatchLocalizeRequest) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    for index, frame_path in enumerate(payload.frame_paths, start=1):
        path = Path(frame_path)
        if not path.exists():
            raise HTTPException(status_code=400, detail=f"Frame path not found: {frame_path}")
        if payload.model_provider == "geoclip":
            try:
                predictions = gps_predictor.predict_path(path, top_k=payload.top_k, hints=payload.hints)
            except RuntimeError as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            result = result_from_gps_predictions(
                predictions,
                method="direct_geoclip_metro_manila_grid",
                provider="geoclip",
                constrained=True,
            )
        elif payload.model_provider == "local_gallery":
            matches = localizer.match_bytes(path.read_bytes(), top_k=payload.top_k, hints=payload.hints)
            result = result_from_matches(matches)
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported model_provider: {payload.model_provider}")
        result["frame_index"] = index
        result["frame_path"] = str(path)
        results.append(result)

    if payload.smooth:
        results = smooth_results(results)

    return {"results": results}
