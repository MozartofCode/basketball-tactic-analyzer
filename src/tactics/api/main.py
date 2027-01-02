"""The web app's server: upload a video, follow the analysis, watch the plays."""

import asyncio
import contextlib
import html
import json
import multiprocessing
import re
import shutil
import time
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from tactics.api import ask, worker
from tactics.api.db import Store
from tactics.api.online import PART_BYTES, Refused, Uploads
from tactics.perception.pipeline import VideoError, video_info
from tactics.plays.accuracy import MIN_GAMES, review, rows, summary
from tactics.plays.defense import read as read_defense
from tactics.plays.rules import PLAYS

TYPES = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}
MAX_BYTES, MAX_MINUTES = 3 * 1024**3, 15
KEEP_HOURS = 24  # uploads are deleted after this; the privacy page promises it
WEB = Path(__file__).parents[3] / "web" / "dist"
AI_LABELS = Path(__file__).parents[3] / "docs" / "ai_labels.json"  # plays AI reviewers marked


class Changes(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    team_a: str | None = Field(None, min_length=1, max_length=40)
    team_b: str | None = Field(None, min_length=1, max_length=40)


class Tags(BaseModel):
    """What a coach adds to a play in the report."""

    note: str | None = Field(None, max_length=500)


class Label(BaseModel):
    play: Literal[*PLAYS]
    team: Literal[0, 1]
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(allow_inf_nan=False)
    unsure: bool = False


class NewVideo(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    size: int = Field(gt=0)


def create_app(
    home: Path = Path("data/games"), start_worker: bool = True, online: bool = False,
    uploads: Uploads | None = None,
) -> FastAPI:  # fmt: skip
    """`online` is the public copy: everyone sees the same videos, so nobody may change them.

    Its visitors' own videos are in `uploads`, which is None while no file store is connected.
    """
    store = Store(home)

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        watcher = asyncio.create_task(_keep_worker_alive(store)) if start_worker else None
        yield
        if watcher:
            watcher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watcher

    app = FastAPI(title="Hoop Lens", lifespan=lifespan)
    if not online:  # The app has no login, so only answer requests addressed to this computer.
        app.add_middleware(
            TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
        )

    @app.exception_handler(Refused)
    async def refused(_request, error: Refused):
        return JSONResponse({"detail": str(error)}, error.status)

    def changeable() -> None:
        if online:
            raise HTTPException(403, "This can't be changed on the public website.")

    def find(game: str) -> dict:
        found = store.game(game) or (uploads.read(game) if uploads else None)
        if found is None:
            raise HTTPException(404, "This video no longer exists.")
        if found["test"] and not found["labeled"]:
            found["plays"] = []  # seeing the model's answer would influence the labels
        elif found["test"]:
            found["review"] = review(found["plays"], found["labels"])
        for play in found["plays"]:
            read = read_defense(play["play"], play["diagram"])
            play |= read | {"coverage": play["coverage"] or read["coverage"]}  # a coach's tag wins
        return found

    def visible(game: str, play: int) -> dict:
        """The play, unless it is gone or its video is still being labeled blind.

        Plays are numbered 1, 2, 3, so a play is only reached through its video's long random id.
        """
        found, video = store.play(play), store.game(game)
        if uploads and video is None and (video := uploads.read(game)):
            found = next((p for p in video["plays"] if p["id"] == play), None)
        if not found or not video or found["game"] != game or (video["test"] and not video["labeled"]):
            raise HTTPException(404, "This play no longer exists.")
        return found

    @app.get("/api/examples")
    def examples():
        games = store.examples()
        for play in (p for g in games for p in g["plays"]):
            play |= read_defense(play["play"], play["diagram"])
        return games

    @app.get("/api/ask")
    def ask_the_game(q: str = ""):
        """A question in plain words, answered from the plays in every finished video."""
        if len(q) > 300:
            raise HTTPException(400, "Ask a shorter question.")
        if not q.strip():
            return {"question": "", "understood": [], "answer": "", "table": None, "plays": [],
                    "examples": ask.EXAMPLES}  # fmt: skip
        return ask.answer(q, ask.library(store.library()))

    @app.get("/api/defense")
    def defense():
        """Every play with how it was defended: man or zone, and the pick and roll coverage."""
        return ask.library(store.library())

    @app.post("/api/games", status_code=201)
    async def upload(request: Request, name: str, test: bool = False):
        changeable()  # the public website takes a video in parts, below
        # Other websites cannot send this content type here without the browser asking first.
        if request.headers.get("content-type") != "application/octet-stream":
            raise HTTPException(415, "Send the video as application/octet-stream.")
        suffix = Path(name).suffix.lower()
        if suffix not in TYPES:
            raise HTTPException(400, "Choose an MP4, MOV, M4V, MKV or WebM video.")
        game = store.new_id()
        folder = store.folder(game)
        folder.mkdir()
        source = folder / f"source{suffix}"
        try:
            size = 0
            with source.open("wb") as file:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise HTTPException(413, "This file is over 3 GB. Trim it and try again.")
                    await run_in_threadpool(file.write, chunk)
            try:
                fps, frames = await run_in_threadpool(video_info, source)
            except VideoError:
                raise HTTPException(
                    400, "This file can't be read as a video. Export it as MP4 and try again."
                ) from None
            seconds = max(frames, 0) / fps
            if seconds > MAX_MINUTES * 60:
                raise HTTPException(
                    400, f"This video is over {MAX_MINUTES} minutes. Trim it and try again."
                )
            store.add(game, Path(name).stem[:120] or "Untitled", source.name, seconds, test)
        except BaseException:  # includes a closed browser tab
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return find(game)

    def parts() -> Uploads:
        if uploads is None:
            raise HTTPException(503, "Adding videos isn't switched on for this website yet.")
        return uploads

    @app.post("/api/uploads", status_code=201)
    def start_upload(video: NewVideo):
        suffix = Path(video.name).suffix.lower()
        if suffix not in TYPES:
            raise HTTPException(400, "Choose an MP4, MOV, M4V, MKV or WebM video.")
        return parts().start(Path(video.name).stem[:120] or "Untitled", suffix, video.size)

    @app.put("/api/uploads/{game}/{number}", status_code=204)
    async def add_part(game: str, number: int, request: Request):
        if request.headers.get("content-type") != "application/octet-stream":
            raise HTTPException(415, "Send the video as application/octet-stream.")
        body = bytearray()
        async for chunk in request.stream():
            body += chunk
            if len(body) > PART_BYTES:
                raise HTTPException(413, "This part is too big.")
        await run_in_threadpool(parts().add_part, game, number, bytes(body))

    @app.post("/api/uploads/{game}/work")
    def work(game: str):
        """One round of the analysis, reported line by line. Ask again while it says "more"."""
        lines = (json.dumps(report) + "\n" for report in parts().work(game))
        return StreamingResponse(lines, media_type="application/x-ndjson")

    @app.get("/api/games/{game}")
    def read(game: str):
        return find(game)

    @app.patch("/api/games/{game}")
    def change(game: str, changes: Changes):
        find(game)
        values = {k: v.strip() for k, v in changes.model_dump(exclude_none=True).items()}
        if not all(values.values()):
            raise HTTPException(400, "A name can't be empty.")
        if uploads and (mine := uploads.read(game)):
            if mine["status"] != "done":
                raise HTTPException(409, "Wait until the analysis is finished.")
            uploads.save(mine | values)
        elif values:
            changeable()
            store.update(game, **values)
        return find(game)

    @app.delete("/api/games/{game}", status_code=204)
    def delete(game: str):
        if uploads and uploads.read(game):
            return uploads.delete(game)
        running = find(game)["status"] == "running"
        changeable()
        store.delete(game)
        if not running:  # otherwise the worker notices and cleans up
            shutil.rmtree(store.folder(game), ignore_errors=True)

    @app.get("/api/games/{game}/video")
    def video(game: str):
        folder, source = store.folder(game), find(game)["source"]
        watch = folder / "watch.mp4"
        path = watch if watch.exists() else folder / source
        if not path.is_file():
            raise HTTPException(404, "The full video isn't kept here.")
        return FileResponse(path)

    @app.post("/api/games/{game}/labels", status_code=201)
    def add_label(game: str, label: Label):
        seconds = find(game)["seconds"]
        changeable()
        if label.start >= seconds:
            raise HTTPException(400, "This play starts after the video ends.")
        label.end = min(label.end, seconds)  # a player can report a moment past the last frame
        if not label.start < label.end:
            raise HTTPException(400, "The end of a play must come after its start.")
        if store.add_label(game, **label.model_dump()) is None:
            raise HTTPException(409, "The labels for this video are already finished.")
        return find(game)["labels"]

    @app.delete("/api/labels/{label}", status_code=204)
    def delete_label(label: int):
        changeable()
        if not store.delete_label(label):
            raise HTTPException(409, "This label can't be removed any more.")

    @app.post("/api/games/{game}/labeled")
    def finish_labels(game: str):
        found = find(game)
        changeable()
        if not (found["test"] or found["train"]) or found["status"] != "done":
            raise HTTPException(409, "This video isn't ready to be scored.")
        store.update(game, labeled=1)
        return find(game)

    @app.get("/api/games/{game}/candidates")
    def candidates(game: str):
        """Plays for a person to confirm with a yes or a no, in the order they happen.

        The app's plays and the AI reviewers' are mixed, and a play both of them saw is listed
        once, so nothing says where a suggestion came from.
        """
        found = store.game(game)
        if found is None:
            raise HTTPException(404, "This video no longer exists.")
        if not found["test"] or found["labeled"] or found["status"] != "done":
            raise HTTPException(409, "This video isn't waiting to be checked.")
        try:
            suggested = json.loads(AI_LABELS.read_text())["first"].get(found["name"], [])
        except (OSError, ValueError, KeyError):
            suggested = []  # a video of your own: only the app has suggestions
        mixed = review(found["plays"], [r | {"unsure": False} for r in rows(suggested)])
        return [
            {"play": r["play"], "team": r["team"], "start": round(max(0.0, r["start"]), 2),
             "end": round(min(r["end"], found["seconds"]), 2)}
            for r in mixed if r["start"] < found["seconds"]
        ]  # fmt: skip

    @app.get("/api/training")
    def training():
        return {"games": store.training_games(), "needed": MIN_GAMES}

    @app.get("/api/accuracy")
    def accuracy():
        games = store.games(test=True)
        reviews = [find(g["id"])["review"] for g in games if g["labeled"]]
        for g in games:
            if not g["labeled"]:
                del g["play_count"]
        return {"games": games, "result": summary(reviews) if reviews else None}

    @app.get("/api/games/{game}/jersey/{team}")
    def jersey(game: str, team: int):
        path = store.folder(find(game)["id"]) / f"jersey{team}.jpg"
        if uploads and not path.exists() and (picture := uploads.file(game, f"jersey{team}.jpg")):
            return Response(picture, media_type="image/jpeg")
        if not path.exists():
            raise HTTPException(404, "No jersey picture.")
        return FileResponse(path)

    @app.get("/api/games/{game}/plays/{play}/clip")
    def clip(game: str, play: int, request: Request):
        name = visible(game, play)["clip"]
        path = store.folder(game) / "clips" / name
        if path.exists():
            # Online a clip never changes, so browsers may keep it instead of asking again.
            keep = {"cache-control": "public, max-age=86400"} if online else None
            return FileResponse(path, media_type="video/mp4", headers=keep)
        body = uploads.file(game, name) if uploads else None
        if body is None:
            raise HTTPException(404, "This clip no longer exists.")
        return _part_of(body, request.headers.get("range"))

    @app.patch("/api/games/{game}/plays/{play}")
    def tag(game: str, play: int, tags: Tags):
        visible(game, play)
        values = tags.model_dump(exclude_none=True)
        if uploads and (mine := uploads.read(game)):
            for found in mine["plays"]:
                if found["id"] == play:
                    found |= values
                    uploads.save(mine)
                    return found
        changeable()
        return store.tag(play, **values)

    @app.post("/api/games/{game}/plays/{play}/share")
    def share(game: str, play: int):
        """Make the play's card: its drawing without any footage, on a link that can be passed on."""
        visible(game, play)
        if uploads and (mine := uploads.read(game)):
            return {"id": uploads.share(mine, next(p for p in mine["plays"] if p["id"] == play))}
        card = store.share(play)
        if card is None:
            raise HTTPException(404, "This play no longer exists.")
        return {"id": card}

    def shared(card: str) -> dict | None:
        return store.card(card) or (uploads.card(card) if uploads else None)

    @app.get("/api/cards/{card}")
    def read_card(card: str):
        found = shared(card)
        if found is None:
            raise HTTPException(404, "This play card doesn't exist.")
        return found

    @app.get("/play/{card}")
    def card_page(card: str):
        """The website, titled for this card so a pasted link shows what it is."""
        page, found = WEB / "index.html", shared(card)
        if not page.exists():
            raise HTTPException(404, "The website isn't built.")
        text = page.read_text()
        if found:
            name = found["play"].replace("_", " ").capitalize()
            title = html.escape(f"{name}: {found['team_name']} | Hoop Lens", quote=True)
            about = html.escape(
                f"An animated drawing of a {name.lower()} found in {found['game_name']}"
                " by Hoop Lens, which finds the plays in basketball video.", quote=True,
            )  # fmt: skip
            tags = (
                f"<title>{title}</title>"
                f'<meta name="description" content="{about}" />'
                f'<meta property="og:title" content="{title}" />'
                f'<meta property="og:description" content="{about}" />'
                '<meta property="og:type" content="website" />'
            )
            text = text.replace("<title>Hoop Lens</title>", tags, 1)
        return HTMLResponse(text, status_code=200 if found else 404)

    if WEB.exists():
        app.mount("/", StaticFiles(directory=WEB, html=True))
    return app


def _part_of(body: bytes, wanted: str | None) -> Response:
    """A clip held in memory, or the part of it a player asks for. Safari plays nothing without it.

    Vercel refuses an answer over 4.5 MB unless it is streamed. A player that asks for more than
    PART_BYTES gets the first of it, and asks again for the rest.
    """
    found = re.fullmatch(r"bytes=(\d*)-(\d*)", wanted or "")
    headers, size = {"accept-ranges": "bytes"}, len(body)
    if not found or found.groups() == ("", ""):
        pieces = (body[i : i + 2**18] for i in range(0, size, 2**18))
        return StreamingResponse(pieces, media_type="video/mp4", headers=headers)
    first, last = found.groups()
    begin = int(first) if first else max(0, size - int(last))
    end = min(int(last), size - 1) if first and last else size - 1
    if begin > end:
        return Response(status_code=416, headers=headers | {"content-range": f"bytes */{size}"})
    end = min(end, begin + PART_BYTES - 1)
    headers["content-range"] = f"bytes {begin}-{end}/{size}"
    return Response(body[begin : end + 1], 206, headers, "video/mp4")


def remove_old_uploads(store: Store, now: float | None = None) -> None:
    """Delete uploaded videos and their clips once they are KEEP_HOURS old."""
    for game in store.expired((now or time.time()) - KEEP_HOURS * 3600):
        if store.delete(game):
            shutil.rmtree(store.folder(game), ignore_errors=True)


def remove_orphans(store: Store) -> None:
    """Delete upload folders no video points to, left when the app stopped mid-upload or mid-delete."""
    known = store.ids()
    for folder in store.home.iterdir():
        if folder.is_dir() and re.fullmatch(r"[0-9a-f]{32}", folder.name) and folder.name not in known:
            shutil.rmtree(folder, ignore_errors=True)


async def _keep_worker_alive(store: Store) -> None:
    store.change_running("queued")  # finish what a previous run started
    remove_orphans(store)  # before any upload can start, so a folder without a video is left over
    spawn = multiprocessing.get_context("spawn")
    process = None
    try:
        while True:
            if process is None or not process.is_alive():
                if process is not None:
                    store.change_running(
                        "failed", "The analysis stopped unexpectedly. Upload the video again."
                    )
                process = spawn.Process(target=worker.run, args=(store.home,), daemon=True)
                process.start()
            remove_old_uploads(store)
            await asyncio.sleep(2)
    finally:
        if process:
            process.terminate()
            process.join(5)
