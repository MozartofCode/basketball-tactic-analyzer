"""Cut CourtTracks into half-court possessions in one standard orientation.

NBA tracking data and broadcast video end up in the same form. Only the way the offense is
decided differs, because the ball handler is unreliable in video.
"""

from dataclasses import dataclass

import numpy as np

from tactics.tracking.schema import FPS, UNKNOWN, CourtTracks

MIN_SECONDS = 4.0
MIN_SECONDS_VIDEO = 3.0  # clips are often cut close to the action
SLOTS = 5
SPREAD_WEIGHT = 0.7  # of team spacing, against 1 for a seen ball handler


@dataclass
class Possession:
    """The offense attacks the basket at x = 5.25. Slots 0-4 are offense, 5-9 defense."""

    xy: np.ndarray  # (frames, 10, 2), NaN when unseen
    handler: np.ndarray  # (frames,) offensive slot or UNKNOWN
    team: int  # which team has the ball
    start: float  # seconds into the source
    source: np.ndarray | None = None  # (frames, 10) player index in the CourtTracks, or UNKNOWN

    @property
    def seconds(self) -> float:
        return len(self.xy) / FPS


def split_possessions(tracks: CourtTracks, video: bool = False) -> list[Possession]:
    """Pass `video=True` for tracks that came from footage rather than from NBA sensors."""
    side = _side(tracks)
    if video:
        side = _drop_short(side, FPS)
        owner = _drop_short(_owner(tracks, side), 2 * FPS)
    else:
        owner = np.where(tracks.handler >= 0, tracks.team[tracks.handler], UNKNOWN)
        # Ignore ownership flickers shorter than a second (deflections, tracking slips).
        owner = _drop_short(_fill(owner, tracks.shot), FPS)
    shortest = MIN_SECONDS_VIDEO if video else MIN_SECONDS
    key = np.where((owner == UNKNOWN) | (side == UNKNOWN), -1, owner * 2 + side)
    key = np.where(key >= 0, key + 4 * (tracks.shot + 1), -1)
    result = []
    for lo, hi in _runs(key):
        if key[lo] < 0 or hi - lo < shortest * FPS:
            continue
        team, right = int(owner[lo]), side[lo] == 1
        xy = tracks.xy[lo:hi]
        if right:
            xy = np.array([94.0, 50.0]) - xy
        slots, source, slot_of = _pack(xy, tracks.team, team)
        handler = np.array([slot_of.get(int(h), UNKNOWN) for h in tracks.handler[lo:hi]])
        handler[handler >= SLOTS] = UNKNOWN
        if video:
            handler = _hold(handler, FPS)
        result.append(Possession(slots, handler, team, tracks.start + lo / FPS, source))
    return result


def _side(tracks: CourtTracks) -> np.ndarray:
    """0 or 1 for the half where play is set up, UNKNOWN while the ball is brought up."""
    x = tracks.xy[:, :, 0]
    seen = np.isfinite(x)
    left = (seen & (x < 47)).sum(axis=1)
    total = seen.sum(axis=1)
    share = np.divide(left, total, out=np.full(len(x), 0.5), where=total >= 6)
    return np.where(share >= 0.8, 0, np.where(share <= 0.2, 1, UNKNOWN))


def _owner(tracks: CourtTracks, side: np.ndarray) -> np.ndarray:
    """Which team is on offense, from two noisy clues gathered over a few seconds.

    The handler is sometimes a defender standing next to the ball. Defenders also stay closer to
    the basket than the players they guard, which holds even when the ball is not seen.
    """
    known = tracks.handler >= 0
    votes = np.zeros(len(side))
    votes[known] = np.select(
        [tracks.team[tracks.handler[known]] == 0, tracks.team[tracks.handler[known]] == 1], [-1, 1]
    )
    basket = np.where(side == 1, 88.75, 5.25)
    distance = np.linalg.norm(tracks.xy - np.stack([basket, np.full(len(side), 25.0)], 1)[:, None],
                              axis=2)  # fmt: skip
    lead = np.zeros(len(side))
    for team, sign in ((0, -1), (1, 1)):
        mine = distance[:, tracks.team == team]
        seen = np.isfinite(mine)
        count = seen.sum(axis=1)
        mean = np.where(seen, mine, 0).sum(axis=1) / np.maximum(count, 1)
        lead += sign * np.where(count >= 3, mean, np.nan)
    spread = np.nan_to_num(np.tanh(lead / 3)) * (side != UNKNOWN)
    total = votes + SPREAD_WEIGHT * spread
    out = np.full(len(side), UNKNOWN)
    reach = np.arange(-FPS, FPS + 1)
    kernel = np.exp(-0.5 * (reach / (FPS / 2)) ** 2)
    for lo, hi in _runs(tracks.shot):
        smooth = np.convolve(np.pad(total[lo:hi], FPS), kernel / kernel.sum(), "valid")
        out[lo:hi] = np.where(np.abs(smooth) < 0.1, UNKNOWN, smooth > 0)
    return _fill(out, tracks.shot)


def _fill(values: np.ndarray, shot: np.ndarray) -> np.ndarray:
    out = values.copy()
    for t in range(1, len(out)):
        if out[t] == UNKNOWN and shot[t] == shot[t - 1]:
            out[t] = out[t - 1]
    return out


def _hold(handler: np.ndarray, longest: int) -> np.ndarray:
    """Keep the last handler through short stretches where the ball is not placed."""
    out, missing = handler.copy(), 0
    for t in range(1, len(out)):
        missing = missing + 1 if handler[t] == UNKNOWN else 0
        if 0 < missing <= longest:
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


def _pack(
    xy: np.ndarray, team: np.ndarray, offense: int
) -> tuple[np.ndarray, np.ndarray, dict[int, int]]:
    """Place tracks into five slots per side. Broken tracks share a slot when they never overlap."""
    slots = np.full((len(xy), 2 * SLOTS, 2), np.nan)
    source = np.full((len(xy), 2 * SLOTS), UNKNOWN)
    slot_of = {}
    seen = np.isfinite(xy[:, :, 0])
    for player in np.argsort(-seen.sum(axis=0), kind="stable"):
        if not seen[:, player].any() or team[player] == UNKNOWN:
            continue
        first = 0 if team[player] == offense else SLOTS
        for slot in range(first, first + SLOTS):
            if not (np.isfinite(slots[:, slot, 0]) & seen[:, player]).any():
                slots[seen[:, player], slot] = xy[seen[:, player], player]
                source[seen[:, player], slot] = player
                slot_of[int(player)] = slot
                break
    return slots, source, slot_of
