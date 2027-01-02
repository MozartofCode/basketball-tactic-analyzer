"""The public website: uploads analyzed in rounds from a file store, and a library nobody can change."""

import json
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from tactics.api import online
from tactics.api.db import Store
from tactics.api.main import _part_of, create_app
from tactics.api.online import Uploads
from tests.test_api import models
from tests.test_pipeline import Fakes, video  # noqa: F401  (video is a fixture)

BINARY = {"content-type": "application/octet-stream"}


class Memory:
    """A file store that keeps everything in a dictionary."""

    def __init__(self):
        self.files, self.written = {}, {}

    def put(self, path, body):
        self.files[path], self.written[path] = bytes(body), time.time()

    def get(self, path):
        return self.files.get(path)

    def find(self, prefix):
        return {p: self.written[p] for p in sorted(self.files) if p.startswith(prefix)}

    def delete(self, paths):
        for path in paths:
            self.files.pop(path, None)


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setattr("tactics.plays.possessions.MIN_SECONDS_VIDEO", 2.0)
    files, detectors = Memory(), models()  # these count frames, so every round shares them

    def another_computer():
        """A fresh copy of the server that shares nothing but the file store."""
        app = create_app(
            tmp_path / "library", start_worker=False, online=True,
            uploads=Uploads(files, tmp_path / "work", lambda: detectors),
        )  # fmt: skip
        return TestClient(app, base_url="https://hoop-lens.example")

    another_computer.files = files
    another_computer.store = Store(tmp_path / "library")
    return another_computer


def add(client, path, name="Lakers at Celtics.mp4"):
    body = path.read_bytes()
    made = client.post("/api/uploads", json={"name": name, "size": len(body)})
    assert made.status_code == 201, made.text
    game, size = made.json()["id"], made.json()["part_bytes"]
    for n, begin in enumerate(range(0, len(body), size)):
        part = body[begin : begin + size]
        assert client.put(f"/api/uploads/{game}/{n}", content=part, headers=BINARY).status_code == 204
    return game


def work(client, game):
    return [json.loads(x) for x in client.post(f"/api/uploads/{game}/work").text.splitlines()]


def test_upload_is_analyzed_in_rounds(site, video, monkeypatch):  # noqa: F811
    monkeypatch.setattr(online, "PART_BYTES", 100_000)  # so that there are several parts
    monkeypatch.setattr(online, "ROUND_SECONDS", 0)  # every round stops as soon as it may
    game = add(site(), video)
    assert sum("/part-" in p for p in site.files.files) > 1
    answers, rounds = [], 0
    while not answers or answers[-1]["status"] == "more":
        answers, rounds = work(site(), game), rounds + 1
        assert rounds < 50
    assert answers[-1]["status"] == "done" and rounds > 3

    client = site()
    done = client.get(f"/api/games/{game}").json()
    assert (done["name"], done["status"], done["seconds"]) == ("Lakers at Celtics", "done", 5)
    (play,) = done["plays"]
    assert play["play"] == "isolation" and 9 <= len(play["diagram"]) <= 10
    assert not any("/part-" in p or "/seen-" in p for p in site.files.files)  # the video is gone
    at = f"/api/games/{game}/plays/{play['id']}"
    whole = client.get(f"{at}/clip")
    part = client.get(f"{at}/clip", headers={"range": "bytes=10-99"})
    assert (whole.status_code, part.status_code) == (200, 206)
    assert part.content == whole.content[10:100]
    assert client.get(f"{at}/clip", headers={"range": "bytes=-5"}).content == whole.content[-5:]
    for team in (0, 1):
        assert client.get(f"/api/games/{game}/jersey/{team}").headers["content-type"] == "image/jpeg"

    client.patch(f"/api/games/{game}", json={"team_a": "Celtics"})
    assert client.patch(at, json={"note": "Late switch"}).json()["note"] == "Late switch"
    card = client.post(f"{at}/share").json()["id"]
    assert client.post(f"{at}/share").json()["id"] == card
    again = site()
    found = again.get(f"/api/games/{game}").json()
    assert (found["team_a"], found["plays"][0]["note"]) == ("Celtics", "Late switch")
    assert again.get("/api/defense").json() == []  # a visitor's video stays on its own page
    assert again.delete(f"/api/games/{game}").status_code == 204
    assert again.get(f"/api/games/{game}").status_code == 404
    assert again.get(f"/api/cards/{card}").json()["game_name"] == "Lakers at Celtics"


