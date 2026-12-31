"""Four-second windows of a possession, with one yes/no/ignore target per play."""

import zlib
from pathlib import Path

import numpy as np

from tactics.plays.possessions import SLOTS, Possession, split_possessions
from tactics.plays.rules import LOOSE, PLAYS, Event, label
from tactics.tracking.augment import corrupt
from tactics.tracking.schema import FPS, UNKNOWN
from tactics.tracking.sportvu import load_game

WINDOW = 4 * FPS
# These happen at a moment; isolations and post-ups last for a stretch of time.
MOMENTARY = {"pick_and_roll", "handoff", "off_ball_screen"}
CORE = 1.0  # a window counts as showing a momentary play within this many seconds of it
FEATURES = 9


def split_of(game: Path) -> str:
    """Fixed by file name: 80% train, 10% valid, 10% test, never splitting a game."""
    bucket = zlib.crc32(game.stem.encode()) % 10
    return {0: "test", 1: "valid"}.get(bucket, "train")


def active(event: Event, times: np.ndarray, slack: float = 0.0) -> np.ndarray:
    """Which window centres show the event."""
    if event.play in MOMENTARY:
        middle = event.end - 2.0  # events run from 1 s before the action to 2 s after
        return np.abs(times - middle) <= CORE + slack
    return (times >= event.start - slack) & (times <= event.end + slack)


def targets(possession: Possession, times: np.ndarray) -> np.ndarray:
    """1 = shows the play, 0 = does not, -1 = ambiguous."""
    out = np.zeros((len(times), len(PLAYS)), np.int8)
    for event in label(possession, LOOSE):
        out[active(event, times, 0.5), PLAYS.index(event.play)] = -1
    strict = label(possession)
    for event in strict:
        out[active(event, times, 0.4), PLAYS.index(event.play)] = -1
    for event in strict:
        out[active(event, times), PLAYS.index(event.play)] = 1
    return out


def windows(possession: Possession, step: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Positions, handlers and centre times. Frames beyond the possession are missing."""
    half = WINDOW // 2
    xy = np.pad(possession.xy, ((half, half), (0, 0), (0, 0)), constant_values=np.nan)
    handler = np.pad(possession.handler, half, constant_values=UNKNOWN)
    centres = np.arange(0, len(possession.xy), step)
    index = centres[:, None] + np.arange(WINDOW)
    return xy[index].astype(np.float32), handler[index].astype(np.int8), centres / FPS


def features(xy: np.ndarray, handler: np.ndarray) -> np.ndarray:
    """(windows, players, frames, FEATURES). No slot numbers, so player order cannot matter."""
    seen = np.isfinite(xy[..., 0])
    velocity = np.zeros_like(xy)
    velocity[:, 1:-1] = np.clip((xy[:, 2:] - xy[:, :-2]) * FPS / 2, -30, 30)
    held = handler >= 0
    rows, cols = np.indices(handler.shape)
    ball = np.where(held[..., None], xy[rows, cols, handler], np.nan)
    offense = np.zeros(seen.shape, np.float32)
    offense[..., :SLOTS] = 1
    has_ball = np.zeros(seen.shape, np.float32)
    has_ball[rows[held], cols[held], handler[held]] = 1
    parts = [
        (xy - [20, 25]) / 15,
        velocity / 10,
        (xy - ball[:, :, None]) / 15,
        offense[..., None],
        has_ball[..., None],
        seen[..., None],
    ]
    out = np.concatenate([np.nan_to_num(p) for p in parts], axis=-1).astype(np.float32)
    out[~seen] = 0
    out[..., 6] = offense
    return out.transpose(0, 2, 1, 3)


def mirrored(xy: np.ndarray) -> np.ndarray:
    """The same play on the other side of the floor."""
    out = xy.copy()
    out[..., 1] = 50 - out[..., 1]
    return out


def game_windows(path: Path, seed: int = 0, copies: int = 2, step: int = 5):
    """Training windows from one game: differently corrupted copies of every possession."""
    rng = np.random.default_rng([seed, zlib.crc32(path.stem.encode())])
    parts = []
    for segment in load_game(path):
        for possession in split_possessions(segment):
            y = targets(possession, np.arange(0, len(possession.xy), step) / FPS)
            useful = (y == 1).any(axis=1) | (rng.random(len(y)) < 0.35)
            for _ in range(copies):
                xy, handler, _ = windows(corrupt(possession, rng, rng.uniform(0.3, 1.3)), step)
                if rng.random() < 0.5:
                    xy = mirrored(xy)
                parts.append((xy[useful].astype(np.float16), handler[useful], y[useful]))
    return tuple(np.concatenate(p) for p in zip(*parts, strict=True))
