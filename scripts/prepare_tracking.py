"""Download the public 2015-16 tracking logs and convert them to 10 samples per second."""

import subprocess
import sys
import urllib.parse
from multiprocessing import Pool
from pathlib import Path

import requests

from tactics.tracking.sportvu import convert, read_game, save_game

REPO = "sealneaward/nba-movement-data"
RAW, OUT = Path("data/sportvu/raw"), Path("data/sportvu/games")


def handle(name: str) -> str | None:
    target = OUT / f"{name.removesuffix('.7z')}.npz"
    if target.exists():
        return None
    archive = RAW / name
    try:
        if not archive.exists():
            url = f"https://raw.githubusercontent.com/{REPO}/master/data/{urllib.parse.quote(name)}"
            response = requests.get(url, timeout=120)
            response.raise_for_status()
            archive.write_bytes(response.content)
        segments = convert(read_game(archive))
        if not segments:
            return f"{name}: no usable tracking"
        save_game(segments, target)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        return f"{name}: {type(error).__name__} {error}"
    return None


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    RAW.mkdir(parents=True, exist_ok=True)
    listing = requests.get(
        f"https://api.github.com/repos/{REPO}/git/trees/master?recursive=1", timeout=60
    )
    listing.raise_for_status()
    names = [Path(f["path"]).name for f in listing.json()["tree"] if f["path"].endswith(".7z")]
    # Each parsed game needs over a gigabyte, so keep the number of workers small.
    with Pool(4, maxtasksperchild=8) as pool:
        problems = [p for p in pool.imap_unordered(handle, names[:limit]) if p]
    print(len(list(OUT.glob("*.npz"))), "games ready")
    print("\n".join(problems))


if __name__ == "__main__":
    main()
