import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List

from .config import DATA_DIR, YOLO_WEIGHTS_PATH
from .severity import derive_severity


@dataclass
class DetectionCandidate:
    damage_class: str
    confidence: float
    severity: str
    bbox: dict


SUPPORTED_DAMAGE_CLASSES = {
    "longitudinal_crack",
    "transverse_crack",
    "alligator_crack",
    "pothole",
    "patch_repair",
}


def normalize_damage_class(label: str) -> str:
    normalized = label.lower().replace(" ", "_").replace("/", "_")
    return {
        "d00": "longitudinal_crack",
        "d10": "transverse_crack",
        "d20": "alligator_crack",
        "d40": "pothole",
        "patch": "patch_repair",
        "potholes": "pothole",
    }.get(normalized, normalized)


def configure_model_runtime_cache() -> None:
    cache_dir = DATA_DIR / "model_cache"
    yolo_cache_dir = cache_dir / "ultralytics"
    matplotlib_cache_dir = cache_dir / "matplotlib"
    xdg_cache_dir = cache_dir / "xdg"
    yolo_cache_dir.mkdir(parents=True, exist_ok=True)
    matplotlib_cache_dir.mkdir(parents=True, exist_ok=True)
    xdg_cache_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("YOLO_CONFIG_DIR", str(yolo_cache_dir))
    os.environ.setdefault("MPLCONFIGDIR", str(matplotlib_cache_dir))
    os.environ.setdefault("XDG_CACHE_HOME", str(xdg_cache_dir))


class DemoDetector:
    model_name = "demo_detector_v1"
    is_model_backed = False

    def _image_size(self, frame_path: Path) -> tuple[int, int]:
        command = [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=s=x:p=0",
            str(frame_path),
        ]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            return (1280, 720)
        width, height = result.stdout.strip().split("x", maxsplit=1)
        return (int(width), int(height))

    def detect(self, frame_path: Path, frame_index: int) -> List[DetectionCandidate]:
        image_width, image_height = self._image_size(frame_path)
        if frame_index % 3 == 1:
            damage_class = "pothole"
            bbox = {
                "x": image_width * 0.33,
                "y": image_height * 0.76,
                "width": image_width * 0.12,
                "height": image_height * 0.1,
            }
        elif frame_index % 3 == 2:
            damage_class = "longitudinal_crack"
            bbox = {
                "x": image_width * 0.58,
                "y": image_height * 0.7,
                "width": image_width * 0.2,
                "height": image_height * 0.04,
            }
        else:
            damage_class = "alligator_crack"
            bbox = {
                "x": image_width * 0.47,
                "y": image_height * 0.72,
                "width": image_width * 0.15,
                "height": image_height * 0.12,
            }

        confidence = round(0.72 + ((frame_index % 4) * 0.06), 3)
        bbox = {key: round(value, 2) for key, value in bbox.items()}

        return [
            DetectionCandidate(
                damage_class=damage_class,
                confidence=confidence,
                severity=derive_severity(damage_class, bbox["width"] * bbox["height"], confidence),
                bbox=bbox,
            )
        ]


class YoloDetector:
    model_name = "yolo_optional_v1"
    is_model_backed = True

    def __init__(self) -> None:
        if not YOLO_WEIGHTS_PATH.exists():
            raise RuntimeError(f"YOLO weights not found at {YOLO_WEIGHTS_PATH}")
        configure_model_runtime_cache()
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
                damage_class = normalize_damage_class(str(names.get(cls, "pothole")))
                if damage_class not in SUPPORTED_DAMAGE_CLASSES:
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


def detector_status() -> dict:
    requested = os.environ.get("ROADWATCH_DETECTOR", "demo").strip().lower() or "demo"
    yolo_weights_present = YOLO_WEIGHTS_PATH.exists()
    status = {
        "requested": requested,
        "active": "demo",
        "model_name": DemoDetector.model_name,
        "model_backed": False,
        "weights_path": str(YOLO_WEIGHTS_PATH),
        "weights_present": yolo_weights_present,
        "supported_classes": sorted(SUPPORTED_DAMAGE_CLASSES),
        "limitations": [
            "DemoDetector is deterministic and is for workflow testing only.",
            "Use ROADWATCH_DETECTOR=yolo with reviewed weights for model-backed detections.",
        ],
    }

    if requested != "yolo":
        return status

    if not yolo_weights_present:
        return {
            **status,
            "active": "unavailable",
            "model_name": YoloDetector.model_name,
            "limitations": [f"YOLO weights not found at {YOLO_WEIGHTS_PATH}."],
        }

    try:
        configure_model_runtime_cache()
        import ultralytics  # noqa: F401
    except ImportError:
        return {
            **status,
            "active": "unavailable",
            "model_name": YoloDetector.model_name,
            "weights_present": True,
            "limitations": ["Install ultralytics after license review to use YOLO mode."],
        }

    return {
        **status,
        "active": "yolo",
        "model_name": YoloDetector.model_name,
        "model_backed": True,
        "weights_present": True,
        "limitations": ["YOLO results still require local validation against labeled PH Roadwatch footage."],
    }
