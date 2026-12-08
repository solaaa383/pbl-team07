"""T-009 GameWindow ウィンドウ基盤・画像読込・キー入力のテスト（REQ-001, REQ-007, NFR-001 / DES-015, DES-017）。"""

import ast
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock

from src.game_logic import GameOverReason, GamePhase, GameSnapshot, GestureType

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
        """REQ-001, REQ-007 / DES-015: 画面部品①〜⑩および改善レイアウト部品が構築されることを確認する。"""
        from PyQt5.QtWidgets import QFrame, QLabel, QProgressBar, QWidget

        window = self._create_window(assets_dir=ASSETS_IMAGES_DIR)
        self.assertIsInstance(window, QWidget)

        required_labels = (
            "score_title_label",
            "result_label",
            "guidance_label",
            "guidance_sub_label",
            "progress_label",
            "prompt_box_header_label",
            "prompt_image_label",
            "prompt_name_label",
            "prompt_finger_label",
            "prompt_note_label",
            "prompt_hint_label",
            "camera_label",
            "remaining_time_label",
            "shortcut_label",
            "error_label",
        )
        for attr in required_labels:
            with self.subTest(component=attr):
                widget = getattr(window, attr, None)
                self.assertIsInstance(widget, QLabel)
                self.assertIs(widget.window(), window)

        for frame_attr in (
            "score_frame",
            "status_banner_frame",
            "progress_frame",
            "prompt_frame",
            "time_frame",
        ):
            with self.subTest(frame=frame_attr):
                frame = getattr(window, frame_attr, None)
                self.assertIsInstance(frame, QFrame)
                self.assertIs(frame.window(), window)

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


