"""Camera cut detection."""

import subprocess
import sys
from pathlib import Path

import numpy as np

LAG = 90  # source frames the search must be ahead before its cuts up to a frame are final
REPORT = 30  # source frames between progress lines


class Cuts:
    """Searches a video for camera cuts in another process, so analysis can start right away."""

    def __init__(self, video: Path):
        self.found: list[int] = []  # source frames where a new shot begins (never frame 0)
        self._reached = -1
        command = [sys.executable, "-m", "tactics.perception.shots", str(video)]
        self._search = subprocess.Popen(command, stdout=subprocess.PIPE, text=True)

    def until(self, frame: int) -> list[int]:
        """The cuts so far, once every cut at or before `frame` is among them."""
        while self._reached < frame + LAG:
            line = self._search.stdout.readline()
            if not line:  # the search is over
                if self._search.wait() != 0:
                    raise RuntimeError("The search for camera cuts failed.")
                self._reached = 2**62
                break
            kind, number = line.split()
            if kind == "cut":
                self.found.append(int(number))
            self._reached = max(self._reached, int(number))
        return self.found

    def close(self) -> None:
        self._search.kill()
        self._search.wait()


def find_cuts(video: Path) -> list[int]:
    """Source frame numbers where a new camera shot begins (excluding frame 0)."""
    return Cuts(video).until(2**62)


def shot_ids(frame_numbers: np.ndarray, cuts: list[int]) -> np.ndarray:
    return np.searchsorted(np.asarray(cuts, dtype=int), frame_numbers, side="right")


def _search(video: str) -> None:
    """Print `cut N` for each cut and `at N` now and then, as the search moves through the video."""
    from scenedetect import AdaptiveDetector, SceneManager, open_video

    class Reporting(AdaptiveDetector):
        def process_frame(self, timecode, frame_img):
            cuts = super().process_frame(timecode, frame_img)
            for cut in cuts:
                print("cut", cut.frame_num)
            if cuts or timecode.frame_num % REPORT == 0:
                print("at", timecode.frame_num, flush=True)
            return cuts

    manager = SceneManager()
    manager.add_detector(Reporting())
    manager.detect_scenes(video=open_video(video))


if __name__ == "__main__":
    _search(sys.argv[1])
