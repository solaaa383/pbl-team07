r"""Real MediaPipe evaluation for NFR-002 / REQ-002, DES-005/006/007.

Run from the repository root (camera test skipped unless RUN_CAMERA_PERF=1):
    .\.venv\Scripts\python.exe -B -m unittest tests/test_recognition_performance.py -v

To explicitly run the real camera measurement yourself in PowerShell:
    $env:RUN_CAMERA_PERF = "1"
    try {
        .\.venv\Scripts\python.exe -B -m unittest tests.test_recognition_performance.TestRecognitionPerformance.test_REQ_002_NFR_002_camera_latency -v
    } finally {
        Remove-Item Env:RUN_CAMERA_PERF
    }

Without RUN_CAMERA_PERF=1, only the camera test is skipped. A skip means the
NFR-002 inference latency is NOT evaluated; it does not establish a pass.

For the camera test, close other camera apps and hold one hand palm-forward
40-80 cm from camera 0 in normal indoor light against a simple background.
Keep it visible until 100 frames finish. No images or video are saved.
Unavailable measurement conditions FAIL; they are never counted as a pass.
"""

from collections import Counter
import csv
from importlib.metadata import version
import os
import platform
from pathlib import Path
import time
import unittest

import cv2
import numpy as np

from src.gesture_recognizer import GestureRecognizer
from src.game_logic import GestureType, RecognitionStatus


DATA_DIR = Path(__file__).resolve().parents[1] / 'data' / 'test_images'


def report_environment():
    """Print measurement provenance without importing PyQt5 before MediaPipe."""
    cpu = platform.processor() or platform.machine()
    if platform.system() == 'Windows':
        import winreg
        with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
            cpu = winreg.QueryValueEx(key, 'ProcessorNameString')[0].strip()
    print(f'\nNFR-002 environment: CPU={cpu}; OS={platform.platform()}; '
          f'Python={platform.python_version()}', flush=True)
    print(f'OpenCV={cv2.__version__}; MediaPipe={version("mediapipe")}; '
          f'NumPy={np.__version__}; PyQt5={version("PyQt5")}', flush=True)


class TestRecognitionPerformance(unittest.TestCase):
    """NFR-002 / REQ-002: real inference, without mocks or dataset changes."""

    def test_REQ_002_NFR_002_accuracy(self):
        """NFR-002 / REQ-002: at least 24 of all 30 labeled images match."""
        report_environment()
        with (DATA_DIR / 'labels.csv').open(encoding='utf-8-sig', newline='') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 30, 'NFR-002 requires exactly 30 labels')
        filenames = [row['filename'] for row in rows]
        self.assertEqual(len(set(filenames)), 30, 'Duplicate image filenames')
        labels = [GestureType(int(row['label'])) for row in rows]
        self.assertEqual(Counter(labels), Counter({g: 5 for g in GestureType}))
        self.assertEqual({row['handedness'] for row in rows}, {'left', 'right'})
        image_files = {p.name for p in DATA_DIR.iterdir()
                       if p.suffix.lower() in {'.jpg', '.jpeg', '.png'}}
        self.assertEqual(set(filenames), image_files, 'Every image must be used')

        recognizer = GestureRecognizer(static_image_mode=True)
        self.addCleanup(recognizer.close)
        correct = Counter()
        errors = []
        for row, expected in zip(rows, labels):
            path = DATA_DIR / row['filename']
            self.assertEqual(path.parent, DATA_DIR)
            # imdecode supports non-ASCII repository paths on Windows too.
            frame = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
            self.assertIsNotNone(frame, f'Cannot decode {path.name}')
            recognizer.reset_tracking()  # independent still images
            result = recognizer.recognize(frame)
            if result.status == RecognitionStatus.VALID and result.gesture == expected:
                correct[expected] += 1
            else:
                actual = (result.gesture.name if result.gesture is not None
                          else result.status.name)
                errors.append((path.name, expected.name, actual))

        total = sum(correct.values())
        print(f'\nNFR-002 accuracy: {total}/30 = {total / 30:.2%}', flush=True)
        for gesture in GestureType:
            print(f'  {gesture.name}: {correct[gesture]}/5 = '
                  f'{correct[gesture] / 5:.2%}', flush=True)
        for filename, expected, actual in errors:
            print(f'  MISMATCH {filename}: expected={expected}, actual={actual}',
                  flush=True)
        if not errors:
            print('  Mismatches: none', flush=True)
        self.assertGreaterEqual(total, 24, 'NFR-002 accuracy must be >= 80%')

    def test_REQ_002_NFR_002_camera_latency(self):
        """NFR-002 / REQ-002: mean recognize time <=100 ms on 100 live frames."""
        if os.environ.get('RUN_CAMERA_PERF') != '1':
            self.skipTest('RUN_CAMERA_PERF is not 1: real camera test disabled; '
                          'NFR-002 inference latency NOT evaluated (not a pass)')
        report_environment()
        print('\nNFR-002 camera: hold one hand palm-forward 40-80 cm from camera 0. '
              'Waiting up to 30 s for a detected hand; then keep it visible for '
              '100 consecutive 640x480 frames. No recording.', flush=True)
        camera = cv2.VideoCapture(0)
        self.addCleanup(camera.release)
        self.assertTrue(camera.isOpened(),
                        'MEASUREMENT UNAVAILABLE: cannot open real camera 0')
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        recognizer = GestureRecognizer(static_image_mode=False)
        self.addCleanup(recognizer.close)

        def read_frame():
            ok, frame = camera.read()  # capture waiting is outside the timer
            self.assertTrue(ok and frame is not None,
                            'MEASUREMENT UNAVAILABLE: camera read failed')
            self.assertEqual(frame.shape, (480, 640, 3),
                             'MEASUREMENT UNAVAILABLE: camera must deliver 640x480')
            return frame

        deadline = time.perf_counter() + 30.0
        while time.perf_counter() < deadline:
            # Warm up actual inference outside timing, including lazy model init.
            result = recognizer.recognize(read_frame())
            if result.status != RecognitionStatus.NO_HAND:
                break
        else:
            self.fail('MEASUREMENT UNAVAILABLE: no hand detected within 30 s; '
                      'hold a hand in view and rerun the test')

        durations = []
        no_hand = 0
        try:
            for _ in range(100):
                frame = read_frame()
                start = time.perf_counter()
                result = recognizer.recognize(frame)
                elapsed = time.perf_counter() - start
                durations.append(elapsed * 1000.0)
                no_hand += result.status == RecognitionStatus.NO_HAND
        finally:
            if durations:
                print(f'\nNFR-002 inference: frames={len(durations)}/100; '
                      f'mean={sum(durations) / len(durations):.3f} ms; '
                      f'min={min(durations):.3f} ms; max={max(durations):.3f} ms; '
                      f'NO_HAND={no_hand}', flush=True)
        self.assertEqual(len(durations), 100, 'Incomplete measurement')
        self.assertEqual(no_hand, 0, 'MEASUREMENT INVALID: hand missing in '
                         f'{no_hand}/100 frames; keep hand visible and rerun')
        self.assertLessEqual(sum(durations) / 100, 100.0,
                             'NFR-002 mean inference time must be <= 100 ms')


if __name__ == '__main__':
    unittest.main()
