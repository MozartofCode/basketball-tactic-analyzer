"""Labels on real broadcasts -> training targets, scores and thresholds."""

import numpy as np

from tactics.api.db import Store
from tactics.plays import finetune
from tactics.plays.accuracy import rows
from tactics.plays.rules import PLAYS
from tactics.tracking.schema import CourtTracks

PNR, HANDOFF = PLAYS.index("pick_and_roll"), PLAYS.index("handoff")


def game(tmp_path, monkeypatch):
    spots = np.array([[30, 25], [8, 3], [8, 47], [24, 4], [24, 46],
                      [26, 25], [9, 8], [9, 42], [21, 9], [21, 41]], float)  # fmt: skip
    n = 100
    tracks = CourtTracks(np.repeat(spots[None], n, axis=0), np.array([0] * 5 + [1] * 5),
                         np.zeros(n, int), np.zeros(n, int))  # fmt: skip
    (tmp_path / "a").mkdir()
    tracks.save(tmp_path / "a" / "tracks.npz")
    monkeypatch.setattr(finetune, "BROADCAST", tmp_path)
    labels = [
        {"play": "pick_and_roll", "team": 0, "moment": 3.0, "unsure": False},
        {"play": "handoff", "team": 0, "moment": 7.0, "unsure": True},
    ]
    return finetune.Game("a", labels)


def test_a_marked_moment_becomes_a_time_range():
    made = rows([{"play": "handoff", "moment": 0.5}, {"play": "post_up", "start": 4, "end": 7}])
    assert [(r["start"], r["end"]) for r in made] == [(0, 2.5), (4, 7)]


def test_targets_mark_sure_plays_and_ignore_unsure_ones(tmp_path, monkeypatch):
    made = game(tmp_path, monkeypatch)
    assert len(made.possessions) == 1
    y, offset = made.training()[2], made.possessions[0].start
    at = {t: round((t - offset) * 10) for t in (3.0, 6.0, 7.0)}
    assert y[at[3.0], PNR] == 1 and y[at[6.0], PNR] == 0
    assert y[at[7.0], HANDOFF] == -1 and not (y[:, HANDOFF] == 1).any()


def test_good_scores_count_as_found_and_thresholds_separate_them(tmp_path, monkeypatch):
    made = game(tmp_path, monkeypatch)
    times = made.cases[0][2] + made.possessions[0].start
    guess = np.full((len(times), len(PLAYS)), 0.05)
    guess[np.abs(times - 3) <= 1, PNR] = 0.6
    thresholds = finetune.tune([made], [[guess]])
    assert 0.05 < thresholds[PNR] < 0.6
    counts = made.count([guess], thresholds)
    assert counts[PNR].tolist() == [1, 0, 0]
    assert made.count([guess], np.full(len(PLAYS), 0.9))[PNR].tolist() == [0, 0, 1]


def test_labels_from_the_app_are_kept_in_a_file(tmp_path, monkeypatch):
    monkeypatch.setattr(finetune, "LABELS", tmp_path / "labels.json")
    store = Store(tmp_path)
    assert finetune.load_labels(store) == {}
    store.add("a", "A", "source.mp4", 9, train=True)
    store.add_label("a", "handoff", 0, 1.0, 4.0, False)
    store.update("a", labeled=1)
    made = finetune.load_labels(store)
    assert made == {"a": [{"play": "handoff", "start": 1.0, "end": 4.0, "unsure": False}]}
    store.delete("a")
    assert finetune.load_labels(store) == made  # repeatable without the app's database


def test_checked_test_videos_can_be_learned_from(tmp_path, monkeypatch):
    monkeypatch.setattr(finetune, "CHECKED", tmp_path / "checked.json")
    store = Store(tmp_path)
    for game in ("a", "b"):
        store.add(game, game.upper(), "source.mp4", 9, test=True)
        store.add_label(game, "handoff", 1, 1.0, 4.0, False)
        store.update(game, status="done")
    store.update("a", labeled=1)  # b is still being checked, so it stays a test
    labels, tracks = finetune.load_checked(store)
    assert labels == {"A": [{"play": "handoff", "team": 1, "start": 1.0, "end": 4.0, "unsure": False}]}
    assert tracks == {"A": store.folder("a") / "tracks.npz"}
    assert finetune.json.loads(finetune.CHECKED.read_text()) == labels
