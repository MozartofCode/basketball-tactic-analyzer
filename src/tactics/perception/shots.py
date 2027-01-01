"""Camera cut detection."""

import threading
import time
from pathlib import Path

import numpy as np
from scenedetect import AdaptiveDetector, SceneManager, open_video

LAG = 90  # source frames the search must be ahead before its cuts up to a frame are final


class Cuts:
    """Searches a video for camera cuts in the background, so analysis can start right away."""

    def __init__(self, video: Path):
        self.found: list[int] = []  # source frames where a new shot begins (never frame 0)
        self._video = open_video(str(video))
        self._done = False
        self._error: BaseException | None = None
        threading.Thread(target=self._search, daemon=True).start()

    def _search(self) -> None:
        try:
            manager = SceneManager()
            manager.add_detector(AdaptiveDetector())
            manager.detect_scenes(
                video=self._video, callback=lambda _, at: self.found.append(at.frame_num)
            )
        except BaseException as error:  # noqa: BLE001 raised again in the thread that asks
            self._error = error
        self._done = True

    def until(self, frame: int) -> list[int]:
        """The cuts so far, once every cut at or before `frame` is among them."""
        while not self._done and self._video.frame_number < frame + LAG:
            time.sleep(0.005)
        if self._error:
            raise self._error
        return self.found


def find_cuts(video: Path) -> list[int]:
    """Source frame numbers where a new camera shot begins (excluding frame 0)."""
    return Cuts(video).until(2**62)


def shot_ids(frame_numbers: np.ndarray, cuts: list[int]) -> np.ndarray:
    return np.searchsorted(np.asarray(cuts, dtype=int), frame_numbers, side="right")
