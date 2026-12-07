"""Landmark-only gesture classification (REQ-002, DES-007)."""

from collections.abc import Sequence
from math import acos, degrees, dist, sqrt

from src.game_logic import GestureType, RecognitionStatus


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