class TestGameWindowRender(unittest.TestCase):
    """T-010: GameWindow.render の状態描画・カメラ映像・代替表示の単体テスト。"""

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

    @staticmethod
    def _make_snapshot(
        phase: GamePhase = GamePhase.IDLE,
        prompts_count: int = 0,
        current_prompt: GestureType | None = None,
        current_prompt_index: int = 0,
        answer_index: int = 0,
        remaining_time: float = 0.0,
        total_time_limit: float = 0.0,
        score: int = 0,
        game_over_reason: GameOverReason = GameOverReason.NONE,
        error_message: str = "",
    ) -> GameSnapshot:
        return GameSnapshot(
            phase=phase,
            prompts_count=prompts_count,
            current_prompt=current_prompt,
            current_prompt_index=current_prompt_index,
            answer_index=answer_index,
            remaining_time=remaining_time,
            total_time_limit=total_time_limit,
            score=score,
            game_over_reason=game_over_reason,
            error_message=error_message,
        )

    def test_req_001_showing_prompt_displays_image_and_name(self) -> None:
        """REQ-001 AC-001-2 / DES-016: SHOWING_PROMPT でお題画像・名前・指の説明・初回案内を表示し残り時間を隠すことを確認する。"""
        window = self._create_window(assets_dir=ASSETS_IMAGES_DIR)
        window.show()
        self.app.processEvents()

        snapshot = self._make_snapshot(
            phase=GamePhase.SHOWING_PROMPT,
            prompts_count=3,
            current_prompt=GestureType.TWO,
            current_prompt_index=0,
            remaining_time=0.0,
            total_time_limit=9.0,
        )
        window.render(snapshot, None)

        self.assertEqual(window.guidance_label.text(), "お題を覚えてください")
        self.assertTrue(window.prompt_name_label.isVisible())
        self.assertEqual(window.prompt_name_label.text(), "2本指")
        self.assertTrue(window.prompt_finger_label.isVisible())
        self.assertEqual(window.prompt_finger_label.text(), "人差し指・中指")
        self.assertTrue(window.prompt_image_label.isVisible())
        pixmap = window.prompt_image_label.pixmap()
        self.assertIsNotNone(pixmap)
        self.assertFalse(pixmap.isNull())

        self.assertEqual(window.progress_label.text(), "提示：1 / 3")
        self.assertTrue(window.remaining_time_label.isHidden())
        self.assertTrue(window.remaining_time_bar.isHidden())
        self.assertTrue(window.shortcut_label.isVisible())

    def test_req_001_showing_prompt_missing_image_displays_fallback_text(self) -> None:
        """REQ-001, NFR-001 / DES-016: PNG欠損時は代替テキストでお題提示しクラッシュしないことを確認する。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            window = self._create_window(assets_dir=Path(tmpdir))
            window.show()
            self.app.processEvents()

            snapshot = self._make_snapshot(
                phase=GamePhase.SHOWING_PROMPT,
                prompts_count=3,
                current_prompt=GestureType.TWO,
                current_prompt_index=1,
                total_time_limit=9.0,
            )
            window.render(snapshot, None)

            self.assertTrue(window.prompt_name_label.isVisible())
            self.assertEqual(
                window.prompt_name_label.text(),
                "2本指：人差し指・中指（画像なし）",
            )
            self.assertTrue(window.prompt_image_label.isHidden())
            self.assertTrue(window.prompt_finger_label.isHidden())
            pixmap = window.prompt_image_label.pixmap()
            self.assertTrue(pixmap is None or pixmap.isNull())

    def test_req_001_non_showing_phases_hide_prompt_and_fallback_text(self) -> None:
        """REQ-001 AC-001-3, AC-001-4 / DES-016: 空白中および回答中等の非提示フェーズで直前のお題画像・名前・指説明・代替テキストを残さず隠すことを確認する。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            shutil.copy2(
                ASSETS_IMAGES_DIR / GestureType.ROCK.image_filename,
                tmp_path / GestureType.ROCK.image_filename,
            )
            window = self._create_window(assets_dir=tmp_path)
            window.show()
            self.app.processEvents()

            # 画像あり提示 -> 空白中・回答中へ遷移
            window.render(
                self._make_snapshot(
                    phase=GamePhase.SHOWING_PROMPT,
                    prompts_count=3,
                    current_prompt=GestureType.ROCK,
                    current_prompt_index=0,
                    total_time_limit=9.0,
                ),
                None,
            )
            self.assertTrue(window.prompt_image_label.isVisible())
            self.assertTrue(window.prompt_finger_label.isVisible())

            for hidden_phase in (
                GamePhase.PROMPT_BLANK,
                GamePhase.ANSWERING,
                GamePhase.COOLDOWN,
                GamePhase.ROUND_CLEAR,
                GamePhase.GAME_OVER,
                GamePhase.IDLE,
            ):
                with self.subTest(source="image", phase=hidden_phase):
                    window.render(
                        self._make_snapshot(
                            phase=hidden_phase,
                            prompts_count=3,
                            current_prompt=None,
                            remaining_time=5.0
                            if hidden_phase in (GamePhase.ANSWERING, GamePhase.COOLDOWN)
                            else 0.0,
                            total_time_limit=9.0,
                        ),
                        None,
                    )
                    self.assertTrue(window.prompt_name_label.isHidden())
                    self.assertEqual(window.prompt_name_label.text(), "")
                    self.assertTrue(window.prompt_finger_label.isHidden())
                    self.assertEqual(window.prompt_finger_label.text(), "")
                    self.assertTrue(window.prompt_note_label.isHidden())
                    self.assertTrue(window.prompt_image_label.isHidden())
                    pixmap = window.prompt_image_label.pixmap()
                    self.assertTrue(pixmap is None or pixmap.isNull())
                    self.assertNotIn("グー", window.prompt_hint_label.text())
                    self.assertNotIn("すべての指", window.prompt_hint_label.text())

            # 代替テキスト提示 -> 回答中へ遷移
            window.render(
                self._make_snapshot(
                    phase=GamePhase.SHOWING_PROMPT,
                    prompts_count=3,
                    current_prompt=GestureType.TWO,
                    current_prompt_index=1,
                    total_time_limit=9.0,
                ),
                None,
            )
            self.assertIn("画像なし", window.prompt_name_label.text())

            window.render(
                self._make_snapshot(
                    phase=GamePhase.ANSWERING,
                    prompts_count=3,
                    remaining_time=9.0,
                    total_time_limit=9.0,
                ),
                None,
            )
            self.assertTrue(window.prompt_name_label.isHidden())
            self.assertEqual(window.prompt_name_label.text(), "")
            self.assertTrue(window.prompt_finger_label.isHidden())
            self.assertEqual(window.prompt_finger_label.text(), "")
            self.assertTrue(window.prompt_image_label.isHidden())

    def test_req_002_req_003_req_005_answering_and_cooldown_display_and_hide_gesture_names(self) -> None:
        """REQ-002, REQ-003 AC-003-3, REQ-005 AC-005-2 / DES-016: 回答受付中と受付停止中の色・文言・進行表示・お題ボックス隠しとジェスチャー名非表示を確認する。"""
        window = self._create_window(assets_dir=ASSETS_IMAGES_DIR)
        window.show()
        self.app.processEvents()

        gesture_names = tuple(g.display_name for g in GestureType)
        labels_to_check = (
            window.score_title_label,
            window.progress_label,
            window.result_label,
            window.guidance_label,
            window.guidance_sub_label,
            window.error_label,
            window.prompt_box_header_label,
            window.prompt_name_label,
            window.prompt_finger_label,
            window.prompt_note_label,
            window.prompt_hint_label,
            window.prompt_image_label,
            window.remaining_time_label,
            window.shortcut_label,
            window.camera_label,
        )

        # ANSWERING フェーズ: 青色「回答してください。」＋補足＋お題ボックス維持でヒント隠し
        window.render(
            self._make_snapshot(
                phase=GamePhase.ANSWERING,
                prompts_count=4,
                answer_index=2,
                remaining_time=7.5,
                total_time_limit=12.0,
                score=3,
            ),
            None,
        )
        self.assertEqual(window.progress_label.text(), "回答：3 / 4")
        self.assertEqual(window.guidance_label.text(), "回答してください。")
        self.assertEqual(
            window.guidance_sub_label.text(), "回答受付中：ポーズを0.5秒キープ"
        )
        answering_banner_style = (
            window.status_banner_frame.styleSheet() + window.guidance_label.styleSheet()
        ).lower()
        self.assertIn("#1d4ed8", answering_banner_style)
        self.assertTrue(window.prompt_frame.isVisible())
        self.assertTrue(window.prompt_hint_label.isVisible())
        self.assertEqual(
            window.prompt_hint_label.text(), "覚えた順番で回答してください"
        )
        self.assertTrue(window.prompt_image_label.isHidden())
        self.assertTrue(window.prompt_name_label.isHidden())
        self.assertTrue(window.prompt_finger_label.isHidden())
        self.assertTrue(window.remaining_time_label.isVisible())
        self.assertIn("7.5", window.remaining_time_label.text())
        self.assertTrue(window.remaining_time_bar.isVisible())
        self.assertGreater(window.remaining_time_bar.value(), 0)
        self.assertLess(window.remaining_time_bar.value(), 1000)
        for label in labels_to_check:
            for gname in gesture_names:
                self.assertNotIn(gname, label.text())

        # COOLDOWN フェーズ: 赤色「次のポーズを準備」＋補足＋次回答番号表示＋お題ボックス隠し
        window.render(
            self._make_snapshot(
                phase=GamePhase.COOLDOWN,
                prompts_count=4,
                answer_index=3,
                remaining_time=5.0,
                total_time_limit=12.0,
                score=3,
            ),
            None,
        )
        self.assertEqual(window.progress_label.text(), "次の回答：4 / 4")
        self.assertEqual(window.guidance_label.text(), "次のポーズを準備")
        self.assertEqual(
            window.guidance_sub_label.text(),
            "受付停止中：次の回答に切り替えています",
        )
        cooldown_banner_style = (
            window.status_banner_frame.styleSheet() + window.guidance_label.styleSheet()
        ).lower()
        self.assertIn("#b91c1c", cooldown_banner_style)
        self.assertNotEqual(answering_banner_style, cooldown_banner_style)
        self.assertTrue(window.prompt_frame.isVisible())
        self.assertTrue(window.prompt_hint_label.isVisible())
        self.assertEqual(
            window.prompt_hint_label.text(), "覚えた順番で回答してください"
        )
        self.assertTrue(window.prompt_image_label.isHidden())
        self.assertTrue(window.prompt_name_label.isHidden())
        self.assertTrue(window.prompt_finger_label.isHidden())
        self.assertTrue(window.remaining_time_label.isVisible())
        self.assertIn("5.0", window.remaining_time_label.text())
        self.assertTrue(window.remaining_time_bar.isVisible())
        for label in labels_to_check:
            for gname in gesture_names:
                self.assertNotIn(gname, label.text())

    def test_req_005_non_answering_phases_hide_remaining_time_controls(self) -> None:
        """REQ-005 / DES-016: 非回答フェーズ中は残り時間数値・バーを非表示にすることを確認する。"""
        window = self._create_window(assets_dir=ASSETS_IMAGES_DIR)
        window.show()
        self.app.processEvents()

        # 一度表示させる
        window.render(
            self._make_snapshot(
                phase=GamePhase.ANSWERING,
                prompts_count=3,
                remaining_time=6.0,
                total_time_limit=9.0,
            ),
            None,
        )
        self.assertTrue(window.remaining_time_label.isVisible())
        self.assertTrue(window.remaining_time_bar.isVisible())

        for non_answering_phase in (
            GamePhase.IDLE,
            GamePhase.SHOWING_PROMPT,
            GamePhase.PROMPT_BLANK,
            GamePhase.ROUND_CLEAR,
            GamePhase.GAME_OVER,
            GamePhase.CAMERA_ERROR,
        ):
            with self.subTest(phase=non_answering_phase):
                window.render(
                    self._make_snapshot(
                        phase=non_answering_phase,
                        prompts_count=3 if non_answering_phase != GamePhase.IDLE else 0,
                        current_prompt=(
                            GestureType.ONE
                            if non_answering_phase == GamePhase.SHOWING_PROMPT
                            else None
                        ),
                        remaining_time=0.0,
                        total_time_limit=9.0,
                        game_over_reason=(
                            GameOverReason.TIMEOUT
                            if non_answering_phase == GamePhase.GAME_OVER
                            else GameOverReason.NONE
                        ),
                        error_message=(
                            "カメラエラー"
                            if non_answering_phase == GamePhase.CAMERA_ERROR
                            else ""
                        ),
                    ),
                    None,
                )
                self.assertTrue(window.remaining_time_label.isHidden())
                self.assertTrue(window.remaining_time_bar.isHidden())

    def test_req_004_round_clear_displays_clear_and_score(self) -> None:
        """REQ-004 AC-004-3 / DES-016: ROUND_CLEAR で「クリア！」とスコアを表示することを確認する。"""
        window = self._create_window(assets_dir=ASSETS_IMAGES_DIR)
        window.show()
        self.app.processEvents()

        window.render(
            self._make_snapshot(
                phase=GamePhase.ROUND_CLEAR,
                prompts_count=3,
                remaining_time=0.0,
                total_time_limit=9.0,
                score=3,
            ),
            None,
        )

        combined_text = f"{window.result_label.text()} {window.guidance_label.text()}"
        self.assertIn("クリア！", combined_text)
        self.assertIn("3", window.result_label.text())
        self.assertNotIn("ゲームオーバー", combined_text)
        self.assertNotIn("時間切れ", combined_text)

    def test_req_005_req_006_game_over_follows_phase_and_reason_not_remaining_time_zero(self) -> None:
        """REQ-005, REQ-006 AC-006-2, AC-006-3 / DES-016: phase と game_over_reason に従いゲームオーバー表示を行うことを確認する。"""
        window = self._create_window(assets_dir=ASSETS_IMAGES_DIR)
        window.show()
        self.app.processEvents()

        # 1. remaining_time == 0.0 の非 GAME_OVER 状態で時間切れ扱いしないこと
        window.render(
            self._make_snapshot(
                phase=GamePhase.SHOWING_PROMPT,
                prompts_count=3,
                current_prompt=GestureType.ROCK,
                remaining_time=0.0,
                total_time_limit=9.0,
                score=0,
            ),
            None,
        )
        self.assertNotIn("ゲームオーバー", window.guidance_label.text())
        self.assertNotIn("時間切れ", window.guidance_label.text())
        self.assertNotIn("ゲームオーバー", window.result_label.text())
        self.assertNotIn("時間切れ", window.result_label.text())

        # 2. 初回未クリア誤答（remaining_time == 0.0 でも誤答とスコア0を表示）
        window.render(
            self._make_snapshot(
                phase=GamePhase.GAME_OVER,
                prompts_count=3,
                remaining_time=0.0,
                total_time_limit=9.0,
                score=0,
                game_over_reason=GameOverReason.WRONG_ANSWER,
            ),
            None,
        )
        self.assertIn("ゲームオーバー", window.guidance_label.text())
        self.assertIn("誤答", window.guidance_label.text())
        self.assertNotIn("時間切れ", window.guidance_label.text())
        self.assertEqual(window.result_label.text(), "0")
        self.assertIn("0", window.guidance_sub_label.text())

        # 3. クリア後の時間切れ（スコア4を表示）
        window.render(
            self._make_snapshot(
                phase=GamePhase.GAME_OVER,
                prompts_count=5,
                remaining_time=0.0,
                total_time_limit=15.0,
                score=4,
                game_over_reason=GameOverReason.TIMEOUT,
            ),
            None,
        )
        self.assertIn("ゲームオーバー", window.guidance_label.text())
        self.assertIn("時間切れ", window.guidance_label.text())
        self.assertEqual(window.result_label.text(), "4")
        self.assertIn("4", window.guidance_sub_label.text())

    def test_req_007_camera_error_displays_and_clears_error_label(self) -> None:
        """REQ-007 AC-007-1 / DES-016: CAMERA_ERROR でエラーメッセージを表示し、通常状態では非表示になることを確認する。"""
        window = self._create_window(assets_dir=ASSETS_IMAGES_DIR)
        window.show()
        self.app.processEvents()

        err_msg = "カメラを使用できません。接続・権限を確認して Q キーで終了してください。"
        window.render(
            self._make_snapshot(
                phase=GamePhase.CAMERA_ERROR,
                error_message=err_msg,
            ),
            None,
        )
        self.assertTrue(window.error_label.isVisible())
        self.assertEqual(window.error_label.text(), err_msg)
        self.assertTrue(window.shortcut_label.isVisible())

        window.render(self._make_snapshot(phase=GamePhase.IDLE), None)
        self.assertTrue(window.error_label.isHidden())
        self.assertEqual(window.error_label.text(), "")

    def test_req_001_nfr_001_render_camera_bgr_frame_and_none_fallback(self) -> None:
        """REQ-001, NFR-001 / DES-016: BGR 映像描画と frame_bgr=None 時の「映像を取得できません」表示を確認する。"""
        import numpy as np

        window = self._create_window(assets_dir=ASSETS_IMAGES_DIR)
        window.show()
        self.app.processEvents()

        # BGR で純青 (B=255, G=0, R=0) のフレームを描画
        frame_bgr = np.zeros((480, 640, 3), dtype=np.uint8)
        frame_bgr[:, :, 0] = 255

        window.render(self._make_snapshot(phase=GamePhase.IDLE), frame_bgr)
        pixmap = window.camera_label.pixmap()
        self.assertIsNotNone(pixmap)
        self.assertFalse(pixmap.isNull())
        pixel_color = pixmap.toImage().pixelColor(0, 0)
        self.assertEqual((pixel_color.red(), pixel_color.green(), pixel_color.blue()), (0, 0, 255))
        self.assertNotIn("映像を取得できません", window.camera_label.text())

        # frame_bgr=None のときは直前画像を残して隠さず「映像を取得できません」を表示
        window.render(self._make_snapshot(phase=GamePhase.ANSWERING, prompts_count=3, remaining_time=8.0, total_time_limit=9.0), None)
        self.assertEqual(window.camera_label.text(), "映像を取得できません")
        cleared_pixmap = window.camera_label.pixmap()
        self.assertTrue(cleared_pixmap is None or cleared_pixmap.isNull())

        # 映像復帰時に再び描画されること
        frame_green = np.zeros((480, 640, 3), dtype=np.uint8)
        frame_green[:, :, 1] = 255
        window.render(self._make_snapshot(phase=GamePhase.ANSWERING, prompts_count=3, remaining_time=7.5, total_time_limit=9.0), frame_green)
        restored_pixmap = window.camera_label.pixmap()
        self.assertIsNotNone(restored_pixmap)
        self.assertFalse(restored_pixmap.isNull())

    def test_req_008_render_completes_within_latency_budget(self) -> None:
        """REQ-008 AC-008-1 / DES-016: 1回の render() 呼び出しが 200ms 未満で完了することを確認する。"""
        import time
        import numpy as np

        window = self._create_window(assets_dir=ASSETS_IMAGES_DIR)
        window.show()
        self.app.processEvents()

        frame_bgr = np.full((480, 640, 3), 128, dtype=np.uint8)
        snapshot = self._make_snapshot(
            phase=GamePhase.ANSWERING,
            prompts_count=3,
            remaining_time=5.0,
            total_time_limit=9.0,
        )

        start = time.perf_counter()
        window.render(snapshot, frame_bgr)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        self.assertLess(elapsed_ms, 200.0)

    def test_req_001_req_004_req_005_round2_showing_and_answering_keeps_accumulated_counts(self) -> None:
        """REQ-001, REQ-004 AC-004-4, AC-004-5, REQ-005 AC-005-1, REQ-006 / DES-016: 2ラウンド目以降のお題1個のみ提示時も「追加のお題を覚えてください」と蓄積全お題数基準の進行・制限時間・スコアを表示することを確認する。"""
        window = self._create_window(assets_dir=ASSETS_IMAGES_DIR)
        window.show()
        self.app.processEvents()

        # Round 2 提示中: 追加された4個目のみ提示 (current_prompt_index=3, prompts_count=4)
        window.render(
            self._make_snapshot(
                phase=GamePhase.SHOWING_PROMPT,
                prompts_count=4,
                current_prompt=GestureType.TWO,
                current_prompt_index=3,
                answer_index=0,
                remaining_time=0.0,
                total_time_limit=12.0,
                score=3,
            ),
            None,
        )
        self.assertEqual(window.guidance_label.text(), "追加のお題を覚えてください")
        self.assertTrue(window.prompt_name_label.isVisible())
        self.assertEqual(window.prompt_name_label.text(), "2本指")
        self.assertTrue(window.prompt_finger_label.isVisible())
        self.assertEqual(window.prompt_finger_label.text(), "人差し指・中指")
        self.assertTrue(window.prompt_note_label.isVisible())
        self.assertIn("追加されたお題だけを表示", window.prompt_note_label.text())
        self.assertTrue(window.prompt_image_label.isVisible())
        self.assertEqual(window.progress_label.text(), "提示：4 / 4")
        self.assertEqual(window.result_label.text(), "3")
        self.assertTrue(window.remaining_time_label.isHidden())

        # Round 2 回答中: 先頭 (1 / 4) から全4個を制限時間 12.0 秒で回答
        window.render(
            self._make_snapshot(
                phase=GamePhase.ANSWERING,
                prompts_count=4,
                current_prompt=None,
                current_prompt_index=3,
                answer_index=0,
                remaining_time=12.0,
                total_time_limit=12.0,
                score=3,
            ),
            None,
        )
        self.assertTrue(window.prompt_name_label.isHidden())
        self.assertTrue(window.prompt_finger_label.isHidden())
        self.assertTrue(window.prompt_image_label.isHidden())
        self.assertEqual(window.prompt_hint_label.text(), "覚えた順番で回答してください")
        self.assertEqual(window.progress_label.text(), "回答：1 / 4")
        self.assertTrue(window.remaining_time_label.isVisible())
        self.assertIn("12.0", window.remaining_time_label.text())
        self.assertEqual(window.remaining_time_bar.value(), 1000)

    def test_req_001_to_007_layout_positions_wordwrap_and_no_overlap(self) -> None:
        """REQ-001〜REQ-007 / DES-015, DES-016: 最小サイズで各領域が仕様どおり配置され重なりや文字切れ対策があることを確認する。"""
        from PyQt5.QtCore import QPoint, QRect

        window = self._create_window(assets_dir=ASSETS_IMAGES_DIR)
        self.assertGreaterEqual(window.minimumWidth(), 1000)
        self.assertGreaterEqual(window.minimumHeight(), 700)
        window.resize(window.minimumSize())
        window.show()
        self.app.processEvents()

        # 折り返し設定の確認
        for wrapped_label in (
            window.guidance_label,
            window.guidance_sub_label,
            window.error_label,
            window.progress_label,
            window.prompt_name_label,
            window.prompt_finger_label,
            window.prompt_note_label,
            window.prompt_hint_label,
        ):
            self.assertTrue(wrapped_label.wordWrap(), f"{wrapped_label.objectName()} に wordWrap が必要です")

        def _rect_in_window(widget) -> QRect:
            top_left = widget.mapTo(window, QPoint(0, 0))
            return QRect(top_left, widget.size())

        snapshots = [
            self._make_snapshot(
                phase=GamePhase.SHOWING_PROMPT,
                prompts_count=4,
                current_prompt=GestureType.THREE,
                current_prompt_index=3,
                score=3,
            ),
            self._make_snapshot(
                phase=GamePhase.PROMPT_BLANK,
                prompts_count=3,
                current_prompt_index=0,
                score=0,
            ),
            self._make_snapshot(
                phase=GamePhase.ANSWERING,
                prompts_count=4,
                answer_index=0,
                remaining_time=12.0,
                total_time_limit=12.0,
                score=3,
            ),
            self._make_snapshot(
                phase=GamePhase.COOLDOWN,
                prompts_count=4,
                answer_index=1,
                remaining_time=11.0,
                total_time_limit=12.0,
                score=3,
            ),
            self._make_snapshot(
                phase=GamePhase.CAMERA_ERROR,
                error_message="カメラを使用できません。接続・権限を確認して Q キーで終了してください。",
            ),
        ]

        prompt_rects: list[QRect] = []
        for snap in snapshots:
            with self.subTest(phase=snap.phase):
                window.render(snap, None)
                self.app.processEvents()

                score_rect = _rect_in_window(window.score_frame)
                banner_rect = _rect_in_window(window.status_banner_frame)
                progress_rect = _rect_in_window(window.progress_frame)
                camera_rect = _rect_in_window(window.camera_label)
                prompt_rect = _rect_in_window(window.prompt_frame)
                time_rect = _rect_in_window(window.time_frame)
                shortcut_rect = _rect_in_window(window.shortcut_label)

                # 上段: 左(スコア) < 中央(状態バナー) < 右(進行)
                self.assertLess(score_rect.right(), banner_rect.left())
                self.assertLess(banner_rect.right(), progress_rect.left())
                self.assertFalse(score_rect.intersects(banner_rect))
                self.assertFalse(banner_rect.intersects(progress_rect))

                # 中段: 上段より下で、左(カメラ) < 右(お題ボックス)
                header_bottom = max(score_rect.bottom(), banner_rect.bottom(), progress_rect.bottom())
                self.assertLess(header_bottom, camera_rect.top())
                self.assertLess(header_bottom, prompt_rect.top())
                self.assertLess(camera_rect.right(), prompt_rect.left())
                self.assertFalse(camera_rect.intersects(prompt_rect))
                self.assertGreaterEqual(camera_rect.width(), 640)
                self.assertGreaterEqual(camera_rect.height(), 480)
                self.assertTrue(window.prompt_frame.isVisible())

                # 下部・最下部: 中段 < 残り時間 < 操作案内
                center_bottom = max(camera_rect.bottom(), prompt_rect.bottom())
                self.assertLess(center_bottom, time_rect.top())
                self.assertLess(time_rect.bottom(), shortcut_rect.top())

                if snap.phase in (
                    GamePhase.SHOWING_PROMPT,
                    GamePhase.PROMPT_BLANK,
                    GamePhase.ANSWERING,
                    GamePhase.COOLDOWN,
                ):
                    prompt_rects.append(prompt_rect)

                if snap.phase == GamePhase.SHOWING_PROMPT:
                    img_rect = _rect_in_window(window.prompt_image_label)
                    name_rect = _rect_in_window(window.prompt_name_label)
                    finger_rect = _rect_in_window(window.prompt_finger_label)
                    self.assertFalse(img_rect.intersects(name_rect))
                    self.assertFalse(img_rect.intersects(finger_rect))
                    self.assertFalse(name_rect.intersects(finger_rect))
                    self.assertTrue(prompt_rect.contains(img_rect))
                    self.assertTrue(prompt_rect.contains(name_rect))
                    self.assertTrue(prompt_rect.contains(finger_rect))

        # お題提示〜回答中〜受付停止中でのお題ボックスの配置・枠サイズが大きく崩れず維持されること
        self.assertEqual(len(prompt_rects), 4)
        base_rect = prompt_rects[0]
        for other_rect in prompt_rects[1:]:
            self.assertEqual(other_rect, base_rect)


if __name__ == "__main__":
    unittest.main()
