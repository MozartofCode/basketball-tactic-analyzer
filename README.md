# Basketball Tactic Analyzer

Turns basketball broadcast footage into a playbook: which plays each team ran, with the clips.

It converts video into a top-down map of player movement, then recognizes plays from the movement.
A pick and roll looks the same on the map whatever the arena, jerseys or camera.

**Status:** milestone 1 of 7, video to court positions. The pipeline runs on synthetic footage;
the detectors still need fine-tuning, and accuracy on real broadcasts has not been measured yet.

## How it works

1. Find camera cuts (`perception/shots.py`).
2. Detect players, ball and court landmarks (`perception/detect.py`).
3. Map the image to court feet; frames without a visible court are dropped (`perception/court.py`).
4. Track players, split them by jersey, find the ball handler (`perception/track.py`, `teams.py`).
5. Save 10 positions per second in the format shared with the play model (`tracking/schema.py`).

## Setup

Needs [uv](https://docs.astral.sh/uv/) and ffmpeg.

```bash
uv sync
cp .env.example .env    # then add your free Roboflow API key
uv run python scripts/download_datasets.py
uv run python scripts/train_detectors.py court
uv run python scripts/train_detectors.py players
uv run python scripts/analyze_clip.py data/clips/my_clip.mp4
```

The last command writes a side-by-side check video to `outputs/`. Use footage from the main
sideline camera; you need the right to use any footage you analyze.

`uv run pytest` runs the tests. `uv run python scripts/benchmark.py` measures model speed.

## License

AGPL-3.0-or-later, because the court model uses Ultralytics YOLO. Footage, datasets and model
weights are not included.
