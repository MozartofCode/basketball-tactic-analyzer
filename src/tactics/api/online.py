"""Uploads for the copy of the app that runs on Vercel.

Nothing on that computer lasts: a request ends after five minutes and its disk is thrown away. So
everything about an uploaded video lives in a file store, and the analysis is done in rounds. Each
round follows the players for a few minutes, saves what it saw, and the next round carries on from
there, maybe on another computer. The result is the same as in one go.

The files of a video are written once and never changed, except game.json when a team is renamed
or a note is added, because the store may hand out an old copy for a minute after a change.
"""

import contextvars
import io
import json
import queue
import re
import secrets
import shutil
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np
import supervision as sv

from tactics.perception import pipeline
from tactics.perception.detect import Objects

PART_BYTES = 4_000_000  # Vercel refuses a request over 4.5 MB, so a video arrives in parts
MAX_BYTES, MAX_SECONDS = 150_000_000, 60
KEEP_SECONDS = 24 * 3600
BATCH = 2  # frames in memory at once; a 4K frame takes 25 MB, several times over
ROUND_SECONDS = 180  # Vercel stops a request at 300; this leaves room to load and to save
# The free plan includes four hours of processor time a month for the whole website. Uploads stop
# before it runs out, because after that the website would stop as well.
MONTH_SECONDS = 2.75 * 3600
COST = 17  # processor seconds for one second of video, a little over what was measured


