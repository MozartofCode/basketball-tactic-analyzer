import cv2
import numpy as np
import pytest

from tactics.perception.court import (
    LANDMARKS,
    MIRROR,
    CourtFit,
    drop_jumps,
    fit_court,
    join_false_cuts,
    on_court,
    project,
    smooth_fits,
)
from tests.helpers import camera


def test_landmarks_are_symmetric():
    assert LANDMARKS.shape == (33, 2)
    mirrored = {(94 - x, y) for x, y in LANDMARKS}
    assert mirrored == {tuple(p) for p in LANDMARKS}
    # spot checks against the published order
    assert tuple(LANDMARKS[19]) == (94 - 29, 25)
    assert tuple(LANDMARKS[26]) == (94 - 5.25, 25)
    assert tuple(LANDMARKS[29]) == (94, 17)


def observe(matrix, noise=0.0, seed=0):
    points = project(matrix, LANDMARKS)
    inside = (points[:, 0] > 0) & (points[:, 0] < 1280) & (points[:, 1] > 0) & (points[:, 1] < 720)
    points = points + np.random.default_rng(seed).normal(0, noise, points.shape)
    return points, np.where(inside, 0.9, 0.0)


def test_recovers_positions_despite_noise_and_a_wrong_landmark():
    matrix = camera(pan=20)
    points, confidence = observe(matrix, noise=1.0)
    points[np.flatnonzero(confidence)[2]] += 150
    fit = fit_court(points, confidence)
    truth = np.array([[10.0, 25.0], [20.0, 10.0], [25.0, 40.0]])
    found = project(fit.image_to_court, project(matrix, truth))
    assert np.linalg.norm(found - truth, axis=1).max() < 1.0


@pytest.mark.parametrize("keep", [[], [0, 1, 2, 3], [0, 1, 2, 3, 4, 5]])
def test_rejects_too_few_or_collinear_landmarks(keep):
    points, _ = observe(camera(pan=20))
    confidence = np.zeros(33)
    confidence[keep] = 0.9
    assert fit_court(points, confidence) is None


def test_rejects_landmarks_stacked_on_one_spot():
    assert fit_court(np.full((33, 2), 500.0), np.ones(33)) is None


def test_smoothing_reduces_error_while_panning_and_fills_gaps():
    matrices = [camera(pan=20 + 0.5 * t) for t in range(20)]
    fits = [fit_court(*observe(m, noise=3.0, seed=t)) for t, m in enumerate(matrices)]
    fits[10] = None
    spot = np.array([[22.0, 30.0]])

    def error(candidates):
        return np.mean([
            np.linalg.norm(project(f.image_to_court, project(m, spot)) - spot)
            for f, m in zip(candidates, matrices, strict=True) if f is not None
        ])

    smooth = smooth_fits(fits, np.zeros(20, int))
    assert smooth[10] is not None
    assert error(smooth) < error(fits)
    # a gap at a camera cut must stay empty
    cut = np.array([0] * 11 + [1] * 9)
    assert smooth_fits(fits, cut)[10] is None


def test_a_fit_on_the_wrong_end_is_dropped():
    fits = [fit_court(*observe(camera(pan=20 + 0.4 * t))) for t in range(15)]
    fits[7] = CourtFit(camera(pan=75), fits[7].visible)
    kept = drop_jumps(fits, np.zeros(15, int), (1280, 720))
    assert [t for t, f in enumerate(kept) if f is None] == [7]


def test_mirror_order():
    assert np.allclose(LANDMARKS[MIRROR], np.column_stack([94 - LANDMARKS[:, 0], LANDMARKS[:, 1]]))


def test_on_court():
    assert on_court(np.array([[47, 25], [-2, 0], [47, 60]])).tolist() == [True, True, False]


def test_camera_helper_is_a_valid_view():
    assert cv2.determinant(camera(20)) != 0


def test_only_real_cuts_survive():
    pans = [20 + 0.4 * t for t in range(10)] + [75 - 0.4 * t for t in range(10)]
    fits = [fit_court(*observe(camera(pan=p))) for p in pans]
    shots = np.array([0] * 5 + [1] * 5 + [2] * 10)
    assert join_false_cuts(shots, fits, (1280, 720)).tolist() == [0] * 10 + [2] * 10
