import json
import os
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .config import DATA_DIR
from .detectors import DemoDetector, detector_status, get_detector, normalize_damage_class
from .processor import extract_frames


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def bbox_iou(first: dict, second: dict) -> float:
    first_x2 = float(first["x"]) + float(first["width"])
    first_y2 = float(first["y"]) + float(first["height"])
    second_x2 = float(second["x"]) + float(second["width"])
    second_y2 = float(second["y"]) + float(second["height"])

    inter_x1 = max(float(first["x"]), float(second["x"]))
    inter_y1 = max(float(first["y"]), float(second["y"]))
    inter_x2 = min(first_x2, second_x2)
    inter_y2 = min(first_y2, second_y2)
    inter_area = max(0.0, inter_x2 - inter_x1) * max(0.0, inter_y2 - inter_y1)
    first_area = max(0.0, float(first["width"])) * max(0.0, float(first["height"]))
    second_area = max(0.0, float(second["width"])) * max(0.0, float(second["height"]))
    union = first_area + second_area - inter_area
    if union <= 0:
        return 0.0
    return inter_area / union


def load_labels(labels_path: Optional[Path]) -> dict[int, list[dict]]:
    if not labels_path:
        return {}
    payload = json.loads(labels_path.read_text(encoding="utf-8"))
    frames = payload.get("frames", payload if isinstance(payload, list) else [])
    labels: dict[int, list[dict]] = {}
    for frame in frames:
        frame_index = int(frame["frame_index"])
        annotations = []
        for annotation in frame.get("annotations", []):
            annotations.append(
                {
                    **annotation,
                    "damage_class": normalize_damage_class(annotation["damage_class"]),
                }
            )
        labels[frame_index] = annotations
    return labels


def score_detections(detections: list[dict], labels: dict[int, list[dict]], iou_threshold: float = 0.5) -> dict:
    if not labels:
        return {"labels_provided": False}

    true_positive = 0
    false_positive = 0
    matched_labels: set[tuple[int, int]] = set()

    for detection in detections:
        frame_index = detection["frame_index"]
        candidates = labels.get(frame_index, [])
        best_match = None
        best_iou = 0.0
        for label_index, label in enumerate(candidates):
            label_key = (frame_index, label_index)
            if label_key in matched_labels or label["damage_class"] != detection["damage_class"]:
                continue
            current_iou = bbox_iou(detection["bbox"], label["bbox"])
            if current_iou > best_iou:
                best_match = label_key
                best_iou = current_iou
        if best_match and best_iou >= iou_threshold:
            true_positive += 1
            matched_labels.add(best_match)
        else:
            false_positive += 1

    total_labels = sum(len(items) for items in labels.values())
    false_negative = total_labels - len(matched_labels)
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0

    return {
        "labels_provided": True,
        "iou_threshold": iou_threshold,
        "true_positive": true_positive,
        "false_positive": false_positive,
        "false_negative": false_negative,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
    }


def detector_with_demo_fallback() -> tuple[object, dict, Optional[str]]:
    requested_status = detector_status()
    try:
        detector = get_detector()
        return detector, requested_status, None
    except RuntimeError as exc:
        if os.environ.get("ROADWATCH_DETECTOR") != "yolo":
            raise
        return DemoDetector(), requested_status, str(exc)


def evaluate_video(
    video_path: Path,
    output_dir: Optional[Path] = None,
    labels_path: Optional[Path] = None,
    max_frames: Optional[int] = None,
) -> dict:
    if not video_path.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")

    evaluation_id = uuid.uuid4().hex[:12]
    base_dir = output_dir or DATA_DIR / "evaluations" / evaluation_id
    frames_dir = base_dir / "frames"
    base_dir.mkdir(parents=True, exist_ok=True)

    detector, requested_status, fallback_reason = detector_with_demo_fallback()
    frame_paths = extract_frames(video_path, frames_dir)
    if max_frames:
        frame_paths = frame_paths[:max_frames]

    detections = []
    for frame_index, frame_path in enumerate(frame_paths, start=1):
        for candidate in detector.detect(frame_path, frame_index):
            detections.append(
                {
                    "frame_index": frame_index,
                    "frame_path": str(frame_path),
                    "damage_class": candidate.damage_class,
                    "confidence": candidate.confidence,
                    "severity": candidate.severity,
                    "bbox": candidate.bbox,
                    "model_name": detector.model_name,
                    "model_backed": bool(getattr(detector, "is_model_backed", False)),
                }
            )

    labels = load_labels(labels_path)
    summary = {
        "frames_evaluated": len(frame_paths),
        "detections": len(detections),
        "damage_class_counts": dict(Counter(item["damage_class"] for item in detections)),
        "severity_counts": dict(Counter(item["severity"] for item in detections)),
        "model_counts": dict(Counter(item["model_name"] for item in detections)),
        "score": score_detections(detections, labels),
    }

    result = {
        "evaluation_id": evaluation_id,
        "created_at": utc_now(),
        "video_path": str(video_path),
        "output_dir": str(base_dir),
        "requested_detector": requested_status,
        "active_detector": {
            "model_name": detector.model_name,
            "model_backed": bool(getattr(detector, "is_model_backed", False)),
        },
        "fallback_reason": fallback_reason,
        "labels_path": str(labels_path) if labels_path else None,
        "summary": summary,
        "detections": detections,
    }
    result_path = base_dir / "evaluation.json"
    result_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    result["result_path"] = str(result_path)
    return result
