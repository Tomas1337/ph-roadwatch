from pathlib import Path
from typing import Any

import httpx

from .config import LOCALIZATION_SERVICE_URL, LOCALIZATION_TIMEOUT_SECONDS


USABLE_LOCATION_CONFIDENCE_LEVELS = {
    "visual_match_high",
    "visual_match_medium",
    "gps_model_high",
    "gps_model_medium",
}


def is_usable_visual_match(result: dict[str, Any]) -> bool:
    return (
        result.get("lat") is not None
        and result.get("lon") is not None
        and result.get("location_confidence") in USABLE_LOCATION_CONFIDENCE_LEVELS
        and not result.get("needs_review", False)
    )


def parse_visual_locations(results: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    locations: dict[int, dict[str, Any]] = {}
    for result in results:
        if not is_usable_visual_match(result):
            continue
        frame_index = int(result["frame_index"])
        locations[frame_index] = {
            "lat": float(result["lat"]),
            "lon": float(result["lon"]),
            "location_confidence": result["location_confidence"],
            "localization": {
                "method": result.get("method"),
                "provider": result.get("provider"),
                "reference_id": result.get("reference_id"),
                "confidence": result.get("confidence"),
            },
        }
    return locations


def localize_frames(frame_paths: list[Path], upload: dict[str, Any]) -> dict[int, dict[str, Any]]:
    if not LOCALIZATION_SERVICE_URL:
        return {}

    payload = {
        "frame_paths": [str(path) for path in frame_paths],
        "hints": {
            "city": upload.get("city"),
            "road_name": upload.get("road_name"),
            "source_url": upload.get("source_url"),
        },
        "top_k": 5,
        "smooth": True,
        "model_provider": "geoclip",
    }

    try:
        response = httpx.post(
            f"{LOCALIZATION_SERVICE_URL}/localize/batch",
            json=payload,
            timeout=LOCALIZATION_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        body = response.json()
    except (httpx.HTTPError, ValueError):
        return {}

    return parse_visual_locations(body.get("results") or [])
