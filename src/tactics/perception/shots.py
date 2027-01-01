"""Camera cut detection."""

from pathlib import Path

import numpy as np
from scenedetect import AdaptiveDetector, detect


def find_cuts(video: Path) -> list[int]:
    """Source frame numbers where a new camera shot begins (excluding frame 0)."""
    scenes = detect(str(video), AdaptiveDetector())
    return [start.frame_num for start, _ in scenes[1:]]


def shot_ids(frame_numbers: np.ndarray, cuts: list[int]) -> np.ndarray:
    return np.searchsorted(np.asarray(cuts, dtype=int), frame_numbers, side="right")
