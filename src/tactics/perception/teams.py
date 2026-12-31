"""Split tracked players into two teams by jersey color.

A general image-embedding model (SigLIP) was tried first and grouped players by pose and blur;
on six test games plain color separated almost every track correctly.
"""

import cv2
import numpy as np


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


def jersey_colors(crops: list[np.ndarray]) -> np.ndarray:
    """Coarse color histogram per crop, in Lab space so brightness and hue are separate."""
    rows = []
    for crop in crops:
        lab = cv2.cvtColor(crop, cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(int)
        light = lab[:, 0] // 43
        a, b = ((lab[:, 1:] - 64).clip(0, 127) // 16).T
        counts = np.bincount(light * 64 + a * 8 + b, minlength=6 * 64)
        rows.append(np.sqrt(counts / len(lab)))
    return np.stack(rows)


def assign_teams(track_ids: list[int], colors: np.ndarray) -> dict[int, int]:
    """Cluster each track's average color; one bad crop barely moves the average."""
    from sklearn.cluster import KMeans

    ids = np.array(track_ids)
    tracks, counts = np.unique(ids, return_counts=True)
    if len(tracks) < 2:
        return {int(t): 0 for t in tracks}
    average = np.stack([colors[ids == t].mean(axis=0) for t in tracks])
    # Find the two colors from well-observed tracks, then place the brief ones.
    solid = counts >= 3 if (counts >= 3).sum() >= 4 else counts > 0
    clusters = KMeans(2, n_init=20, random_state=0).fit(average[solid])
    return {int(t): int(k) for t, k in zip(tracks, clusters.predict(average), strict=True)}


def typical_jerseys(
    crops: list[np.ndarray], colors: np.ndarray, teams: list[int]
) -> dict[int, np.ndarray]:
    """For each team, a large crop whose colors are close to the team's average."""
    chosen = {}
    for team in sorted(set(teams)):
        members = np.flatnonzero(np.array(teams) == team)
        area = np.array([crops[i].shape[0] * crops[i].shape[1] for i in members])
        large = members[area >= np.median(area)]
        distance = np.linalg.norm(colors[large] - colors[members].mean(axis=0), axis=1)
        chosen[team] = crops[large[distance.argmin()]]
    return chosen