class Refused(Exception):
    """An upload that can't be taken. The message is for the visitor."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class Files(Protocol):
    def put(self, path: str, body: bytes) -> None: ...
    def get(self, path: str) -> bytes | None: ...
    def find(self, prefix: str) -> dict[str, float]: ...  # path -> when it was written
    def delete(self, paths: list[str]) -> None: ...


class BlobFiles:
    """Vercel Blob, in a private store connected to the project."""

    def put(self, path: str, body: bytes) -> None:
        from vercel.blob import sync as blob

        blob.put_blob(path, body, access="private", allow_overwrite=True, cache_control_max_age=60)

    def get(self, path: str) -> bytes | None:
        from vercel.blob import sync as blob

        try:
            return blob.get_blob(path, access="private").body
        except blob.BlobNotFoundError:
            return None

    def find(self, prefix: str) -> dict[str, float]:
        from vercel.blob import sync as blob

        return {b.pathname: b.uploaded_at.timestamp() for b in blob.query_blobs(prefix=prefix)}

    def delete(self, paths: list[str]) -> None:
        from vercel.blob import sync as blob

        for i in range(0, len(paths), 1000):
            blob.delete_blob(paths[i : i + 1000])


class Seen:
    """What the two detectors found in the frames so far, as a file without any code in it."""

    def __init__(self):
        self.objects: list[Objects] = []
        self.court: list[tuple[np.ndarray, np.ndarray]] = []

    def pack(self) -> bytes:
        players = [o.players for o in self.objects]
        out = io.BytesIO()
        np.savez_compressed(
            out,
            count=[len(p) for p in players],
            box=np.concatenate([p.xyxy for p in players]),
            confidence=np.concatenate([p.confidence for p in players]),
            kind=np.concatenate([np.zeros(len(p), int) if p.class_id is None else p.class_id for p in players]),
            has_ball=np.concatenate([o.has_ball for o in self.objects]),
            ball=np.stack([np.full(4, np.nan) if o.ball is None else o.ball for o in self.objects]),
            points=np.stack([points for points, _ in self.court]),
            sure=np.stack([sure for _, sure in self.court]),
        )
        return out.getvalue()

    @classmethod
    def unpack(cls, data: bytes) -> "Seen":
        seen, f = cls(), np.load(io.BytesIO(data), allow_pickle=False)
        ends = np.cumsum(f["count"])
        box, confidence, kind, has_ball = f["box"], f["confidence"], f["kind"], f["has_ball"]
        for begin, end, ball in zip(ends - f["count"], ends, f["ball"], strict=True):
            players = sv.Detections(
                xyxy=box[begin:end], confidence=confidence[begin:end], class_id=kind[begin:end]
            )
            ball = None if np.isnan(ball[0]) else ball
            seen.objects.append(Objects(players, has_ball[begin:end].astype(bool), ball))
        seen.court = list(zip(f["points"], f["sure"], strict=True))
        return seen


def replay(answers: list) -> Callable:
    """Stands in for a detector that has already looked at every frame, in order."""
    left = iter(answers)
    return lambda frames: [next(left) for _ in frames]


class Uploads:
    def __init__(self, files: Files, scratch: Path, load_models: Callable):
        self.files, self.scratch, self.load_models = files, scratch, load_models
        self.models = None
        self.working = threading.Lock()  # memory allows one analysis at a time
        self.finished: dict[str, dict] = {}  # videos opened lately, to ask the store less

    # Adding a video

    def start(self, name: str, suffix: str, size: int) -> dict:
        if size > MAX_BYTES:
            raise Refused(413, "This file is over 150 MB. Trim it and try again.")
        self._check_month()
        self._clean()
        game = secrets.token_hex(16)
        about = {"name": name, "suffix": suffix, "parts": -(-size // PART_BYTES), "size": size,
                 "created": time.time()}  # fmt: skip
        self.files.put(f"games/{game}/about.json", json.dumps(about).encode())
        return {"id": game, "part_bytes": PART_BYTES}

    def add_part(self, game: str, number: int, body: bytes) -> None:
        about = self._about(game)
        if about is None or not 0 <= number < about["parts"] or len(body) > PART_BYTES:
            raise Refused(400, "This part doesn't belong to the upload. Add the video again.")
        self.files.put(f"games/{game}/part-{number:03d}", body)

    def _check_month(self) -> None:
        month = time.strftime("%Y-%m", time.gmtime())
        used = sum(float(p.rsplit("_", 1)[1]) for p in self.files.find(f"usage/{month}/"))
        if used * COST > MONTH_SECONDS:
            raise Refused(
                429, "This free website has used up its video analysis for the month. You can still"
                " watch every example, or run the app on your own computer.",
            )  # fmt: skip

    def _clean(self) -> None:
        old = time.time() - KEEP_SECONDS
        gone = [path for path, written in self.files.find("games/").items() if written < old]
        if gone:
            self.files.delete(gone)

    # Reading it back

    def _about(self, game: str) -> dict | None:
        found = self.files.get(f"games/{game}/about.json") if _is_id(game) else None
        return json.loads(found) if found else None

    def read(self, game: str) -> dict | None:
        """The video as the website shows it, or None when it is gone."""
        found = self.finished.get(game)
        if found is None and _is_id(game):
            text = self.files.get(f"games/{game}/game.json")
            found = json.loads(text) if text else self._unfinished(game)
        if found is None or found["created"] < time.time() - KEEP_SECONDS:
            return None
        if found["status"] in ("done", "failed"):
            self.finished = dict([*self.finished.items(), (game, found)][-20:])
        return json.loads(json.dumps(found))

    def _unfinished(self, game: str) -> dict | None:
        about = self._about(game)
        return about and self._game(game, about, status="queued")

    @staticmethod
    def _game(game: str, about: dict, **values) -> dict:
        return {
            "id": game, "name": about["name"], "source": "", "seconds": 0.0, "status": "done",
            "stage": "", "progress": 0.0, "error": None, "team_a": "Team 1", "team_b": "Team 2",
            "created": about["created"], "test": 0, "labeled": 0, "train": 0, "example": 0,
            "away": "", "home": "", "team0": "", "plays": [], "labels": [],
        } | values  # fmt: skip

    def file(self, game: str, name: str) -> bytes | None:
        return self.files.get(f"games/{game}/{name}") if self.read(game) else None

    # Changing it

    def save(self, found: dict) -> None:
        self.files.put(f"games/{found['id']}/game.json", json.dumps(found).encode())
        self.finished.pop(found["id"], None)
        self.finished[found["id"]] = found

    def delete(self, game: str) -> None:
        self.files.delete(list(self.files.find(f"games/{game}/")))
        self.finished.pop(game, None)

    def share(self, found: dict, play: dict) -> str:
        """A card with the play's drawing, which stays when the video is deleted."""
        card = play.get("card") or secrets.token_urlsafe(8)
        if "card" not in play:
            about = {"id": card, "play": play["play"], "team": play["team"],
                     "team_name": found["team_b" if play["team"] else "team_a"],
                     "game_name": found["name"], "start": play["start"],
                     "diagram": play["diagram"]}  # fmt: skip
            self.files.put(f"cards/{card}.json", json.dumps(about).encode())
            play["card"] = card
            self.save(found)
        return card

    def card(self, card: str) -> dict | None:
        found = self.files.get(f"cards/{card}.json") if re.fullmatch(r"[\w-]{6,20}", card) else None
        return json.loads(found) if found else None

    # Analyzing it

    def work(self, game: str) -> Iterator[dict]:
        """Do one round, reporting as it goes. The last report says whether there is more to do.

        The work runs on its own, so a visitor who closes the page doesn't lose the round.
        """
        found = self.read(game)
        if found is None:
            yield {"status": "gone"}
            return
        if found["status"] in ("done", "failed"):
            yield {"status": found["status"]}
            return
        if not self.working.acquire(blocking=False):
            yield {"status": "waiting"}  # another video has this computer; ask again in a moment
            return
        reports: queue.SimpleQueue = queue.SimpleQueue()

        def run():
            folder, status = self.scratch / game, "stopped"
            try:
                self._round(game, folder, lambda p: reports.put({"status": "running", "progress": p}))
                status = (self.read(game) or {"status": "gone"})["status"]
            finally:
                shutil.rmtree(folder, ignore_errors=True)
                self.working.release()  # before the last report, which brings the next request
                reports.put({"status": "more" if status == "queued" else status})

        # The store signs in with the visitor's request, which a new thread doesn't know about.
        threading.Thread(target=contextvars.copy_context().run, args=(run,), daemon=True).start()
        last = {"status": "running", "progress": None}
        while last["status"] == "running":
            try:
                last = reports.get(timeout=5)
            except queue.Empty:
                pass  # say something anyway, so the connection isn't dropped as idle
            yield last

    def _round(self, game: str, folder: Path, report: Callable[[float], None]) -> None:
        begin, about = time.monotonic(), self._about(game)
        written = self.files.find(f"games/{game}/")
        rounds = sorted(p for p in written if "/seen-" in p)
        source = folder / f"source{about['suffix']}"
        try:
            self._join(game, about, written, source)
            fps, count = pipeline.video_info(source)
            seconds = max(count, 0) / fps
            if seconds > MAX_SECONDS + 1:
                raise pipeline.VideoError(
                    f"This video is over {MAX_SECONDS} seconds. Trim it and try again."
                )
            if not rounds:
                self._check_month()
                month = time.strftime("%Y-%m", time.gmtime())
                self.files.put(f"usage/{month}/{game}_{seconds:.0f}", b"-")
            if self.models is None:
                self.models = self.load_models()
            stride = max(1, round(fps / pipeline.ANALYSIS_FPS))
            frames = -(-count // stride)
            seen = Seen.unpack(self.files.get(rounds[-1])) if rounds else Seen()
            if not (rounds and rounds[-1].endswith("-all")):
                done = self._look(source, stride, seen, begin, lambda n: report(0.9 * n / max(frames, 1)))
                if seen.objects:
                    last = "-all" if done else ""
                    self.files.put(f"games/{game}/seen-{len(rounds):03d}{last}", seen.pack())
                if not done or time.monotonic() - begin > ROUND_SECONDS / 2:
                    return  # the clips get a round of their own when this one is well under way
            self._finish(game, about, source, seconds, seen, report)
        except pipeline.VideoError as error:
            self.save(self._game(game, about, status="failed", error=str(error)))
        except Refused as error:
            self.save(self._game(game, about, status="failed", error=str(error)))
        found = self.finished.get(game)
        if found:  # the video itself is no longer needed
            kept = [p for p in written if "/part-" in p or "/seen-" in p]
            self.files.delete(kept + [p for p in self.files.find(f"games/{game}/seen-") if p not in kept])

    def _join(self, game: str, about: dict, written: dict, source: Path) -> None:
        parts = [f"games/{game}/part-{n:03d}" for n in range(about["parts"])]
        if any(part not in written for part in parts):
            raise pipeline.VideoError("The upload was cut off. Add the video again.")
        source.parent.mkdir(parents=True, exist_ok=True)
        with source.open("wb") as file:
            for part in parts:
                file.write(self.files.get(part) or b"")
        if source.stat().st_size != about["size"]:
            raise pipeline.VideoError("The upload was cut off. Add the video again.")

    def _look(self, source: Path, stride: int, seen: Seen, begin: float, report: Callable) -> bool:
        """Run the detectors from where the last round stopped. True when no frames are left."""
        objects, court, _ = self.models
        known, at = len(seen.objects), 0
        for _, frames in pipeline.read_batches(source, stride, BATCH):
            new = frames[max(0, known - at) :]
            at += len(frames)
            if not new:
                continue
            if time.monotonic() - begin > ROUND_SECONDS and len(seen.objects) > known:
                return False
            seen.objects += objects([cv2.cvtColor(f, cv2.COLOR_BGR2RGB) for f in new])
            seen.court += court(new)
            report(len(seen.objects))
        return True

    def _finish(self, game: str, about: dict, source: Path, seconds: float, seen: Seen, report) -> None:
        from tactics.perception.highlight import write_highlights
        from tactics.plays.playbook import playbook

        result = pipeline.analyze(source, replay(seen.objects), replay(seen.court), batch=BATCH)
        report(0.92)
        plays = playbook(result.tracks, self.models[2])
        clips = write_highlights(
            source, result, plays, source.parent / "clips",
            progress=lambda p: report(0.92 + 0.07 * p), small=True,
        )  # fmt: skip
        for team, crop in result.jerseys.items():
            ok, picture = cv2.imencode(".jpg", cv2.cvtColor(crop, cv2.COLOR_RGB2BGR))
            if ok:
                self.files.put(f"games/{game}/jersey{team}.jpg", picture.tobytes())
        kept = []
        for play, clip in zip(plays, clips, strict=True):
            if clip:
                self.files.put(f"games/{game}/{clip.name}", clip.read_bytes())
                kept.append(
                    {k: play[k] for k in ("play", "team", "start", "end", "confidence", "diagram")}
                    | {"id": len(kept) + 1, "game": game, "clip": clip.name, "coverage": "", "note": ""}
                )
        self.save(self._game(game, about, seconds=seconds, progress=1.0, plays=kept))


def _is_id(game: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{32}", game))
