"""Rules, possessions, windows and event decoding on small hand-made plays."""

import numpy as np
import pytest

from tactics.plays.dataset import WINDOW, active, features, mirrored, targets, windows
from tactics.plays.defense import coverage, scheme, side
from tactics.plays.evaluate import match, scores
from tactics.plays.events import decode
from tactics.plays.possessions import Possession, split_possessions
from tactics.plays.roles import ROLES, participants
from tactics.plays.rules import PLAYS, Event, label
from tactics.tracking.augment import corrupt
from tactics.tracking.schema import CourtTracks

SPOTS = np.array(
    [[30, 25], [8, 3], [8, 47], [24, 4], [24, 46], [26, 25], [9, 8], [9, 42], [21, 9], [21, 41]],
    float,
)


def still(frames=80):
    return np.repeat(SPOTS[None], frames, axis=0), np.zeros(frames, int)


def line(a, b, n):
    return np.linspace(a, b, n)


def pick_and_roll():
    xy, handler = still()
    xy[:, 1] = [27, 28]  # the screener stands next to the defender
    xy[30:50, 0] = line([30, 25], [15, 31], 20)
    xy[50:, 0] = [15, 31]
    xy[30:50, 5] = line([26, 25], [22, 27], 20)
    xy[50:, 5] = [18, 29]
    return Possession(xy, handler, 0, 0.0)


def handoff():
    xy, handler = still()
    xy[20:40, 3] = line([24, 4], [29, 23], 20)
    xy[40:60, 3] = line([29, 23], [18, 40], 20)
    xy[60:, 3] = [18, 40]
    handler[40:] = 3
    return Possession(xy, handler, 0, 0.0)


def isolation():
    xy, handler = still()
    xy[30:60, 0] = line([30, 25], [9, 25], 30)
    xy[30:60, 5] = line([26, 25], [7, 25], 30)
    xy[60:, 0], xy[60:, 5] = [9, 25], [7, 25]
    return Possession(xy, handler, 0, 0.0)


def post_up():
    xy, handler = still()
    xy[:, 0], xy[:, 5] = [10, 36], [8, 33.5]
    return Possession(xy, handler, 0, 0.0)


def off_ball_screen():
    xy, handler = still()
    xy[:, 4], xy[:, 9] = [16, 12], [13, 10]
    xy[20:45, 3] = line([24, 4], [8, 20], 25)
    xy[45:, 3] = [8, 20]
    xy[20:34, 8] = line([21, 6], [16, 13], 14)
    xy[34:, 8] = [16, 13]  # stuck on the screen
    return Possession(xy, handler, 0, 0.0)


@pytest.mark.parametrize("play", [pick_and_roll, handoff, isolation, post_up, off_ball_screen])
def test_each_rule_finds_its_own_play(play):
    found = {e.play for e in label(play())}
    assert found == {play.__name__}


def test_nothing_happening_has_no_label():
    xy, handler = still()
    assert label(Possession(xy, handler, 0, 0.0)) == []


def tracks(xy, handler, team=None):
    n = len(xy)
    return CourtTracks(xy, np.array([0] * 5 + [1] * 5) if team is None else team, handler,
                       np.zeros(n, int))


def test_possessions_split_on_turnover_and_face_the_same_basket():
    xy, handler = still(120)
    xy[60:] = np.array([94.0, 50.0]) - xy[60:]
    handler[60:] = 7
    first, second = split_possessions(tracks(xy, handler))
    assert (first.team, second.team) == (0, 1)
    assert first.seconds == second.seconds == 6
    # team 1 has the ball, so its players fill the offensive slots
    assert np.allclose(second.xy[0, second.handler[0]], SPOTS[7])


def test_broken_tracks_share_a_slot():
    xy, handler = still()
    late = np.full((80, 1, 2), np.nan)
    late[40:, 0] = xy[40:, 1]
    xy[40:, 1] = np.nan
    joined = np.concatenate([xy, late], axis=1)
    team = np.array([0] * 5 + [1] * 5 + [0])
    (possession,) = split_possessions(tracks(joined, handler, team))
    assert np.isfinite(possession.xy).all()


