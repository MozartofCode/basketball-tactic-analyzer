"""NBA 2015-16 SportVU logs -> CourtTracks.

Each game lists overlapping events, so moments repeat. They are merged on their timestamp, then
cut wherever the clock jumps or the lineup changes.
"""

import json
import subprocess
from pathlib import Path

import numpy as np

from tactics.perception.track import steady_handler
from tactics.tracking.schema import FPS, UNKNOWN, CourtTracks

SOURCE_FPS = 25
MIN_SECONDS = 4.0
HOLD_RADIUS = 3.0  # feet between ball and player
HOLD_HEIGHT = 8.0


def read_game(archive: Path) -> dict:
    # bsdtar streams the single JSON member, so nothing is unpacked to disk.
    raw = subprocess.run(["bsdtar", "-xOf", str(archive)], check=True, capture_output=True).stdout
    return json.loads(raw)


def merge_moments(game: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Returns times (seconds), values (frames, 11, 3) and ids (frames, 11, 2), ball first."""
    seen = {}
    for event in game["events"]:
        for moment in event["moments"]:
            # A stopped clock means a dead ball; a full set is ten players and the ball.
            if len(moment[5]) == 11 and moment[5][0][0] == -1:
                seen.setdefault(moment[1], (moment[2], moment[5]))
    stamps = sorted(seen)
    table = np.array([seen[s][1] for s in stamps], dtype=float).reshape(len(stamps), 11, 5)
    clock = np.array([seen[s][0] if seen[s][0] is not None else np.nan for s in stamps])
    running = np.ones(len(stamps), bool)
    running[1:] = np.diff(clock) < 0
    table = table[running]
    return np.array(stamps)[running] / 1000, table[:, :, 2:], table[:, :, :2].astype(int)


def raw_handler(ball: np.ndarray, players: np.ndarray) -> np.ndarray:
    distance = np.linalg.norm(players - ball[:, None, :2], axis=2)
    nearest = distance.argmin(axis=1)
    held = (distance.min(axis=1) < HOLD_RADIUS) & (ball[:, 2] < HOLD_HEIGHT)
    return np.where(held, nearest, UNKNOWN)


def convert(game: dict) -> list[CourtTracks]:
    times, values, ids = merge_moments(game)
    if len(times) < 2:
        return []
    changed = (ids[1:] != ids[:-1]).any(axis=(1, 2)) | (np.diff(times) > 0.25)
    segments = np.split(np.arange(len(times)), np.flatnonzero(changed) + 1)
    result = []
    for segment in segments:
        begin, end = times[segment[0]], times[segment[-1]]
        if end - begin < MIN_SECONDS:
            continue
        grid = np.arange(begin, end, 1 / FPS)
        nearest = np.searchsorted(times[segment], grid).clip(0, len(segment) - 1)
        chosen = segment[nearest]
        ball, players = values[chosen, 0], values[chosen, 1:, :2]
        teams = ids[segment[0], 1:, 0]
        shot = np.zeros(len(grid), int)
        result.append(
            CourtTracks(
                xy=players,
                team=(teams != teams[0]).astype(int),
                handler=steady_handler(raw_handler(ball, players), shot),
                shot=shot,
                start=float(begin - times[0]),
            )
        )
    return result


def save_game(segments: list[CourtTracks], path: Path) -> None:
    lengths = [len(s.handler) for s in segments]
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path,
        xy=np.concatenate([s.xy for s in segments]).astype(np.float32),
        handler=np.concatenate([s.handler for s in segments]).astype(np.int8),
        team=np.stack([s.team for s in segments]).astype(np.int8),
        start=np.array([s.start for s in segments]),
        lengths=np.array(lengths),
    )


def load_game(path: Path) -> list[CourtTracks]:
    with np.load(path) as data:
        xy, handler, team = data["xy"].astype(float), data["handler"].astype(int), data["team"]
        starts, lengths = data["start"], data["lengths"]
    segments, at = [], 0
    for i, n in enumerate(lengths):
        part = slice(at, at + n)
        segments.append(
            CourtTracks(xy[part], team[i].astype(int), handler[part], np.zeros(n, int), starts[i])
        )
        at += n
    return segments
