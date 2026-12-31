"""Gradient boosting on hand-made measurements: the middle ground between rules and transformer."""

import numpy as np

from tactics.plays.possessions import SLOTS
from tactics.plays.rules import BASKET, PLAYS


def summary(xy: np.ndarray, handler: np.ndarray) -> np.ndarray:
    """Per half second: where the ball is and how close the relevant players are."""
    xy, handler = xy[:, ::5].astype(np.float32), handler[:, ::5].astype(int)
    n, steps = handler.shape
    rows, cols = np.indices((n, steps))
    held = handler >= 0
    ball = np.where(held[..., None], xy[rows, cols, handler], np.nan)
    to_ball = np.linalg.norm(xy - ball[:, :, None], axis=3)
    mates, rivals = to_ball[..., :SLOTS].copy(), np.sort(to_ball[..., SLOTS:], axis=2)
    mates[rows[held], cols[held], handler[held]] = np.nan
    mates = np.sort(mates, axis=2)
    offense, defense = xy[:, :, :SLOTS], xy[:, :, SLOTS:]
    pairs = np.linalg.norm(offense[:, :, :, None] - offense[:, :, None], axis=4)
    upper = np.triu_indices(SLOTS, 1)
    pairs = np.sort(pairs[:, :, upper[0], upper[1]], axis=2)[:, :, :2]
    cover = np.nan_to_num(np.linalg.norm(offense[:, :, :, None] - defense[:, :, None], axis=4),
                          nan=99).min(axis=3)  # fmt: skip
    cover = np.sort(np.where(cover < 90, cover, np.nan), axis=2)[:, :, -2:]
    moved = np.full((n, steps, SLOTS), np.nan, np.float32)
    moved[:, 1:] = np.linalg.norm(np.diff(offense, axis=1), axis=3)
    ball_speed = np.full((n, steps), np.nan, np.float32)
    same = held[:, 1:] & (handler[:, 1:] == handler[:, :-1])
    step = np.linalg.norm(np.diff(ball, axis=1), axis=2)
    ball_speed[:, 1:] = np.where(same, step, np.nan)
    changed = np.zeros((n, steps), np.float32)
    changed[:, 1:] = held[:, 1:] & held[:, :-1] & (handler[:, 1:] != handler[:, :-1])
    columns = [
        ball, np.linalg.norm(ball - BASKET, axis=2)[..., None], mates[..., :2], rivals[..., :2],
        pairs, cover, np.sort(moved, axis=2)[..., [0, -1]], ball_speed[..., None],
        changed[..., None],
    ]  # fmt: skip
    return np.concatenate(columns, axis=2).reshape(n, -1)


class Boosting:
    def __init__(self):
        self.models = []

    def fit(self, xy, handler, y):
        from sklearn.ensemble import HistGradientBoostingClassifier

        x = summary(xy, handler)
        for k in range(len(PLAYS)):
            known = y[:, k] >= 0
            model = HistGradientBoostingClassifier(max_iter=250, learning_rate=0.08, random_state=0)
            self.models.append(model.fit(x[known], y[known, k]))
        return self

    def __call__(self, xy, handler) -> np.ndarray:
        x = summary(xy, handler)
        return np.column_stack([m.predict_proba(x)[:, 1] for m in self.models])
