DAMAGE_CLASSES = {
    "longitudinal_crack",
    "transverse_crack",
    "alligator_crack",
    "pothole",
    "patch_repair",
}

SEVERITIES = ["minor", "moderate", "severe", "critical"]

BASE_SEVERITY = {
    "longitudinal_crack": "minor",
    "transverse_crack": "minor",
    "alligator_crack": "severe",
    "pothole": "severe",
    "patch_repair": "moderate",
}


def severity_rank(severity: str) -> int:
    return SEVERITIES.index(severity) + 1


def max_severity(left: str, right: str) -> str:
    return left if severity_rank(left) >= severity_rank(right) else right


def derive_severity(damage_class: str, bbox_area: float, confidence: float, repeat_sightings: int = 1) -> str:
    rank = severity_rank(BASE_SEVERITY[damage_class])

    if bbox_area >= 42_000:
        rank += 1
    if confidence < 0.55:
        rank -= 1
    if repeat_sightings >= 3:
        rank += 1

    rank = max(1, min(4, rank))
    return SEVERITIES[rank - 1]

