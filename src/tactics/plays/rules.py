"""Hand-written play definitions, in feet and seconds.

They label the tracking data for training and serve as the baseline the model must beat.

Each play has a strict form, used as the label, and a loose one. Moments that only match the loose
form are ambiguous, so training skips them instead of calling them negatives.
"""

from dataclasses import dataclass, field

import numpy as np

from tactics.plays.possessions import SLOTS, Possession
from tactics.tracking.schema import FPS, UNKNOWN

PLAYS = ["pick_and_roll", "handoff", "isolation", "post_up", "off_ball_screen"]
BASKET = np.array([5.25, 25.0])


@dataclass
class Event:
    play: str
    start: float  # seconds from the start of the possession
    end: float
    players: list[int] = field(default_factory=list)  # offensive slots
    confidence: float = 1.0


@dataclass(frozen=True)
class Limits:
    """Thresholds that differ between the two forms (feet, feet per second, seconds)."""

    screen_guard: float  # screener to the defender being screened
    screener_speed: float
    travel: float  # how far the dribbler goes in 1.2 s
    screen_range: float  # dribbler to screener at the start
    screen_brush: float  # closest the dribbler gets to the screener
    handoff_range: float
    taker_speed: float
    iso_space: float
    iso_gain: float
    iso_reach: float  # how close to the basket the drive must get
    iso_seconds: float
    post_seconds: float
    cutter_speed: float
    freed: float


STRICT = Limits(3.5, 5.0, 6.0, 7.0, 4.5, 4.0, 7.0, 10.0, 7.0, 17.0, 2.5, 1.5, 9.0, 2.5)
LOOSE = Limits(5.0, 9.0, 4.0, 9.0, 6.5, 6.5, 4.0, 9.0, 3.0, 24.0, 1.5, 0.8, 7.0, 1.0)


def label(possession: Possession, limits: Limits = STRICT) -> list[Event]:
    scene = _Scene(possession, limits)
    if len(scene.xy) < 2 * FPS:
        return []
    picks, handoffs = pick_and_rolls(scene), handoffs_in(scene)
    if limits is LOOSE:
        everything = picks + handoffs + isolations_in(scene) + post_ups(scene)
        return sorted(everything + off_ball_screens(scene), key=lambda e: e.start)
    # A handoff that also screens the defender is counted once, as a handoff.
    picks = [p for p in picks if not any(_overlap(p, h, 0.3) for h in handoffs)]
    screens = off_ball_screens(scene)
    posts = post_ups(scene)
    isolations = [
        i for i in isolations_in(scene) if not any(_overlap(i, e) for e in picks + handoffs + posts)
    ]
    return sorted(picks + handoffs + isolations + posts + screens, key=lambda e: e.start)


class _Scene:
    def __init__(self, possession: Possession, limits: Limits):
        self.limits = limits
        self.xy = possession.xy
        self.offense, self.defense = self.xy[:, :SLOTS], self.xy[:, SLOTS:]
        self.handler = possession.handler
        padded = np.concatenate([self.xy[:1]] * 2 + [self.xy] + [self.xy[-1:]] * 2)
        self.velocity = (padded[4:] - padded[:-4]) * FPS / 4
        self.speed = np.linalg.norm(self.velocity, axis=2)
        gaps = self.offense[:, :, None] - self.defense[:, None]
        self.gap = np.nan_to_num(np.linalg.norm(gaps, axis=3), nan=99.0)  # (t, offense, defense)
        mates = self.offense[:, :, None] - self.offense[:, None]
        self.mates = np.nan_to_num(np.linalg.norm(mates, axis=3), nan=99.0)
        self.to_basket = np.linalg.norm(self.xy - BASKET, axis=2)

    def guard(self, player: int, t: int) -> int:
        """The defender who stayed closest over the second before t."""
        return int(self.gap[max(0, t - FPS) : t + 1, player].mean(axis=0).argmin())

    def settled(self, player: int, t: int) -> bool:
        """Set as a screener: slow around t, though possibly still arriving or already rolling."""
        around = self.speed[max(0, t - 3) : t + 4, player]
        return np.median(around) < self.limits.screener_speed and around.min() < 4

    def between(self, player: int, defender: int, lo: int, hi: int) -> float:
        return float(self.gap[lo:hi, player, defender].mean())


