"""OpenCV camera input (DES-001--DES-004)."""

import cv2
import numpy as np


class CameraCapture:
    """Manage camera frames and resources for REQ-002 and REQ-007."""

    def __init__(self, device_index: int = 0, width: int = 640,
                 height: int = 480) -> None:
        """DES-001: retain settings without opening a device."""
        if device_index < 0 or width <= 0 or height <= 0:
            raise ValueError("device_index must be >= 0; width and height must be > 0")
        self._device_index = device_index
        self._width = width
        self._height = height
        self._capture = None

    def open(self) -> bool:
        """DES-002: configure the camera and verify an initial frame."""
        self.release()
        try:
            self._capture = cv2.VideoCapture(self._device_index)
            if (self._capture.isOpened()
                    and self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, self._width)
                    and self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self._height)
                    and self.read_frame() is not None):
                return True
        except cv2.error:
            pass
        self.release()
        return False

    def read_frame(self) -> np.ndarray | None:
        """DES-003: return a current uint8 BGR frame, or None on failure."""
        if self._capture is None:
            return None
        try:
            success, frame = self._capture.read()
        except cv2.error:
            return None
        if (not success or not isinstance(frame, np.ndarray)
                or frame.dtype != np.uint8 or frame.ndim != 3
                or frame.shape[2] != 3 or frame.size == 0):
            return None
        return frame

    def release(self) -> None:
        """DES-004: detach and release a handle safely, at most once."""
        capture = self._capture
        self._capture = None
        if capture is not None:
            try:
                capture.release()
            except cv2.error:
                pass
