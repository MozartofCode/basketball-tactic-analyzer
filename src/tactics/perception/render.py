"""Side-by-side check video: broadcast on the left, court map on the right."""

import subprocess
from pathlib import Path

import cv2
import numpy as np

from tactics.perception.court import LANDMARKS, draw_court, project, to_pixels
from tactics.perception.pipeline import Analysis
from tactics.tracking.schema import FPS

COLORS = {0: (60, 90, 230), 1: (200, 130, 30), -1: (150, 150, 150)}  # BGR
HEIGHT = 720


def render(video: Path, analysis: Analysis, output: Path) -> None:
    observations, tracks = analysis.observations, analysis.tracks
    rate = (len(observations) - 1) / max(observations[-1].time - observations[0].time, 1e-6)
    base = draw_court()
    capture = cv2.VideoCapture(str(video))
    output.parent.mkdir(parents=True, exist_ok=True)
    encoder, number = None, -1
    try:
        for seen, fit in zip(observations, analysis.fits, strict=True):
            while number < seen.frame and capture.grab():
                number += 1
            ok, frame = capture.retrieve()
            if not ok:
                break
            moment = min(round(seen.time * FPS), len(tracks.xy) - 1)
            canvas = np.hstack(
                [_fit_height(_left(frame, seen, fit, analysis)), _right(base, tracks, moment)]
            )
            canvas = canvas[:, : canvas.shape[1] // 2 * 2]
            if encoder is None:
                encoder = _encoder(output, canvas.shape[1], canvas.shape[0], rate)
            encoder.stdin.write(canvas.tobytes())
    finally:
        capture.release()
        if encoder:
            encoder.stdin.close()
            if encoder.wait() != 0:
                raise RuntimeError("ffmpeg could not write the check video")


def _left(frame, seen, fit, analysis):
    if fit is not None:
        for x, y in project(fit.court_to_image, LANDMARKS[fit.visible]):
            cv2.circle(frame, (int(x), int(y)), 6, (0, 230, 230), -1, cv2.LINE_AA)
    else:
        cv2.putText(frame, "court not visible", (30, 60), 0, 1.4, (0, 0, 255), 3, cv2.LINE_AA)
    for i, (box, track) in enumerate(zip(seen.boxes, seen.ids, strict=True)):
        player = analysis.player_of.get(int(track))
        if player is None:
            continue
        x1, y1, x2, y2 = box.astype(int)
        color = COLORS[int(analysis.tracks.team[player])]
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 5 if i == seen.handler else 2)
        cv2.putText(frame, str(player), (x1, y1 - 6), 0, 0.8, color, 2, cv2.LINE_AA)
    if seen.ball is not None:
        x1, y1, x2, y2 = seen.ball.astype(int)
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 200, 255), 2)
    return frame


def _right(base, tracks, moment):
    court = base.copy()
    for player, point in enumerate(tracks.xy[moment]):
        if np.isnan(point).any():
            continue
        x, y = to_pixels(point).astype(int)
        cv2.circle(court, (x, y), 14, COLORS[int(tracks.team[player])], -1, cv2.LINE_AA)
        if tracks.handler[moment] == player:
            cv2.circle(court, (x, y), 19, (0, 140, 255), 4, cv2.LINE_AA)
        cv2.putText(court, str(player), (x - 9, y + 5), 0, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
    canvas = np.full((HEIGHT, court.shape[1], 3), 238, np.uint8)
    top = (HEIGHT - court.shape[0]) // 2
    canvas[top : top + court.shape[0]] = court
    return canvas


def _fit_height(frame):
    return cv2.resize(frame, (round(frame.shape[1] * HEIGHT / frame.shape[0]), HEIGHT))


def _encoder(output, width, height, rate):
    command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24"]
    command += ["-s", f"{width}x{height}", "-r", f"{rate:.4f}", "-i", "-"]
    command += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)]
    return subprocess.Popen(command, stdin=subprocess.PIPE)
