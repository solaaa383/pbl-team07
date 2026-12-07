"""T-003 camera contracts (DES-001--DES-004, REQ-002, REQ-007)."""

import unittest
from unittest.mock import Mock, call, patch

import cv2
import numpy as np

from src.camera import CameraCapture


class TestCameraCapture(unittest.TestCase):
    def setUp(self):
        self.capture = Mock()
        self.capture.isOpened.return_value = True
        self.capture.set.return_value = True
        self.frame = np.full((480, 640, 3), (11, 73, 201), dtype=np.uint8)
        self.capture.read.return_value = (True, self.frame)
        patcher = patch("cv2.VideoCapture", return_value=self.capture)
        self.factory = patcher.start()
        self.addCleanup(patcher.stop)

    def test_REQ_002_REQ_007_constructor_does_not_open(self):
        """REQ-002, REQ-007 / DES-001: construction leaves camera unopened."""
        camera = CameraCapture()
        self.factory.assert_not_called()
        self.assertIsNone(camera.read_frame())
        self.capture.read.assert_not_called()

    def test_REQ_002_REQ_007_invalid_argument_ranges(self):
        """REQ-002, REQ-007 / DES-001: reject out-of-range arguments."""
        for kwargs in ({"device_index": -1}, {"width": 0}, {"width": -1},
                       {"height": 0}, {"height": -1}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    CameraCapture(**kwargs)
        self.factory.assert_not_called()

    def test_REQ_002_open_sets_default_resolution_before_initial_read(self):
        """REQ-002 / DES-002: set 640x480 and verify initial readability."""
        camera = CameraCapture()
        self.assertIs(camera.open(), True)
        self.factory.assert_called_once_with(0)
        self.capture.assert_has_calls([
            call.isOpened(), call.set(cv2.CAP_PROP_FRAME_WIDTH, 640),
            call.set(cv2.CAP_PROP_FRAME_HEIGHT, 480), call.read(),
        ])
        self.capture.release.assert_not_called()

    def test_REQ_002_open_preserves_custom_settings(self):
        """REQ-002 / DES-001, DES-002: retain device and requested size."""
        camera = CameraCapture(device_index=2, width=320, height=240)
        self.assertIs(camera.open(), True)
        self.factory.assert_called_once_with(2)
        self.capture.set.assert_has_calls([
            call(cv2.CAP_PROP_FRAME_WIDTH, 320),
            call(cv2.CAP_PROP_FRAME_HEIGHT, 240),
        ])

    def test_REQ_007_unavailable_camera_is_released(self):
        """REQ-007 AC-007-1 / DES-002: unavailable device returns False."""
        self.capture.isOpened.return_value = False
        camera = CameraCapture()
        self.assertIs(camera.open(), False)
        self.capture.release.assert_called_once_with()
        self.capture.read.assert_not_called()
        self.assertIsNone(camera.read_frame())

    def test_REQ_007_initial_read_failure_is_released(self):
        """REQ-007 AC-007-1 / DES-002: failed initial frame rejects open."""
        for result in ((False, None), (False, self.frame), (True, None)):
            with self.subTest(result_ok=result[0], frame_none=result[1] is None):
                self.capture.reset_mock()
                self.capture.read.return_value = result
                camera = CameraCapture()
                self.assertIs(camera.open(), False)
                self.capture.release.assert_called_once_with()
                self.assertIsNone(camera.read_frame())

    def test_REQ_007_resolution_setting_failure_is_released(self):
        """REQ-007 AC-007-1 / DES-002: failed size setting rejects open."""
        for results in ((False,), (True, False)):
            with self.subTest(results=results):
                self.capture.reset_mock()
                self.capture.set.side_effect = results
                camera = CameraCapture()
                self.assertIs(camera.open(), False)
                self.capture.release.assert_called_once_with()
                self.assertIsNone(camera.read_frame())

    def test_REQ_007_open_converts_opencv_errors_to_false(self):
        """REQ-007 AC-007-1 / DES-002: OpenCV failures do not escape."""
        for method in ("isOpened", "set", "read"):
            with self.subTest(method=method):
                self.capture.reset_mock()
                getattr(self.capture, method).side_effect = cv2.error("failure")
                camera = CameraCapture()
                self.assertIs(camera.open(), False)
                self.capture.release.assert_called_once_with()
                self.assertIsNone(camera.read_frame())
                getattr(self.capture, method).side_effect = None

    def test_REQ_007_capture_creation_error_returns_false(self):
        """REQ-007 AC-007-1 / DES-002: capture creation may fail safely."""
        self.factory.side_effect = cv2.error("failure")
        camera = CameraCapture()
        self.assertIs(camera.open(), False)
        self.assertIsNone(camera.read_frame())
        camera.release()

    def test_REQ_002_read_returns_current_uint8_bgr_frame(self):
        """REQ-002 / DES-003: return the current frame without color changes."""
        camera = CameraCapture()
        self.assertTrue(camera.open())
        current = np.full((480, 640, 3), (3, 42, 219), dtype=np.uint8)
        self.capture.read.return_value = (True, current)
        result = camera.read_frame()
        self.assertIsInstance(result, np.ndarray)
        self.assertEqual(result.shape, (480, 640, 3))
        self.assertEqual(result.dtype, np.uint8)
        np.testing.assert_array_equal(result, current)
        self.assertEqual(self.capture.read.call_count, 2)

    def test_REQ_002_read_failure_returns_none_and_can_recover(self):
        """REQ-002 / DES-003: transient read failure returns None."""
        camera = CameraCapture()
        self.assertTrue(camera.open())
        for result in ((False, None), (False, self.frame), (True, None)):
            with self.subTest(result_ok=result[0], frame_none=result[1] is None):
                self.capture.read.return_value = result
                self.assertIsNone(camera.read_frame())
        self.capture.read.return_value = (True, self.frame)
        np.testing.assert_array_equal(camera.read_frame(), self.frame)

    def test_REQ_002_read_opencv_error_returns_none(self):
        """REQ-002 / DES-003: OpenCV read exceptions do not escape."""
        camera = CameraCapture()
        self.assertTrue(camera.open())
        self.capture.read.side_effect = cv2.error("failure")
        self.assertIsNone(camera.read_frame())

    def test_REQ_007_release_is_idempotent(self):
        """REQ-007 AC-007-3 / DES-004: release once and stop reading."""
        camera = CameraCapture()
        self.assertTrue(camera.open())
        self.capture.read.reset_mock()
        self.assertIsNone(camera.release())
        self.assertIsNone(camera.release())
        self.capture.release.assert_called_once_with()
        self.assertIsNone(camera.read_frame())
        self.capture.read.assert_not_called()

    def test_REQ_007_release_before_open_is_safe(self):
        """REQ-007 AC-007-3 / DES-004: unopened release is harmless."""
        camera = CameraCapture()
        self.assertIsNone(camera.release())
        self.assertIsNone(camera.release())
        self.factory.assert_not_called()

    def test_REQ_007_release_opencv_error_does_not_escape(self):
        """REQ-007 AC-007-3 / DES-004: release errors do not escape."""
        camera = CameraCapture()
        self.assertTrue(camera.open())
        self.capture.release.side_effect = cv2.error("failure")
        self.assertIsNone(camera.release())
        self.assertIsNone(camera.release())
        self.assertIsNone(camera.read_frame())
        self.capture.release.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
