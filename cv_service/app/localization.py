import hashlib
import json
from dataclasses import dataclass
from math import sqrt
from pathlib import Path
from typing import Any, Iterable, Optional, Protocol


DEFAULT_GALLERY_DIR = Path(__file__).resolve().parents[2] / "data" / "reference_gallery"
DEFAULT_INDEX_DIR = Path(__file__).resolve().parents[2] / "data" / "localization_index"
DEFAULT_METADATA_PATH = DEFAULT_INDEX_DIR / "gallery.json"
METRO_MANILA_BOUNDS = {
    "min_lat": 14.45,
    "max_lat": 14.76,
    "min_lon": 120.90,
    "max_lon": 121.16,
    "step": 0.0025,
}


@dataclass(frozen=True)
class ReferenceImage:
    id: str
    image_path: Path
    lat: float
    lon: float
    provider: str
    source_url: Optional[str]
    road_name: Optional[str]
    city: Optional[str]
    embedding: list[float]


@dataclass(frozen=True)
class Match:
    reference_id: str
    lat: float
    lon: float
    score: float
    provider: str
    source_url: Optional[str]
    road_name: Optional[str]
    city: Optional[str]


class DirectGpsPredictor(Protocol):
    provider: str

    def predict_path(
        self,
        image_path: Path,
        top_k: int = 5,
        hints: Optional[dict[str, Any]] = None,
    ) -> list[dict[str, Any]]:
        ...


def ensure_localization_dirs() -> None:
    DEFAULT_GALLERY_DIR.mkdir(parents=True, exist_ok=True)
    DEFAULT_INDEX_DIR.mkdir(parents=True, exist_ok=True)


