import os
from dataclasses import dataclass
from pathlib import Path
from typing import List

from .config import YOLO_WEIGHTS_PATH
from .severity import derive_severity


@dataclass
class DetectionCandidate:
    damage_class: str
    confidence: float
    severity: str
    bbox: dict


class DemoDetector:
    model_name = "demo_detector_v1"

    def detect(self, frame_path: Path, frame_index: int) -> List[DetectionCandidate]:
        if frame_index % 3 == 1:
            damage_class = "pothole"
            width, height = 190, 130
        elif frame_index % 3 == 2:
            damage_class = "longitudinal_crack"
            width, height = 260, 42
        else:
            damage_class = "alligator_crack"
            width, height = 220, 150

        confidence = round(0.72 + ((frame_index % 4) * 0.06), 3)
        bbox = {
            "x": 280 + (frame_index * 11),
            "y": 420 - ((frame_index % 5) * 18),
            "width": width,
            "height": height,
        }

        return [
            DetectionCandidate(
                damage_class=damage_class,
                confidence=confidence,
                severity=derive_severity(damage_class, width * height, confidence),
                bbox=bbox,
            )
        ]


class YoloDetector:
    model_name = "yolo_optional_v1"

    def __init__(self) -> None:
        if not YOLO_WEIGHTS_PATH.exists():
            raise RuntimeError(f"YOLO weights not found at {YOLO_WEIGHTS_PATH}")
        try:
            from ultralytics import YOLO
        except ImportError as exc:
            raise RuntimeError("Install ultralytics after license review to use YOLO mode") from exc
        self.model = YOLO(str(YOLO_WEIGHTS_PATH))

    def detect(self, frame_path: Path, frame_index: int) -> List[DetectionCandidate]:
        results = self.model(str(frame_path), verbose=False)
        detections: List[DetectionCandidate] = []
        names = getattr(self.model, "names", {})

        for result in results:
            for box in result.boxes:
                confidence = float(box.conf[0])
                cls = int(box.cls[0])
                label = str(names.get(cls, "pothole")).lower().replace(" ", "_").replace("/", "_")
                damage_class = {
                    "d00": "longitudinal_crack",
                    "d10": "transverse_crack",
                    "d20": "alligator_crack",
                    "d40": "pothole",
                    "patch": "patch_repair",
                }.get(label, label)
                if damage_class not in {"longitudinal_crack", "transverse_crack", "alligator_crack", "pothole", "patch_repair"}:
                    continue

                x1, y1, x2, y2 = [float(value) for value in box.xyxy[0]]
                width = max(0.0, x2 - x1)
                height = max(0.0, y2 - y1)
                bbox = {"x": x1, "y": y1, "width": width, "height": height}
                detections.append(
                    DetectionCandidate(
                        damage_class=damage_class,
                        confidence=round(confidence, 3),
                        severity=derive_severity(damage_class, width * height, confidence),
                        bbox=bbox,
                    )
                )
        return detections


def get_detector():
    if os.environ.get("ROADWATCH_DETECTOR") == "yolo":
        return YoloDetector()
    return DemoDetector()
