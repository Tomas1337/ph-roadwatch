# PH Roadwatch

Local-first dashcam road anomaly mapping for consented user uploads.

Phase one runs on your machine only:

- Upload or import dashcam `.mp4` footage.
- Extract evidence frames with `ffmpeg`.
- Run a deterministic demo detector, or optional YOLO weights later.
- Cluster detections into map-ready road anomalies.
- Review anomalies and clear privacy before they can enter agency reports.
- Export agency-ready ZIP bundles with GeoJSON, CSV, JSON summary, and evidence frames.

No login, cloud storage, Supabase, Stripe, Facebook scraping, or automatic government submission is included in this phase.

## Quick Start

One-command local run:

```bash
yarn dev
```

This stops any existing Roadwatch listeners and starts the three local services:

- frontend on `http://127.0.0.1:5173`
- backend API on `http://127.0.0.1:8000`
- CV localization service on `http://127.0.0.1:8010`

Logs are written under `data/logs/`. Press `Ctrl-C` to stop the attached services.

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

## Optional CV Localization Service

The main backend can call a separate CV localization service for frame-to-GPS estimates. This service currently uses GeoCLIP as a direct GPS model constrained to a Metro Manila candidate grid, then smooths predictions over video time. It requires Python 3.10+ because of the GeoCLIP/Torch dependency stack.

Install service dependencies:

```bash
cd /Users/tomaslastrilla/ph-roadwatch
source .venv/bin/activate
pip install -r cv_service/requirements.txt
```

Run the service:

```bash
cd /Users/tomaslastrilla/ph-roadwatch
source .venv/bin/activate
uvicorn cv_service.app.main:app --reload --port 8010
```

Then start the backend with:

```bash
export ROADWATCH_LOCALIZATION_URL=http://127.0.0.1:8010
uvicorn backend.app.main:app --reload --port 8000
```

Reference imagery and indexes live under ignored `data/reference_gallery/` and `data/localization_index/`. YouTube candidates belong in `samples/metro_manila_dashcam_manifest.json` as metadata only until permission or compatible license is confirmed.

The reference-gallery path is no longer required for the default workflow; it remains available as `model_provider=local_gallery` for validation or later retrieval-based upgrades. GeoReasoner is a possible direct-GPS upgrade path, but it has not been tested in this project yet.

## Test

```bash
source .venv/bin/activate
pytest

cd frontend
npm run build
```

## Real Video Evaluation Harness

Use the evaluation script to inspect detector output on consented local footage without writing git-tracked artifacts:

```bash
source .venv/bin/activate
python scripts/evaluate_video.py data/inbox/1Ozc-wAiTlc_first_5min.mp4 --max-frames 30
```

The script writes `evaluation.json` and extracted frames under ignored `data/evaluations/`. It records the active detector, whether detections are model-backed, class/severity counts, and optional precision/recall when a hand-label JSON is provided.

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

Check runtime detector readiness with:

```bash
curl http://127.0.0.1:8000/detector/status
```

Agency exports now require anomalies to be both approved and privacy-cleared in the local review workflow. The ZIP includes `review_manifest.json` with evidence, detector model names, and privacy status.

## Video Policy

Only use videos you own or have permission to process. Do not scrape Facebook. If a user posted a road video publicly, ask them for permission or have them upload the original file through the app.
