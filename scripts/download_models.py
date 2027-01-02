"""Fetch the three trained models the app needs, so it can run without training anything.

They are published with the project's releases on GitHub. Each file is checked against the
fingerprint below before it is kept, because a model file can run code when it is loaded.
Safe to run again: files that are already here and correct are left alone.
"""

import hashlib
import sys
from pathlib import Path

import requests

RELEASE = "https://github.com/MozartofCode/basketball-tactic-analyzer/releases/download/models-v1"
MODELS = {
    "players.pth": "cafa62c1f8d19015ca3148183202a62d7b0fec4b27e030d95f8b3943c72e0401",
    "court.pt": "c2b16f26e670d7a8e0c216239a5f9058e191c1b8848273adaa2b910e06b2db80",
    "plays.pt": "503e8b3d549b0bbfe90eb5c1e166ab62147131e9d6d236fa9b1d72debeb6f5e5",
}


def fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(name: str, expected: str, folder: Path) -> None:
    target = folder / name
    if target.exists() and fingerprint(target) == expected:
        print(f"{name}: already here")
        return
    part = target.with_name(target.name + ".part")
    with requests.get(f"{RELEASE}/{name}", stream=True, timeout=60) as response:
        response.raise_for_status()
        with part.open("wb") as file:
            for block in response.iter_content(1 << 20):
                file.write(block)
    if fingerprint(part) != expected:
        part.unlink()
        sys.exit(f"{name} is not the file that was published. Nothing was kept; try again.")
    part.replace(target)
    print(f"{name}: downloaded, {target.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    folder = Path("models")
    folder.mkdir(exist_ok=True)
    for name, expected in MODELS.items():
        fetch(name, expected, folder)
