"""Make clean tracking data look like positions recovered from broadcast video."""

import numpy as np

from tactics.plays.possessions import SLOTS, Possession
from tactics.tracking.schema import UNKNOWN


def corrupt(possession: Possession, rng: np.random.Generator, level: float = 1.0) -> Possession:
    xy, handler = possession.xy.copy(), possession.handler.copy()
    frames = len(xy)

    # The court fit drifts slowly: a small shift, rotation and stretch that varies over time.
    centre = np.array([20.0, 25.0])
    drift = _wander(rng, frames, 3) * [0.7, 0.7, 0.012] * level
    xy = (xy - centre) * (1 + drift[:, None, 2:]) + centre + drift[:, None, :2]

    # Boxes jitter, more so for players far from the camera (one sideline, picked at random).
    far = np.abs(xy[..., 1] - rng.choice([0.0, 50.0])) / 50
    jitter = np.stack([_wander(rng, frames, 2, memory=0.6) for _ in range(2 * SLOTS)], axis=1)
    xy += jitter * (0.35 + 0.5 * np.nan_to_num(far)[..., None]) * level

    # The camera follows the ball, so players on the far side leave the picture.
    focus = np.nanmean(np.where(np.isfinite(xy[..., 0]), xy[..., 0], np.nan), axis=1)
    if rng.random() < 0.4 * level:
        xy[xy[..., 0] < (focus - rng.uniform(14, 24))[:, None]] = np.nan
    if rng.random() < 0.4 * level:
        xy[xy[..., 0] > (focus + rng.uniform(14, 24))[:, None]] = np.nan

    # Players hidden behind others are lost for a while.
    for player in range(2 * SLOTS):
        for _ in range(rng.poisson(frames / 120 * level)):
            start, length = rng.integers(frames), rng.integers(4, 25)
            xy[start : start + length, player] = np.nan

    # Teammates who cross can swap identities.
    for side in (0, SLOTS):
        for _ in range(rng.poisson(frames / 250 * level)):
            t, (a, b) = rng.integers(frames), rng.choice(SLOTS, 2, replace=False) + side
            if np.linalg.norm(xy[t, a] - xy[t, b]) < 6:
                xy[t:, [a, b]] = xy[t:, [b, a]]
                if side == 0:
                    after = handler[t:]
                    handler[t:] = np.select([after == a, after == b], [b, a], after)

    # The ball is small: the handler is often unknown, sometimes wrong, and noticed late.
    handler = np.roll(handler, lag := int(rng.integers(0, 3)))
    handler[:lag] = UNKNOWN
    for _ in range(rng.poisson(frames / 60 * level)):
        start, length = rng.integers(frames), rng.integers(3, 15)
        handler[start : start + length] = (
            UNKNOWN if rng.random() < 0.7 else rng.integers(SLOTS)
        )
    return Possession(xy, handler, possession.team, possession.start)


def _wander(rng, frames: int, channels: int, memory: float = 0.97) -> np.ndarray:
    """Smooth random noise with unit variance."""
    steps = rng.normal(size=(frames, channels)) * np.sqrt(1 - memory**2)
    out = np.empty_like(steps)
    value = rng.normal(size=channels)
    for t in range(frames):
        value = memory * value + steps[t]
        out[t] = value
    return out
