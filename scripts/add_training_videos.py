"""Put the games from scripts/prepare_broadcast.py on the app's training page, ready to label.

Safe to run again: games already there keep their labels.
"""

import os
from pathlib import Path

from add_test_videos import title

from tactics.api.db import Store
from tactics.perception.pipeline import video_info

BROADCAST = Path("data/broadcast")


def main():
    store = Store(Path("data/games"))
    known = {g["id"] for g in store.training_games()}
    folders = [p.parent for p in sorted(BROADCAST.glob("*/tracks.npz"))]
    for folder in folders:
        if folder.name in known:
            continue
        target = store.folder(folder.name) / "source.mp4"
        target.parent.mkdir(exist_ok=True)
        if not target.exists():
            os.link(folder / "video.mp4", target)  # the same file, not a second copy
        fps, frames = video_info(target)
        store.add(folder.name, title(folder), target.name, frames / fps, train=True)
    print(f"{len(store.training_games())} training videos: http://localhost:8000/#/training")


if __name__ == "__main__":
    main()
