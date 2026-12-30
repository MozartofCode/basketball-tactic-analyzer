"""Measure model speed on this machine using pretrained weights and 1080p noise frames.

Accuracy is meaningless here; speed matches the fine-tuned models, which share the architecture.
"""

import time

import numpy as np
from ultralytics import YOLO

from tactics.perception.detect import ObjectDetector, device
from tactics.perception.pipeline import ANALYSIS_FPS
from tactics.perception.teams import JerseyEmbedder

BATCH, ROUNDS = 8, 8


def rate(run, items: int) -> float:
    run()  # warm-up
    begin = time.perf_counter()
    for _ in range(ROUNDS):
        run()
    return ROUNDS * items / (time.perf_counter() - begin)


def main():
    noise = np.random.default_rng(0)
    frames = list(noise.integers(0, 255, (BATCH, 1080, 1920, 3), np.uint8))
    crops = list(noise.integers(0, 255, (64, 60, 30, 3), np.uint8))
    players, embed, pose = ObjectDetector(None), JerseyEmbedder(), YOLO("models/yolo11s-pose.pt")
    objects = rate(lambda: players(frames), BATCH)
    court = rate(lambda: pose.predict(frames, device=device(), verbose=False), BATCH)
    jerseys = rate(lambda: embed(crops), len(crops))
    needed = 300 * ANALYSIS_FPS
    print(f"device {device()}: objects {objects:.1f} fps, court {court:.1f} fps, "
          f"jerseys {jerseys:.0f} crops/s")
    minutes = (needed / objects + needed / court + 300 / 0.7 * 10 / jerseys) / 60
    print(f"model time for a 5-minute video: about {minutes:.1f} minutes")


if __name__ == "__main__":
    main()
