"""NBA court geometry and image-to-court mapping.

Court coordinates are in feet: x runs along the 94 ft length, y across the 50 ft width.
"""

from dataclasses import dataclass

import cv2
import numpy as np

LENGTH, WIDTH = 94.0, 50.0
RIM_X = 5.25
THREE_RADIUS = 23.75
LEFT_BASKET = np.array([RIM_X, WIDTH / 2])
RIGHT_BASKET = np.array([LENGTH - RIM_X, WIDTH / 2])

_CORNER_THREE_X, _HASH_X, _PAINT_X = 14.0, 28.0, 19.0
_THREE_Y, _PAINT_Y, _MID = 3.0, 17.0, WIDTH / 2


def _landmarks() -> np.ndarray:
    """33 landmarks in the order used by Roboflow's basketball court configuration."""
    w, m = WIDTH, _MID
    left_baseline = [(0, 0), (0, _THREE_Y), (0, _PAINT_Y), (0, w - _PAINT_Y), (0, w - _THREE_Y), (0, w)]
    left = [
        (RIM_X, m),
        (_CORNER_THREE_X, _THREE_Y),
        (_CORNER_THREE_X, w - _THREE_Y),
        (_PAINT_X, _PAINT_Y),
        (_PAINT_X, m),
        (_PAINT_X, w - _PAINT_Y),
        (_HASH_X, 0),
        (RIM_X + THREE_RADIUS, m),
        (_HASH_X, w),
    ]
    half = [(LENGTH / 2, 0), (LENGTH / 2, m), (LENGTH / 2, w)]

    def mirror(points):
        return [(LENGTH - x, y) for x, y in points]

    # The right side lists the same groups in reverse, keeping y ascending inside each group.
    right = mirror(left[6:9]) + mirror(left[3:6]) + mirror(left[1:3]) + mirror(left[0:1])
    points = left_baseline + left + half + right + mirror(left_baseline)
    return np.array(points, dtype=np.float64)


LANDMARKS = _landmarks()
# Which landmark each one becomes when the image is mirrored left to right.
MIRROR = [
    int(np.abs(LANDMARKS - [LENGTH - x, y]).sum(axis=1).argmin()) for x, y in LANDMARKS
]


def project(matrix: np.ndarray, points: np.ndarray) -> np.ndarray:
    """Apply a 3x3 homography to an (N, 2) array."""
    points = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if len(points) == 0:
        return points
    return cv2.perspectiveTransform(points[None], matrix)[0]


@dataclass
class CourtFit:
    court_to_image: np.ndarray
    visible: np.ndarray  # indices of the landmarks that support the fit

    @property
    def image_to_court(self) -> np.ndarray:
        return np.linalg.inv(self.court_to_image)


def fit_court(
    keypoints: np.ndarray,
    confidence: np.ndarray,
    min_confidence: float = 0.5,
    max_error_ft: float = 1.5,
    min_points: int = 5,
) -> CourtFit | None:
    """Fit one frame. None means the frame does not show a usable court view."""
    seen = np.flatnonzero(confidence >= min_confidence)
    if len(seen) < min_points:
        return None
    # A model or label failure can stack every landmark on one spot.
    if np.linalg.svd(keypoints[seen] - keypoints[seen].mean(axis=0), compute_uv=False)[1] < 20.0:
        return None
    image, court = keypoints[seen].astype(np.float64), LANDMARKS[seen]
    # RANSAC measures error in destination units, so fit towards the court to threshold in feet.
    to_court, inliers = cv2.findHomography(image, court, cv2.RANSAC, max_error_ft)
    if to_court is None or abs(np.linalg.det(to_court)) < 1e-12:
        return None
    good = inliers.ravel().astype(bool)
    # Points along one line cannot pin down a plane.
    if good.sum() < min_points or np.linalg.svd(
        court[good] - court[good].mean(axis=0), compute_uv=False
    )[1] < 5.0:
        return None
    to_image, _ = cv2.findHomography(court[good], image[good], 0)
    if to_image is None or abs(np.linalg.det(to_image)) < 1e-12:
        return None
    error = np.linalg.norm(project(np.linalg.inv(to_image), image[good]) - court[good], axis=1)
    if np.median(error) > max_error_ft:
        return None
    return CourtFit(to_image, seen[good])


def _aim(fit: CourtFit, size: tuple[int, int]) -> np.ndarray:
    """Where three fixed points of the picture land on the court."""
    spots = np.array([[0.3, 0.55], [0.5, 0.65], [0.7, 0.55]]) * size
    return project(fit.image_to_court, spots)


def join_false_cuts(
    shots: np.ndarray, fits: list[CourtFit | None], size: tuple[int, int], limit_ft: float = 6.0
) -> np.ndarray:
    """Undo cuts where the camera keeps looking at the same place (flashes, fast pans)."""
    shots = shots.copy()
    for t in np.flatnonzero(np.diff(shots)) + 1:
        before = [f for f in fits[max(0, t - 4) : t] if f is not None]
        after = [f for f in fits[t : t + 4] if f is not None]
        if len(before) >= 2 and len(after) >= 2:
            a = np.median([_aim(f, size) for f in before], axis=0)
            b = np.median([_aim(f, size) for f in after], axis=0)
            if np.median(np.linalg.norm(a - b, axis=1)) < limit_ft:
                shots[t:][shots[t:] == shots[t]] = shots[t - 1]
    return shots


