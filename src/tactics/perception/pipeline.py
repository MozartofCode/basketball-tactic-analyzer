"""Broadcast video in, player movement on the court out."""

import queue
import threading
import time
from collections import defaultdict
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from trackers import ByteTrackTracker

from tactics.perception.court import (
    CourtFit,
    drop_jumps,
    fit_court,
    join_false_cuts,
    on_court,
    project,
    smooth_fits,
)
from tactics.perception.shots import Cuts, shot_ids
from tactics.perception.teams import assign_teams, jersey_colors, jersey_crop, typical_jerseys
from tactics.perception.track import Tracklet, ball_handler, relink, resample, steady_handler
from tactics.tracking.schema import FPS, UNKNOWN, CourtTracks

ANALYSIS_FPS = 15
CROP_INTERVAL = 0.3  # seconds between jersey samples of one track
MIN_TRACK_SECONDS = 0.5


class VideoError(ValueError):
    """The file cannot be analyzed. The message is safe to show to a user."""


@dataclass
class Observation:
    frame: int  # source frame number
    time: float
    shot: int
    boxes: np.ndarray
    ids: np.ndarray  # tracker id per box
    ball: np.ndarray | None
    handler: int | None  # index into boxes


@dataclass
class Analysis:
    tracks: CourtTracks
    observations: list[Observation]
    fits: list[CourtFit | None]
    player_of: dict[int, int]  # tracker id -> player index in `tracks`
    timings: dict[str, float] = field(default_factory=dict)
    jerseys: dict[int, np.ndarray] = field(default_factory=dict)  # team -> example RGB crop


def video_info(path: Path) -> tuple[float, int]:
    capture = cv2.VideoCapture(str(path))
    fps, count = capture.get(cv2.CAP_PROP_FPS), int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    readable = capture.isOpened() and capture.grab()
    capture.release()
    if not readable or fps <= 0:
        raise VideoError(f"{path.name} is not a readable video file.")
    return fps, count


def read_batches(
    path: Path, stride: int, size: int
) -> Iterator[tuple[list[int], list[np.ndarray]]]:
    """Every `stride`-th frame, a few at a time, so long videos fit in memory."""
    capture = cv2.VideoCapture(str(path))
    numbers, frames, number = [], [], 0
    try:
        while capture.grab():
            if number % stride == 0:
                ok, frame = capture.retrieve()
                if ok:
                    numbers.append(number)
                    frames.append(frame)
            if len(frames) == size:
                yield numbers, frames
                numbers, frames = [], []
            number += 1
        if frames:
            yield numbers, frames
    finally:
        capture.release()


def ahead(items: Iterator, size: int = 6) -> Iterator:
    """Run an iterator in a background thread, so reading video overlaps with the detectors."""
    ready: queue.Queue = queue.Queue(size)
    stop = threading.Event()

    def put(item) -> None:
        while not stop.is_set():
            try:
                return ready.put(item, timeout=0.1)
            except queue.Full:
                pass

    def fill() -> None:
        try:
            for item in items:
                put((item, None))
                if stop.is_set():
                    return
            put((None, StopIteration()))
        except BaseException as error:  # noqa: BLE001 raised again in the reading thread
            put((None, error))

    threading.Thread(target=fill, daemon=True).start()
    try:
        while True:
            item, error = ready.get()
            if isinstance(error, StopIteration):
                return
            if error:
                raise error
            yield item
    finally:
        stop.set()


