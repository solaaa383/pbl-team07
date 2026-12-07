"""MediaPipe hand tracking and gesture classification (REQ-002, DES-005-009)."""

from collections.abc import Sequence
from math import acos, degrees, dist, sqrt

import cv2
import mediapipe as mp
import numpy as np

from src.game_logic import GestureType, RecognitionResult, RecognitionStatus


# Initial geometric thresholds, to be evaluated with real images in T-014.
# 1.1 follows the example in design.md 3.2: require a 10% tip reach margin.
_FINGER_REACH_RATIO = 1.1
# Allow 20 degrees of flexion from a straight (180 degree) PIP/IP joint.
_EXTENDED_ANGLE_DEGREES = 160.0
# Half a palm width separates an abducted thumb from one folded near index MCP.
_THUMB_SEPARATION_RATIO = 0.5

_GESTURES = {
    (False, False, False, False, False): GestureType.ROCK,
    (False, True, False, False, False): GestureType.ONE,
    (False, True, True, False, False): GestureType.TWO,
    (False, True, True, True, False): GestureType.THREE,
    (False, True, True, True, True): GestureType.FOUR,
    (True, True, True, True, True): GestureType.FIVE,
}


def _joint_angle(before, joint, after) -> float:
    """Return the interior xyz angle; zero-length bones are not extended."""
    a = tuple(p - q for p, q in zip(before, joint))
    b = tuple(p - q for p, q in zip(after, joint))
    denominator = sqrt(sum(v * v for v in a) * sum(v * v for v in b))
    if denominator == 0.0:
        return 0.0
    cosine = sum(u * v for u, v in zip(a, b)) / denominator
    return degrees(acos(max(-1.0, min(1.0, cosine))))


def classify_hand_landmarks(
    landmarks: Sequence[tuple[float, float, float]],
) -> tuple[RecognitionStatus, GestureType | None]:
    """Classify 21 normalized xyz points without mutation (DES-007).

    Distances and angles use all three coordinates and are independent of
    reflection, rigid rotation and uniform scale in normalized coordinate space.
    PIP angles use MCP-PIP-DIP; the thumb IP angle uses MCP-IP-TIP.
    """
    if len(landmarks) != 21:
        raise ValueError("Expected exactly 21 hand landmarks")

    palm_width = dist(landmarks[5], landmarks[17])
    thumb_extended = (
        dist(landmarks[4], landmarks[17]) > dist(landmarks[2], landmarks[17])
        and dist(landmarks[4], landmarks[5]) > _THUMB_SEPARATION_RATIO * palm_width
        and _joint_angle(landmarks[2], landmarks[3], landmarks[4])
        >= _EXTENDED_ANGLE_DEGREES
    )
    extended = [thumb_extended]
    for mcp, pip, dip, tip in ((5, 6, 7, 8), (9, 10, 11, 12),
                               (13, 14, 15, 16), (17, 18, 19, 20)):
        extended.append(
            dist(landmarks[0], landmarks[tip])
            > _FINGER_REACH_RATIO * dist(landmarks[0], landmarks[pip])
            and _joint_angle(landmarks[mcp], landmarks[pip], landmarks[dip])
            >= _EXTENDED_ANGLE_DEGREES
        )

    gesture = _GESTURES.get(tuple(extended))
    if gesture is None:
        return RecognitionStatus.INVALID_POSE, None
    return RecognitionStatus.VALID, gesture


class GestureRecognizer:
    """Recognize one hand, preferring the previous frame's target (DES-005-009)."""

    def __init__(
        self,
        static_image_mode: bool = False,
        min_detection_confidence: float = 0.7,
        min_tracking_confidence: float = 0.5,
    ) -> None:
        for confidence in (min_detection_confidence, min_tracking_confidence):
            if not 0.0 <= confidence <= 1.0:
                raise ValueError("Confidence must be between 0.0 and 1.0")
        self._hand_center: tuple[float, float] | None = None
        self._hands = mp.solutions.hands.Hands(
            static_image_mode=static_image_mode,
            max_num_hands=2,
            min_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )

    def recognize(self, frame_bgr: np.ndarray) -> RecognitionResult:
        """Process a nonempty HxWx3 uint8 BGR frame before close (DES-006)."""
        if (not isinstance(frame_bgr, np.ndarray)
                or frame_bgr.dtype != np.uint8
                or frame_bgr.ndim != 3
                or frame_bgr.shape[2] != 3
                or frame_bgr.size == 0):
            raise ValueError("Expected a nonempty HxWx3 uint8 BGR image")

        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        detections = self._hands.process(frame_rgb).multi_hand_landmarks
        if not detections:
            self.reset_tracking()
            return RecognitionResult(RecognitionStatus.NO_HAND)

        hands = [[(point.x, point.y, point.z) for point in hand.landmark]
                 for hand in detections]
        centers = [(sum(point[0] for point in hand) / 21,
                    sum(point[1] for point in hand) / 21) for hand in hands]
        selected = 0
        if self._hand_center is not None:
            distances = [dist(self._hand_center, center) for center in centers]
            nearest = min(range(len(hands)), key=distances.__getitem__)
            if distances[nearest] <= 0.25:
                selected = nearest

        status, gesture = classify_hand_landmarks(hands[selected])
        self._hand_center = centers[selected]
        return RecognitionResult(status, gesture, self._hand_center)

    def reset_tracking(self) -> None:
        """Discard the target so the next detection selects index zero (DES-008)."""
        self._hand_center = None

    def close(self) -> None:
        """Release MediaPipe Hands resources (REQ-007, DES-009)."""
        if self._hands is not None:
            self._hands.close()
            self._hands = None
