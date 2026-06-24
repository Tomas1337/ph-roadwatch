# Model Notes

Phase one defaults to deterministic demo detections so the app can be tested without model weights.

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

