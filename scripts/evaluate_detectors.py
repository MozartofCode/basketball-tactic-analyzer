"""Score both detectors on games they never saw: `evaluate_detectors.py court|players`.

Position error compares where labelled players' feet land on the court under the predicted and the
hand-labelled court landmarks. The targets are at least 8 of 10 players and under 3 ft typical.
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np
import supervision as sv

from tactics.perception.court import LENGTH, WIDTH, fit_court, project
from tactics.perception.detect import PLAYER_CLASSES, CourtDetector, ObjectDetector

DATA = Path("data/detectors")


def batches(items, size=8):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def court():
    model = CourtDetector(Path("models/court.pt"))
    floor = np.stack(np.meshgrid(np.arange(2, LENGTH, 4), np.arange(2, WIDTH, 4)), -1).reshape(-1, 2)
    typical, missed, total = [], 0, 0
    for group in batches(sorted((DATA / "court/test/images").glob("*.jpg"))):
        images = [cv2.imread(str(p)) for p in group]
        for path, image, (points, confidence) in zip(group, images, model(images), strict=True):
            total += 1
            h, w = image.shape[:2]
            row = np.array((path.parent.parent / "labels" / f"{path.stem}.txt").read_text().split())
            label = row[5:].astype(float).reshape(-1, 3)
            truth = fit_court(label[:, :2] * [w, h], (label[:, 2] > 0).astype(float))
            fit = fit_court(points, confidence)
            if fit is None:
                missed += 1
                continue
            pixels = project(truth.court_to_image, floor)
            inside = ((pixels > 0) & (pixels < [w, h])).all(axis=1)
            error = project(fit.image_to_court, pixels[inside]) - floor[inside]
            typical.append(np.median(np.linalg.norm(error, axis=1)))
    print(f"court, {total} frames from unseen games: no fit in {missed}")
    print(f"position error: median {np.median(typical):.2f} ft, "
          f"90% of frames under {np.percentile(typical, 90):.2f} ft")


def players():
    model = ObjectDetector(Path("models/players.pth"))
    folder = DATA / "players/test"
    coco = json.loads((folder / "_annotations.coco.json").read_text())
    names = {c["id"]: c["name"] for c in coco["categories"]}
    found, real, extra, short, balls, ball_hits = 0, 0, 0, 0, 0, 0
    for group in batches(coco["images"]):
        images = [cv2.cvtColor(cv2.imread(str(folder / i["file_name"])), cv2.COLOR_BGR2RGB)
                  for i in group]  # fmt: skip
        for info, seen in zip(group, model(images), strict=True):
            mine = [a for a in coco["annotations"] if a["image_id"] == info["id"]]

            def corners(wanted, mine=mine):
                boxes = [a["bbox"] for a in mine if names[a["category_id"]] in wanted]
                boxes = np.array(boxes, float).reshape(-1, 4)
                return np.column_stack([boxes[:, :2], boxes[:, :2] + boxes[:, 2:]])

            truth = sv.Detections(corners(PLAYER_CLASSES), class_id=None) if mine else None
            boxes = truth.xyxy if truth is not None else np.empty((0, 4))
            overlap = sv.box_iou_batch(boxes, seen.players.xyxy)
            hits = 0
            while overlap.size and overlap.max() >= 0.5:
                i, j = np.unravel_index(overlap.argmax(), overlap.shape)
                overlap[i], overlap[:, j] = 0, 0
                hits += 1
            found, real = found + hits, real + len(boxes)
            extra += len(seen.players) - hits
            short += hits < 0.8 * len(boxes)
            for box in corners({"ball"}):
                balls += 1
                if seen.ball is not None:
                    centre = (seen.ball[:2] + seen.ball[2:]) / 2
                    ball_hits += bool(((centre > box[:2] - 5) & (centre < box[2:] + 5)).all())
    frames = len(coco["images"])
    print(f"players, {frames} frames from an unseen game: found {found / real:.0%} of players, "
          f"{extra / frames:.2f} false boxes per frame")
    print(f"frames with under 8 in 10 players found: {short / frames:.0%}")
    print(f"ball found in {ball_hits / max(balls, 1):.0%} of frames where it is visible")


if __name__ == "__main__":
    {"court": court, "players": players}[sys.argv[1]]()
