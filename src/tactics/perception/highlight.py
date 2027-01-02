"""Draw the recognized play on the broadcast picture: who is involved and how they moved."""

import subprocess
import threading
from bisect import bisect_right
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from tactics.perception.court import draw_court, project, to_pixels
from tactics.perception.pipeline import Analysis, video_info
from tactics.tracking.schema import FPS

TEAM = {0: (235, 160, 60), 1: (80, 80, 235), -1: (170, 170, 170)}  # BGR
ROLE = [(0, 215, 255), (255, 90, 220)]  # first and second role of a play
INK, PAPER = (25, 25, 25), (255, 255, 255)
OUTPUT_FPS, HEIGHT, TRAIL_SECONDS = 30, 720, 2.5
MARGIN_SECONDS = 1.0
WRITERS = 6  # clips written at the same time


def play_name(play: str) -> str:
    return play.replace("_", " ").capitalize()


def clip_start(play: dict) -> float:
    return max(0.0, play["start"] - MARGIN_SECONDS)


def write_highlights(
    video: Path, analysis: Analysis, plays: list[dict], folder: Path,
    progress: Callable[[float], None] | None = None, small: bool = False,
) -> list[Path | None]:  # fmt: skip
    """One annotated clip per play, starting and ending a second around it.

    Each clip reads only its own few seconds of the video, and several are written at once. A play
    whose frames can't be read gets None instead of a clip that would not play. `small` is for a
    computer with little memory: one clip at a time, and ffmpeg keeps fewer pictures around.
    """
    fps, _ = video_info(video)
    step = max(1, round(fps / OUTPUT_FPS))
    end = analysis.observations[-1].time
    capture = cv2.VideoCapture(str(video))
    height, width = capture.read()[1].shape[:2]
    capture.release()
    folder.mkdir(parents=True, exist_ok=True)

    stop = threading.Event()  # set when the work is called off, so running clips end early

    def write(item: tuple[int, dict]) -> Path | None:
        i, play = item
        if stop.is_set():
            return None
        path = folder / f"{i:02d}_{play['play']}_team{play['team'] + 1}.mp4"
        first, last = round(clip_start(play) * fps), int(min(play["end"] + MARGIN_SECONDS, end) * fps)
        artist, count = _Artist(analysis, [play]), (last - first) // step + 1
        reader, encoder = _reader(video, first, fps, step, count, small), None
        try:
            for k in range(count):
                if stop.is_set():
                    return None
                data = reader.stdout.read(width * height * 3)
                if len(data) < width * height * 3:
                    break
                frame = np.frombuffer(data, np.uint8).reshape(height, width, 3)
                picture = artist.draw(frame, (first + k * step) / fps)
                if encoder is None:
                    size = (picture.shape[1], picture.shape[0])
                    encoder = _encoder(video, path, size, fps / step, first / fps, small)
                encoder.stdin.write(picture.tobytes())
            if encoder:
                encoder.stdin.close()
                if encoder.wait() != 0:
                    raise RuntimeError(f"ffmpeg could not write {path.name}")
        finally:
            for process in (reader, encoder):
                if process:
                    process.kill()
                    process.wait()
        return path if encoder else None

    clips = []
    with ThreadPoolExecutor(1 if small else WRITERS) as pool:
        try:
            for path in pool.map(write, enumerate(plays, 1)):
                clips.append(path)
                if progress:
                    progress(len(clips) / len(plays))
        except BaseException:  # the video was deleted, or a clip failed: don't finish the rest
            stop.set()
            pool.shutdown(cancel_futures=True)
            raise
    return clips


