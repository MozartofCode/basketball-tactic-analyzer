"""Pack the example and accuracy-test videos' plays into library/, which the online copy serves.

It holds a database without your own uploads or training videos, the shirt pictures, and every clip
at a size that loads quickly online. The full videos stay out. Safe to run again: clips that are
already packed are left alone.
"""

import os
import shutil
import sqlite3
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tactics.api.db import Store

HOME, LIBRARY = Path("data/games"), Path("library")


def copy_database(source: Path, target: Path) -> None:
    target.unlink(missing_ok=True)
    with sqlite3.connect(f"file:{source}?mode=ro", uri=True) as old, sqlite3.connect(target) as new:
        old.backup(new)
    store = Store(target.parent)
    with store._open() as db:
        db.execute("DELETE FROM games WHERE train OR NOT (example OR test) OR status != 'done'")
        db.execute("DELETE FROM cards")
        db.execute("UPDATE plays SET note = ''")  # a coach's notes are private
        plays = [row["id"] for row in db.execute("SELECT id FROM plays")]
    for play in plays:
        store.share(play)  # the online copy is read only, so every card is made here
    with sqlite3.connect(target) as db:
        db.execute("PRAGMA journal_mode = DELETE")  # one file, without the -wal and -shm beside it
    with sqlite3.connect(target) as db:
        db.execute("VACUUM")


def shrink(clip: Path, target: Path) -> None:
    if target.exists() and target.stat().st_mtime >= clip.stat().st_mtime:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".part.mp4")
    command = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(clip), "-c:v", "libx264"]
    command += ["-preset", "medium", "-crf", "28", "-threads", "2", "-pix_fmt", "yuv420p"]
    command += ["-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", str(part)]
    subprocess.run(command, check=True)
    part.replace(target)


def main() -> None:
    LIBRARY.mkdir(exist_ok=True)
    copy_database(HOME / "app.db", LIBRARY / "app.db")
    with sqlite3.connect(LIBRARY / "app.db") as db:
        games = {row[0] for row in db.execute("SELECT id FROM games")}
        clips = [Path(game, "clips", clip) for game, clip in db.execute("SELECT game, clip FROM plays")]
    for folder in LIBRARY.iterdir():
        if folder.is_dir() and folder.name not in games:
            shutil.rmtree(folder)
    for game in games:
        (LIBRARY / game).mkdir(exist_ok=True)
        for shirt in (HOME / game).glob("jersey*.jpg"):
            shutil.copy2(shirt, LIBRARY / game / shirt.name)
    with ThreadPoolExecutor(max(1, (os.cpu_count() or 4) // 4)) as pool:
        list(pool.map(lambda clip: shrink(HOME / clip, LIBRARY / clip), clips))
    size = sum(f.stat().st_size for f in LIBRARY.rglob("*") if f.is_file())
    print(f"{len(games)} videos, {len(clips)} clips, {size / 1e6:.0f} MB in {LIBRARY}/")


if __name__ == "__main__":
    main()
