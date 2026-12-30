"""Video to court positions with a synthetic broadcast and stand-in detectors."""

import cv2
import numpy as np
import pytest
import supervision as sv

from tactics.perception.court import LANDMARKS, project
from tactics.perception.detect import Objects, split_objects
from tactics.perception.pipeline import VideoError, analyze
from tactics.perception.render import render
from tests.helpers import camera

FPS, CUT, FRAMES = 30, 90, 150  # the last two seconds are a close-up without a court


def truth(t):
    """Ten players; the first five are team A. Player 0 dribbles across the wing."""
    starts = [(20 + 5 * i, 8 + 8 * (i % 5)) for i in range(5)] + [
        (17 + 5 * i, 12 + 8 * (i % 5)) for i in range(5)
    ]
    points = np.array(starts, float)
    points[0] += [3 * t, 2 * t]
    return points


def boxes_at(number):
    matrix = camera(pan=25 + 3 * number / FPS)
    feet = project(matrix, truth(number / FPS))
    return matrix, np.column_stack([feet - [16, 80], feet + [16, 0]])


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    path = tmp_path_factory.mktemp("video") / "game.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (1280, 720))
    noise = np.random.default_rng(0).integers(0, 255, (720, 1280, 3), np.uint8)
    for n in range(FRAMES):
        frame = np.full((720, 1280, 3), (120, 170, 210), np.uint8)
        if n >= CUT:
            frame = noise
        else:
            for i, box in enumerate(boxes_at(n)[1].astype(int)):
                color = (0, 0, 220) if i < 5 else (220, 0, 0)
                cv2.rectangle(frame, tuple(box[:2]), tuple(box[2:]), color, -1)
        writer.write(frame)
    writer.release()
    return path


class Fakes:
    def __init__(self):
        self.objects_seen = self.courts_seen = 0

    def objects(self, frames):
        result = []
        for _ in frames:
            number = self.objects_seen * 2
            self.objects_seen += 1
            boxes = boxes_at(number)[1] if number < CUT else np.array([[500, 100, 800, 700.0]])
            players = sv.Detections(boxes, confidence=np.full(len(boxes), 0.9),
                                    class_id=np.zeros(len(boxes), int))
            ball = np.concatenate([boxes[0, :2] + [18, 40], boxes[0, :2] + [26, 48]])
            result.append(Objects(players, np.zeros(len(boxes), bool), ball))
        return result

    def court(self, frames):
        result = []
        for _ in frames:
            number = self.courts_seen * 2
            self.courts_seen += 1
            points = project(boxes_at(number)[0], LANDMARKS)
            inside = ((points > 0) & (points < [1280, 720])).all(axis=1) & (number < CUT)
            result.append((points, inside * 0.9))
        return result

    @staticmethod
    def embed(crops):
        return np.stack([c.reshape(-1, 3).mean(axis=0) / 255 for c in crops])


def test_video_to_court_positions(video, tmp_path):
    fakes = Fakes()
    result = analyze(video, fakes.objects, fakes.court, fakes.embed)
    tracks = result.tracks
    assert tracks.xy.shape[1] == 10
    assert sorted(np.bincount(tracks.team)) == [5, 5]
    for step in (5, 15, 25):
        expected = truth(step / 10)
        distance = np.linalg.norm(tracks.xy[step][:, None] - expected[None], axis=2)
        assert distance.min(axis=0).max() < 1.0
        assert distance[tracks.handler[step]].argmin() == 0
    # the close-up produces no positions
    assert np.isnan(tracks.xy[32:]).all() and (tracks.shot[32:] == -1).all()
    render(video, result, tmp_path / "check.mp4")
    capture = cv2.VideoCapture(str(tmp_path / "check.mp4"))
    assert capture.get(cv2.CAP_PROP_FRAME_COUNT) == len(result.observations)


def test_clear_errors(video, tmp_path):
    broken = tmp_path / "broken.mp4"
    broken.write_bytes(b"not a video")
    fakes = Fakes()
    with pytest.raises(VideoError, match="not a readable"):
        analyze(broken, fakes.objects, fakes.court, fakes.embed)

    def no_court(frames):
        return [(np.zeros((33, 2)), np.zeros(33)) for _ in frames]

    with pytest.raises(VideoError, match="No basketball court"):
        analyze(video, fakes.objects, no_court, fakes.embed)


def test_split_objects_merges_duplicate_player_classes():
    detections = sv.Detections(
        np.array([[0, 0, 40, 100], [1, 0, 41, 100], [200, 0, 240, 100], [30, 40, 38, 48.0]]),
        confidence=np.array([0.8, 0.7, 0.9, 0.5]),
        class_id=np.array([1, 2, 3, 0]),
        data={"class_name": np.array(["player-in-possession", "player", "referee", "ball"])},
    )
    objects = split_objects(detections)
    assert len(objects.players) == 1 and objects.has_ball.tolist() == [True]
    assert objects.ball is not None
    assert len(split_objects(sv.Detections.empty()).players) == 0
