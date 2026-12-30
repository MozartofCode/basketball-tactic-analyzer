"""Analyze one clip and write the side-by-side check video."""

import argparse
import sys
from pathlib import Path

from tactics.perception.detect import CourtDetector, ObjectDetector
from tactics.perception.pipeline import VideoError, analyze
from tactics.perception.render import render
from tactics.perception.teams import JerseyEmbedder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--players", type=Path, default=Path("models/players.pth"))
    parser.add_argument("--court", type=Path, default=Path("models/court.pt"))
    parser.add_argument("--out", type=Path, default=Path("outputs"))
    args = parser.parse_args()
    for path in (args.video, args.players, args.court):
        if not path.exists():
            sys.exit(f"Missing {path}. See the README for setup steps.")
    try:
        result = analyze(
            args.video, ObjectDetector(args.players), CourtDetector(args.court), JerseyEmbedder(),
            progress=lambda p: print(f"\r{p:4.0%}", end="", flush=True),
        )
    except VideoError as error:
        sys.exit(f"\n{error}")
    print()
    result.tracks.save(args.out / f"{args.video.stem}.npz")
    render(args.video, result, args.out / f"{args.video.stem}_check.mp4")
    seconds = result.observations[-1].time
    for name, spent in result.timings.items():
        print(f"{name:10s} {spent:7.1f}s")
    print(f"total      {sum(result.timings.values()):7.1f}s for {seconds:.1f}s of video")


if __name__ == "__main__":
    main()
