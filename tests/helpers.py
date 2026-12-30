"""A synthetic broadcast camera."""

import numpy as np


def camera(pan: float, size=(1280, 720)) -> np.ndarray:
    """Court feet -> pixels for a sideline camera looking at court x = `pan`."""
    position = np.array([47.0, -70.0, 35.0])
    forward = np.array([pan, 25.0, 0.0]) - position
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    rotation = np.stack([right, np.cross(forward, right), forward])
    focal = 1500.0
    intrinsics = np.array([[focal, 0, size[0] / 2], [0, focal, size[1] / 2], [0, 0, 1]])
    pose = np.column_stack([rotation[:, 0], rotation[:, 1], -rotation @ position])
    matrix = intrinsics @ pose
    return matrix / matrix[2, 2]
