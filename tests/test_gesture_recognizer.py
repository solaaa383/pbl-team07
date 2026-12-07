"""Synthetic landmark tests for REQ-002 AC-002-1/7 and DES-007."""

import itertools
import math
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from src.game_logic import GestureType, RecognitionResult, RecognitionStatus
from src import gesture_recognizer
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


class TestGestureRecognizer(unittest.TestCase):
    """REQ-002 / REQ-007: exercise Hands integration without a camera/model."""

    def setUp(self):
        hands_patch = patch('mediapipe.solutions.hands.Hands')
        self.hands_factory = hands_patch.start()
        self.addCleanup(hands_patch.stop)
        self.hands = self.hands_factory.return_value
        self.hands.process.return_value = SimpleNamespace(multi_hand_landmarks=None)
        self.frame = np.zeros((12, 16, 3), dtype=np.uint8)

    def recognizer(self, **kwargs):
        recognizer = gesture_recognizer.GestureRecognizer(**kwargs)
        self.addCleanup(recognizer.close)
        return recognizer

    def detect(self, recognizer, *point_sets):
        self.hands.process.return_value = SimpleNamespace(multi_hand_landmarks=[
            SimpleNamespace(landmark=[SimpleNamespace(x=x, y=y, z=z)
                                      for x, y, z in points])
            for points in point_sets
        ])
        return recognizer.recognize(self.frame)

    def hand_at(self, center, pattern=(False, True, False, False, False)):
        points = make_hand(pattern)
        mean = tuple(sum(p[i] for p in points) / 21 for i in (0, 1))
        return [(center[0] + (x - mean[0]) * 0.2,
                 center[1] + (y - mean[1]) * 0.2, z * 0.2)
                for x, y, z in points]

    def assert_center(self, result, expected):
        self.assertIsInstance(result, RecognitionResult)
        for actual, value in zip(result.hand_center, expected):
            self.assertAlmostEqual(actual, value)

    def test_REQ_002_constructor_defaults_and_static_image_mode(self):
        """REQ-002 / NFR-002 DES-005: configure video and still-image Hands."""
        self.recognizer()
        self.hands_factory.assert_called_once_with(
            static_image_mode=False, max_num_hands=2,
            min_detection_confidence=0.7, min_tracking_confidence=0.5)
        self.hands_factory.reset_mock()
        self.recognizer(static_image_mode=True, min_detection_confidence=0.8,
                        min_tracking_confidence=0.6)
        self.hands_factory.assert_called_once_with(
            static_image_mode=True, max_num_hands=2,
            min_detection_confidence=0.8, min_tracking_confidence=0.6)

    def test_REQ_002_confidence_validation(self):
        """REQ-002 DES-005: reject out-of-range confidence before allocating Hands."""
        for name in ('min_detection_confidence', 'min_tracking_confidence'):
            for value in (-0.01, 1.01, float('nan'), float('inf'), -float('inf')):
                with self.subTest(name=name, value=value):
                    with self.assertRaises(ValueError):
                        self.recognizer(**{name: value})
        self.hands_factory.assert_not_called()
        for value in (0.0, 1.0):
            with self.subTest(boundary=value):
                self.recognizer(min_detection_confidence=value,
                                min_tracking_confidence=value)

    def test_REQ_002_invalid_images_raise_value_error(self):
        """REQ-002 DES-006: require nonempty HxWx3 uint8 ndarray input."""
        recognizer = self.recognizer()
        invalid = [None, [], [[[0, 0, 0]]], np.array(1, dtype=np.uint8),
                   np.zeros((2, 3), dtype=np.uint8),
                   np.zeros((2, 3, 1), dtype=np.uint8),
                   np.zeros((2, 3, 4), dtype=np.uint8),
                   np.zeros((1, 2, 3, 3), dtype=np.uint8),
                   np.zeros((0, 3, 3), dtype=np.uint8),
                   np.zeros((2, 0, 3), dtype=np.uint8),
                   np.zeros((2, 3, 3), dtype=np.float32),
                   np.zeros((2, 3, 3), dtype=np.uint16)]
        for frame in invalid:
            with self.subTest(shape=getattr(frame, 'shape', None),
                              dtype=getattr(frame, 'dtype', None)):
                with self.assertRaises(ValueError):
                    recognizer.recognize(frame)
        self.hands.process.assert_not_called()

    def test_REQ_002_bgr_to_rgb_without_input_mutation(self):
        """REQ-002 DES-006/3.1: pass RGB pixels to Hands and preserve BGR input."""
        recognizer = self.recognizer()
        frame = np.array([[[10, 20, 30], [40, 50, 60]]], dtype=np.uint8)
        original = frame.copy()
        recognizer.recognize(frame)
        self.hands.process.assert_called_once()
        np.testing.assert_array_equal(self.hands.process.call_args.args[0],
                                      original[:, :, ::-1])
        np.testing.assert_array_equal(frame, original)

    def test_REQ_002_no_hand(self):
        """REQ-002 DES-006: absent detections return NO_HAND with no coordinates."""
        recognizer = self.recognizer()
        for detections in (None, []):
            with self.subTest(detections=detections):
                self.hands.process.return_value = SimpleNamespace(
                    multi_hand_landmarks=detections)
                self.assertEqual(recognizer.recognize(self.frame),
                                 RecognitionResult(RecognitionStatus.NO_HAND))

    def test_REQ_002_one_hand_uses_existing_classifier_and_xy_mean(self):
        """REQ-002 AC-002-1/7: classify all six gestures for either hand."""
        recognizer = self.recognizer()
        for pattern, gesture in POSES.items():
            for mirror in (False, True):
                with self.subTest(gesture=gesture, mirror=mirror):
                    points = transform(make_hand(pattern), mirror, 30)
                    with patch.object(gesture_recognizer, 'classify_hand_landmarks',
                                      wraps=classify_hand_landmarks) as classify:
                        result = self.detect(recognizer, points)
                        classify.assert_called_once_with(points)
                    self.assertEqual((result.status, result.gesture),
                                     (RecognitionStatus.VALID, gesture))
                    self.assert_center(result, tuple(
                        sum(p[i] for p in points) / 21 for i in (0, 1)))

    def test_REQ_002_invalid_pose_keeps_hand_center_and_tracking(self):
        """REQ-002 AC-002-6/7: invalid pose retains its detected hand as target."""
        recognizer = self.recognizer()
        invalid = self.hand_at((0.7, 0.6), (True, False, False, False, False))
        result = self.detect(recognizer, invalid)
        self.assertEqual((result.status, result.gesture),
                         (RecognitionStatus.INVALID_POSE, None))
        self.assert_center(result, (0.7, 0.6))
        self.assert_center(self.detect(recognizer, self.hand_at((0.1, 0.1)),
                                       self.hand_at((0.71, 0.6))), (0.71, 0.6))

    def test_REQ_002_first_multiple_hands_choose_index_zero(self):
        """REQ-002 AC-002-6: initial selection uses detection index zero."""
        recognizer = self.recognizer()
        result = self.detect(recognizer, self.hand_at((0.8, 0.7)),
                             self.hand_at((0.2, 0.3)))
        self.assert_center(result, (0.8, 0.7))

    def test_REQ_002_tracking_survives_detection_order_changes(self):
        """REQ-002 AC-002-6: tracking follows the moving target across reordering."""
        recognizer = self.recognizer()
        for centers, expected in (
                ([(0.7, 0.7), (0.1, 0.2)], (0.7, 0.7)),
                ([(0.1, 0.2), (0.65, 0.65)], (0.65, 0.65)),
                ([(0.5, 0.5), (0.1, 0.2)], (0.5, 0.5)),
                ([(0.9, 0.9), (0.35, 0.35)], (0.35, 0.35))):
            self.assert_center(self.detect(recognizer, *map(self.hand_at, centers)),
                               expected)

    def test_REQ_002_nearest_hand_within_threshold(self):
        """REQ-002 AC-002-6: prefer the nearest candidate within distance 0.25."""
        recognizer = self.recognizer()
        self.detect(recognizer, self.hand_at((0.5, 0.5)))
        self.assert_center(self.detect(recognizer, self.hand_at((0.7, 0.5)),
                                       self.hand_at((0.55, 0.5))), (0.55, 0.5))

    def test_REQ_002_euclidean_threshold_boundary(self):
        """REQ-002 AC-002-6: include 0.25 and reject larger diagonal distances."""
        recognizer = self.recognizer()
        for offset, expected in (((0.25, 0), (0.75, 0.5)),
                                 ((0.2501, 0), (0.1, 0.1)),
                                 ((0.2, 0.2), (0.1, 0.1))):
            with self.subTest(offset=offset):
                recognizer.reset_tracking()
                # Constant points make exact boundary arithmetic reproducible.
                self.detect(recognizer, [(0.5, 0.5, 0.0)] * 21)
                result = self.detect(recognizer, [(0.1, 0.1, 0.0)] * 21,
                                     [(0.5 + offset[0], 0.5 + offset[1], 0.0)] * 21)
                self.assert_center(result, expected)

    def test_REQ_002_lost_target_falls_back_and_updates_tracking(self):
        """REQ-002 AC-002-6: choose index zero when no candidate is close."""
        recognizer = self.recognizer()
        self.detect(recognizer, self.hand_at((0.8, 0.8)))
        self.assert_center(self.detect(recognizer, self.hand_at((0.1, 0.1)),
                                       self.hand_at((0.4, 0.4))), (0.1, 0.1))
        self.assert_center(self.detect(recognizer, self.hand_at((0.4, 0.4)),
                                       self.hand_at((0.12, 0.1))), (0.12, 0.1))

    def test_REQ_002_reset_tracking_selects_first_hand(self):
        """REQ-002 DES-008: reset discards tracking without rebuilding Hands."""
        recognizer = self.recognizer()
        self.detect(recognizer, self.hand_at((0.7, 0.7)))
        self.assertIsNone(recognizer.reset_tracking())
        self.assertIsNone(recognizer.reset_tracking())
        self.assert_center(self.detect(recognizer, self.hand_at((0.1, 0.1)),
                                       self.hand_at((0.71, 0.7))), (0.1, 0.1))
        self.hands_factory.assert_called_once()
        self.hands.close.assert_not_called()

    def test_REQ_007_close_releases_hands(self):
        """REQ-007 AC-007-3 / DES-009: release the allocated Hands resource."""
        recognizer = self.recognizer()
        self.assertIsNone(recognizer.close())
        self.hands.close.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
