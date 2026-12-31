"""Scoring the app against plays marked by a person."""

import pytest

from tactics.plays.accuracy import review, summary


def play(kind, start, team=0, length=3.0, **extra):
    return {"play": kind, "team": team, "start": start, "end": start + length, **extra}


def label(kind, start, team=0, length=3.0, unsure=0):
    return play(kind, start, team, length, unsure=unsure)


def verdicts(rows):
    return [(r["play"], r["verdict"]) for r in rows]


def test_every_kind_of_verdict():
    found = [
        play("handoff", 10.6, team=1, confidence=0.9),  # right play, wrong team
        play("handoff", 11.0, confidence=0.6),  # a second report of the same handoff
        play("pick_and_roll", 30, confidence=0.9),  # called the wrong thing
        play("post_up", 50, confidence=0.9),  # the person was not sure either
    ]
    labels = [label("handoff", 10), label("off_ball_screen", 30), label("post_up", 50, unsure=1)]
    rows = review(found, labels)
    assert verdicts(rows) == [
        ("handoff", "found"),
        ("handoff", "false"),
        ("pick_and_roll", "false"),
        ("off_ball_screen", "missed"),
        ("post_up", "unsure"),
    ]
    assert rows[0]["team_right"] is False and rows[0]["start"] == 10


def test_summary():
    good = review([play("handoff", 1, confidence=1)], [label("handoff", 1)])
    bad = review([play("isolation", 9, confidence=1)], [label("handoff", 1), label("handoff", 20)])
    result = summary([good, bad])
    assert (result["videos"], result["plays"]) == (2, 3)
    assert result["recall"] == pytest.approx(1 / 3, abs=1e-3)
    assert (result["precision"], result["team_right"]) == (0.5, 1)
    assert result["recall_range"] is None and result["average_f1"] is None
    assert result["table"][1] == {"play": "handoff", "found": 1, "false": 0, "missed": 2, "f1": 0.5}
    low, high = summary([good, bad] * 5)["recall_range"]
    assert low < 1 / 3 < high


def test_a_video_without_plays():
    result = summary([review([], [])])
    assert (result["plays"], result["recall"], result["precision"]) == (0, None, None)