def drop_jumps(
    fits: list[CourtFit | None], shots: np.ndarray, size: tuple[int, int], limit_ft: float = 8.0
) -> list[CourtFit | None]:
    """Remove fits that disagree with the frames around them, since a camera cannot teleport."""
    where = np.full((len(fits), 3, 2), np.nan)
    for t, fit in enumerate(fits):
        if fit is not None:
            where[t] = _aim(fit, size)
    kept = list(fits)
    for t, fit in enumerate(fits):
        if fit is None:
            continue
        lo, hi = max(0, t - 7), t + 8
        near = where[lo:hi][(shots[lo:hi] == shots[t]) & np.isfinite(where[lo:hi, 0, 0])]
        gap = np.linalg.norm(np.median(near, axis=0) - where[t], axis=1)
        if len(near) >= 4 and np.median(gap) > limit_ft:
            kept[t] = None
    return kept


def smooth_fits(
    fits: list[CourtFit | None], shots: np.ndarray, radius: int = 4
) -> list[CourtFit | None]:
    """Reduce jitter and fill short gaps, never mixing frames from different shots.

    Each court landmark's image position is fitted as a straight line over the neighbouring
    frames, which follows a panning camera instead of lagging behind it.
    """
    result: list[CourtFit | None] = []
    for t, fit in enumerate(fits):
        lo, hi = max(0, t - radius), min(len(fits), t + radius + 1)
        near = [s for s in range(lo, hi) if fits[s] is not None and shots[s] == shots[t]]
        bracketed = any(s < t for s in near) and any(s > t for s in near)
        if len(near) < 3 or (fit is None and not bracketed):
            result.append(fit)
            continue
        anchor = fit or fits[min(near, key=lambda s: abs(s - t))]
        court = LANDMARKS[anchor.visible]
        images = np.stack([project(fits[s].court_to_image, court) for s in near])
        offsets = np.array(near, dtype=float) - t
        design = np.column_stack([np.ones_like(offsets), offsets])
        weights = np.sqrt(np.exp(-0.5 * (offsets / (radius / 2)) ** 2))[:, None]
        solution = np.linalg.lstsq(
            design * weights, images.reshape(len(near), -1) * weights, rcond=None
        )[0]
        matrix, _ = cv2.findHomography(court, solution[0].reshape(-1, 2), 0)
        ok = matrix is not None and abs(np.linalg.det(matrix)) > 1e-12
        result.append(CourtFit(matrix, anchor.visible) if ok else fit)
    return result


def on_court(points: np.ndarray, margin: float = 3.0) -> np.ndarray:
    x, y = points[:, 0], points[:, 1]
    return (x > -margin) & (x < LENGTH + margin) & (y > -margin) & (y < WIDTH + margin)


def draw_court(scale: int = 10, pad: int = 40) -> np.ndarray:
    """Top-down court image. Use `to_pixels` to place points on it."""
    canvas = np.full((int(WIDTH * scale) + 2 * pad, int(LENGTH * scale) + 2 * pad, 3), 238, np.uint8)
    line = (90, 90, 90)

    def pixel(x, y):
        return tuple(int(v) for v in to_pixels(np.array([[x, y]]), scale, pad)[0])

    def rect(a, b):
        cv2.rectangle(canvas, pixel(*a), pixel(*b), line, 2, cv2.LINE_AA)

    rect((0, 0), (LENGTH, WIDTH))
    cv2.line(canvas, pixel(LENGTH / 2, 0), pixel(LENGTH / 2, WIDTH), line, 2)
    cv2.circle(canvas, pixel(LENGTH / 2, _MID), 6 * scale, line, 2, cv2.LINE_AA)
    corner = np.arcsin((_MID - _THREE_Y) / THREE_RADIUS)
    for flip in (False, True):

        def side(x, flip=flip):
            return LENGTH - x if flip else x

        rect((side(0), _PAINT_Y), (side(_PAINT_X), WIDTH - _PAINT_Y))
        cv2.circle(canvas, pixel(side(_PAINT_X), _MID), 6 * scale, line, 2, cv2.LINE_AA)
        cv2.circle(canvas, pixel(side(RIM_X), _MID), int(0.75 * scale), (0, 90, 230), 2, cv2.LINE_AA)
        angles = np.linspace(-corner, corner, 60)
        arc = np.column_stack(
            [side(RIM_X + THREE_RADIUS * np.cos(angles)), _MID + THREE_RADIUS * np.sin(angles)]
        )
        three = np.vstack([[side(0), _THREE_Y], arc, [side(0), WIDTH - _THREE_Y]])
        cv2.polylines(
            canvas, [to_pixels(three, scale, pad).astype(np.int32)], False, line, 2, cv2.LINE_AA
        )
    return canvas


def to_pixels(points: np.ndarray, scale: int = 10, pad: int = 40) -> np.ndarray:
    return np.asarray(points) * scale + pad
