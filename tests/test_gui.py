"""T-009 GameWindow ウィンドウ基盤・画像読込・キー入力のテスト（REQ-001, REQ-007, NFR-001 / DES-015, DES-017）。"""

import ast
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock

from src.game_logic import GestureType

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_IMAGES_DIR = ROOT_DIR / "assets" / "images"
GUI_MODULE_PATH = ROOT_DIR / "src" / "gui.py"


def _ensure_qapplication():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt5.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class TestGameWindowSetupAndInput(unittest.TestCase):
    """T-009: GameWindow.__init__ と keyPressEvent の単体テスト。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = _ensure_qapplication()

    def tearDown(self) -> None:
        self.app.processEvents()

    def _create_window(self, **kwargs):
        from src.gui import GameWindow

        window = GameWindow(**kwargs)
        self.addCleanup(window.close)
        self.addCleanup(window.deleteLater)
        return window

    def test_nfr_001_gui_module_respects_allowed_dependencies(self) -> None:
        """NFR-001 / design.md 2章: src/gui.py が cv2 や mediapipe に依存しないことを確認する。"""
        self.assertTrue(GUI_MODULE_PATH.is_file(), "src/gui.py が存在しません。")
        tree = ast.parse(GUI_MODULE_PATH.read_text(encoding="utf-8"))

        imported_top_modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported_top_modules.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                imported_top_modules.add(node.module.split(".")[0])

        self.assertNotIn("cv2", imported_top_modules)
        self.assertNotIn("mediapipe", imported_top_modules)

    def test_req_001_req_007_window_builds_required_ui_components(self) -> None:
        """REQ-001, REQ-007 / DES-015: 画面部品①〜⑩に対応するUI部品が構築されることを確認する。"""
        from PyQt5.QtWidgets import QLabel, QProgressBar, QWidget

        window = self._create_window(assets_dir=ASSETS_IMAGES_DIR)
        self.assertIsInstance(window, QWidget)

        required_labels = (
            "prompt_image_label",
            "prompt_name_label",
            "camera_label",
            "progress_label",
            "remaining_time_label",
            "guidance_label",
            "result_label",
            "shortcut_label",
            "error_label",
        )
        for attr in required_labels:
            with self.subTest(component=attr):
                widget = getattr(window, attr, None)
                self.assertIsInstance(widget, QLabel)
                self.assertIs(widget.window(), window)

        self.assertIsInstance(getattr(window, "remaining_time_bar", None), QProgressBar)
        self.assertIs(window.remaining_time_bar.window(), window)

        # 非回答フェーズ初期状態ではお題・残り時間・エラー表示は露出していないこと
        self.assertTrue(window.remaining_time_label.isHidden())
        self.assertTrue(window.remaining_time_bar.isHidden())
        self.assertTrue(window.error_label.isHidden())

    def test_req_007_shortcut_guidance_is_always_displayed_at_bottom(self) -> None:
        """REQ-007 AC-007-4 / DES-015: 画面下方に操作案内が常時表示されることを確認する。"""
        window = self._create_window(assets_dir=ASSETS_IMAGES_DIR)
        window.show()
        self.app.processEvents()

        self.assertEqual(window.shortcut_label.text(), "Enter: 開始・再挑戦 / Q: 終了")
        self.assertTrue(window.shortcut_label.isVisible())

        # 操作案内がカメラ映像・進行表示よりも下方に配置されていること
        shortcut_y = window.shortcut_label.geometry().y()
        camera_y = window.camera_label.geometry().y()
        progress_y = window.progress_label.geometry().y()
        self.assertGreater(shortcut_y, camera_y)
        self.assertGreater(shortcut_y, progress_y)

    def test_req_001_loads_all_six_gesture_png_images(self) -> None:
        """REQ-001 / DES-015: 6種類のジェスチャー PNG 画像がすべて読み込まれることを確認する。"""
        from PyQt5.QtGui import QPixmap

        for assets_arg in (ASSETS_IMAGES_DIR, str(ASSETS_IMAGES_DIR)):
            with self.subTest(assets_dir_type=type(assets_arg).__name__):
                window = self._create_window(assets_dir=assets_arg)
                self.assertEqual(set(window.gesture_pixmaps.keys()), set(GestureType))
                for gesture in GestureType:
                    pixmap = window.gesture_pixmaps[gesture]
                    self.assertIsInstance(pixmap, QPixmap)
                    self.assertFalse(pixmap.isNull(), f"{gesture.image_filename} の読込に失敗しました")

    def test_req_001_nfr_001_missing_and_corrupt_images_prepare_fallback_without_crash(self) -> None:
        """REQ-001, NFR-001 / DES-015: 画像欠損・破損時もクラッシュせず代替テキストを準備できることを確認する。"""
        from PyQt5.QtGui import QPixmap

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            # 1種は正常画像をコピー、1種は破損バイト列、1種は空ファイル、残りは欠損とする
            shutil.copy2(
                ASSETS_IMAGES_DIR / GestureType.ROCK.image_filename,
                tmp_path / GestureType.ROCK.image_filename,
            )
            (tmp_path / GestureType.TWO.image_filename).write_bytes(b"corrupted-not-a-png")
            (tmp_path / GestureType.THREE.image_filename).write_bytes(b"")

            window = self._create_window(assets_dir=tmp_path)

            # 正常ファイルのみ QPixmap が有効に読み込まれていること
            rock_pixmap = window.gesture_pixmaps[GestureType.ROCK]
            self.assertIsInstance(rock_pixmap, QPixmap)
            self.assertFalse(rock_pixmap.isNull())

            # 欠損・破損ファイルはクラッシュせず未読込(None)として扱われること
            for missing_or_corrupt in (
                GestureType.ONE,
                GestureType.TWO,
                GestureType.THREE,
                GestureType.FOUR,
                GestureType.FIVE,
            ):
                self.assertIsNone(window.gesture_pixmaps[missing_or_corrupt])

            # 代替テキストにジェスチャー名・指の組み合わせ・「画像なし」が含まれること
            self.assertEqual(set(window.gesture_fallback_texts.keys()), set(GestureType))
            expected_keywords = {
                GestureType.ROCK: ("グー", "すべての指", "画像なし"),
                GestureType.ONE: ("1本指", "人差し指", "画像なし"),
                GestureType.TWO: ("2本指", "人差し指", "中指", "画像なし"),
                GestureType.THREE: ("3本指", "人差し指", "中指", "薬指", "画像なし"),
                GestureType.FOUR: ("4本指", "親指以外", "画像なし"),
                GestureType.FIVE: ("5本指", "すべての指", "画像なし"),
            }
            for gesture, keywords in expected_keywords.items():
                fallback_text = window.gesture_fallback_texts[gesture]
                for kw in keywords:
                    self.assertIn(kw, fallback_text)

            self.assertEqual(
                window.gesture_fallback_texts[GestureType.TWO],
                "2本指：人差し指・中指（画像なし）",
            )

        # アセットディレクトリ自体が存在しない場合もクラッシュしないこと
        nonexistent_dir = Path(tmpdir) / "does_not_exist"
        window_no_dir = self._create_window(assets_dir=nonexistent_dir)
        for gesture in GestureType:
            self.assertIsNone(window_no_dir.gesture_pixmaps[gesture])
            self.assertIn("画像なし", window_no_dir.gesture_fallback_texts[gesture])

    def test_req_007_key_press_invokes_start_and_quit_callbacks(self) -> None:
        """REQ-007 AC-007-2, AC-007-3 / DES-017: Return/Enter/Q キーでコールバックが呼ばれることを確認する。"""
        from PyQt5.QtCore import Qt
        from PyQt5.QtTest import QTest

        on_start = Mock()
        on_quit = Mock()
        window = self._create_window(
            assets_dir=ASSETS_IMAGES_DIR,
            on_start=on_start,
            on_quit=on_quit,
        )
        window.show()
        self.app.processEvents()

        QTest.keyClick(window, Qt.Key_Return)
        on_start.assert_called_once_with()
        on_quit.assert_not_called()

        QTest.keyClick(window, Qt.Key_Enter)
        self.assertEqual(on_start.call_count, 2)
        on_quit.assert_not_called()

        QTest.keyClick(window, Qt.Key_Q)
        on_quit.assert_called_once_with()
        self.assertEqual(on_start.call_count, 2)

        # 無関係なキーではコールバックが呼ばれないこと
        QTest.keyClick(window, Qt.Key_A)
        self.assertEqual(on_start.call_count, 2)
        self.assertEqual(on_quit.call_count, 1)

    def test_req_007_key_press_without_callbacks_does_not_raise(self) -> None:
        """REQ-007 / DES-017: コールバック未指定時でもキー押下で例外が発生しないことを確認する。"""
        from PyQt5.QtCore import Qt
        from PyQt5.QtTest import QTest

        window = self._create_window(assets_dir=ASSETS_IMAGES_DIR, on_start=None, on_quit=None)
        window.show()
        self.app.processEvents()

        QTest.keyClick(window, Qt.Key_Return)
        QTest.keyClick(window, Qt.Key_Enter)
        QTest.keyClick(window, Qt.Key_Q)


if __name__ == "__main__":
    unittest.main()
