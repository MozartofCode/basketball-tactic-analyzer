"""Record docs/demo.gif: the real app analyzing a real video, with the footage drawn over.

Everything on screen is what the app does and finds. Only the pictures inside the clips are replaced
by a drawing of the court and the detected players, because broadcast footage can't be published.

    uv run --with playwright python scripts/make_demo.py game.mp4 --name "Knicks at Magic"
"""

import argparse
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import uvicorn
from playwright.sync_api import sync_playwright
from starlette.responses import Response

from tactics.api.db import Store
from tactics.api.main import create_app
from tactics.api.worker import load_models, process
from tactics.perception import highlight
from tactics.perception.court import draw_court

PORT, FPS = 8017, 10
SKIN = (120, 160, 205)
FLOOR = np.array([150, 200, 232]) / 238  # BGR tint for the light court drawing
SCALE = 16


class Drawn(highlight._Artist):
    """The app's own clip artist, given a drawing instead of the broadcast picture."""

    floor = (draw_court(SCALE, 0) * FLOOR).clip(0, 255).astype(np.uint8)

    def draw(self, frame, now):
        index = max(0, np.searchsorted(self.times, now, side="right") - 1)
        following = min(index + 1, len(self.times) - 1)
        a, b = self.analysis.observations[index], self.analysis.observations[following]
        if b.shot != a.shot:
            b, following = a, index
        mix = 0.0 if a is b else min(1.0, (now - a.time) / (b.time - a.time))
        fits = self.analysis.fits[index], self.analysis.fits[following]
        scene = np.full_like(frame, (62, 50, 44))
        if None not in fits:
            pair = [f.court_to_image / f.court_to_image[2, 2] for f in fits]
            to_feet = np.diag([1 / SCALE, 1 / SCALE, 1.0])  # drawing pixels to court feet
            matrix = (pair[0] * (1 - mix) + pair[1] * mix) @ to_feet
            size = (frame.shape[1], frame.shape[0])
            cv2.warpPerspective(
                self.floor, matrix, size, scene, cv2.INTER_AREA, cv2.BORDER_TRANSPARENT
            )
        boxes = self._boxes(a, b, mix, 1.0)
        for player, box in sorted(boxes.items(), key=lambda item: item[1][3]):
            figure(scene, box, highlight.TEAM[int(self.analysis.tracks.team[player])])
        return super().draw(scene, now)


