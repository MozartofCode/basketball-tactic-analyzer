"""Split tracked players into two teams by jersey appearance."""

from collections import defaultdict

import numpy as np
import torch

from tactics.perception.detect import device

MODEL = "google/siglip-base-patch16-224"


def jersey_crop(frame_rgb: np.ndarray, box: np.ndarray) -> np.ndarray | None:
    """The torso: the middle of the box, away from other players and the floor."""
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    height, width = frame_rgb.shape[:2]
    left, right = int(max(0, x1 + 0.25 * w)), int(min(width, x2 - 0.25 * w))
    top, bottom = int(max(0, y1 + 0.15 * h)), int(min(height, y1 + 0.55 * h))
    if right - left < 6 or bottom - top < 6:
        return None
    return frame_rgb[top:bottom, left:right].copy()


class JerseyEmbedder:
    def __init__(self):
        from transformers import AutoImageProcessor, SiglipVisionModel

        self.device = device()
        self.processor = AutoImageProcessor.from_pretrained(MODEL)
        self.model = SiglipVisionModel.from_pretrained(MODEL).to(self.device).eval()

    @torch.inference_mode()
    def __call__(self, crops: list[np.ndarray], batch: int = 64) -> np.ndarray:
        parts = []
        for i in range(0, len(crops), batch):
            inputs = self.processor(images=crops[i : i + batch], return_tensors="pt")
            output = self.model(**inputs.to(self.device)).pooler_output
            parts.append(torch.nn.functional.normalize(output, dim=1).cpu().numpy())
        return np.concatenate(parts)


def assign_teams(track_ids: list[int], embeddings: np.ndarray) -> dict[int, int]:
    """Cluster crops into two groups, then let each track vote."""
    from sklearn.cluster import KMeans
    from sklearn.decomposition import PCA

    if len(set(track_ids)) < 2:
        return dict.fromkeys(track_ids, 0)
    reduced = PCA(min(16, *embeddings.shape), random_state=0).fit_transform(embeddings)
    labels = KMeans(2, n_init=10, random_state=0).fit_predict(reduced)
    votes = defaultdict(list)
    for track, label in zip(track_ids, labels, strict=True):
        votes[track].append(label)
    return {track: int(np.mean(v) > 0.5) for track, v in votes.items()}
