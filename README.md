# PH Roadwatch

Local-first dashcam road anomaly mapping for consented user uploads.

Phase one runs on your machine only:

- Upload or import dashcam `.mp4` footage.
- Extract evidence frames with `ffmpeg`.
- Run a deterministic demo detector, or optional YOLO weights later.
- Cluster detections into map-ready road anomalies.
- Review anomalies before they can enter agency reports.
- Export agency-ready ZIP bundles with GeoJSON, CSV, JSON summary, and evidence frames.

No login, cloud storage, Supabase, Stripe, Facebook scraping, or automatic government submission is included in this phase.

## Quick Start

```bash
cd /Users/tomaslastrilla/ph-roadwatch

python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements-dev.txt

python scripts/generate_sample_video.py
uvicorn backend.app.main:app --reload --port 8000
```

In a second terminal:

```bash
cd /Users/tomaslastrilla/ph-roadwatch/frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Test

```bash
source .venv/bin/activate
pytest

cd frontend
npm run build
```

## Optional YOLO Mode

The app defaults to `DemoDetector`, which produces deterministic detections so the product loop works without model weights.

Later, place compatible weights at:

```text
models/road_damage_yolo.pt
```

Then install Ultralytics after license review and set:

```bash
export ROADWATCH_DETECTOR=yolo
```

Ultralytics licensing may require commercial review before production use.

## Video Policy

Only use videos you own or have permission to process. Do not scrape Facebook. If a user posted a road video publicly, ask them for permission or have them upload the original file through the app.

