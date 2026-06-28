# Model Notes

Phase one defaults to deterministic demo detections so the app can be tested without model weights.

The backend exposes detector readiness at:

```text
GET /detector/status
```

Use this before interpreting outputs. `demo_detector_v1` is deterministic workflow scaffolding, not a road-damage model.

## Evaluation Harness

Run consented local videos through the detector inspection path:

```bash
python scripts/evaluate_video.py data/inbox/1Ozc-wAiTlc_first_5min.mp4 --max-frames 30
```

Outputs are written under ignored `data/evaluations/` and include frame paths, detector provenance, detections, class/severity counts, and optional label scoring. A future hand-label file can use:

```json
{
  "frames": [
    {
      "frame_index": 1,
      "annotations": [
        {"damage_class": "pothole", "bbox": {"x": 10, "y": 20, "width": 30, "height": 40}}
      ]
    }
  ]
}
```

## Geolocation Models

The first real localization workflow uses GeoCLIP as a direct GPS predictor. Instead of matching frames to a street-view reference gallery, the CV service scores a constrained Metro Manila GPS grid and returns the best coordinate per frame. The system then applies temporal smoothing across the video.

Observed behavior from local tests: worldwide GeoCLIP predictions can jump to visually similar cities, but constraining predictions to Metro Manila produces more useful approximate coordinates. Treat GeoCLIP output as a coarse model estimate, not agency-grade GPS truth.

Possible upgrade path:

- `geoclip`: current direct GPS model.
- `GeoReasoner`: future direct geolocation candidate, untested here and likely heavier.
- `local_gallery`: optional validation/retrieval mode using geotagged reference images.

Recommended model path for future YOLO experiments:

```text
models/road_damage_yolo.pt
```

Target classes:

- `longitudinal_crack`
- `transverse_crack`
- `alligator_crack`
- `pothole`
- `patch_repair`

RDD2022 is the recommended benchmark family for training/evaluation. Its image data is CC BY-SA 4.0; check downstream obligations before mixing it into a commercial dataset.

Ultralytics may require commercial license review depending on use.
