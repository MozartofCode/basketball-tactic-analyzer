"""Measure model speed on this machine using pretrained weights and 1080p noise frames.

Accuracy is meaningless here; speed matches the fine-tuned models, which share the architecture.
"""

import time

import numpy as np
from ultralytics import YOLO

from tactics.perception.detect import ObjectDetector, device
from tactics.perception.pipeline import ANALYSIS_FPS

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
    players, pose = ObjectDetector(None), YOLO("models/yolo11n-pose.pt")
    objects = rate(lambda: players(frames), BATCH)
    court = rate(lambda: pose.predict(frames, device=device(), verbose=False), BATCH)
    needed = 300 * ANALYSIS_FPS
    print(f"device {device()}: objects {objects:.1f} fps, court {court:.1f} fps")
    minutes = (needed / objects + needed / court) / 60
    print(f"model time for a 5-minute video: about {minutes:.1f} minutes")


if __name__ == "__main__":
    main()
