"""Who ran the play. The model says what happened and when; geometry says who."""

import warnings

import numpy as np

from tactics.plays.possessions import SLOTS, Possession
from tactics.plays.rules import LOOSE, Event, label
from tactics.tracking.schema import FPS, UNKNOWN

ROLES = {
    "pick_and_roll": ("Ball handler", "Screener"),
    "handoff": ("Receiver", "Passer"),
    "isolation": ("Isolation",),
    "post_up": ("Post player",),
    "off_ball_screen": ("Cutter", "Screener"),
}


def participants(possession: Possession, event: Event) -> list[int]:
    """Offensive slots in the order of ROLES. Empty or short when it cannot be decided."""
    agreeing = [
        e for e in label(possession, LOOSE)
        if e.play == event.play and min(e.end, event.end) - max(e.start, event.start) > 1.0
    ]  # fmt: skip
    if agreeing:
        middle = (event.start + event.end) / 2
        return min(agreeing, key=lambda e: abs((e.start + e.end) / 2 - middle)).players
    lo, hi = int(event.start * FPS), min(int(event.end * FPS) + 1, len(possession.xy))
    offense, defense = possession.xy[lo:hi, :SLOTS], possession.xy[lo:hi, SLOTS:]
    held = possession.handler[lo:hi]
    held = held[held != UNKNOWN]
    if event.play == "off_ball_screen":
        return _cutter_and_screener(offense, set(held.tolist()))
    if len(held) == 0:
        return []
    if event.play == "handoff":
        order = held[np.flatnonzero(np.diff(held, prepend=-9))]
        return [int(order[1]), int(order[0])] if len(order) > 1 else [int(order[0])]
    handler = int(np.bincount(held).argmax())
    if event.play != "pick_and_roll":
        return [handler]
    guard = _closest(defense, offense[:, handler])
    if guard is None:
        return [handler]
    screener = _closest(offense, defense[:, guard], skip={handler}, limit=7)
    return [handler] if screener is None else [handler, screener]


def _closest(group, target, skip=frozenset(), limit=99.0) -> int | None:
    """The member of `group` that comes nearest to `target` at any moment."""
    distance = np.linalg.norm(group - target[:, None], axis=2)
    nearest = np.where(np.isfinite(distance), distance, np.inf).min(axis=0)
    nearest[list(skip)] = np.inf
    best = int(nearest.argmin())
    return best if nearest[best] < limit else None


def _cutter_and_screener(offense: np.ndarray, holders: set[int]) -> list[int]:
    pairs = np.linalg.norm(offense[:, :, None] - offense[:, None], axis=3).min(
        axis=0, initial=np.inf, where=np.isfinite(offense[:, :, None, 0] - offense[:, None, :, 0])
    )
    pairs[np.diag_indices(SLOTS)] = np.inf
    for holder in holders:
        pairs[holder] = pairs[:, holder] = np.inf
    a, b = np.unravel_index(pairs.argmin(), pairs.shape)
    if pairs[a, b] > 7:
        return []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # a slot can be empty throughout
        travel = np.nansum(np.linalg.norm(np.diff(offense, axis=0), axis=2), axis=0)
    return [int(a), int(b)] if travel[a] > travel[b] else [int(b), int(a)]


def role_players(possession: Possession, event: Event) -> list[dict]:
    """Each role with the CourtTracks player indices that fill it during the event."""
    if possession.source is None:
        return []
    window = slice(max(0, int(event.start * FPS)), int(event.end * FPS) + 1)
    found = []
    for role, slot in zip(ROLES[event.play], participants(possession, event), strict=False):
        players = np.unique(possession.source[window, slot])
        found.append({"role": role, "players": [int(p) for p in players if p != UNKNOWN]})
    return found