def test_windows_targets_and_features():
    possession = pick_and_roll()
    xy, handler, times = windows(possession, 5)
    assert xy.shape == (16, WINDOW, 10, 2) and np.isnan(xy[0, : WINDOW // 2]).all()
    y = targets(possession, times)
    (event,) = label(possession)
    assert (y[active(event, times), 0] == 1).all() and (y[[0, -1], 0] == 0).all()
    x = features(xy, handler)
    assert np.isfinite(x).all() and (x[0, :, 0] == [0] * 6 + [1, 0, 0]).sum() > 0
    assert mirrored(xy)[8, 20, 1, 1] == 50 - xy[8, 20, 1, 1]


def test_corruption_keeps_shape_and_does_not_touch_the_original():
    possession = handoff()
    before = possession.xy.copy()
    for seed in range(20):
        noisy = corrupt(possession, np.random.default_rng(seed))
        assert noisy.xy.shape == before.shape and noisy.handler.max() < 5
    assert np.array_equal(possession.xy, before)


def test_perfect_scores_decode_to_the_true_events():
    for play in (pick_and_roll(), isolation()):
        times = np.arange(0, 80, 3) / 10
        truth = label(play)
        found = decode((targets(play, times) == 1).astype(float), times, 8.0, [0.5] * len(PLAYS))
        assert match(found, truth, []).sum(axis=0).tolist() == [1, 0, 0]


def test_matching_counts():
    truth = [Event("handoff", 1, 4), Event("handoff", 6, 9)]
    found = [Event("handoff", 1.2, 4), Event("handoff", 1, 4.1), Event("post_up", 0, 3)]
    counts = match(found, truth, [Event("post_up", 0, 3)])
    assert counts[PLAYS.index("handoff")].tolist() == [1, 1, 1]
    assert counts[PLAYS.index("post_up")].tolist() == [0, 0, 0]
    assert scores(counts)[1].tolist() == [0.5, 0.5, 0.5]


def test_playbook_reports_source_video_times(tmp_path):
    import torch

    from tactics.plays.model import PlayModel, PlayTransformer
    from tactics.plays.playbook import playbook

    path = tmp_path / "m.pt"
    torch.save({"weights": PlayTransformer().state_dict(), "thresholds": [0.5] * 5}, path)
    model = PlayModel(path)
    xy, handler = still(80)
    source = tracks(xy, handler)
    source.start = 100.0
    assert model(*windows(pick_and_roll(), 5)[:2]).shape == (16, 5)

    class Certain:
        thresholds = [0.5] * 5

        def __call__(self, xy, handler):
            out = np.zeros((len(xy), 5))
            out[8:16, 2] = 0.9
            return out

    (play,) = playbook(source, Certain())
    assert play["play"] == "isolation" and play["team"] == 0
    assert 102 <= play["start"] < play["end"] <= 105
    assert play["roles"] == [{"role": "Isolation", "players": [0]}]


@pytest.mark.parametrize(
    ("play", "slots"),
    [(pick_and_roll, [0, 1]), (handoff, [3, 0]), (isolation, [0]), (post_up, [0]),
     (off_ball_screen, [3, 4])],
)  # fmt: skip
@pytest.mark.parametrize("use_rules", [True, False])
def test_participants(play, slots, use_rules, monkeypatch):
    possession = play()
    (event,) = label(possession)
    if not use_rules:  # the model can find plays that the rules miss
        monkeypatch.setattr("tactics.plays.roles.label", lambda *_: [])
    assert participants(possession, event) == slots
    assert len(ROLES[event.play]) == len(slots)


def test_video_offense_survives_a_wrong_ball_handler():
    """Defenders guard the basket, so spacing outvotes brief mistakes about who has the ball."""
    xy, handler = still(100)
    handler[30:42] = 5  # the defender next to the ball
    handler[60:75] = -1  # ball not seen
    (found,) = split_possessions(tracks(xy, handler), video=True)
    assert found.team == 0
    assert found.seconds == 10


def _drawing(moves: dict[int, tuple], frames=40, roles=None, mark=None):
    """A diagram of SPOTS where the listed slots walk from one point to another."""
    paths = []
    for slot, spot in enumerate(SPOTS):
        a, b = moves.get(slot, (spot, spot))
        path = {"offense": slot < 5, "role": (roles or {}).get(slot), "points": line(a, b, frames).tolist()}
        if mark is not None and path["role"] == "Screener":
            path["mark"] = mark
        paths.append(path)
    return paths


def test_man_or_zone():
    cuts = {2: ([8, 47], [8, 27]), 3: ([24, 4], [12, 20])}
    followed = cuts | {7: ([9, 42], [9, 22]), 8: ([21, 9], [10, 24])}
    assert scheme(_drawing(followed)) == "man"
    assert scheme(_drawing(cuts)) == "zone"  # the defenders never leave their spots
    assert scheme(_drawing({})) is None  # nobody moved, so there is nothing to read


def test_pick_and_roll_coverage():
    roles = {0: "Ball handler", 1: "Screener"}
    # The handler (guarded by slot 5) comes off a screen at [27, 28]; slot 6 guards the screener.
    drive = {0: ([30, 25], [14, 34]), 1: ([27, 28], [18, 22])}

    def read(defenders):
        return coverage(_drawing(drive | defenders, frames=20, roles=roles, mark=5))

    assert read({5: ([26, 25], [13, 33]), 6: ([20, 27], [9, 27])}) == "stay"
    assert read({5: ([26, 25], [17, 22]), 6: ([25, 29], [13, 33])}) == "switch"
    assert read({5: ([26, 25], [15, 33]), 6: ([25, 29], [15, 36])}) == "stay"  # both go to the ball, but nobody trades
    assert coverage(_drawing(drive)) is None  # no roles drawn
    assert side(_drawing({}, roles=roles)) == "middle"