def analyze(
    video: Path,
    objects: Callable,
    court: Callable,
    batch: int = 16,
    progress: Callable[[float], None] | None = None,
) -> Analysis:
    """`objects` and `court` are the detectors, passed in so tests can replace them."""
    timings: dict[str, float] = defaultdict(float)

    @contextmanager
    def timed(name):
        begin = time.perf_counter()
        yield
        timings[name] += time.perf_counter() - begin

    fps, count = video_info(video)
    stride = max(1, round(fps / ANALYSIS_FPS))
    search = Cuts(video)

    def new_tracker():
        return ByteTrackTracker(
            frame_rate=fps / stride,
            track_activation_threshold=0.5,
            high_conf_det_threshold=0.5,
        )

    tracker, id_offset, highest = new_tracker(), 0, -1
    observations: list[Observation] = []
    raw_fits: list[CourtFit | None] = []
    crops, crop_ids, last_crop, size = [], [], {}, (1, 1)

    batches = (
        (numbers, frames, [cv2.cvtColor(f, cv2.COLOR_BGR2RGB) for f in frames])
        for numbers, frames in read_batches(video, stride, batch)
    )
    pool = ThreadPoolExecutor(1)
    try:
        for numbers, frames, rgb in ahead(batches):
            size = (frames[0].shape[1], frames[0].shape[0])
            with timed("detectors"):  # both at once: each leaves the GPU idle part of the time
                wait = pool.submit(court, frames)
                found, landmarks = objects(rgb), wait.result()
            with timed("cuts"):
                cuts = search.until(numbers[-1])
            for number, frame, seen, (points, confidence) in zip(
                numbers, rgb, found, landmarks, strict=True
            ):
                now, shot = number / fps, int(shot_ids(np.array([number]), cuts)[0])
                if observations and shot != observations[-1].shot:
                    tracker, id_offset = new_tracker(), highest + 1
                with timed("tracking"):
                    seen.players.data = {"has_ball": seen.has_ball}
                    players = tracker.update(seen.players)
                    if len(players):
                        players = players[players.tracker_id >= 0]
                fit = fit_court(points, confidence)
                raw_fits.append(fit)
                ids = np.array([], dtype=int)
                if len(players):
                    ids = players.tracker_id.astype(int) + id_offset
                    highest = max(highest, int(ids.max()))
                has_ball = np.asarray(players.data.get("has_ball", np.zeros(len(ids))), dtype=bool)
                observations.append(
                    Observation(
                        number, now, shot, players.xyxy, ids, seen.ball,
                        ball_handler(players.xyxy, has_ball, seen.ball),
                    )
                )
                if fit is None:
                    continue
                feet = project(fit.image_to_court, _feet(players.xyxy))
                for box, track, inside in zip(players.xyxy, ids, on_court(feet), strict=True):
                    if inside and now - last_crop.get(track, -1e9) >= CROP_INTERVAL:
                        crop = jersey_crop(frame, box)
                        if crop is not None:
                            crops.append(crop)
                            crop_ids.append(int(track))
                            last_crop[track] = now
            if progress:
                progress(min(1.0, numbers[-1] / max(count, 1)))
    finally:
        search.close()
        pool.shutdown(cancel_futures=True)

    shots = join_false_cuts(np.array([o.shot for o in observations]), raw_fits, size)
    for seen, shot in zip(observations, shots, strict=True):
        seen.shot = int(shot)
    fits = smooth_fits(drop_jumps(raw_fits, shots, size), shots)
    if not any(fits):
        raise VideoError(
            "No basketball court was found. Use footage from the main sideline broadcast camera."
        )
    with timed("teams"):
        colors = jersey_colors(crops) if crops else np.empty((0, 1))
        teams = assign_teams(crop_ids, colors) if crops else {}
        jerseys = typical_jerseys(crops, colors, [teams[i] for i in crop_ids])
    tracks, player_of = _to_court_tracks(observations, fits, teams)
    return Analysis(tracks, observations, fits, player_of, dict(timings), jerseys)


def _feet(boxes: np.ndarray) -> np.ndarray:
    return np.column_stack([(boxes[:, 0] + boxes[:, 2]) / 2, boxes[:, 3]])


def _to_court_tracks(
    observations: list[Observation], fits: list[CourtFit | None], teams: dict[int, int]
) -> tuple[CourtTracks, dict[int, int]]:
    found: dict[int, Tracklet] = {}
    for seen, fit in zip(observations, fits, strict=True):
        if fit is None or len(seen.boxes) == 0:
            continue
        feet = project(fit.image_to_court, _feet(seen.boxes))
        for track, point, inside in zip(seen.ids, feet, on_court(feet), strict=True):
            if inside:
                t = found.setdefault(
                    int(track), Tracklet(seen.shot, teams.get(int(track), UNKNOWN), ids=[int(track)])
                )
                t.times.append(seen.time)
                t.points.append(point)
    joined = [
        t for t in relink(list(found.values())) if t.times[-1] - t.times[0] >= MIN_TRACK_SECONDS
    ]
    player_of = {track: i for i, t in enumerate(joined) for track in t.ids}

    observed = np.array([o.time for o in observations])
    grid = np.arange(0, observed[-1] + 1e-6, 1 / FPS)
    nearest = np.abs(grid[:, None] - observed[None]).argmin(axis=1)
    visible = np.array([f is not None for f in fits])
    shots = np.array([o.shot for o in observations])
    raw_handler = np.array(
        [
            UNKNOWN if o.handler is None else player_of.get(int(o.ids[o.handler]), UNKNOWN)
            for o in observations
        ]
    )
    xy = np.full((len(grid), len(joined), 2), np.nan)
    for i, t in enumerate(joined):
        xy[:, i] = resample(t, grid)
    xy[~visible[nearest]] = np.nan
    tracks = CourtTracks(
        xy=xy,
        team=np.array([t.team for t in joined], dtype=int),
        handler=steady_handler(raw_handler[nearest], shots[nearest]),
        shot=np.where(visible[nearest], shots[nearest], UNKNOWN),
    )
    return tracks, player_of
