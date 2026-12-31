import numpy as np
import pytest

from tactics.perception.teams import assign_teams, jersey_colors
from tactics.perception.track import Tracklet, ball_handler, relink, resample, steady_handler
from tactics.tracking.schema import CourtTracks


def tracklet(start, points, shot=0, team=0, track=0):
    return Tracklet(
        shot, team, [start + i / 10 for i in range(len(points))],
        [np.array(p, float) for p in points], [track],
    )


def test_relink_joins_only_plausible_continuations():
    a = tracklet(0, [(10, 10), (11, 10)], track=1)
    near = tracklet(0.5, [(13, 10), (14, 10)], track=2)
    far = tracklet(0.5, [(60, 10)], track=3)
    rival = tracklet(0.5, [(12, 10)], team=1, track=4)
    replay = tracklet(0.5, [(12, 10)], shot=1, track=5)
    assert sorted(t.ids for t in relink([a, near, far, rival, replay])) == [[1, 2], [3], [4], [5]]


def test_resample_fills_short_gaps_only():
    t = Tracklet(0, 0, [0.0, 0.5, 3.0], [np.array([v, 0.0]) for v in (0, 0, 0)], [0])
    out = resample(t, np.array([0.2, 1.5, 3.0, 3.5]))
    assert np.isnan(out[:, 0]).tolist() == [False, True, False, True]


def test_ball_handler():
    boxes = np.array([[0, 0, 40, 100], [200, 0, 240, 100]], float)
    none = np.zeros(2, bool)
    assert ball_handler(boxes, none, np.array([235, 40, 245, 50.0])) == 1
    assert ball_handler(boxes, none, np.array([115, 5, 125, 15.0])) is None  # a pass in the air
    assert ball_handler(boxes, np.array([True, False]), None) == 0
    assert ball_handler(np.empty((0, 4)), np.array([], bool), None) is None


def test_steady_handler_ignores_touches_and_resets_on_cuts():
    raw = np.array([0] * 5 + [1] + [0] * 3 + [-1] * 2 + [1] * 5)
    shots = np.zeros(len(raw), int)
    assert steady_handler(raw, shots).tolist() == [0] * 11 + [1] * 5
    shots[9:] = 1
    assert steady_handler(raw, shots)[9] == -1


def test_teams_split_by_jersey_color():
    rng = np.random.default_rng(0)

    def crop(color):
        noise = rng.normal(0, 12, (40, 24, 3))
        return (np.array(color) + noise).clip(0, 255).astype(np.uint8)

    white, black, floor = (225, 225, 230), (30, 30, 40), (200, 160, 110)
    ids = [1, 2, 3] * 4 + [4, 5, 6] * 4 + [7]
    crops = [crop(white) for _ in range(12)] + [crop(black) for _ in range(13)]
    crops[0] = crop(floor)  # one bad crop of player 1
    teams = assign_teams(ids, jersey_colors(crops))
    assert teams[1] == teams[2] == teams[3] != teams[4]
    assert teams[4] == teams[5] == teams[6] == teams[7]


def test_schema_round_trip_and_validation(tmp_path):
    tracks = CourtTracks(
        np.full((3, 2, 2), 10.0), np.array([0, 1]), np.array([0, -1, 1]), np.zeros(3, int), 4.5
    )
    tracks.save(tmp_path / "a.npz")
    loaded = CourtTracks.load(tmp_path / "a.npz")
    assert loaded.start == 4.5 and np.array_equal(loaded.xy, tracks.xy)
    assert tracks.rotated().xy[0, 0].tolist() == [84, 40]
    with pytest.raises(ValueError):
        CourtTracks(tracks.xy, tracks.team, np.array([0, 2, 0]), tracks.shot)