def figure(scene, box, color):
    x1, y1, x2, y2 = box
    middle, tall = (x1 + x2) // 2, y2 - y1
    wide = max(4, int(tall * 0.13))
    cv2.ellipse(
        scene, (middle, y2), (wide * 2, wide // 2), 0, 0, 360, (70, 90, 110), -1, cv2.LINE_AA
    )
    for side in (-1, 1):
        hip, foot = (middle + side * wide // 2, y1 + tall * 6 // 10), (middle + side * wide, y2 - 2)
        cv2.line(scene, hip, foot, SKIN, max(3, wide * 2 // 3), cv2.LINE_AA)
    top, bottom = (middle, y1 + tall * 3 // 10), (middle, y1 + tall * 6 // 10)
    cv2.line(scene, top, bottom, color, wide * 2, cv2.LINE_AA)
    cv2.circle(scene, (middle, y1 + tall // 10), max(3, tall // 11), SKIN, -1, cv2.LINE_AA)


def swatch(team: int) -> np.ndarray:
    return np.full((130, 100, 3), highlight.TEAM[team], np.uint8)


def analyze(store: Store, models) -> None:
    while (game := store.claim()) is None:
        time.sleep(0.1)
    process(store, game, models)


class Recorder:
    def __init__(self, page, folder: Path):
        self.page, self.folder, self.count = page, folder, 0

    def caption(self, text: str) -> None:
        self.page.evaluate(
            """text => { let bar = document.querySelector('#demo');
            if (!bar) { bar = document.createElement('div'); bar.id = 'demo';
              bar.style.cssText = 'position:fixed;inset:auto 0 0;padding:18px 36px;font-size:26px;'
                + 'font-weight:600;background:#1b2440;color:#fff;z-index:9';
              document.body.append(bar); }
            bar.textContent = text; }""",
            text,
        )

    def shot(self, copies: int = 1) -> None:
        picture = self.folder / f"{self.count:05d}.png"
        self.page.screenshot(path=picture)
        for i in range(1, copies):
            shutil.copy(picture, self.folder / f"{self.count + i:05d}.png")
        self.count += copies

    def play(self, seconds: float = 60) -> None:
        """Step through the clip frame by frame, so the recording never stutters."""
        video = self.page.locator("video")
        video.evaluate("v => { v.removeAttribute('controls'); v.pause() }")
        length = min(seconds, video.evaluate("v => v.duration"))
        for i in range(int(length * FPS)):
            video.evaluate(
                "(v, t) => new Promise(r => { v.onseeked = () => requestAnimationFrame(r);"
                " v.currentTime = t })",
                i / FPS + 0.01,
            )
            self.shot()


def record(page, frames: Path, video: Path) -> None:
    recorder = Recorder(page, frames)
    page.goto(f"http://localhost:{PORT}")
    page.wait_for_selector(".drop")
    recorder.caption("1. Add a game video")
    recorder.shot(2 * FPS)
    page.locator("input[type=file]").set_input_files(video)
    page.wait_for_selector(".narrow h1", timeout=60_000)
    recorder.caption("2. Wait while the app follows every player (sped up)")
    first, last = recorder.count, ""
    while not page.locator(".playbook").count():
        if page.locator(".error").count():
            raise SystemExit(page.locator(".error").inner_text())
        label = page.locator(".progress").inner_text() if page.locator(".progress").count() else ""
        if label != last:
            recorder.shot(2)
            last = label
        time.sleep(0.2)
    print(f"{recorder.count - first} progress pictures")
    page.wait_for_function("document.querySelector('video').readyState >= 4")
    page.locator("video").evaluate("v => v.removeAttribute('controls')")
    recorder.caption("3. Click a play to watch it")
    recorder.shot(FPS)
    clips = page.locator(".clip")
    for i in range(min(2, clips.count())):
        clips.nth(i).click()
        page.wait_for_function("document.querySelector('video').readyState >= 2")
        recorder.play()
    other = page.locator(".sides button[aria-pressed=false]")
    other.click()
    recorder.caption("4. Switch to the other team")
    recorder.shot(FPS)
    if clips.count():
        clips.first.click()
        page.wait_for_function("document.querySelector('video').readyState >= 2")
        recorder.play()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--name", required=True, help="title shown in the app")
    parser.add_argument("--output", type=Path, default=Path("docs/demo.gif"))
    args = parser.parse_args()
    highlight._Artist = Drawn
    with tempfile.TemporaryDirectory() as temporary:
        home, frames = Path(temporary) / "app", Path(temporary) / "frames"
        frames.mkdir()
        named = Path(temporary) / f"{args.name}{args.video.suffix}"
        shutil.copy(args.video, named)
        app = create_app(home, start_worker=False)

        @app.middleware("http")
        async def no_footage(request, call_next):
            """The team pictures are cut from the video, so show the plain team color instead."""
            if "/jersey/" in request.url.path:
                team = int(request.url.path[-1])
                return Response(
                    cv2.imencode(".png", swatch(team))[1].tobytes(), media_type="image/png"
                )
            return await call_next(request)

        server = uvicorn.Server(uvicorn.Config(app, port=PORT, log_level="warning"))
        threading.Thread(target=server.run, daemon=True).start()
        models = load_models()
        threading.Thread(target=analyze, args=(Store(home), models), daemon=True).start()
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome")  # the bundled Chromium has no H.264
            page = browser.new_page(viewport={"width": 1200, "height": 860})
            record(page, frames, named)
            browser.close()
        server.should_exit = True
        args.output.parent.mkdir(parents=True, exist_ok=True)
        source = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS)]
        source += ["-i", str(frames / "%05d.png")]
        colors = "scale=900:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];"
        colors += "[b][p]paletteuse=dither=none:diff_mode=rectangle"
        subprocess.run([*source, "-vf", colors, str(args.output)], check=True)
        movie = ["-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
        subprocess.run([*source, *movie, str(args.output.with_suffix(".mp4"))], check=True)
    print(args.output, f"{args.output.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
