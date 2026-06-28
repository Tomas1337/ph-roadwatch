# Architecture

PH Roadwatch is local-first in phase one.

```mermaid
flowchart LR
  U["Dashcam video upload"] --> API["FastAPI API"]
  API --> FS["Local file storage"]
  API --> DB["SQLite"]
  API --> FFMPEG["ffmpeg frame extraction"]
  FFMPEG --> LOC["CV localization service"]
  LOC --> GPS["GeoCLIP direct GPS model"]
  GPS --> GRID["Metro Manila GPS candidate grid"]
  LOC -. optional .-> REF["Reference gallery + index"]
  FFMPEG --> DET["Detector interface"]
  DET --> CLUSTER["Anomaly clustering"]
  CLUSTER --> MAP["React + Leaflet map"]
  MAP --> REVIEW["Human review"]
  REVIEW --> REPORT["Agency report ZIP"]
```

The detector interface is intentionally narrow. `DemoDetector` keeps the full product loop working locally. `YoloDetector` can be enabled later with compatible weights and a license review.

## Direct GPS Localization

Videos are assumed to have no embedded GPS. The backend can optionally call a separate FastAPI CV service by setting:

```bash
export ROADWATCH_LOCALIZATION_URL=http://127.0.0.1:8010
```

The CV service accepts extracted frames and uses a direct GPS model to predict approximate coordinates. The current implementation uses GeoCLIP constrained to a Metro Manila GPS grid, then smooths coordinates over time so consecutive video frames form a plausible path. This avoids requiring a street-view reference gallery for the first working version.

The backend accepts high/medium model outputs with `gps_model_high` or `gps_model_medium` confidence. If the service is unavailable, low-confidence, or not configured, processing falls back to manual/default route interpolation.

GeoReasoner is a possible future upgrade path for direct geolocation, but it is untested in this project and is expected to be heavier than GeoCLIP. The older reference-gallery retrieval path remains available as `model_provider=local_gallery` for experiments and validation.

## Local Storage

- `data/uploads`: original videos.
- `data/frames`: extracted frames and evidence images.
- `data/reference_gallery`: permissioned geotagged street-level reference images.
- `data/localization_index`: derived visual localization metadata/index files.
- `data/reports`: generated GeoJSON, CSV, JSON, and ZIP reports.
- `data/roadwatch.sqlite3`: local SQLite database.

All runtime data is ignored by git.
