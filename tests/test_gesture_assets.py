from pathlib import Path
import unittest

import cv2
import numpy as np

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_IMAGES_DIR = ROOT_DIR / "assets" / "images"
EXPECTED_FILENAMES = [f"gesture_{i}.png" for i in range(6)]
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class TestGestureAssets(unittest.TestCase):
    """T-008 お題用ジェスチャー PNG イラスト画像（6種）のテスト（REQ-001 / D-16 / D-28）。"""

    def test_req_001_all_six_gesture_png_files_exist(self) -> None:
        """REQ-001 / design.md 3.3: gesture_0.png 〜 gesture_5.png が assets/images/ に存在することを確認する。"""
        for filename in EXPECTED_FILENAMES:
            path = ASSETS_IMAGES_DIR / filename
            with self.subTest(filename=filename):
                self.assertTrue(path.is_file(), f"お題画像が見つかりません: {path}")
                self.assertGreater(path.stat().st_size, 0, f"お題画像が空ファイルです: {path}")

    def test_req_001_gesture_png_files_are_valid_and_loadable(self) -> None:
        """REQ-001 / D-16: 6種の PNG 画像が壊れておらず、PNG 署名・OpenCV・PyQt5 (QImage) で有効に読み込めることを確認する。"""
        from PyQt5.QtGui import QImage

        for filename in EXPECTED_FILENAMES:
            path = ASSETS_IMAGES_DIR / filename
            with self.subTest(filename=filename):
                self.assertTrue(path.is_file(), f"お題画像が見つかりません: {path}")

                raw = path.read_bytes()
                self.assertTrue(
                    raw.startswith(PNG_SIGNATURE),
                    f"PNG ファイルシグネチャが不正です: {path}",
                )

                img_cv = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
                self.assertIsNotNone(img_cv, f"OpenCV で画像を読み込めません: {path}")
                self.assertEqual(img_cv.ndim, 3, f"画像チャンネル次元が不正です: {path}")
                self.assertIn(img_cv.shape[2], (3, 4), f"RGB/RGBA 形式ではありません: {path}")
                self.assertGreaterEqual(img_cv.shape[0], 64, f"画像高さが小さすぎます: {path}")
                self.assertGreaterEqual(img_cv.shape[1], 64, f"画像幅が小さすぎます: {path}")
                self.assertEqual(img_cv.dtype, np.uint8, f"uint8 画像ではありません: {path}")

                if img_cv.shape[2] == 4:
                    alpha = img_cv[:, :, 3]
                    self.assertGreater(int(alpha.max()), 0, f"全画素が完全透過です: {path}")

                qimg = QImage(str(path))
                self.assertFalse(qimg.isNull(), f"PyQt5 QImage で画像を読み込めません: {path}")
                self.assertEqual(qimg.width(), img_cv.shape[1])
                self.assertEqual(qimg.height(), img_cv.shape[0])

    def test_req_001_gesture_png_files_are_distinct(self) -> None:
        """REQ-001 / D-28: 6種のジェスチャー画像がそれぞれ異なる画像内容であることを確認する。"""
        image_bytes: dict[str, bytes] = {}
        for filename in EXPECTED_FILENAMES:
            path = ASSETS_IMAGES_DIR / filename
            self.assertTrue(path.is_file(), f"お題画像が見つかりません: {path}")
            img_cv = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
            self.assertIsNotNone(img_cv, f"OpenCV で画像を読み込めません: {path}")
            image_bytes[filename] = img_cv.tobytes()

        self.assertEqual(
            len(set(image_bytes.values())),
            len(EXPECTED_FILENAMES),
            "6種のジェスチャー画像に重複（同一内容の画像）が含まれています。",
        )


if __name__ == "__main__":
    unittest.main()