def pick_and_rolls(s: _Scene) -> list[Event]:
    found = []
    ahead = round(1.2 * FPS)
    for t in range(FPS // 2, len(s.xy) - ahead):
        h = s.handler[t]
        # The dribbler keeps the ball through the screen.
        if h == UNKNOWN or (s.handler[t - FPS // 2 : t + FPS // 2 + 1] != h).any():
            continue
        if not 12 < s.to_basket[t, h] < 38:
            continue
        guard = s.guard(h, t)
        if s.between(h, guard, max(0, t - FPS), t + 1) > 8:
            continue
        travel = np.linalg.norm(s.offense[t + ahead, h] - s.offense[t, h])
        if not travel > s.limits.travel:
            continue
        for m in range(SLOTS):
            if m == h or s.gap[t, m, guard] > s.limits.screen_guard:
                continue
            if s.mates[t, h, m] > s.limits.screen_range:
                continue
            if not s.settled(m, t):
                continue
            # The dribbler runs past the screener, on either side.
            to_mate = s.offense[t, m] - s.offense[t, h]
            path = s.offense[t + ahead, h] - s.offense[t, h]
            past = np.dot(path, to_mate) > np.dot(to_mate, to_mate) * 0.8
            if past and s.mates[t : t + ahead, h, m].min() < s.limits.screen_brush:
                found.append(_event("pick_and_roll", t - FPS, t + 2 * FPS, s, [h, m]))
    return _merge(found, gap=1.0)


def handoffs_in(s: _Scene) -> list[Event]:
    found = []
    for t in range(3, len(s.xy) - 5):
        giver, taker = s.handler[t - 1], s.handler[t]
        if UNKNOWN in (giver, taker) or giver == taker:
            continue
        if (s.handler[t : t + 5] != taker).any() or (s.handler[t - 3 : t] != giver).any():
            continue
        # The change is registered up to a few samples late, so look for the closest moment.
        window = slice(max(0, t - 4), t + 3)
        if s.mates[window, giver, taker].min() > s.limits.handoff_range:
            continue
        slow = np.median(s.speed[window, giver]) < 8
        if s.speed[window, taker].max() < s.limits.taker_speed or not slow:
            continue
        if min(s.to_basket[t, giver], s.to_basket[t, taker]) < 8:
            continue
        found.append(_event("handoff", t - FPS, t + 2 * FPS, s, [taker, giver]))
    return _merge(found, gap=1.0)


def isolations_in(s: _Scene) -> list[Event]:
    alone = np.zeros(len(s.xy), bool)
    for t, h in enumerate(s.handler):
        if h == UNKNOWN or not 6 < s.to_basket[t, h] < 32:
            continue
        near = np.sort(s.gap[t, h])
        space = np.delete(s.mates[t, h], h).min()
        alone[t] = near[0] < 8 and near[1] > 8 and space > s.limits.iso_space
    found = []
    for lo, hi in _spans(alone, s.handler, minimum=s.limits.iso_seconds):
        h = s.handler[lo]
        after = min(len(s.xy), hi + FPS)
        # Holding the ball is not an isolation: the player has to attack the basket.
        closest = np.nanmin(s.to_basket[lo:after, h])
        gained = s.to_basket[lo, h] - closest
        if gained > s.limits.iso_gain and closest < s.limits.iso_reach:
            found.append(_event("isolation", lo, hi, s, [h]))
    return found


def post_ups(s: _Scene) -> list[Event]:
    inside = np.zeros(len(s.xy), bool)
    for t, h in enumerate(s.handler):
        if h == UNKNOWN or not 4 < s.to_basket[t, h] < 16:
            continue
        x, y = s.offense[t, h]
        guard = int(s.gap[t, h].argmin())
        fronted = s.to_basket[t, SLOTS + guard] < s.to_basket[t, h]
        slow = s.speed[t, h] < 6
        inside[t] = x < 18 and abs(y - 25) > 4 and s.gap[t, h, guard] < 4.5 and fronted and slow
    return [
        _event("post_up", lo, hi, s, [s.handler[lo]])
        for lo, hi in _spans(inside, s.handler, minimum=s.limits.post_seconds)
    ]


def off_ball_screens(s: _Scene) -> list[Event]:
    found = []
    for t in range(FPS // 2, len(s.xy) - FPS):
        for cutter in range(SLOTS):
            if s.speed[t, cutter] < s.limits.cutter_speed or cutter in s.handler[t - 3 : t + 4]:
                continue
            guard = s.guard(cutter, t)
            if s.between(cutter, guard, max(0, t - FPS), t + 1) > 7:
                continue
            for m in range(SLOTS):
                if m == cutter or m in s.handler[t - 3 : t + 4]:
                    continue
                if s.mates[t, cutter, m] > s.limits.screen_brush or not s.settled(m, t):
                    continue
                caught = s.gap[t : t + 7, m, guard].min() < s.limits.screen_guard
                freed = s.gap[t + 5 : t + 11, cutter, guard].max() - s.gap[t, cutter, guard]
                if caught and freed > s.limits.freed and s.to_basket[t, m] > 6:
                    found.append(_event("off_ball_screen", t - FPS, t + 2 * FPS, s, [cutter, m]))
    return _merge(found, gap=1.0)


def _event(play, lo, hi, s, players) -> Event:
    hi = min(hi, len(s.xy))
    return Event(play, max(0, lo) / FPS, hi / FPS, [int(p) for p in players])


def _spans(mask: np.ndarray, handler: np.ndarray, minimum: float) -> list[tuple[int, int]]:
    """Stretches of one handler where mask holds, tolerating gaps of 0.3 s."""
    spans, start, last = [], None, None
    for t in range(len(mask) + 1):
        on = t < len(mask) and mask[t]
        if start is not None and (
            t == len(mask) or handler[t] != handler[start] or (not on and t - last > 3)
        ):
            if last + 1 - start >= minimum * FPS:
                spans.append((start, last + 1))
            start = None
        if on:
            start = t if start is None else start
            last = t
    return spans


def _overlap(a: Event, b: Event, margin: float = 0.0) -> bool:
    return a.start < b.end + margin and b.start < a.end + margin


def _merge(events: list[Event], gap: float) -> list[Event]:
    """Consecutive frames of one action become one event, centred on the action."""
    merged: list[list[Event]] = []
    for event in sorted(events, key=lambda e: e.start):
        if merged and event.start - merged[-1][-1].start <= gap:
            merged[-1].append(event)
        else:
            merged.append([event])
    return [group[len(group) // 2] for group in merged]
