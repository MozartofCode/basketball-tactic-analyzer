"""A small transformer over player movement."""

from pathlib import Path

import numpy as np
import torch
from torch import nn

from tactics.plays.dataset import FEATURES, WINDOW, features
from tactics.plays.rules import PLAYS

PATCH = 5  # half a second


class PlayTransformer(nn.Module):
    """One token per player per half second; attention relates players to each other over time."""

    def __init__(self, width: int = 96, layers: int = 4, heads: int = 4, dropout: float = 0.1):
        super().__init__()
        self.embed = nn.Sequential(
            nn.Linear(FEATURES * PATCH, width), nn.GELU(), nn.Linear(width, width)
        )
        self.time = nn.Parameter(torch.randn(WINDOW // PATCH, width) * 0.02)
        layer = nn.TransformerEncoderLayer(
            width, heads, width * 3, dropout, "gelu", batch_first=True, norm_first=True
        )
        self.encoder = nn.TransformerEncoder(layer, layers, enable_nested_tensor=False)
        self.query = nn.Parameter(torch.randn(len(PLAYS), width) * 0.02)
        self.pool = nn.MultiheadAttention(width, heads, batch_first=True)
        self.head = nn.Sequential(nn.LayerNorm(width), nn.Linear(width, 1))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        n, players, frames, channels = x.shape
        tokens = self.embed(x.reshape(n, players, frames // PATCH, PATCH * channels)) + self.time
        encoded = self.encoder(tokens.flatten(1, 2))
        pooled, _ = self.pool(self.query.expand(n, -1, -1), encoded, encoded, need_weights=False)
        return self.head(pooled).squeeze(-1)


class PlayModel:
    """Trained weights plus the decision threshold chosen for each play."""

    def __init__(self, path: Path, device: str = "cpu"):
        saved = torch.load(path, map_location=device, weights_only=True)
        self.device, self.thresholds = device, np.array(saved["thresholds"])
        self.net = PlayTransformer().to(device).eval()
        self.net.load_state_dict(saved["weights"])

    def __call__(self, xy: np.ndarray, handler: np.ndarray) -> np.ndarray:
        return predict(self.net, xy, handler, self.device)


@torch.inference_mode()
def predict(net: nn.Module, xy, handler, device: str, batch: int = 1024) -> np.ndarray:
    parts = [np.zeros((0, len(PLAYS)), np.float32)]
    for i in range(0, len(xy), batch):
        x = features(xy[i : i + batch].astype(np.float32), handler[i : i + batch])
        parts.append(net(torch.from_numpy(x).to(device)).sigmoid().cpu().numpy())
    return np.concatenate(parts)
