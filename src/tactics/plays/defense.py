"""How a play was defended, read from the drawing of where all ten players moved.

Two reads, both plain geometry on a play's diagram (see `playbook.diagram`): whether the defense
was man to man or a zone, and how a pick and roll's screen was covered. The limits are chosen by
hand and have not been checked against a coach's labels.
"""

import numpy as np
from scipy.optimize import linear_sum_assignment

BASKET = np.array([5.25, 25.0])
RATE = 5  # diagram points a second

MIN_POINTS = 8  # a pair seen together for less than this says nothing
FAR = 8.0  # feet an attacker must travel before following him can show
MAN, ZONE = 0.30, 0.15  # share of the attackers' travel their defenders copy
ON_BALL = 5.0  # feet: a defender this close to the ball handler is guarding him
LEFT = 8.0  # feet: a defender this far from the screener has left him
SAG = 4.0  # feet the screener's defender stays below the screen in a drop


def _paths(diagram: list[dict], offense: bool) -> tuple[np.ndarray, list[dict]]:
    """(players, points, 2) on one clock, NaN where a player is not drawn."""
    chosen = [p for p in diagram if p["offense"] == offense and p["points"]]
    length = max((p.get("from", 0) + len(p["points"]) for p in chosen), default=0)
    xy = np.full((len(chosen), length, 2), np.nan)
    for row, path in zip(xy, chosen, strict=True):
        start = path.get("from", 0)
        row[start : start + len(path["points"])] = path["points"]
    return xy, chosen


def scheme(diagram: list[dict]) -> str | None:
    """"man" when defenders move with the players they guard, "zone" when they hold their ground."""
    share = following(diagram)
    if share is None:
        return None
    return "man" if share >= MAN else "zone" if share <= ZONE else None


def following(diagram: list[dict]) -> float | None:
    """The share of the attackers' travel that their defenders copy, 0 to 1.

    Each defender is paired with the attacker he stays nearest. When an attacker crosses the
    floor, a man-to-man defender goes with him and a zone defender stays in his area. None unless
    two attackers travelled far enough to tell.
    """
    offense, _ = _paths(diagram, True)
    defense, _ = _paths(diagram, False)
    length = min(offense.shape[1], defense.shape[1])
    if len(offense) < 3 or len(defense) < 3 or length < MIN_POINTS:
        return None
    offense, defense = offense[:, :length], defense[:, :length]
    gaps = np.linalg.norm(defense[:, None] - offense[None], axis=3)  # (defenders, attackers, points)
    together = np.isfinite(gaps)
    count = together.sum(axis=2)
    cost = np.where(count >= MIN_POINTS, np.where(together, gaps, 0).sum(axis=2) / count.clip(1), 99)
    copied, weights = [], []
    for d, a in zip(*linear_sum_assignment(cost), strict=True):
        seen = np.flatnonzero(together[d, a])
        if len(seen) < MIN_POINTS or cost[d, a] > 25:
            continue
        attacker, defender = offense[a, seen], defense[d, seen]
        went = attacker[-3:].mean(axis=0) - attacker[:3].mean(axis=0)
        far = float(np.linalg.norm(went))
        if far < FAR:
            continue
        with_him = (defender[-3:].mean(axis=0) - defender[:3].mean(axis=0)) @ went / far**2
        copied.append(np.clip(with_him, 0, 1))
        weights.append(far)
    if len(copied) < 2:
        return None
    return float(np.average(copied, weights=weights))


def coverage(diagram: list[dict]) -> str | None:
    """How a pick and roll's screen was defended: "switch", "trap" or "drop". None when unclear.

    The ball handler's defender and the screener's defender are the ones nearest each in the
    second before the screen. Where those two are one to two seconds after it decides the read.
    """
    offense, paths = _paths(diagram, True)
    defense, _ = _paths(diagram, False)
    roles = {p["role"]: i for i, p in enumerate(paths)}
    if not {"Ball handler", "Screener"} <= roles.keys() or len(defense) < 2:
        return None
    screener_path = paths[roles["Screener"]]
    if "mark" not in screener_path:
        return None
    screen = screener_path.get("from", 0) + screener_path["mark"]
    length = min(offense.shape[1], defense.shape[1])
    handler, screener = offense[roles["Ball handler"], :length], offense[roles["Screener"], :length]
    defense = defense[:, :length]
    before = slice(max(0, screen - RATE), screen + 1)
    after = slice(screen + RATE, min(screen + 2 * RATE + 1, length))
    if after.stop - after.start < 3:
        return None

    def apart(target: np.ndarray, window: slice) -> np.ndarray:
        """Each defender's average distance to `target`, infinite when never seen together."""
        gap = np.linalg.norm(defense[:, window] - target[window], axis=2)
        seen = np.isfinite(gap)
        return np.where(seen.any(axis=1), np.where(seen, gap, 0).sum(axis=1) / seen.sum(axis=1).clip(1), np.inf)

    on_ball = int(apart(handler, before).argmin())
    to_screener = apart(screener, before)
    to_screener[on_ball] = np.inf
    on_screener = int(to_screener.argmin())
    if not np.isfinite(apart(handler, before)[on_ball]) or not np.isfinite(to_screener[on_screener]):
        return None
    ball, big = apart(handler, after), apart(screener, after)
    if not np.isfinite([ball[on_ball], ball[on_screener], big[on_ball], big[on_screener]]).all():
        return None
    if ball[on_ball] < ON_BALL and ball[on_screener] < ON_BALL and big[on_screener] > LEFT:
        return "trap"  # both defenders on the ball, the screener left alone
    if ball[on_screener] + 2 < ball[on_ball] and big[on_ball] < big[on_screener]:
        return "switch"  # they traded players
    # Drop: the screener's defender waits below the screen, and stays between the ball and the rim.
    to_rim = lambda xy: np.nanmean(np.linalg.norm(xy - BASKET, axis=-1))
    if (
        to_rim(defense[on_screener, before]) + SAG < to_rim(screener[before])
        and to_rim(defense[on_screener, after]) + 2 < to_rim(handler[after])
        and ball[on_ball] < ball[on_screener]
    ):
        return "drop"
    return None


def side(diagram: list[dict]) -> str | None:
    """Where the play started as the offense sees it facing the basket: left, middle or right."""
    offense = [p for p in diagram if p["offense"] and p["points"]]
    main = [p for p in offense if p["role"]][:1] or offense
    if not main:
        return None
    y = float(np.mean([p["points"][0][1] for p in main]))
    return "left" if y > 33 else "right" if y < 17 else "middle"


def read(play: str, diagram: list[dict]) -> dict:
    return {
        "scheme": scheme(diagram),
        "coverage": coverage(diagram) if play == "pick_and_roll" else None,
        "side": side(diagram),
    }
