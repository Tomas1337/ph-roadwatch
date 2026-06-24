# Architecture

PH Roadwatch is local-first in phase one.

```mermaid
flowchart LR
  U["Dashcam video upload"] --> API["FastAPI API"]
  API --> FS["Local file storage"]
  API --> DB["SQLite"]
  API --> FFMPEG["ffmpeg frame extraction"]
  FFMPEG --> DET["Detector interface"]
  DET --> CLUSTER["Anomaly clustering"]
  CLUSTER --> MAP["React + Leaflet map"]
  MAP --> REVIEW["Human review"]
  REVIEW --> REPORT["Agency report ZIP"]
```

The detector interface is intentionally narrow. `DemoDetector` keeps the full product loop working locally. `YoloDetector` can be enabled later with compatible weights and a license review.

## Local Storage

- `data/uploads`: original videos.
- `data/frames`: extracted frames and evidence images.
- `data/reports`: generated GeoJSON, CSV, JSON, and ZIP reports.
- `data/roadwatch.sqlite3`: local SQLite database.

All runtime data is ignored by git.

