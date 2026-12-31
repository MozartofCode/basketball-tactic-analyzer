"""Cut CourtTracks into half-court possessions in one standard orientation.

Used unchanged for NBA tracking data and for broadcast video.
"""

from dataclasses import dataclass

import numpy as np

from tactics.tracking.schema import FPS, UNKNOWN, CourtTracks

MIN_SECONDS = 4.0
SLOTS = 5


@dataclass
class Possession:
    """The offense attacks the basket at x = 5.25. Slots 0-4 are offense, 5-9 defense."""

    xy: np.ndarray  # (frames, 10, 2), NaN when unseen
    handler: np.ndarray  # (frames,) offensive slot or UNKNOWN
    team: int  # which team has the ball
    start: float  # seconds into the source

    @property
    def seconds(self) -> float:
        return len(self.xy) / FPS


def split_possessions(tracks: CourtTracks) -> list[Possession]:
    owner = np.where(tracks.handler >= 0, tracks.team[tracks.handler], UNKNOWN)
    owner = _fill(owner, tracks.shot)
    side = _side(tracks)
    # Ignore ownership flickers shorter than a second (deflections, tracking slips).
    owner = _drop_short(owner, FPS)
    key = np.where((owner == UNKNOWN) | (side == UNKNOWN), -1, owner * 2 + side)
    key = np.where(key >= 0, key + 4 * (tracks.shot + 1), -1)
    result = []
    for lo, hi in _runs(key):
        if key[lo] < 0 or hi - lo < MIN_SECONDS * FPS:
            continue
        team, right = int(owner[lo]), side[lo] == 1
        xy = tracks.xy[lo:hi]
        if right:
            xy = np.array([94.0, 50.0]) - xy
        slots, slot_of = _pack(xy, tracks.team, team)
        handler = np.array([slot_of.get(int(h), UNKNOWN) for h in tracks.handler[lo:hi]])
        handler[handler >= SLOTS] = UNKNOWN
        result.append(Possession(slots, handler, team, tracks.start + lo / FPS))
    return result


def _side(tracks: CourtTracks) -> np.ndarray:
    """0 or 1 for the half where play is set up, UNKNOWN while the ball is brought up."""
    x = tracks.xy[:, :, 0]
    seen = np.isfinite(x)
    left = (seen & (x < 47)).sum(axis=1)
    total = seen.sum(axis=1)
    share = np.divide(left, total, out=np.full(len(x), 0.5), where=total >= 6)
    return np.where(share >= 0.8, 0, np.where(share <= 0.2, 1, UNKNOWN))


def _fill(values: np.ndarray, shot: np.ndarray) -> np.ndarray:
    out = values.copy()
    for t in range(1, len(out)):
        if out[t] == UNKNOWN and shot[t] == shot[t - 1]:
            out[t] = out[t - 1]
    return out


def _runs(key: np.ndarray) -> list[tuple[int, int]]:
    if len(key) == 0:
        return []
    edges = np.flatnonzero(np.diff(key)) + 1
    return list(zip([0, *edges], [*edges, len(key)], strict=True))


def _drop_short(values: np.ndarray, length: int) -> np.ndarray:
    out = values.copy()
    for lo, hi in _runs(values):
        if hi - lo < length and 0 < lo and hi < len(values) and out[lo - 1] == values[hi]:
            out[lo:hi] = out[lo - 1]
    return out


def _pack(xy: np.ndarray, team: np.ndarray, offense: int) -> tuple[np.ndarray, dict[int, int]]:
    """Place tracks into five slots per side. Broken tracks share a slot when they never overlap."""
    slots = np.full((len(xy), 2 * SLOTS, 2), np.nan)
    slot_of = {}
    seen = np.isfinite(xy[:, :, 0])
    for player in np.argsort(-seen.sum(axis=0), kind="stable"):
        if not seen[:, player].any() or team[player] == UNKNOWN:
            continue
        first = 0 if team[player] == offense else SLOTS
        for slot in range(first, first + SLOTS):
            if not (np.isfinite(slots[:, slot, 0]) & seen[:, player]).any():
                slots[seen[:, player], slot] = xy[seen[:, player], player]
                slot_of[int(player)] = slot
                break
    return slots, slot_of
