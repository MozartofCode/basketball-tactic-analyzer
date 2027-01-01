"""Neural detectors. The rest of the pipeline only depends on their return types."""

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import supervision as sv
import torch

PLAYER_CLASSES = {
    "player",
    "player-in-possession",
    "player-jump-shot",
    "player-layup-dunk",
    "player-shot-block",
    "person",  # pretrained COCO name, used only before fine-tuning
}
BALL_CLASSES = {"ball", "sports ball"}


def device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    return "mps" if torch.backends.mps.is_available() else "cpu"


@dataclass
class Objects:
    players: sv.Detections
    has_ball: np.ndarray  # per player: detector labelled them as in possession
    ball: np.ndarray | None = field(default=None)  # xyxy of the most confident ball


def split_objects(
    detections: sv.Detections, player_threshold: float = 0.4, ball_threshold: float = 0.25
) -> Objects:
    names = np.asarray(detections.data.get("class_name", []), dtype=str)
    confidence = detections.confidence if len(detections) else np.array([])
    is_player = np.isin(names, list(PLAYER_CLASSES)) & (confidence >= player_threshold)
    is_ball = np.isin(names, list(BALL_CLASSES)) & (confidence >= ball_threshold)
    players = detections[is_player]
    has_ball = names[is_player] == "player-in-possession"
    # The class changes while a player moves, so suppress duplicates across player classes.
    if len(players):
        players.data = {"has_ball": has_ball}
        players = players.with_nms(threshold=0.7, class_agnostic=True)
        has_ball = np.asarray(players.data["has_ball"], dtype=bool)
        players.data = {}
    ball = None
    if is_ball.any():
        balls = detections[is_ball]
        ball = balls.xyxy[int(np.argmax(balls.confidence))]
    return Objects(players, has_ball, ball)


class ObjectDetector:
    """RF-DETR. Without weights it falls back to generic COCO classes (no referees)."""

    def __init__(self, weights: Path | None):
        from rfdetr import RFDETR, RFDETRSmall

        # Only our own checkpoints are loaded, so unpickling them is safe.
        self.model = (
            RFDETR.from_checkpoint(weights, trust_checkpoint=True) if weights else RFDETRSmall()
        )
        if device() != "cpu":
            # Half precision is about three times faster on a GPU and finds the same players.
            self.model = self.model.inference(compile=False, dtype="float16")

    def __call__(self, frames_rgb: list[np.ndarray]) -> list[Objects]:
        output = self.model.predict(frames_rgb, threshold=0.25, include_source_image=False)
        output = output if isinstance(output, list) else [output]
        return [split_objects(d) for d in output]


class CourtDetector:
    """YOLO pose model that returns (landmarks, confidence) per frame."""

    def __init__(self, weights: Path):
        from ultralytics import YOLO

        self.model = YOLO(str(weights))

    def __call__(self, frames_bgr: list[np.ndarray]) -> list[tuple[np.ndarray, np.ndarray]]:
        from tactics.perception.court import LANDMARKS

        found = []
        for result in self.model.predict(
            frames_bgr, device=device(), quantize=None if device() == "cpu" else 16, verbose=False
        ):
            keypoints = result.keypoints
            if keypoints is None or keypoints.conf is None or len(keypoints) == 0:
                n = len(LANDMARKS)
                found.append((np.zeros((n, 2)), np.zeros(n)))
                continue
            best = int(result.boxes.conf.argmax())
            xy, conf = keypoints.xy[best].cpu().numpy(), keypoints.conf[best].cpu().numpy()
            if len(xy) != len(LANDMARKS):
                raise ValueError(f"court model has {len(xy)} landmarks, expected {len(LANDMARKS)}")
            found.append((xy, conf))
        return found
