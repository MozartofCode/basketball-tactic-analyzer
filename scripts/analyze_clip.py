"""Analyze one clip: list the plays, cut a highlighted clip of each, and write a check video."""

import argparse
import json
import sys
from pathlib import Path

from tactics.perception.detect import CourtDetector, ObjectDetector
from tactics.perception.highlight import write_highlights
from tactics.perception.pipeline import VideoError, analyze
from tactics.perception.render import render
from tactics.plays.model import PlayModel
from tactics.plays.playbook import playbook


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--players", type=Path, default=Path("models/players.pth"))
    parser.add_argument("--court", type=Path, default=Path("models/court.pt"))
    parser.add_argument("--plays", type=Path, default=Path("models/plays.pt"))
    parser.add_argument("--out", type=Path, default=Path("outputs"))
    args = parser.parse_args()
    for path in (args.video, args.players, args.court, args.plays):
        if not path.exists():
            sys.exit(f"Missing {path}. See the README for setup steps.")
    try:
        result = analyze(
            args.video, ObjectDetector(args.players), CourtDetector(args.court),
            progress=lambda p: print(f"\r{p:4.0%}", end="", flush=True),
        )
    except VideoError as error:
        sys.exit(f"\n{error}")
    print()
    result.tracks.save(args.out / f"{args.video.stem}.npz")
    render(args.video, result, args.out / f"{args.video.stem}_check.mp4")
    plays = playbook(result.tracks, PlayModel(args.plays))
    (args.out / f"{args.video.stem}.json").write_text(json.dumps(plays, indent=1))
    for p in plays:
        print(f"team {p['team']}  {p['start']:6.1f}-{p['end']:5.1f}s  {p['play']:16s} "
              f"{p['confidence']:.0%}")
    if not plays:
        print("no plays recognized")
    folder = args.out / args.video.stem
    write_highlights(args.video, result, plays, folder)
    print(f"{len(plays)} highlighted clips in {folder}")
    seconds = result.observations[-1].time
    for name, spent in result.timings.items():
        print(f"{name:10s} {spent:7.1f}s")
    print(f"total      {sum(result.timings.values()):7.1f}s for {seconds:.1f}s of video")


if __name__ == "__main__":
    main()