def test_rounds_give_the_same_answer_as_one_go():
    fakes = Fakes()
    seen = online.Seen()
    seen.objects = fakes.objects([None] * 50)
    seen.court = fakes.court([None] * 50)
    seen.objects[3].ball = None
    copy = online.Seen.unpack(seen.pack())
    assert len(copy.objects) == len(copy.court) == 50 and copy.objects[3].ball is None
    for a, b in zip(seen.objects, copy.objects, strict=True):
        assert np.array_equal(a.players.xyxy, b.players.xyxy)
        assert np.array_equal(a.players.confidence, b.players.confidence)
        assert np.array_equal(a.has_ball, b.has_ball)
    assert np.array_equal(seen.court[7][0], copy.court[7][0])


def test_uploads_that_are_refused(site, video, monkeypatch):  # noqa: F811
    client = site()
    new = lambda **v: client.post("/api/uploads", json={"name": "a.mp4", "size": 9} | v)
    assert new(name="a.txt").status_code == 400
    assert new(size=online.MAX_BYTES + 1).status_code == 413
    game = new(size=video.stat().st_size).json()["id"]
    assert client.put(f"/api/uploads/{game}/7", content=b"x", headers=BINARY).status_code == 400
    assert client.put(f"/api/uploads/{'0' * 32}/0", content=b"x", headers=BINARY).status_code == 400
    assert client.put(f"/api/uploads/{game}/0", content=b"x").status_code == 415
    assert work(client, game)[-1]["status"] == "failed"  # its parts never arrived
    assert "cut off" in client.get(f"/api/games/{game}").json()["error"]
    monkeypatch.setattr(online, "MAX_SECONDS", 2)
    game = add(client, video)
    assert work(client, game)[-1]["status"] == "failed"
    assert "over 2 seconds" in client.get(f"/api/games/{game}").json()["error"]
    monkeypatch.setattr(online, "MONTH_SECONDS", 10)
    site.files.put(f"usage/{time.strftime('%Y-%m', time.gmtime())}/x_30", b"-")
    assert new().status_code == 429


def test_uploads_are_gone_after_a_day(site, video, monkeypatch):  # noqa: F811
    client = site()
    game = add(client, video)
    later = time.time() + online.KEEP_SECONDS + 60
    monkeypatch.setattr(online.time, "time", lambda: later)
    assert client.get(f"/api/games/{game}").status_code == 404
    add(client, video)
    assert not any(game in path for path in site.files.files)


def test_nobody_can_change_the_library(site):
    store = site.store
    store.add("a" * 32, "Nuggets at Celtics", "source.mp4", 30, example=True)
    play = {"play": "isolation", "team": 0, "start": 1, "end": 4, "confidence": 0.9, "diagram": []}
    store.finish("a" * 32, [play], [Path("1.mp4")])
    client = site()
    game = f"/api/games/{'a' * 32}"
    assert client.get(game).json()["plays"][0]["play"] == "isolation"
    refused = [
        client.patch(game, json={"team_a": "X"}), client.delete(game),
        client.patch(f"{game}/plays/1", json={"note": "X"}), client.post(f"{game}/labeled"),
        client.post(f"{game}/labels", json={"play": "isolation", "team": 0, "start": 1, "end": 2}),
        client.delete("/api/labels/1"),
        client.post("/api/games", params={"name": "a.mp4"}, content=b"x", headers=BINARY),
    ]  # fmt: skip
    assert [r.status_code for r in refused] == [403] * len(refused)
    assert client.get(f"{game}/video").status_code == 404
    bare = TestClient(create_app(store.home, start_worker=False, online=True))
    assert bare.post("/api/uploads", json={"name": "a.mp4", "size": 9}).status_code == 503
    assert bare.get(game).status_code == 200


def test_a_long_clip_is_sent_in_parts_vercel_accepts():
    body = bytes(range(256)) * 40_000  # 10 MB
    got = b""
    while len(got) < len(body):
        part = _part_of(body, f"bytes={len(got)}-")
        assert part.status_code == 206 and len(part.body) <= online.PART_BYTES
        assert part.headers["content-range"].startswith(f"bytes {len(got)}-")
        got += part.body
    assert got == body
    assert _part_of(body, f"bytes={len(body)}-").status_code == 416
