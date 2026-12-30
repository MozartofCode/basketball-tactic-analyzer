"""Turn per-frame observations into continuous player tracks."""

from dataclasses import dataclass, field

import numpy as np

MAX_SPEED = 28.0  # ft/s, a little above an NBA sprint


@dataclass
class Tracklet:
    shot: int
    team: int = -1
    times: list[float] = field(default_factory=list)
    points: list[np.ndarray] = field(default_factory=list)
    ids: list[int] = field(default_factory=list)


def relink(tracklets: list[Tracklet], max_gap: float = 1.5, slack: float = 3.0) -> list[Tracklet]:
    """Join tracklets the image tracker broke, when the player could have covered the distance.

    Closest pairs are joined first. Different teams and different shots are never joined.
    """
    pairs = []
    for i, a in enumerate(tracklets):
        for j, b in enumerate(tracklets):
            gap = b.times[0] - a.times[-1]
            if i == j or a.shot != b.shot or a.team != b.team or not 0 < gap <= max_gap:
                continue
            distance = float(np.linalg.norm(b.points[0] - a.points[-1]))
            if distance <= slack + MAX_SPEED * gap * 0.5:
                pairs.append((distance + 4.0 * gap, i, j))
    following, taken = {}, set()
    for _, i, j in sorted(pairs):
        if i not in following and j not in taken:
            following[i] = j
            taken.add(j)
    joined = []
    for i, first in enumerate(tracklets):
        if i in taken:
            continue
        merged = Tracklet(first.shot, first.team)
        k: int | None = i
        while k is not None:
            merged.times += tracklets[k].times
            merged.points += tracklets[k].points
            merged.ids += tracklets[k].ids
            k = following.get(k)
        joined.append(merged)
    return joined


def resample(tracklet: Tracklet, times: np.ndarray, max_gap: float = 1.0) -> np.ndarray:
    """Positions at `times`, interpolating short gaps and leaving long ones NaN."""
    known = np.array(tracklet.times)
    points = _smooth(np.stack(tracklet.points))
    out = np.column_stack([np.interp(times, known, points[:, k]) for k in range(2)])
    after = np.searchsorted(known, times, side="left").clip(0, len(known) - 1)
    before = (np.searchsorted(known, times, side="right") - 1).clip(0, len(known) - 1)
    outside = (times < known[0] - 1e-6) | (times > known[-1] + 1e-6)
    out[outside | (known[after] - known[before] > max_gap)] = np.nan
    return out


def _smooth(points: np.ndarray) -> np.ndarray:
    """Median then mean of 3, which removes single-frame jumps from bad boxes."""
    if len(points) < 3:
        return points
    for reduce in (np.median, np.mean):
        padded = np.concatenate([points[:1], points, points[-1:]])
        points = reduce(np.stack([padded[:-2], padded[1:-1], padded[2:]]), axis=0)
    return points


def ball_handler(
    boxes: np.ndarray, has_ball: np.ndarray, ball: np.ndarray | None
) -> int | None:
    """Index of the player holding the ball, judged in the image.

    A ball in the air projects to the wrong place on the court, so court distance is not used.
    """
    if len(boxes) == 0:
        return None
    if ball is not None:
        centre = np.array([(ball[0] + ball[2]) / 2, (ball[1] + ball[3]) / 2])
        nearest = np.clip(centre, boxes[:, :2], boxes[:, 2:])
        width = np.maximum(boxes[:, 2] - boxes[:, 0], 1.0)
        distance = np.linalg.norm(nearest - centre, axis=1) / width
        middle = np.abs((boxes[:, 0] + boxes[:, 2]) / 2 - centre[0]) / width
        best = int(np.argmin(distance + 0.25 * middle - 0.3 * has_ball))
        return best if distance[best] < 0.35 else None
    flagged = np.flatnonzero(has_ball)
    return int(flagged[0]) if len(flagged) == 1 else None


def steady_handler(raw: np.ndarray, shots: np.ndarray, hold: int = 3, fill: int = 10) -> np.ndarray:
    """Ignore touches shorter than `hold` samples and carry the handler over short misses."""
    out = np.full_like(raw, -1)
    current, candidate, count, missing = -1, -1, 0, 0
    for t, player in enumerate(raw):
        if t and shots[t] != shots[t - 1]:
            current, candidate, count, missing = -1, -1, 0, 0
        if player < 0:
            missing += 1
            if missing > fill:
                current = -1
        else:
            missing = 0
            count = count + 1 if player == candidate else 1
            candidate = player
            if count >= hold and current != player:
                current = player
                out[t - hold + 1 : t] = player
        out[t] = current
    return out
