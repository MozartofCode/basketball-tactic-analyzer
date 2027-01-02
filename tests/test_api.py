"""Upload to playable clip through the real server and worker code, with stand-in detectors."""

import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from tactics.api import worker
from tactics.api.db import Store
from tactics.api.main import KEEP_HOURS, create_app, remove_old_uploads, remove_orphans
from tactics.plays.rules import PLAYS
from tests.test_pipeline import Fakes, video  # noqa: F401  (video is a fixture)

BINARY = {"content-type": "application/octet-stream"}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, start_worker=False)) as client:
        client.store = Store(tmp_path)
        yield client


def upload(client, path, name="Lakers at Celtics.mp4", test=False):
    return client.post(
        "/api/games", params={"name": name, "test": test}, content=path.read_bytes(), headers=BINARY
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
    at = f"/api/games/{game['id']}/plays/{play['id']}"
    part = client.get(f"{at}/clip", headers={"range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100  # browsers need this to seek
    for team in (0, 1):
        assert client.get(f"/api/games/{game['id']}/jersey/{team}").status_code == 200

    renamed = client.patch(f"/api/games/{game['id']}", json={"team_a": " Celtics "}).json()
    assert (renamed["team_a"], renamed["team_b"]) == ("Celtics", "Team 2")
    assert client.patch(at, json={"note": "Late switch"}).json()["note"] == "Late switch"
    assert client.patch(at, json={"note": "x" * 501}).status_code == 422
    # A play's number alone is easy to guess, so it only answers under its own video's id.
    guess = f"/api/games/{'0' * 32}/plays/{play['id']}"
    assert client.get(f"{guess}/clip").status_code == 404
    assert client.patch(guess, json={"note": "not mine"}).status_code == 404
    assert client.post(f"{guess}/share").status_code == 404
    assert client.get(f"/api/plays/{play['id']}/clip").status_code == 404
    card = client.post(f"{at}/share").json()["id"]
    assert client.post(f"{at}/share").json()["id"] == card
    assert client.delete(f"/api/games/{game['id']}").status_code == 204
    assert not client.store.folder(game["id"]).exists()
    assert client.get(f"{at}/clip").status_code == 404
    kept = client.get(f"/api/cards/{card}").json()  # the shared drawing outlives the video
    assert (kept["play"], kept["game_name"]) == ("isolation", "Lakers at Celtics")
    assert kept["team_name"] == ("Celtics", "Team 2")[play["team"]]
    assert kept["diagram"] == play["diagram"] and "from" in kept["diagram"][0]
    assert client.post(f"/api/games/{game['id']}/plays/{play['id'] + 99}/share").status_code == 404
    assert client.get("/api/cards/nothing").status_code == 404


def test_bad_uploads_leave_nothing_behind(client, tmp_path):
    broken = tmp_path / "broken.mp4"
    broken.write_bytes(b"not a video")
    before = sorted(p.name for p in tmp_path.iterdir())
    assert "can't be read" in upload(client, broken).json()["detail"]
    assert "Choose an MP4" in upload(client, broken, "notes.txt").json()["detail"]
    assert client.post("/api/games", params={"name": "a.mp4"}, content=b"x").status_code == 415
    assert client.store.games() == []
    assert sorted(p.name for p in tmp_path.iterdir()) == before


def test_file_names_cannot_escape_the_folder(client, video):  # noqa: F811
    game = upload(client, video, "../../evil.mp4").json()
    assert (game["name"], game["source"]) == ("evil", "source.mp4")


def test_other_hosts_are_refused(client):
    assert client.get("/api/examples", headers={"host": "evil.example"}).status_code == 400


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
    assert client.store.games() == []


def test_jobs_run_in_order_and_survive_a_restart(tmp_path):
    store = Store(tmp_path)
    for name in ("a", "b"):
        store.add(name, name, "source.mp4", 1)
        time.sleep(0.01)
    assert store.claim()["id"] == "a"
    store.change_running("queued")
    assert [store.claim()["id"], store.claim()["id"], store.claim()] == ["a", "b", None]


def test_labels_are_made_blind_then_fixed(client, video, monkeypatch):  # noqa: F811
    monkeypatch.setattr("tactics.plays.possessions.MIN_SECONDS_VIDEO", 2.0)
    game = upload(client, video, test=True).json()["id"]
    assert client.post(f"/api/games/{game}/labeled").status_code == 409  # not analyzed yet
    worker.process(client.store, client.store.claim(), models())
    assert client.store.games() == []  # kept apart from ordinary videos
    hidden = client.get(f"/api/games/{game}").json()
    assert hidden["plays"] == [] and "review" not in hidden
    (secret,) = client.store.game(game)["plays"]
    peek = f"/api/games/{game}/plays/{secret['id']}"
    assert client.get(f"{peek}/clip").status_code == 404  # no way around it
    assert client.patch(peek, json={"note": "peek"}).status_code == 404
    waiting = client.get("/api/accuracy").json()
    assert waiting["result"] is None and "play_count" not in waiting["games"][0]
    assert client.get(f"/api/games/{game}/video").status_code == 200
    assert client.store.folder(game).joinpath("watch.mp4").exists()  # source is not H.264

    (real,) = client.store.game(game)["plays"]
    label = {"play": "isolation", "team": real["team"], "start": real["start"], "end": real["end"]}
    url = f"/api/games/{game}/labels"
    assert client.post(url, json={**label, "play": "dunk"}).status_code == 422
    assert client.post(url, json={**label, "end": 0}).status_code == 400
    client.post(url, json=label)
    extra = client.post(url, json={**label, "play": "handoff"}).json()
    assert len(extra) == 2
    wrong = next(x["id"] for x in extra if x["play"] == "handoff")
    assert client.delete(f"/api/labels/{wrong}").status_code == 204

    done = client.post(f"/api/games/{game}/labeled").json()
    assert [r["verdict"] for r in done["review"]] == ["found"]
    assert len(done["plays"]) == 1
    assert client.post(url, json=label).status_code == 409
    assert client.delete(f"/api/labels/{done['labels'][0]['id']}").status_code == 409
    result = client.get("/api/accuracy").json()["result"]
    assert (result["plays"], result["recall"], result["precision"]) == (1, 1, 1)


def test_ordinary_videos_cannot_be_labeled(client, video):  # noqa: F811
    game = upload(client, video).json()["id"]
    label = {"play": "handoff", "team": 0, "start": 1, "end": 2}
    assert client.post(f"/api/games/{game}/labels", json=label).status_code == 409


def test_older_databases_are_upgraded(tmp_path):
    import sqlite3

    db = sqlite3.connect(tmp_path / "app.db")
    db.execute(
        "CREATE TABLE games (id TEXT PRIMARY KEY, name TEXT, source TEXT, seconds REAL,"
        " status TEXT DEFAULT 'queued', stage TEXT, progress REAL, error TEXT, team_a TEXT,"
        " team_b TEXT, created REAL)"
    )
    db.execute("INSERT INTO games (id, name, created) VALUES ('old', 'Old game', 1)")
    db.commit()
    assert [g["name"] for g in Store(tmp_path).games()] == ["Old game"]


def test_training_games_stay_apart_and_editable(client, video):  # noqa: F811
    folder = client.store.folder("a-vs-b")
    folder.mkdir()
    (folder / "source.mp4").write_bytes(video.read_bytes())
    client.store.add("a-vs-b", "A at B", "source.mp4", 5, train=True)
    assert client.store.claim() is None  # already tracked, so nothing to analyze
    assert client.store.games() == []
    assert client.get("/api/accuracy").json()["games"] == []

    url = "/api/games/a-vs-b/labels"
    label = {"play": "handoff", "team": 0, "start": 1, "end": 4}
    client.post(url, json=label)
    assert client.store.training_labels() == {}  # not finished yet
    assert client.post("/api/games/a-vs-b/labeled").status_code == 200
    first, _ = client.post(url, json={**label, "play": "post_up", "unsure": True}).json()
    assert client.delete(f"/api/labels/{first['id']}").status_code == 204
    assert client.store.training_labels() == {
        "a-vs-b": [{"play": "post_up", "start": 1, "end": 4, "unsure": True}]
    }
    (listed,) = client.get("/api/training").json()["games"]
    assert (listed["labeled"], listed["label_count"]) == (1, 1)
    assert client.get("/api/accuracy").json()["result"] is None


def test_example_games_are_marked_in_the_list(tmp_path):
    store = Store(tmp_path)
    store.add("a", "Mine", "source.mp4", 30)
    store.add("b", "Shown", "source.mp4", 30, example=True)
    assert {g["name"]: g["example"] for g in store.games()} == {"Mine": 0, "Shown": 1}


def test_examples_carry_their_teams_and_plays(client):
    client.store.add("a", "Mine", "source.mp4", 30)
    client.store.add("b", "Knicks at Magic", "source.mp4", 30, example=True, away="nyk", home="orl")
    play = {"play": "handoff", "team": 1, "start": 2.0, "end": 6.0, "confidence": 0.9,
            "diagram": []}  # fmt: skip
    client.store.finish("b", [play], [worker.Path("0.mp4")])
    (shown,) = client.get("/api/examples").json()
    assert (shown["away"], shown["home"]) == ("nyk", "orl")
    assert [(p["play"], p["team"]) for p in shown["plays"]] == [("handoff", 1)]


def test_uploads_are_deleted_after_a_day_but_examples_stay(client):
    for game, example in (("mine", False), ("shown", True)):
        client.store.add(game, game, "source.mp4", 30, example=example)
        client.store.folder(game).mkdir()
    remove_old_uploads(client.store)  # nothing is old enough yet
    assert len(client.store.games()) == 2
    remove_old_uploads(client.store, now=time.time() + KEEP_HOURS * 3600 + 1)
    assert [g["name"] for g in client.store.games()] == ["shown"]
    assert not client.store.folder("mine").exists()
    assert client.store.folder("shown").exists()


def test_ask_and_defense(client):
    spots = [[30, 25], [8, 3], [8, 47], [24, 4], [24, 46], [26, 25], [9, 8], [9, 42], [21, 9], [21, 41]]
    drawing = [{"offense": i < 5, "role": "Isolation" if i == 0 else None, "points": [spot] * 12}
               for i, spot in enumerate(spots)]  # fmt: skip
    play = {"play": "isolation", "team": 1, "start": 3.0, "end": 7.0, "confidence": 0.9, "diagram": drawing}
    client.store.add("g", "Knicks at Magic", "source.mp4", 40, example=True, away="nyk", home="orl")
    client.store.finish("g", [play], [client.store.folder("g") / "clips" / "0.mp4"])
    client.store.update("g", team0="nyk", team_a="Knicks", team_b="Magic")

    shown = client.get("/api/games/g").json()["plays"][0]  # the game and team pages get the reads too
    assert (shown["scheme"], shown["coverage"]) == (None, None)
    assert "scheme" in client.get("/api/examples").json()[0]["plays"][0]
    (found,) = client.get("/api/defense").json()
    assert (found["offense"], found["defense"], found["side"]) == ("Magic", "Knicks", "middle")
    assert (found["scheme"], found["coverage"]) == (None, None)  # nobody moved

    def ask(question):
        return client.get("/api/ask", params={"q": question}).json()

    reply = ask("How many isos did Orlando run?")
    assert reply["understood"] == ["Play: isolation", "Offense: Magic"]
    assert reply["answer"] == "Found 1 isolation by the Magic." and len(reply["plays"]) == 1
    assert ask("isolations against the Knicks")["understood"] == ["Play: isolation", "Defense: Knicks"]
    assert ask("isolations by the Knicks")["plays"] == []
    assert ask("off-ball screens")["understood"] == ["Play: off-ball screen"]  # not a ball screen
    ranked = ask("Which team runs the most isolations?")
    assert ranked["table"] == [{"label": "Magic", "count": 1}] and "Magic" in ranked["answer"]
    assert ask("What does Orlando run most?")["table"] == [{"label": "Isolation", "count": 1}]
    assert ask("How are isolations defended?")["table"] == []  # unclear reads are not listed
    assert ask("isolations from the left")["plays"] == []
    assert ask("isolatons by the magc")["understood"] == ["Play: isolation", "Offense: Magic"]  # typos
    assert ask("isolations in Knicks at Magic")["understood"] == ["Play: isolation", "Video: Knicks at Magic"]
    assert ask("Magic vs Knicks isolations")["answer"] == "Isolations: Magic 1, Knicks 0."
    assert ask("How often do the Magic run isolation?")["answer"].endswith("100%.")
    assert ask("Where do isolations start?")["table"] == [{"label": "Middle", "count": 1}]
    assert ask("the clearest isolation")["answer"] == "The clearest isolation."
    lost = ask("hello there")
    assert lost["plays"] == [] and lost["examples"]
    players = ask("who is the best player")  # the app knows plays and teams, not players
    assert players["plays"] == [] and "not single players" in players["answer"]
    assert ask("which team has the best isolations")["table"] == [{"label": "Magic", "count": 1}]

    client.store.add("h", "Mine", "source.mp4", 40)  # an upload whose owner typed the name in small letters
    client.store.finish("h", [play], [worker.Path("0.mp4")])
    client.store.update("h", team_b="magic ")
    assert ask("Which team runs the most isolations?")["table"] == [{"label": "Magic", "count": 2}]
    client.store.delete("h")

    client.store.update("g", team_a="76ers", name="76ers at Magic")  # a name that is not Title Case
    assert ask("76ers vs Magic isolations")["answer"] == "Isolations: Magic 1, 76ers 0."
    assert ask("isolations against the 76ers")["understood"] == ["Play: isolation", "Defense: 76ers"]
    assert ask("")["examples"] and client.get("/api/ask", params={"q": "x" * 301}).status_code == 400


def test_a_reused_play_number_gets_its_own_card(client):
    """SQLite gives a deleted play's number to the next play, which must not inherit its card."""
    play = {"play": "handoff", "team": 0, "start": 1.0, "end": 5.0, "confidence": 0.9, "diagram": []}
    cards = []
    for game in ("First video", "Second video"):
        client.store.add(game, game, "source.mp4", 30)
        client.store.finish(game, [play], [worker.Path("0.mp4")])
        (found,) = client.store.game(game)["plays"]
        cards.append(client.post(f"/api/games/{game}/plays/{found['id']}/share").json()["id"])
        assert client.post(f"/api/games/{game}/plays/{found['id']}/share").json()["id"] == cards[-1]
        assert found["id"] == 1 and client.store.delete(game)
    assert cards[0] != cards[1]
    assert [client.get(f"/api/cards/{c}").json()["game_name"] for c in cards] == ["First video", "Second video"]


def test_cards_from_an_older_database_are_kept(tmp_path):
    import sqlite3

    Store(tmp_path)
    with sqlite3.connect(tmp_path / "app.db") as db:
        db.execute("DROP TABLE cards")
        db.execute(
            "CREATE TABLE cards (id TEXT PRIMARY KEY, source INTEGER NOT NULL UNIQUE, play TEXT NOT NULL,"
            " team INTEGER NOT NULL, team_name TEXT NOT NULL, game_name TEXT NOT NULL,"
            " start REAL NOT NULL, diagram TEXT NOT NULL, created REAL NOT NULL)"
        )
        db.execute("INSERT INTO cards VALUES ('old', 1, 'handoff', 0, 'Team 1', 'Gone', 2.0, '[]', 0)")
    db.close()
    store = Store(tmp_path)
    assert store.card("old")["game_name"] == "Gone"
    store.add("new", "New", "source.mp4", 30)
    play = {"play": "handoff", "team": 0, "start": 1.0, "end": 5.0, "confidence": 0.9, "diagram": []}
    store.finish("new", [play], [worker.Path("0.mp4")])
    assert store.share(1) not in (None, "old")


def test_folders_without_a_video_are_removed_at_startup(client):
    kept, orphan, other = "a" * 32, "b" * 32, "notes"
    client.store.add(kept, "Kept", "source.mp4", 30)
    for name in (kept, orphan, other):
        client.store.folder(name).mkdir()
    remove_orphans(client.store)
    assert [client.store.folder(n).exists() for n in (kept, orphan, other)] == [True, False, True]


def test_a_label_stays_inside_the_video(client):
    client.store.add("a-vs-b", "A at B", "source.mp4", 5, train=True)
    url = "/api/games/a-vs-b/labels"
    label = {"play": "handoff", "team": 0, "start": 4, "end": 99}
    assert client.post(url, json=label).json()[0]["end"] == 5  # cut off at the last frame
    assert "after the video ends" in client.post(url, json=label | {"start": 6}).json()["detail"]
    assert client.post(url, json=label | {"start": 3, "end": 2}).status_code == 400


def test_candidates_mix_the_app_and_the_ai_without_saying_which(client, tmp_path, monkeypatch):
    play = {"play": "handoff", "team": 0, "start": 9.0, "end": 12.0, "confidence": 0.9, "diagram": []}
    wrong = play | {"play": "isolation", "start": 20.0, "end": 24.0}
    client.store.add("t", "AAA at BBB", "source.mp4", 30, test=True)
    assert client.get("/api/games/t/candidates").status_code == 409  # not analyzed yet
    client.store.finish("t", [play, wrong], [worker.Path("0.mp4"), worker.Path("1.mp4")])
    labels = tmp_path / "ai.json"
    labels.write_text(
        '{"first": {"AAA at BBB": [{"play": "handoff", "team": 0, "moment": 10.0, "unsure": false},'
        ' {"play": "pick_and_roll", "team": 1, "moment": 29.0, "unsure": true}]}}'
    )
    monkeypatch.setattr("tactics.api.main.AI_LABELS", labels)
    found = client.get("/api/games/t/candidates").json()
    # the handoff both saw is asked once; the app's isolation and the AI's pick and roll once each
    assert [(c["play"], c["team"]) for c in found] == [("handoff", 0), ("isolation", 0), ("pick_and_roll", 1)]
    assert all(set(c) == {"play", "team", "start", "end"} for c in found) and found[-1]["end"] == 30

    # yes to the handoff, no to the isolation, yes to the pick and roll the app missed
    for c in (found[0], found[2]):
        assert client.post("/api/games/t/labels", json=c).status_code == 201
    verdicts = {r["play"]: r["verdict"] for r in client.post("/api/games/t/labeled").json()["review"]}
    assert verdicts == {"handoff": "found", "isolation": "false", "pick_and_roll": "missed"}
    assert client.get("/api/games/t/candidates").status_code == 409  # finished

    monkeypatch.setattr("tactics.api.main.AI_LABELS", tmp_path / "missing.json")
    client.store.add("u", "Mine", "source.mp4", 30, test=True)
    client.store.finish("u", [play], [worker.Path("0.mp4")])
    assert [c["play"] for c in client.get("/api/games/u/candidates").json()] == ["handoff"]