def embedding_for_bytes(content: bytes, dimensions: int = 64) -> list[float]:
    """Small deterministic image descriptor used until a VPR model is installed.

    This hashes byte windows into a fixed vector, giving exact or near-exact fixture
    matches without pulling Torch/FAISS into the repo. The service boundary and
    metadata/index shape are intentionally compatible with replacing this embedder.
    """
    buckets = [0.0] * dimensions
    if not content:
        return buckets

    digest = hashlib.sha256(content).digest()
    for index, value in enumerate(digest):
        buckets[index % dimensions] += value / 255.0

    stride = max(1, len(content) // 512)
    for index in range(0, len(content), stride):
        value = content[index]
        buckets[(value + index) % dimensions] += 1.0

    length = sqrt(sum(value * value for value in buckets)) or 1.0
    return [value / length for value in buckets]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(left * right for left, right in zip(a, b))


def confidence_bucket(score: float) -> str:
    if score >= 0.92:
        return "visual_match_high"
    if score >= 0.82:
        return "visual_match_medium"
    return "visual_match_low"


def gps_confidence_bucket(score: float) -> str:
    if score >= 0.65:
        return "gps_model_high"
    if score >= 0.35:
        return "gps_model_medium"
    return "gps_model_low"


def should_review(score: float) -> bool:
    return score < 0.82


def should_review_gps(score: float) -> bool:
    return score < 0.35


def metro_manila_grid(bounds: dict[str, float] = METRO_MANILA_BOUNDS) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    lat = bounds["min_lat"]
    while lat <= bounds["max_lat"]:
        lon = bounds["min_lon"]
        while lon <= bounds["max_lon"]:
            points.append((round(lat, 6), round(lon, 6)))
            lon += bounds["step"]
        lat += bounds["step"]
    return points


def confidence_from_ranked_scores(scores: list[float], constrained: bool = True) -> float:
    if not scores:
        return 0.0
    if len(scores) == 1:
        return 0.45 if constrained else 0.2

    top = max(0.0, float(scores[0]))
    runner_up = max(0.0, float(scores[1]))
    top_five_mass = sum(max(0.0, float(score)) for score in scores[:5]) or top or 1.0
    dominance = top / top_five_mass
    margin = max(0.0, top - runner_up)
    base = 0.32 if constrained else 0.08
    confidence = base + (dominance * 0.48) + min(0.2, margin * 20)
    return round(min(0.99, confidence), 4)


def result_from_gps_predictions(
    predictions: list[dict[str, Any]],
    method: str = "direct_gps_model",
    provider: str = "geoclip",
    constrained: bool = True,
) -> dict[str, Any]:
    if not predictions:
        return {
            "lat": None,
            "lon": None,
            "confidence": 0.0,
            "location_confidence": "gps_model_low",
            "method": method,
            "provider": provider,
            "reference_id": None,
            "matches": [],
            "needs_review": True,
        }

    scores = [float(prediction.get("score", 0.0)) for prediction in predictions]
    confidence = confidence_from_ranked_scores(scores, constrained=constrained)
    best = predictions[0]
    return {
        "lat": float(best["lat"]),
        "lon": float(best["lon"]),
        "confidence": confidence,
        "location_confidence": gps_confidence_bucket(confidence),
        "method": method,
        "provider": provider,
        "reference_id": None,
        "matches": [
            {
                "lat": float(prediction["lat"]),
                "lon": float(prediction["lon"]),
                "score": round(float(prediction.get("score", 0.0)), 6),
                "provider": provider,
            }
            for prediction in predictions
        ],
        "needs_review": should_review_gps(confidence),
    }


def load_gallery(metadata_path: Path = DEFAULT_METADATA_PATH) -> list[ReferenceImage]:
    if not metadata_path.exists():
        return []

    raw_items = json.loads(metadata_path.read_text())
    references: list[ReferenceImage] = []
    for item in raw_items:
        image_path = Path(item["image_path"])
        if not image_path.is_absolute():
            image_path = metadata_path.parent / image_path

        embedding = item.get("embedding")
        if embedding is None:
            if not image_path.exists():
                continue
            embedding = embedding_for_bytes(image_path.read_bytes())

        references.append(
            ReferenceImage(
                id=item["id"],
                image_path=image_path,
                lat=float(item["lat"]),
                lon=float(item["lon"]),
                provider=item.get("provider") or "local_gallery",
                source_url=item.get("source_url"),
                road_name=item.get("road_name"),
                city=item.get("city"),
                embedding=[float(value) for value in embedding],
            )
        )
    return references


def build_gallery_index(records: Iterable[dict[str, Any]], metadata_path: Path = DEFAULT_METADATA_PATH) -> list[dict[str, Any]]:
    ensure_localization_dirs()
    indexed: list[dict[str, Any]] = []
    for record in records:
        image_path = Path(record["image_path"])
        if not image_path.exists():
            raise FileNotFoundError(f"Reference image not found: {image_path}")
        indexed.append(
            {
                "id": record["id"],
                "image_path": str(image_path),
                "lat": float(record["lat"]),
                "lon": float(record["lon"]),
                "provider": record.get("provider") or "local_gallery",
                "source_url": record.get("source_url"),
                "road_name": record.get("road_name"),
                "city": record.get("city"),
                "embedding": embedding_for_bytes(image_path.read_bytes()),
            }
        )

    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path.write_text(json.dumps(indexed, indent=2))
    return indexed


class VisualLocalizer:
    def __init__(self, metadata_path: Path = DEFAULT_METADATA_PATH):
        self.metadata_path = metadata_path
        self.references = load_gallery(metadata_path)

    def reload(self) -> None:
        self.references = load_gallery(self.metadata_path)

    def match_bytes(self, content: bytes, top_k: int = 5, hints: Optional[dict[str, Any]] = None) -> list[Match]:
        if not self.references:
            return []

        query = embedding_for_bytes(content)
        city_hint = (hints or {}).get("city")
        road_hint = (hints or {}).get("road_name")
        scored: list[Match] = []

        for reference in self.references:
            score = cosine_similarity(query, reference.embedding)
            if city_hint and reference.city and city_hint.lower() == reference.city.lower():
                score += 0.015
            if road_hint and reference.road_name and road_hint.lower() == reference.road_name.lower():
                score += 0.025
            score = min(1.0, score)
            scored.append(
                Match(
                    reference_id=reference.id,
                    lat=reference.lat,
                    lon=reference.lon,
                    score=score,
                    provider=reference.provider,
                    source_url=reference.source_url,
                    road_name=reference.road_name,
                    city=reference.city,
                )
            )

        return sorted(scored, key=lambda match: match.score, reverse=True)[:top_k]


class GeoClipPredictor:
    provider = "geoclip"

    def __init__(self, bounds: dict[str, float] = METRO_MANILA_BOUNDS):
        self.bounds = bounds
        self._model = None
        self._grid = None

    def _load(self) -> None:
        if self._model is not None and self._grid is not None:
            return

        try:
            import torch
            from geoclip import GeoCLIP
        except ImportError as exc:
            raise RuntimeError("GeoCLIP is not installed. Install cv_service/requirements-geoclip.txt.") from exc

        self._torch = torch
        self._model = GeoCLIP()
        self._model.eval()
        self._grid = torch.tensor(metro_manila_grid(self.bounds), dtype=torch.float32)

    def predict_path(
        self,
        image_path: Path,
        top_k: int = 5,
        hints: Optional[dict[str, Any]] = None,
    ) -> list[dict[str, Any]]:
        self._load()

        from PIL import Image

        image = Image.open(image_path).convert("RGB")
        image_tensor = self._model.image_encoder.preprocess_image(image).to(self._model.device)
        grid = self._grid.to(self._model.device)
        with self._torch.no_grad():
            logits = self._model.forward(image_tensor, grid)
            probs = logits.softmax(dim=-1).cpu()[0]
            top = self._torch.topk(probs, min(top_k, len(self._grid)))

        predictions: list[dict[str, Any]] = []
        for index, score in zip(top.indices.tolist(), top.values.tolist()):
            lat, lon = self._grid[index]
            predictions.append({"lat": float(lat), "lon": float(lon), "score": float(score)})
        return predictions


def result_from_matches(matches: list[Match]) -> dict[str, Any]:
    if not matches:
        return {
            "lat": None,
            "lon": None,
            "confidence": 0.0,
            "location_confidence": "visual_match_low",
            "method": "visual_retrieval",
            "provider": None,
            "reference_id": None,
            "matches": [],
            "needs_review": True,
        }

    best = matches[0]
    return {
        "lat": best.lat,
        "lon": best.lon,
        "confidence": round(best.score, 4),
        "location_confidence": confidence_bucket(best.score),
        "method": "visual_retrieval",
        "provider": best.provider,
        "reference_id": best.reference_id,
        "matches": [
            {
                "reference_id": match.reference_id,
                "lat": match.lat,
                "lon": match.lon,
                "score": round(match.score, 4),
                "provider": match.provider,
                "source_url": match.source_url,
                "road_name": match.road_name,
                "city": match.city,
            }
            for match in matches
        ],
        "needs_review": should_review(best.score),
    }


def smooth_results(results: list[dict[str, Any]], blend: float = 0.65) -> list[dict[str, Any]]:
    smoothed: list[dict[str, Any]] = []
    previous: Optional[dict[str, Any]] = None

    for result in results:
        current = dict(result)
        if (
            previous
            and previous.get("lat") is not None
            and previous.get("lon") is not None
            and current.get("lat") is not None
            and current.get("lon") is not None
            and current.get("confidence", 0.0) < 0.92
        ):
            previous_weight = 1 - blend
            current["lat"] = (float(previous["lat"]) * previous_weight) + (float(current["lat"]) * blend)
            current["lon"] = (float(previous["lon"]) * previous_weight) + (float(current["lon"]) * blend)
            method = current.get("method") or "localization"
            if not method.endswith("_temporal_smoothing"):
                current["method"] = f"{method}_temporal_smoothing"
        smoothed.append(current)
        previous = current

    return smoothed
