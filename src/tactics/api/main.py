"""The web app's server: upload a video, follow the analysis, watch the plays."""

import asyncio
import contextlib
import multiprocessing
import shutil
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from tactics.api import worker
from tactics.api.db import Store
from tactics.perception.pipeline import VideoError, video_info

TYPES = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}
MAX_BYTES, MAX_MINUTES = 3 * 1024**3, 15
WEB = Path(__file__).parents[3] / "web" / "dist"


class Changes(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    team_a: str | None = Field(None, min_length=1, max_length=40)
    team_b: str | None = Field(None, min_length=1, max_length=40)


def create_app(home: Path = Path("data/games"), start_worker: bool = True) -> FastAPI:
    store = Store(home)

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        watcher = asyncio.create_task(_keep_worker_alive(store)) if start_worker else None
        yield
        if watcher:
            watcher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watcher

    app = FastAPI(title="Basketball Tactic Analyzer", lifespan=lifespan)
    # The app has no login, so only answer requests addressed to this computer.
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )

    def find(game: str) -> dict:
        found = store.game(game)
        if found is None:
            raise HTTPException(404, "This video no longer exists.")
        return found

    @app.get("/api/games")
    def games():
        return store.games()

    @app.post("/api/games", status_code=201)
    async def upload(request: Request, name: str):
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
            store.add(game, Path(name).stem[:120] or "Untitled", source.name, seconds)
        except BaseException:  # includes a closed browser tab
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return find(game)

    @app.get("/api/games/{game}")
    def read(game: str):
        return find(game)

    @app.patch("/api/games/{game}")
    def change(game: str, changes: Changes):
        find(game)
        values = {k: v.strip() for k, v in changes.model_dump(exclude_none=True).items()}
        if not all(values.values()):
            raise HTTPException(400, "A name can't be empty.")
        if values:
            store.update(game, **values)
        return find(game)

    @app.delete("/api/games/{game}", status_code=204)
    def delete(game: str):
        running = find(game)["status"] == "running"
        store.delete(game)
        if not running:  # otherwise the worker notices and cleans up
            shutil.rmtree(store.folder(game), ignore_errors=True)

    @app.get("/api/games/{game}/jersey/{team}")
    def jersey(game: str, team: int):
        path = store.folder(find(game)["id"]) / f"jersey{team}.jpg"
        if not path.exists():
            raise HTTPException(404, "No jersey picture.")
        return FileResponse(path)

    @app.get("/api/plays/{play}/clip")
    def clip(play: int):
        found = store.play(play)
        path = store.folder(found["game"]) / "clips" / found["clip"] if found else None
        if path is None or not path.exists():
            raise HTTPException(404, "This clip no longer exists.")
        return FileResponse(path, media_type="video/mp4")

    if WEB.exists():
        app.mount("/", StaticFiles(directory=WEB, html=True))
    return app


async def _keep_worker_alive(store: Store) -> None:
    store.change_running("queued")  # finish what a previous run started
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
            await asyncio.sleep(2)
    finally:
        if process:
            process.terminate()
            process.join(5)
