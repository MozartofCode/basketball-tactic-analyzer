"""Upload to playable clip through the real server and worker code, with stand-in detectors."""

import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from tactics.api import worker
from tactics.api.db import Store
from tactics.api.main import create_app
from tactics.plays.rules import PLAYS
from tests.test_pipeline import Fakes, video  # noqa: F401  (video is a fixture)

BINARY = {"content-type": "application/octet-stream"}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, start_worker=False)) as client:
        client.store = Store(tmp_path)
        yield client


def upload(client, path, name="Lakers at Celtics.mp4"):
    return client.post(
        "/api/games", params={"name": name}, content=path.read_bytes(), headers=BINARY
    )


def models(play="isolation"):
    fakes = Fakes()

    def recognize(xy, handler):
        scores = np.zeros((len(xy), len(PLAYS)))
        scores[:, PLAYS.index(play)] = 0.95
        return scores

    recognize.thresholds = np.full(len(PLAYS), 0.5)
    return fakes.objects, fakes.court, recognize


def test_upload_to_clip(client, video, monkeypatch):  # noqa: F811
    # the synthetic broadcast shows the court for just under three seconds
    monkeypatch.setattr("tactics.plays.possessions.MIN_SECONDS_VIDEO", 2.0)
    game = upload(client, video).json()
    assert (game["name"], game["status"], game["seconds"]) == ("Lakers at Celtics", "queued", 5)
    worker.process(client.store, client.store.claim(), models())
    done = client.get(f"/api/games/{game['id']}").json()
    assert (done["status"], done["error"]) == ("done", None)
    (play,) = done["plays"]
    assert play["play"] == "isolation"
    named = [p for p in play["diagram"] if p["role"]]
    assert [p["role"] for p in named] == ["Isolation"]
    assert 9 <= len(play["diagram"]) <= 10
    part = client.get(f"/api/plays/{play['id']}/clip", headers={"range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100  # browsers need this to seek
    for team in (0, 1):
        assert client.get(f"/api/games/{game['id']}/jersey/{team}").status_code == 200

    renamed = client.patch(f"/api/games/{game['id']}", json={"team_a": " Celtics "}).json()
    assert (renamed["team_a"], renamed["team_b"]) == ("Celtics", "Team 2")
    assert client.delete(f"/api/games/{game['id']}").status_code == 204
    assert not client.store.folder(game["id"]).exists()
    assert client.get(f"/api/plays/{play['id']}/clip").status_code == 404


def test_bad_uploads_leave_nothing_behind(client, tmp_path):
    broken = tmp_path / "broken.mp4"
    broken.write_bytes(b"not a video")
    before = sorted(p.name for p in tmp_path.iterdir())
    assert "can't be read" in upload(client, broken).json()["detail"]
    assert "Choose an MP4" in upload(client, broken, "notes.txt").json()["detail"]
    assert client.post("/api/games", params={"name": "a.mp4"}, content=b"x").status_code == 415
    assert client.get("/api/games").json() == []
    assert sorted(p.name for p in tmp_path.iterdir()) == before


def test_file_names_cannot_escape_the_folder(client, video):  # noqa: F811
    game = upload(client, video, "../../evil.mp4").json()
    assert (game["name"], game["source"]) == ("evil", "source.mp4")


def test_other_hosts_are_refused(client):
    assert client.get("/api/games", headers={"host": "evil.example"}).status_code == 400


def test_video_without_a_court_fails_clearly(client, video):  # noqa: F811
    game = upload(client, video).json()
    objects, _, recognize = models()
    nothing = lambda frames: [(np.zeros((33, 2)), np.zeros(33)) for _ in frames]
    worker.process(client.store, client.store.claim(), (objects, nothing, recognize))
    failed = client.get(f"/api/games/{game['id']}").json()
    assert failed["status"] == "failed"
    assert "No basketball court" in failed["error"]


def test_deleting_during_analysis_cleans_up(client, video):  # noqa: F811
    game = upload(client, video).json()
    job = client.store.claim()
    objects, court, recognize = models()

    def delete_midway(frames):
        client.delete(f"/api/games/{game['id']}")
        return court(frames)

    worker.process(client.store, job, (objects, delete_midway, recognize))
    assert not client.store.folder(game["id"]).exists()
    assert client.get("/api/games").json() == []


def test_jobs_run_in_order_and_survive_a_restart(tmp_path):
    store = Store(tmp_path)
    for name in ("a", "b"):
        store.add(name, name, "source.mp4", 1)
        time.sleep(0.01)
    assert store.claim()["id"] == "a"
    store.change_running("queued")
    assert [store.claim()["id"], store.claim()["id"], store.claim()] == ["a", "b", None]
