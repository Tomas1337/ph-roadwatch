#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from backend.app.evaluation import evaluate_video


def main() -> None:
    parser = argparse.ArgumentParser(description="Run PH Roadwatch detector evaluation on a local video.")
    parser.add_argument("video", type=Path, help="Path to a consented local video file.")
    parser.add_argument("--labels-json", type=Path, default=None, help="Optional hand-label JSON for scoring.")
    parser.add_argument("--max-frames", type=int, default=None, help="Limit frames for a quick smoke run.")
    parser.add_argument("--output-dir", type=Path, default=None, help="Output directory. Defaults to data/evaluations/<id>.")
    args = parser.parse_args()

    result = evaluate_video(
        video_path=args.video,
        output_dir=args.output_dir,
        labels_path=args.labels_json,
        max_frames=args.max_frames,
    )
    print(json.dumps({
        "result_path": result["result_path"],
        "active_detector": result["active_detector"],
        "fallback_reason": result["fallback_reason"],
        "summary": result["summary"],
    }, indent=2))


if __name__ == "__main__":
    main()
