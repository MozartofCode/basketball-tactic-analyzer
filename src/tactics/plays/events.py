"""Window scores -> play events with a start, end and confidence."""

import numpy as np

from tactics.plays.dataset import MOMENTARY, windows
from tactics.plays.possessions import Possession
from tactics.plays.rules import PLAYS, Event

STEP = 3  # samples between windows


def decode(scores: np.ndarray, times: np.ndarray, seconds: float, thresholds) -> list[Event]:
    if len(scores) == 0:
        return []
    padded = np.concatenate([scores[:1], scores, scores[-1:]])
    smooth = (padded[:-2] + padded[1:-1] + padded[2:]) / 3
    events = []
    for k, play in enumerate(PLAYS):
        on = np.concatenate([[False], smooth[:, k] >= thresholds[k], [False]])
        edges = np.flatnonzero(np.diff(on.astype(int)))
        for lo, hi in zip(edges[::2], edges[1::2], strict=True):
            run = smooth[lo:hi, k]
            if play in MOMENTARY:
                # A long run is several plays in a row, each visible for about two seconds.
                count = max(1, round((times[hi - 1] - times[lo]) / 2.6))
                for part in np.array_split(np.arange(lo, hi), count):
                    weight = smooth[part, k]
                    middle = float(np.average(times[part], weights=weight))
                    start, end = max(0.0, middle - 1), min(seconds, middle + 2)
                    events.append(Event(play, start, end, confidence=float(weight.max())))
            elif times[hi - 1] - times[lo] >= 0.9:
                events.append(
                    Event(play, float(times[lo]), float(times[hi - 1]), confidence=float(run.max()))
                )
    return sorted(events, key=lambda e: e.start)


def recognize(possession: Possession, model) -> list[Event]:
    xy, handler, times = windows(possession, STEP)
    return decode(model(xy, handler), times, possession.seconds, model.thresholds)
