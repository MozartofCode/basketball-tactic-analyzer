"""The contract between the video half and the play-recognition half.

Broadcast video and NBA tracking data are both converted to `CourtTracks`, so the play model
never knows which one it is looking at.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np

FPS = 10
UNKNOWN = -1


@dataclass
class CourtTracks:
    """Player movement sampled at FPS. Missing positions are NaN."""

    xy: np.ndarray  # (frames, players, 2) in feet
    team: np.ndarray  # (players,) 0, 1 or UNKNOWN
    handler: np.ndarray  # (frames,) player index, or UNKNOWN
    shot: np.ndarray  # (frames,) camera shot id, or UNKNOWN when the court is not visible
    start: float = 0.0  # seconds into the source video

    def __post_init__(self):
        frames, players = self.xy.shape[:2]
        if self.xy.shape != (frames, players, 2):
            raise ValueError(f"xy must be (frames, players, 2), got {self.xy.shape}")
        if self.team.shape != (players,):
            raise ValueError("team needs one entry per player")
        if self.handler.shape != (frames,) or self.shot.shape != (frames,):
            raise ValueError("handler and shot need one entry per frame")
        if frames and self.handler.max() >= players:
            raise ValueError("handler refers to a player that does not exist")

    def rotated(self) -> "CourtTracks":
        """The same play attacking the other basket (a half turn, so left stays left)."""
        return CourtTracks(
            np.array([94.0, 50.0]) - self.xy, self.team, self.handler, self.shot, self.start
        )

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, **vars(self))

    @classmethod
    def load(cls, path: Path) -> "CourtTracks":
        with np.load(path) as data:
            return cls(**{**{k: data[k] for k in data.files}, "start": float(data["start"])})
