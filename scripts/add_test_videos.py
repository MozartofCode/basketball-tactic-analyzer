"""Queue unseen BARD games for labeling in the app: one stitched video per game.

Needs `scripts/download_datasets.py --clips`. Run the app to analyze them, then open Accuracy.
"""

import argparse
import shutil
import subprocess
from pathlib import Path

from tactics.api.db import Store
from tactics.perception.pipeline import video_info

CLIPS = Path("data/bard")
# Clips from these games were watched or measured while the pipeline was being fixed, so scores on
# them would look better than they should.
USED = ["bkn-vs-det", "cle-vs-chi", "den-vs-bos", "det-vs-lac", "det-vs-por", "gsw-vs-nyk", "lac-vs-dal", "mia-vs-det", "mil-vs-chi", "min-vs-sas", "nyk-vs-mia", "nyk-vs-orl", "okc-vs-mia", "phi-vs-uta", "por-vs-phx", "sas-vs-sac", "uta-vs-tor", "was-vs-cha"]


def title(folder: Path) -> str:
    away, _, home = folder.name.split("-")[:3]
    return f"{away.upper()} at {home.upper()}"


def stitch(folder: Path, target: Path) -> None:
    """Join a game's clips into one 720p video."""
    clips = sorted(folder.glob("*.mp4"), key=lambda p: int(p.stem))
    inputs = [part for clip in clips for part in ("-i", str(clip))]
    joined = "".join(
        f"[{i}:v]scale=1280:720,fps=60,setsar=1[v{i}];" for i in range(len(clips))
    ) + "".join(f"[v{i}]" for i in range(len(clips)))
    command = ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex"]
    command += [f"{joined}concat=n={len(clips)}:v=1[out]", "-map", "[out]", "-c:v", "libx264"]
    command += ["-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-g", "30"]
    subprocess.run([*command, "-movflags", "+faststart", str(target)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=int, default=20)
    args = parser.parse_args()
    store = Store(Path("data/games"))
    taken = {g["name"] for g in store.games(test=True)}
    unseen = [
        f for f in sorted(CLIPS.glob("*-vs-*"))
        if "-".join(f.name.split("-")[:3]) not in USED and title(f) not in taken
    ]  # fmt: skip
    for folder in unseen[: args.games]:
        game = store.new_id()
        target = store.folder(game) / "source.mp4"
        target.parent.mkdir()
        try:
            stitch(folder, target)
            fps, frames = video_info(target)
        except BaseException:
            shutil.rmtree(target.parent)
            raise
        store.add(game, title(folder), target.name, frames / fps, test=True)
        print(f"{title(folder)}: {frames / fps:.0f} s", flush=True)


if __name__ == "__main__":
    main()
