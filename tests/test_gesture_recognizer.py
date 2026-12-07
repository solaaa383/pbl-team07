"""Synthetic landmark tests for REQ-002 AC-002-1/7 and DES-007."""

import itertools
import math
import unittest

from src.game_logic import GestureType, RecognitionStatus
from src.gesture_recognizer import classify_hand_landmarks


POSES = {
    (False, False, False, False, False): GestureType.ROCK,
    (False, True, False, False, False): GestureType.ONE,
    (False, True, True, False, False): GestureType.TWO,
    (False, True, True, True, False): GestureType.THREE,
    (False, True, True, True, True): GestureType.FOUR,
    (True, True, True, True, True): GestureType.FIVE,
}


def make_hand(extended):
    """Build 21 normalized xyz points in MediaPipe landmark order."""
    points = [(0.5, 0.8, 0.0)]
    if extended[0]:
        points += [(0.36, 0.70, 0.0), (0.30, 0.63, 0.0),
                   (0.24, 0.57, 0.0), (0.18, 0.51, 0.0)]
    else:
        points += [(0.36, 0.70, 0.0), (0.32, 0.63, 0.0),
                   (0.40, 0.61, 0.0), (0.45, 0.64, 0.0)]
    for x, straight in zip((0.38, 0.46, 0.54, 0.62), extended[1:]):
        points += [(x, 0.62, 0.0), (x, 0.46, 0.0)]
        points += ([(x, 0.35, 0.0), (x, 0.26, 0.0)] if straight
                   else [(x + 0.03, 0.49, 0.0), (x + 0.02, 0.60, 0.0)])
    return points


def transform(points, mirror=False, angle=0, depth_angle=0, scale=1.0):
    """Mirror and rotate in plane/depth, then scale about the palm."""
    a, b = math.radians(angle), math.radians(depth_angle)
    result = []
    for x, y, z in points:
        x, y = x - 0.5, y - 0.5
        if mirror:
            x = -x
        y, z = y * math.cos(b) - z * math.sin(b), y * math.sin(b) + z * math.cos(b)
        x, y = x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)
        result.append((0.5 + scale * x, 0.5 + scale * y, scale * z))
    return result


class TestClassifyHandLandmarks(unittest.TestCase):
    def test_REQ_002_six_gestures_both_hands_and_tilts(self):
        """REQ-002 AC-002-1/7: all six patterns survive reflection and tilt."""
        for pattern, gesture in POSES.items():
            for mirror, angle, depth, scale in itertools.product(
                    (False, True), (-60, 0, 45, 120), (0, 30), (0.6, 1.0)):
                with self.subTest(gesture=gesture, mirror=mirror, angle=angle,
                                  depth=depth, scale=scale):
                    points = transform(make_hand(pattern), mirror, angle, depth, scale)
                    self.assertEqual(len(points), 21)
                    self.assertTrue(all(0 <= p[0] <= 1 and 0 <= p[1] <= 1 for p in points))
                    status, result = classify_hand_landmarks(points)
                    self.assertIs(status, RecognitionStatus.VALID)
                    self.assertIs(result, gesture)

    def test_REQ_002_all_other_finger_combinations_are_invalid(self):
        """REQ-002 AC-002-7: reject wrong combinations, including thumb/pinky only."""
        for pattern in itertools.product((False, True), repeat=5):
            if pattern in POSES:
                continue
            for mirror in (False, True):
                with self.subTest(pattern=pattern, mirror=mirror):
                    self.assertEqual(classify_hand_landmarks(
                        transform(make_hand(pattern), mirror, 35)),
                        (RecognitionStatus.INVALID_POSE, None))

    def test_REQ_002_ok_sign_is_invalid(self):
        """REQ-002 AC-002-7: thumb/index contact with other three extended is invalid."""
        points = make_hand((False, False, True, True, True))
        points[8] = points[4]  # Thumb and index form a closed ring.
        for mirror in (False, True):
            with self.subTest(mirror=mirror):
                self.assertEqual(classify_hand_landmarks(transform(points, mirror, -40)),
                                 (RecognitionStatus.INVALID_POSE, None))

    def test_REQ_002_finger_distance_alone_is_insufficient(self):
        """REQ-002 AC-002-7: a bent PIP must not count as an extended finger."""
        points = make_hand((False, False, False, False, False))
        points[7], points[8] = (0.48, 0.46, 0.0), (0.55, 0.36, 0.0)
        self.assertEqual(classify_hand_landmarks(points),
                         (RecognitionStatus.VALID, GestureType.ROCK))

    def test_REQ_002_finger_angle_alone_is_insufficient(self):
        """REQ-002 AC-002-7: straight PIP without sufficient tip reach is folded."""
        points = make_hand((False, False, False, False, False))
        points[7], points[8] = (0.38, 0.45, 0.0), (0.38, 0.44, 0.0)
        self.assertEqual(classify_hand_landmarks(points),
                         (RecognitionStatus.VALID, GestureType.ROCK))

    def test_REQ_002_thumb_requires_straight_ip(self):
        """REQ-002 AC-002-7: thumb reach alone cannot replace IP angle."""
        points = make_hand((True, True, True, True, True))
        points[3] = (0.18, 0.63, 0.0)  # IP angle is 90 degrees.
        self.assertEqual(classify_hand_landmarks(points),
                         (RecognitionStatus.VALID, GestureType.FOUR))

    def test_REQ_002_wrong_landmark_count_raises_value_error(self):
        """REQ-002 / DES-007: every non-21 landmark count is rejected."""
        for count in (0, 1, 20, 22, 42):
            with self.subTest(count=count):
                with self.assertRaises(ValueError):
                    classify_hand_landmarks([(0.5, 0.5, 0.0)] * count)

    def test_REQ_002_classification_has_no_input_side_effects(self):
        """REQ-002 / DES-007: classification does not mutate its input."""
        points = make_hand((False, True, True, False, False))
        original = points.copy()
        self.assertEqual(classify_hand_landmarks(tuple(points)),
                         (RecognitionStatus.VALID, GestureType.TWO))
        classify_hand_landmarks(points)
        self.assertEqual(points, original)


if __name__ == '__main__':
    unittest.main()
