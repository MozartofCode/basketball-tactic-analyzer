"""Analyzes one uploaded video at a time, in its own process so the website stays responsive."""

import logging
import os
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import cv2

from tactics.api.db import Store
from tactics.perception.pipeline import VideoError

FOLDER = Path(__file__).parents[3] / "models"
MODELS = {name: FOLDER / name for name in ("players.pth", "court.pt", "plays.pt")}
log = logging.getLogger("tactics.worker")


class Deleted(Exception):
    """The user deleted the video while it was being analyzed."""


def load_models() -> tuple[Callable, Callable, Callable]:
    from tactics.perception.detect import CourtDetector, ObjectDetector
    from tactics.plays.model import PlayModel

    return (
        ObjectDetector(MODELS["players.pth"]),
        CourtDetector(MODELS["court.pt"]),
        PlayModel(MODELS["plays.pt"]),
    )


def make_watchable(source: Path, folder: Path) -> None:
    """Browsers cannot play every upload, so write watch.mp4 when the original needs it."""
    probe = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-of", "csv=p=0"]
    probe += ["-show_entries", "stream=codec_name,pix_fmt", str(source)]
    kind = subprocess.run(probe, capture_output=True, text=True, check=True).stdout.strip()
    playable = kind == "h264,yuv420p"
    if playable and source.suffix in (".mp4", ".m4v"):
        return
    video = ["copy"] if playable else ["libx264", "-crf", "20", "-pix_fmt", "yuv420p"]
    command = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(source), "-map", "0:v:0"]
    command += ["-map", "0:a?", "-c:v", *video, "-c:a", "aac", "-movflags", "+faststart"]
    subprocess.run([*command, str(folder / "watch.mp4")], check=True)


def process(store: Store, game: dict, models: tuple[Callable, Callable, Callable]) -> None:
    from tactics.perception.highlight import write_highlights
    from tactics.perception.pipeline import analyze
    from tactics.plays.playbook import playbook

    folder = store.folder(game["id"])
    source = folder / game["source"]

    def report(stage: str, progress: float) -> None:
        if not store.update(game["id"], stage=stage, progress=round(progress, 3)):
            raise Deleted

    objects, court, recognize = models
    try:
        report("Finding camera cuts", 0)
        result = analyze(
            source, objects, court,
            progress=lambda p: report("Following the players", 0.05 + 0.7 * p),
        )  # fmt: skip
        report("Recognizing plays", 0.76)
        plays = playbook(result.tracks, recognize)
        for team, crop in result.jerseys.items():
            cv2.imwrite(str(folder / f"jersey{team}.jpg"), cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
        result.tracks.save(folder / "tracks.npz")  # lets a later model be scored without the video
        if game["test"]:
            make_watchable(source, folder)
        clips = write_highlights(
            source, result, plays, folder / "clips",
            progress=lambda p: report("Cutting clips", 0.8 + 0.2 * p),
        )  # fmt: skip
        kept = [(play, clip) for play, clip in zip(plays, clips, strict=True) if clip]
        if not store.finish(game["id"], [p for p, _ in kept], [c for _, c in kept]):
            raise Deleted
    except Deleted:
        shutil.rmtree(folder, ignore_errors=True)
    except VideoError as error:
        store.update(game["id"], status="failed", error=str(error))
    except Exception:
        log.exception("Analysis of %s failed", game["id"])
        store.update(
            game["id"], status="failed",
            error="The analysis stopped because of an unexpected problem. "
                  "The terminal running the app shows the details.",
        )  # fmt: skip


def run(home: Path) -> None:
    parent, store, models = os.getppid(), Store(home), None
    while os.getppid() == parent:  # stop when the server is gone
        game = store.claim()
        if game is None:
            time.sleep(0.5)
            continue
        if models is None:
            store.update(game["id"], stage="Loading the models")
            models = load_models()
        process(store, game, models)
