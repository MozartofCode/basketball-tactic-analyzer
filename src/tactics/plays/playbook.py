"""Court tracks -> the list of plays each team ran, timed against the source video."""

import numpy as np

from tactics.plays.events import recognize
from tactics.plays.possessions import SLOTS, Possession, split_possessions
from tactics.plays.roles import ROLES, participants, role_players
from tactics.plays.rules import Event
from tactics.tracking.schema import FPS, CourtTracks


def playbook(tracks: CourtTracks, model) -> list[dict]:
    plays = []
    for possession in split_possessions(tracks, video=True):
        for event in recognize(possession, model):
            plays.append(
                {
                    "play": event.play,
                    "team": possession.team,
                    "start": round(float(possession.start + event.start), 2),
                    "end": round(float(possession.start + event.end), 2),
                    "confidence": round(event.confidence, 2),
                    "roles": role_players(possession, event),
                    "diagram": diagram(possession, event),
                }
            )
    return plays


def diagram(possession: Possession, event: Event) -> list[dict]:
    """Each player's smoothed path in feet, five points a second, attacking the basket at x = 5.25.

    `mark` is the point of a path where a screen is set or the ball is handed over, and `from`
    is how many points after the start of the play the path begins.
    """
    lo, hi = max(0, int(event.start * FPS)), int(event.end * FPS) + 1
    roles = dict(
        zip(participants(possession, event), ROLES[event.play], strict=False)
    )
    # Events run from 1 s before the action to 2 s after, unless the possession cuts them short.
    action = int((event.start + 1.0 if event.start > 0 else event.end - 2.0) * FPS) - lo
    paths = []
    for slot in range(2 * SLOTS):
        xy = possession.xy[lo:hi, slot]
        seen = np.flatnonzero(np.isfinite(xy[:, 0]))
        if len(seen) < 3:
            continue
        times = np.arange(seen[0], seen[-1] + 1)
        whole = np.column_stack([np.interp(times, seen, xy[seen, k]) for k in (0, 1)])
        padded = np.pad(whole, ((2, 2), (0, 0)), mode="edge")
        smooth = np.column_stack([np.convolve(padded[:, k], np.ones(5) / 5, "valid") for k in (0, 1)])
        path = {"offense": slot < SLOTS, "role": roles.get(slot), "from": int(seen[0]) // 2,
                "points": np.round(smooth[::2], 1).tolist()}  # fmt: skip
        if path["role"] in ("Screener", "Passer"):
            path["mark"] = int(np.clip((action - seen[0]) // 2, 0, len(path["points"]) - 1))
        paths.append(path)
    # Main player first, then the second role, then everyone else.
    order = [*ROLES[event.play], None]
    return sorted(paths, key=lambda p: order.index(p["role"]))
