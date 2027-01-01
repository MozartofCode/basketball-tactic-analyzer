"""Uploaded videos and their plays, in one SQLite file next to the video folders."""

import json
import secrets
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, source TEXT NOT NULL, seconds REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',  -- queued, running, done or failed
    stage TEXT NOT NULL DEFAULT '', progress REAL NOT NULL DEFAULT 0, error TEXT,
    team_a TEXT NOT NULL DEFAULT 'Team 1', team_b TEXT NOT NULL DEFAULT 'Team 2',
    created REAL NOT NULL,
    test INTEGER NOT NULL DEFAULT 0,  -- part of the accuracy test
    labeled INTEGER NOT NULL DEFAULT 0,  -- a person has marked every play
    train INTEGER NOT NULL DEFAULT 0,  -- labeled to retrain the play model, never to test it
    example INTEGER NOT NULL DEFAULT 0,  -- shown in the team examples
    away TEXT NOT NULL DEFAULT '', home TEXT NOT NULL DEFAULT '',  -- NBA team codes, if known
    team0 TEXT NOT NULL DEFAULT ''  -- which of the two the app tracks as its first team
);
CREATE TABLE IF NOT EXISTS plays (
    id INTEGER PRIMARY KEY, game TEXT NOT NULL REFERENCES games(id) ON DELETE CASCADE,
    play TEXT NOT NULL, team INTEGER NOT NULL, start REAL NOT NULL, end REAL NOT NULL,
    confidence REAL NOT NULL, diagram TEXT NOT NULL, clip TEXT NOT NULL,
    -- what a coach adds in the report; empty until they do
    outcome TEXT NOT NULL DEFAULT '', coverage TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '', starred INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS labels (
    id INTEGER PRIMARY KEY, game TEXT NOT NULL REFERENCES games(id) ON DELETE CASCADE,
    play TEXT NOT NULL, team INTEGER NOT NULL, start REAL NOT NULL, end REAL NOT NULL,
    unsure INTEGER NOT NULL
);
-- A play someone chose to share: a copy of its drawing, kept after the video is deleted.
CREATE TABLE IF NOT EXISTS cards (
    id TEXT PRIMARY KEY, source INTEGER NOT NULL UNIQUE,  -- the play it was copied from
    play TEXT NOT NULL, team INTEGER NOT NULL, team_name TEXT NOT NULL, game_name TEXT NOT NULL,
    start REAL NOT NULL, diagram TEXT NOT NULL, created REAL NOT NULL
);
-- A coach's starred plays and notes on one link for the team. Kept after the video is deleted.
CREATE TABLE IF NOT EXISTS playbooks (
    id TEXT PRIMARY KEY, key TEXT NOT NULL,  -- the key lets the coach read the replies
    game TEXT NOT NULL UNIQUE, title TEXT NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS pages (
    id INTEGER PRIMARY KEY, playbook TEXT NOT NULL REFERENCES playbooks(id) ON DELETE CASCADE,
    source INTEGER NOT NULL,  -- the play it was copied from
    play TEXT NOT NULL, team INTEGER NOT NULL, team_name TEXT NOT NULL, start REAL NOT NULL,
    diagram TEXT NOT NULL, note TEXT NOT NULL, UNIQUE (playbook, source)
);
-- What players send back: that they opened it, "got it" on a play, or a question about one.
CREATE TABLE IF NOT EXISTS replies (
    id INTEGER PRIMARY KEY, playbook TEXT NOT NULL REFERENCES playbooks(id) ON DELETE CASCADE,
    page INTEGER REFERENCES pages(id) ON DELETE CASCADE, name TEXT NOT NULL, kind TEXT NOT NULL,
    text TEXT NOT NULL DEFAULT '', created REAL NOT NULL
);
"""
MAX_REPLIES = 500  # for one playbook, so a public link can't be used to fill the disk


class Store:
    def __init__(self, home: Path):
        self.home = Path(home)
        self.home.mkdir(parents=True, exist_ok=True)
        with self._open() as db:
            db.execute("PRAGMA journal_mode = WAL")  # the server reads while the worker writes
            db.executescript(SCHEMA)
            known = {row["name"] for row in db.execute("PRAGMA table_info(games)")}
            for column in ("test", "labeled", "train", "example"):  # databases from before labeling
                if column not in known:
                    db.execute(f"ALTER TABLE games ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0")
            for column in ("away", "home", "team0"):
                if column not in known:
                    db.execute(f"ALTER TABLE games ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
            known = {row["name"] for row in db.execute("PRAGMA table_info(plays)")}
            for column in ("outcome", "coverage", "note"):  # databases from before the report
                if column not in known:
                    db.execute(f"ALTER TABLE plays ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
            if "starred" not in known:
                db.execute("ALTER TABLE plays ADD COLUMN starred INTEGER NOT NULL DEFAULT 0")

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.home / "app.db", timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def new_id() -> str:
        return uuid.uuid4().hex

    def folder(self, game: str) -> Path:
        return self.home / game

    def add(
        self, game: str, name: str, source: str, seconds: float, test: bool = False,
        train: bool = False, example: bool = False, away: str = "", home: str = "",
    ) -> None:  # fmt: skip
        """Training games arrive already tracked, so the worker has nothing to do."""
        with self._open() as db:
            db.execute(
                "INSERT INTO games (id, name, source, seconds, created, test, train, example,"
                " away, home, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    game,
                    name,
                    source,
                    seconds,
                    time.time(),
                    test,
                    train,
                    example,
                    away,
                    home,
                    "done" if train else "queued",
                ),
            )

    def games(self, test: bool = False) -> list[dict]:
        with self._open() as db:
            rows = db.execute(
                "SELECT g.*, (SELECT COUNT(*) FROM plays WHERE game = g.id) AS play_count"
                " FROM games g WHERE test = ? AND NOT train ORDER BY created DESC",
                (test,),
            )
            return [dict(r) for r in rows]

    def examples(self) -> list[dict]:
        """Example games with the plays found in each, for the team pages."""
        with self._open() as db:
            games = [dict(r) for r in db.execute("SELECT * FROM games WHERE example ORDER BY name")]
            plays = db.execute(
                "SELECT id, game, play, team, start, diagram FROM plays"
                " WHERE game IN (SELECT id FROM games WHERE example) ORDER BY start"
            )
            found: dict[str, list[dict]] = {}
            for p in plays:
                found.setdefault(p["game"], []).append(
                    {**dict(p), "diagram": json.loads(p["diagram"])}
                )
            return [{**g, "plays": found.get(g["id"], [])} for g in games]

    def training_games(self) -> list[dict]:
        with self._open() as db:
            rows = db.execute(
                "SELECT g.*, (SELECT COUNT(*) FROM labels WHERE game = g.id) AS label_count"
                " FROM games g WHERE train ORDER BY name"
            )
            return [dict(r) for r in rows]

    def training_labels(self) -> dict[str, list[dict]]:
        """The plays in every training game a person has finished. The team is not asked for."""
        kept = ("play", "start", "end", "unsure")
        return {
            g["id"]: [{k: r[k] for k in kept} | {"unsure": bool(r["unsure"])}
                      for r in self.game(g["id"])["labels"]]
            for g in self.training_games() if g["labeled"]
        }  # fmt: skip

    def game(self, game: str) -> dict | None:
        with self._open() as db:
            row = db.execute("SELECT * FROM games WHERE id = ?", (game,)).fetchone()
            if row is None:
                return None
            plays = db.execute("SELECT * FROM plays WHERE game = ? ORDER BY start", (game,))
            found = [{**dict(p), "diagram": json.loads(p["diagram"])} for p in plays]
            labels = db.execute("SELECT * FROM labels WHERE game = ? ORDER BY start", (game,))
            return {**dict(row), "plays": found, "labels": [dict(r) for r in labels]}

    def add_label(self, game: str, play: str, team: int, start: float, end: float, unsure: bool):
        """None when a test video is already finished or the video is not meant for labeling."""
        with self._open() as db:
            done = db.execute(
                "INSERT INTO labels (game, play, team, start, end, unsure)"
                " SELECT id, ?, ?, ?, ?, ? FROM games"
                " WHERE id = ? AND (train OR (test AND NOT labeled))",
                (play, team, start, end, unsure, game),
            )
            return done.lastrowid if done.rowcount == 1 else None

    def delete_label(self, label: int) -> bool:
        with self._open() as db:
            done = db.execute(
                "DELETE FROM labels WHERE id = ?"
                " AND game IN (SELECT id FROM games WHERE train OR NOT labeled)",
                (label,),
            )
            return done.rowcount == 1

    def play(self, play: int) -> dict | None:
        with self._open() as db:
            row = db.execute("SELECT * FROM plays WHERE id = ?", (play,)).fetchone()
            return dict(row) if row else None

    def tag(self, play: int, **values) -> dict | None:
        """Save a coach's tags on a play. Column names come from code, never from users."""
        columns = ", ".join(f"{name} = ?" for name in values)
        with self._open() as db:
            if values:
                db.execute(f"UPDATE plays SET {columns} WHERE id = ?", (*values.values(), play))
            row = db.execute("SELECT * FROM plays WHERE id = ?", (play,)).fetchone()
            return {**dict(row), "diagram": json.loads(row["diagram"])} if row else None

    def share(self, play: int) -> str | None:
        """The id of the play's card, made on the first call. None when the play is gone."""
        with self._open() as db:
            db.execute(
                "INSERT OR IGNORE INTO cards (id, source, play, team, team_name, game_name, start,"
                " diagram, created) SELECT ?, p.id, p.play, p.team,"
                " CASE p.team WHEN 0 THEN g.team_a ELSE g.team_b END, g.name, p.start, p.diagram, ?"
                " FROM plays p JOIN games g ON g.id = p.game"
                " WHERE p.id = ? AND NOT (g.test AND NOT g.labeled)",
                (secrets.token_urlsafe(8), time.time(), play),
            )
            row = db.execute("SELECT id FROM cards WHERE source = ?", (play,)).fetchone()
            return row["id"] if row else None

    def card(self, card: str) -> dict | None:
        with self._open() as db:
            row = db.execute(
                "SELECT id, play, team, team_name, game_name, start, diagram FROM cards"
                " WHERE id = ?", (card,),
            ).fetchone()  # fmt: skip
            return {**dict(row), "diagram": json.loads(row["diagram"])} if row else None

    def publish(self, game: dict) -> dict:
        """Copy the game's starred plays into its playbook, making it on the first call.

        Publishing again updates the same link: notes change, unstarred plays leave with their
        replies, and the replies to plays that stay are kept.
        """
        plays = [p for p in game["plays"] if p["starred"]]
        names = (game["team_a"], game["team_b"])
        with self._open() as db:
            db.execute(
                "INSERT OR IGNORE INTO playbooks (id, key, game, title, created)"
                " VALUES (?, ?, ?, ?, ?)",
                (secrets.token_urlsafe(8), secrets.token_urlsafe(16), game["id"], game["name"],
                 time.time()),
            )  # fmt: skip
            db.execute("UPDATE playbooks SET title = ? WHERE game = ?", (game["name"], game["id"]))
            book = db.execute(
                "SELECT id, key FROM playbooks WHERE game = ?", (game["id"],)
            ).fetchone()
            kept = ", ".join("?" * len(plays))
            db.execute(
                f"DELETE FROM pages WHERE playbook = ? AND source NOT IN ({kept})",
                (book["id"], *(p["id"] for p in plays)),
            )
            db.executemany(
                "INSERT INTO pages (playbook, source, play, team, team_name, start, diagram, note)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (playbook, source) DO UPDATE SET"
                " note = excluded.note, team_name = excluded.team_name",
                [
                    (book["id"], p["id"], p["play"], p["team"], names[p["team"]], p["start"],
                     json.dumps(p["diagram"]), p["note"])
                    for p in plays
                ],
            )  # fmt: skip
            return dict(book)

    def playbook_of(self, game: str) -> dict | None:
        """The link and the coach's key of a game's playbook, if it has been shared."""
        with self._open() as db:
            row = db.execute("SELECT id, key FROM playbooks WHERE game = ?", (game,)).fetchone()
            return dict(row) if row else None

    def playbook(self, playbook: str) -> dict | None:
        """A playbook with its pages in game order and every reply, oldest first."""
        with self._open() as db:
            row = db.execute("SELECT * FROM playbooks WHERE id = ?", (playbook,)).fetchone()
            if row is None:
                return None
            pages = db.execute(
                "SELECT id, play, team, team_name, start, diagram, note FROM pages"
                " WHERE playbook = ? ORDER BY start", (playbook,),
            )  # fmt: skip
            replies = db.execute(
                "SELECT id, page, name, kind, text, created FROM replies"
                " WHERE playbook = ? ORDER BY id", (playbook,),
            )  # fmt: skip
            return {
                **dict(row),
                "pages": [{**dict(p), "diagram": json.loads(p["diagram"])} for p in pages],
                "replies": [dict(r) for r in replies],
            }

    def reply(self, playbook: str, page: int | None, name: str, kind: str, text: str) -> bool:
        """False when the page isn't in this playbook or the playbook is full.

        A person opens a playbook once and gets a play once, so repeats are not saved again.
        """
        with self._open() as db:
            if (
                page is not None
                and not db.execute(
                    "SELECT 1 FROM pages WHERE id = ? AND playbook = ?", (page, playbook)
                ).fetchone()
            ):
                return False
            if kind != "question" and db.execute(
                "SELECT 1 FROM replies WHERE playbook = ? AND page IS ? AND kind = ?"
                " AND name = ? COLLATE NOCASE", (playbook, page, kind, name),
            ).fetchone():  # fmt: skip
                return True
            count = db.execute(
                "SELECT COUNT(*) FROM replies WHERE playbook = ?", (playbook,)
            ).fetchone()[0]
            if count >= MAX_REPLIES:
                return False
            db.execute(
                "INSERT INTO replies (playbook, page, name, kind, text, created)"
                " VALUES (?, ?, ?, ?, ?, ?)", (playbook, page, name, kind, text, time.time()),
            )  # fmt: skip
            return True

    def update(self, game: str, **values) -> bool:
        """False when the game has been deleted. Column names come from code, never from users."""
        columns = ", ".join(f"{name} = ?" for name in values)
        with self._open() as db:
            done = db.execute(f"UPDATE games SET {columns} WHERE id = ?", (*values.values(), game))
            return done.rowcount == 1

    def delete(self, game: str) -> bool:
        with self._open() as db:
            return db.execute("DELETE FROM games WHERE id = ?", (game,)).rowcount == 1

    def expired(self, before: float) -> list[str]:
        """Uploads older than `before`. Examples and labeled games are kept."""
        with self._open() as db:
            rows = db.execute(
                "SELECT id FROM games WHERE created < ? AND status != 'running'"
                " AND NOT example AND NOT test AND NOT train",
                (before,),
            )
            return [r["id"] for r in rows]

    def claim(self) -> dict | None:
        """The oldest waiting game, now marked as running."""
        with self._open() as db:
            row = db.execute(
                "UPDATE games SET status = 'running' WHERE id ="
                " (SELECT id FROM games WHERE status = 'queued' ORDER BY test, created LIMIT 1)"
                " RETURNING *"
            ).fetchall()
            return dict(row[0]) if row else None

    def finish(self, game: str, plays: list[dict], clips: list[Path]) -> bool:
        with self._open() as db:
            done = db.execute(
                "UPDATE games SET status = 'done', progress = 1 WHERE id = ?", (game,)
            )
            if done.rowcount == 0:
                return False
            db.executemany(
                "INSERT INTO plays (game, play, team, start, end, confidence, diagram, clip)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (game, p["play"], p["team"], p["start"], p["end"], p["confidence"],
                     json.dumps(p["diagram"]), clip.name)
                    for p, clip in zip(plays, clips, strict=True)
                ],
            )  # fmt: skip
            return True

    def change_running(self, status: str, error: str | None = None) -> None:
        """What to do with work that was cut off by a restart or a crash."""
        with self._open() as db:
            db.execute(
                "UPDATE games SET status = ?, error = ?, progress = 0 WHERE status = 'running'",
                (status, error),
            )
