import os
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("ROADWATCH_DATA_DIR", REPO_ROOT / "data"))
UPLOADS_DIR = DATA_DIR / "uploads"
FRAMES_DIR = DATA_DIR / "frames"
REPORTS_DIR = DATA_DIR / "reports"
INBOX_DIR = DATA_DIR / "inbox"
DB_PATH = DATA_DIR / "roadwatch.sqlite3"
MODELS_DIR = REPO_ROOT / "models"
YOLO_WEIGHTS_PATH = MODELS_DIR / "road_damage_yolo.pt"
LOCALIZATION_SERVICE_URL = os.getenv("ROADWATCH_LOCALIZATION_URL", "").rstrip("/")
LOCALIZATION_TIMEOUT_SECONDS = float(os.getenv("ROADWATCH_LOCALIZATION_TIMEOUT_SECONDS", "8"))

DEFAULT_CITY = "Pilot City"
DEFAULT_ROUTE_START = {"lat": 14.5995, "lon": 120.9842}
DEFAULT_ROUTE_END = {"lat": 14.6055, "lon": 120.9902}
CLUSTER_DISTANCE_METERS = 45


def ensure_runtime_dirs() -> None:
    for path in [DATA_DIR, UPLOADS_DIR, FRAMES_DIR, REPORTS_DIR, INBOX_DIR, MODELS_DIR]:
        path.mkdir(parents=True, exist_ok=True)