class _Artist:
    def __init__(self, analysis: Analysis, plays: list[dict]):
        self.analysis, self.plays = analysis, plays
        self.times = [o.time for o in analysis.observations]
        self.court = draw_court(4, 12)

    def draw(self, frame: np.ndarray, now: float) -> np.ndarray:
        scale = HEIGHT / frame.shape[0]
        width = round(frame.shape[1] * scale / 2) * 2
        canvas = cv2.resize(frame, (width, HEIGHT), interpolation=cv2.INTER_AREA)
        before = max(0, bisect_right(self.times, now) - 1)
        after = min(before + 1, len(self.times) - 1)
        a, b = self.analysis.observations[before], self.analysis.observations[after]
        if b.shot != a.shot:
            b, after = a, before
        mix = 0.0 if b.time == a.time else min(1.0, (now - a.time) / (b.time - a.time))

        def on_screen(points):
            """Court feet to pixels, following the camera between analyzed frames."""
            fits = self.analysis.fits[before], self.analysis.fits[after]
            if None in fits:
                return None
            pair = [project(f.court_to_image, points) * scale for f in fits]
            return pair[0] * (1 - mix) + pair[1] * mix

        boxes = self._boxes(a, b, mix, scale)
        active = [p for p in self.plays if p["start"] <= now <= p["end"]]
        roles = {}
        for play in active:
            for k, role in enumerate(play["roles"]):
                for player in role["players"]:
                    roles.setdefault(player, (role["role"], ROLE[k]))
        moment = min(round(now * FPS), len(self.analysis.tracks.xy) - 1)
        self._floor(canvas, active, roles, moment, on_screen)
        for player, box in boxes.items():
            if player not in roles:
                color = TEAM[int(self.analysis.tracks.team[player])]
                cv2.rectangle(canvas, box[:2], box[2:], color, 1, cv2.LINE_AA)
        for player, box in boxes.items():
            if player in roles:
                name, color = roles[player]
                cv2.rectangle(canvas, box[:2], box[2:], INK, 5, cv2.LINE_AA)
                cv2.rectangle(canvas, box[:2], box[2:], color, 3, cv2.LINE_AA)
                _tag(canvas, name, (box[0], box[1] - 8), color)
        self._banner(canvas, active)
        self._map(canvas, roles, moment)
        return canvas

    def _boxes(self, a, b, mix, scale) -> dict[int, tuple]:
        later = dict(zip(b.ids.tolist(), b.boxes, strict=True))
        found = {}
        for track, box in zip(a.ids.tolist(), a.boxes, strict=True):
            player = self.analysis.player_of.get(track)
            if player is not None:
                middle = box * (1 - mix) + later.get(track, box) * mix
                found[player] = tuple(int(v) for v in middle * scale)
        return found

    def _floor(self, canvas, active, roles, moment, on_screen):
        tracks = self.analysis.tracks
        layer = canvas.copy()
        angles = np.linspace(0, 2 * np.pi, 40)
        ring = np.column_stack([np.cos(angles), np.sin(angles)]) * 2.2
        for player, (_, color) in roles.items():
            begin = max(0, moment - round(TRAIL_SECONDS * FPS))
            trail = tracks.xy[begin : moment + 1, player]
            trail = trail[np.isfinite(trail[:, 0])]
            if len(trail) == 0 or (pixels := on_screen(trail)) is None:
                continue
            pixels = pixels.astype(np.int32)
            for i in range(1, len(pixels)):
                thickness = 2 + round(5 * i / len(pixels))
                cv2.line(layer, pixels[i - 1], pixels[i], color, thickness, cv2.LINE_AA)
            if np.isfinite(tracks.xy[moment, player, 0]):
                circle = on_screen(tracks.xy[moment, player] + ring).astype(np.int32)
                cv2.fillPoly(layer, [circle], color, cv2.LINE_AA)
        cv2.addWeighted(layer, 0.6, canvas, 0.4, 0, canvas)
        for play in active:
            spots = [self._where(role["players"], moment) for role in play["roles"]]
            if len(spots) == 2 and None not in (spots[0], spots[1]):
                ends = on_screen(np.array(spots))
                if ends is not None:
                    _dashes(canvas, ends[0], ends[1])

    def _where(self, players, moment):
        for player in players:
            spot = self.analysis.tracks.xy[moment, player]
            if np.isfinite(spot[0]):
                return tuple(spot)
        return None

    def _banner(self, canvas, active):
        for i, play in enumerate(active):
            text = f"{play_name(play['play'])}  {play['confidence']:.0%}"
            (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_DUPLEX, 0.9, 1)
            top = 20 + i * (h + 34)
            cv2.rectangle(canvas, (20, top), (w + 58, top + h + 24), INK, -1)
            cv2.rectangle(canvas, (20, top), (28, top + h + 24), TEAM[play["team"]], -1)
            place = (42, top + h + 11)
            cv2.putText(canvas, text, place, cv2.FONT_HERSHEY_DUPLEX, 0.9, PAPER, 1, cv2.LINE_AA)

    def _map(self, canvas, roles, moment):
        court, tracks = self.court.copy(), self.analysis.tracks
        for player, spot in enumerate(tracks.xy[moment]):
            if np.isfinite(spot[0]):
                color = roles[player][1] if player in roles else TEAM[int(tracks.team[player])]
                centre = tuple(int(v) for v in to_pixels(spot, 4, 12))
                cv2.circle(court, centre, 8 if player in roles else 5, INK, -1, cv2.LINE_AA)
                cv2.circle(court, centre, 7 if player in roles else 4, color, -1, cv2.LINE_AA)
        h, w = court.shape[:2]
        corner = canvas[16 : 16 + h, canvas.shape[1] - w - 16 : canvas.shape[1] - 16]
        cv2.addWeighted(court, 0.88, corner, 0.12, 0, corner)


def _tag(canvas, text, corner, color):
    (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_DUPLEX, 0.6, 1)
    x = min(max(0, corner[0]), canvas.shape[1] - w - 12)
    y = max(h + 12, corner[1])
    cv2.rectangle(canvas, (x, y - h - 10), (x + w + 12, y + 2), color, -1)
    cv2.putText(canvas, text, (x + 6, y - 5), cv2.FONT_HERSHEY_DUPLEX, 0.6, INK, 1, cv2.LINE_AA)


def _dashes(canvas, a, b, dash: int = 12):
    count = max(1, int(np.linalg.norm(b - a) // dash))
    points = np.linspace(a, b, count + 1).astype(int)
    for i in range(0, count, 2):
        cv2.line(canvas, points[i], points[i + 1], PAPER, 3, cv2.LINE_AA)


def _reader(
    video: Path, first: int, fps: float, step: int, count: int, small: bool
) -> subprocess.Popen:
    """Every `step`-th frame from source frame `first` on, as raw pictures."""
    command = ["ffmpeg", "-loglevel", "error"] + (["-threads", "1"] if small else [])
    if first:
        command += ["-ss", f"{(first - 0.5) / fps:.6f}"]  # the first frame at or after this time
    command += ["-i", str(video), "-map", "0:v:0", "-vf", f"select=not(mod(n\\,{step}))"]
    command += ["-fps_mode", "passthrough", "-frames:v", str(count)]
    command += ["-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    return subprocess.Popen(command, stdout=subprocess.PIPE)


def _encoder(video: Path, output: Path, size, rate: float, start: float, small: bool):
    command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24"]
    command += ["-s", f"{size[0]}x{size[1]}", "-r", f"{rate:.4f}", "-i", "-"]
    # Keep the broadcast sound when there is any.
    command += ["-ss", f"{start:.3f}", "-i", str(video), "-map", "0:v", "-map", "1:a?", "-shortest"]
    command += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]
    command += ["-threads", "1"] if small else []
    command += ["-c:a", "aac", "-movflags", "+faststart", str(output)]
    return subprocess.Popen(command, stdin=subprocess.PIPE)
