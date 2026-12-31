"""Event-level comparison of rules, gradient boosting and the transformer on held-out games.

The truth is what the strict rules find in the clean tracking data. Every method then sees only a
corrupted copy that imitates broadcast video. This measures robustness to messy input. It does not
measure agreement with a human coach, and it is not accuracy on real broadcast footage.
"""

from collections.abc import Callable, Iterable
from pathlib import Path

import numpy as np

from tactics.plays.dataset import windows
from tactics.plays.events import STEP, decode
from tactics.plays.possessions import Possession, split_possessions
from tactics.plays.rules import LOOSE, PLAYS, Event, label
from tactics.tracking.augment import corrupt
from tactics.tracking.sportvu import load_game

MIN_IOU = 0.5


def iou(a: Event, b: Event) -> float:
    shared = min(a.end, b.end) - max(a.start, b.start)
    return max(0.0, shared) / max(a.end - a.start + b.end - b.start - max(0.0, shared), 1e-9)


def pair(found: list[Event], truth: list[Event]) -> list[tuple[Event, Event | None]]:
    """Each found event with the true event it hits, for one kind of play. Surest first."""
    left, pairs = list(truth), []
    for event in sorted(found, key=lambda e: -e.confidence):
        best = max(left, key=lambda t: iou(event, t), default=None)
        if best is not None and iou(event, best) >= MIN_IOU:
            left = [t for t in left if t is not best]
        else:
            best = None
        pairs.append((event, best))
    return pairs


def on_ambiguous(event: Event, ambiguous: list[Event]) -> bool:
    return any(iou(event, m) >= 0.3 for m in ambiguous if m.play == event.play)


def match(found: list[Event], truth: list[Event], ambiguous: list[Event]) -> np.ndarray:
    """(plays, 3) counts of hits, false alarms and misses. Each true event is matched once.

    An unmatched prediction that sits on an ambiguous moment counts neither way.
    """
    counts = np.zeros((len(PLAYS), 3), int)
    for k, play in enumerate(PLAYS):
        real = [e for e in truth if e.play == play]
        pairs = pair([e for e in found if e.play == play], real)
        counts[k, 0] = sum(hit is not None for _, hit in pairs)
        counts[k, 1] = sum(hit is None and not on_ambiguous(e, ambiguous) for e, hit in pairs)
        counts[k, 2] = len(real) - counts[k, 0]
    return counts


def scores(counts: np.ndarray) -> np.ndarray:
    """(plays, 3) precision, recall and F1."""
    hit, false, missed = counts.T.astype(float)
    precision = hit / np.maximum(hit + false, 1)
    recall = hit / np.maximum(hit + missed, 1)
    f1 = 2 * hit / np.maximum(2 * hit + false + missed, 1)
    return np.column_stack([precision, recall, f1])


class Benchmark:
    def __init__(self, games: Iterable[Path], seed: int = 1, level: float = 1.0):
        rng = np.random.default_rng(seed)
        self.cases: list[tuple[Possession, list[Event], list[Event]]] = []
        for path in games:
            for segment in load_game(path):
                for clean in split_possessions(segment):
                    noisy = corrupt(clean, rng, level) if level else clean
                    self.cases.append((noisy, label(clean), label(clean, LOOSE)))
        cut = [windows(p, STEP) for p, _, _ in self.cases]
        self.xy = np.concatenate([c[0] for c in cut])
        self.handler = np.concatenate([c[1] for c in cut])
        self.times = [c[2] for c in cut]

    def rules(self) -> np.ndarray:
        return sum(match(label(p), t, a) for p, t, a in self.cases)

    def predict(self, model: Callable) -> list[np.ndarray]:
        flat = model(self.xy, self.handler)
        return np.split(flat, np.cumsum([len(t) for t in self.times])[:-1])

    def score(self, predictions: list[np.ndarray], thresholds) -> np.ndarray:
        return sum(
            match(decode(s, times, case.seconds, thresholds), truth, ambiguous)
            for s, times, (case, truth, ambiguous) in zip(
                predictions, self.times, self.cases, strict=True
            )
        )

    def tune(self, predictions: list[np.ndarray]) -> np.ndarray:
        """The threshold with the best F1 for each play. Use on validation games only."""
        grid = np.arange(0.2, 0.9, 0.05)
        table = np.stack(
            [scores(self.score(predictions, np.full(len(PLAYS), g)))[:, 2] for g in grid]
        )
        return grid[table.argmax(axis=0)]


def report(name: str, counts: np.ndarray) -> str:
    lines = [f"{name:18s} precision  recall     F1"]
    table = scores(counts)
    for play, row in zip(PLAYS, table, strict=True):
        lines.append(f"  {play:16s}   {row[0]:.2f}     {row[1]:.2f}    {row[2]:.2f}")
    lines.append(f"  {'average':16s}   {'':4s}     {'':4s}    {table[:, 2].mean():.2f}")
    return "\n".join(lines)
