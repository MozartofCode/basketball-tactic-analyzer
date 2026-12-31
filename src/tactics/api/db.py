"""Uploaded videos and their plays, in one SQLite file next to the video folders."""

import json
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
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS plays (
    id INTEGER PRIMARY KEY, game TEXT NOT NULL REFERENCES games(id) ON DELETE CASCADE,
    play TEXT NOT NULL, team INTEGER NOT NULL, start REAL NOT NULL, end REAL NOT NULL,
    confidence REAL NOT NULL, diagram TEXT NOT NULL, clip TEXT NOT NULL
);
"""


class Store:
    def __init__(self, home: Path):
        self.home = Path(home)
        self.home.mkdir(parents=True, exist_ok=True)
        with self._open() as db:
            db.execute("PRAGMA journal_mode = WAL")  # the server reads while the worker writes
            db.executescript(SCHEMA)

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

    def add(self, game: str, name: str, source: str, seconds: float) -> None:
        with self._open() as db:
            db.execute(
                "INSERT INTO games (id, name, source, seconds, created) VALUES (?, ?, ?, ?, ?)",
                (game, name, source, seconds, time.time()),
            )

    def games(self) -> list[dict]:
        with self._open() as db:
            rows = db.execute(
                "SELECT g.*, (SELECT COUNT(*) FROM plays WHERE game = g.id) AS play_count"
                " FROM games g ORDER BY created DESC"
            )
            return [dict(r) for r in rows]

    def game(self, game: str) -> dict | None:
        with self._open() as db:
            row = db.execute("SELECT * FROM games WHERE id = ?", (game,)).fetchone()
            if row is None:
                return None
            plays = db.execute("SELECT * FROM plays WHERE game = ? ORDER BY start", (game,))
            found = [{**dict(p), "diagram": json.loads(p["diagram"])} for p in plays]
            return {**dict(row), "plays": found}

    def play(self, play: int) -> dict | None:
        with self._open() as db:
            row = db.execute("SELECT * FROM plays WHERE id = ?", (play,)).fetchone()
            return dict(row) if row else None

    def update(self, game: str, **values) -> bool:
        """False when the game has been deleted. Column names come from code, never from users."""
        columns = ", ".join(f"{name} = ?" for name in values)
        with self._open() as db:
            done = db.execute(f"UPDATE games SET {columns} WHERE id = ?", (*values.values(), game))
            return done.rowcount == 1

    def delete(self, game: str) -> bool:
        with self._open() as db:
            return db.execute("DELETE FROM games WHERE id = ?", (game,)).rowcount == 1

    def claim(self) -> dict | None:
        """The oldest waiting game, now marked as running."""
        with self._open() as db:
            row = db.execute(
                "UPDATE games SET status = 'running' WHERE id ="
                " (SELECT id FROM games WHERE status = 'queued' ORDER BY created LIMIT 1)"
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
