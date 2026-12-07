"""T-011 GameController 起動・終了・main の仕様テスト（REQ-006, REQ-007, REQ-008, NFR-001 / DES-018, DES-019, DES-021, DES-022）。"""

import ast
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from src.game_logic import GameLogic, GamePhase

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_IMAGES_DIR = ROOT_DIR / "assets" / "images"
MAIN_MODULE_PATH = ROOT_DIR / "src" / "main.py"


def _ensure_qapplication():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt5.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class TestMainLifecycle(unittest.TestCase):
    """T-011: GameController.__init__, start, shutdown, Enter/Q コールバック, main の単体テスト。"""

    @classmethod
    def setUpClass(cls) -> None:
        # Windows 環境制約（NFR-001）に従い、PyQt5 読み込み前に mediapipe を読み込める状態を維持する
        import mediapipe  # noqa: F401

        cls.app = _ensure_qapplication()

    def tearDown(self) -> None:
        self.app.processEvents()

    def _create_window(self):
        from src.gui import GameWindow

        window = GameWindow(assets_dir=ASSETS_IMAGES_DIR)
        self.addCleanup(window.close)
        self.addCleanup(window.deleteLater)
        return window

    def test_nfr_001_main_imports_gesture_recognizer_before_pyqt5_and_gui(self) -> None:
        """NFR-001 / DES-022: src/main.py が gesture_recognizer を PyQt5・gui より先に import することを確認する。"""
        self.assertTrue(MAIN_MODULE_PATH.is_file(), "src/main.py が存在しません。")
        tree = ast.parse(MAIN_MODULE_PATH.read_text(encoding="utf-8"))

        import_order: list[str] = []
        for node in tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    import_order.append(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                import_order.append(node.module)

        def _first_index(prefix: str) -> int:
            for idx, name in enumerate(import_order):
                if name == prefix or name.startswith(prefix + "."):
                    return idx
            self.fail(f"{prefix} の import が src/main.py に見つかりません: {import_order}")

        recognizer_idx = _first_index("src.gesture_recognizer")
        pyqt_idx = _first_index("PyQt5")
        gui_idx = _first_index("src.gui")

        self.assertLess(recognizer_idx, pyqt_idx)
        self.assertLess(recognizer_idx, gui_idx)

        # 別プロセスで src.main を直接 import しても DLL エラー等が起きないこと
        env = os.environ.copy()
        env["QT_QPA_PLATFORM"] = "offscreen"
        proc = subprocess.run(
            [sys.executable, "-c", "import src.main"],
            cwd=str(ROOT_DIR),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"src.main の単独 import に失敗しました:\n{proc.stderr}",
        )

    def test_req_007_req_008_init_connects_callbacks_and_timer_without_starting(self) -> None:
        """REQ-007, REQ-008, NFR-001 / DES-018: __init__ がコールバックと QTimer を接続し未開始で保持することを確認する。"""
        from PyQt5.QtCore import QTimer
        from src.main import GameController

        camera = Mock()
        recognizer = Mock()
        logic = GameLogic()
        window = self._create_window()

        controller = GameController(
            camera=camera,
            recognizer=recognizer,
            logic=logic,
            window=window,
            clock=lambda: 12.5,
            tick_interval_ms=40,
        )
        self.addCleanup(controller.shutdown)

        self.assertIsInstance(controller.timer, QTimer)
        self.assertEqual(controller.timer.interval(), 40)
        self.assertFalse(controller.timer.isActive())
        self.assertIsNotNone(window._on_start)
        self.assertIsNotNone(window._on_quit)
        camera.open.assert_not_called()

        # 既定 tick_interval_ms=33 の確認
        default_window = self._create_window()
        default_controller = GameController(
            camera=Mock(),
            recognizer=Mock(),
            logic=GameLogic(),
            window=default_window,
        )
        self.addCleanup(default_controller.shutdown)
        self.assertEqual(default_controller.timer.interval(), 33)

    def test_req_007_start_success_renders_initial_screen_and_starts_timer(self) -> None:
        """REQ-007, NFR-001 / DES-019: カメラオープン成功時に初期画面描画とタイマー開始を行い True を返すことを確認する。"""
        from src.main import GameController

        camera = Mock()
        camera.open.return_value = True
        camera.read_frame.return_value = None
        recognizer = Mock()
        logic = GameLogic()
        window = self._create_window()

        controller = GameController(
            camera=camera,
            recognizer=recognizer,
            logic=logic,
            window=window,
        )
        self.addCleanup(controller.shutdown)

        with patch.object(window, "render", wraps=window.render) as render_spy:
            started = controller.start()

        self.assertIs(started, True)
        camera.open.assert_called_once_with()
        self.assertTrue(controller.timer.isActive())
        render_spy.assert_called_once()
        rendered_snapshot, _ = render_spy.call_args.args
        self.assertEqual(rendered_snapshot.phase, GamePhase.IDLE)
        self.assertTrue(window.error_label.isHidden())
        self.assertEqual(window.progress_label.text(), "待機中")

    def test_req_007_start_camera_failure_sets_error_renders_none_and_keeps_timer_stopped(self) -> None:
        """REQ-007 AC-007-1 / DES-019: カメラオープン失敗時にエラー状態設定・render(..., None)・タイマー非開始で False を返すことを確認する。"""
        from src.main import GameController

        camera = Mock()
        camera.open.return_value = False
        recognizer = Mock()
        logic = GameLogic()
        window = self._create_window()

        controller = GameController(
            camera=camera,
            recognizer=recognizer,
            logic=logic,
            window=window,
        )
        self.addCleanup(controller.shutdown)

        with patch.object(window, "render", wraps=window.render) as render_spy:
            started = controller.start()

        self.assertIs(started, False)
        camera.open.assert_called_once_with()
        self.assertFalse(controller.timer.isActive())
        render_spy.assert_called_once()
        rendered_snapshot, rendered_frame = render_spy.call_args.args
        self.assertEqual(rendered_snapshot.phase, GamePhase.CAMERA_ERROR)
        self.assertTrue(rendered_snapshot.error_message)
        self.assertIsNone(rendered_frame)
        self.assertFalse(window.error_label.isHidden())
        self.assertEqual(window.error_label.text(), rendered_snapshot.error_message)

    def test_req_007_enter_key_starts_game_when_started_and_ignores_when_camera_error(self) -> None:
        """REQ-007 AC-007-1, AC-007-2 / DES-018, DES-019: Enter キーが正常時のみゲームを開始し、カメラエラー時は開始しないことを確認する。"""
        from PyQt5.QtCore import Qt
        from PyQt5.QtTest import QTest
        from src.main import GameController

        # 正常開始時: Enter でゲーム開始
        now = 100.0
        camera_ok = Mock()
        camera_ok.open.return_value = True
        camera_ok.read_frame.return_value = None
        logic_ok = GameLogic()
        window_ok = self._create_window()

        controller_ok = GameController(
            camera=camera_ok,
            recognizer=Mock(),
            logic=logic_ok,
            window=window_ok,
            clock=lambda: now,
        )
        self.addCleanup(controller_ok.shutdown)

        self.assertIs(controller_ok.start(), True)
        window_ok.show()
        self.app.processEvents()

        QTest.keyClick(window_ok, Qt.Key_Return)
        snap = logic_ok.get_snapshot()
        self.assertEqual(snap.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(snap.prompts_count, 3)
        self.assertFalse(window_ok.prompt_name_label.isHidden())

        # カメラエラー時: Enter を押してもゲーム開始しない
        camera_ng = Mock()
        camera_ng.open.return_value = False
        logic_ng = Mock()
        logic_ng.set_camera_error.return_value = GameLogic().set_camera_error("カメラエラー")
        window_ng = self._create_window()

        controller_ng = GameController(
            camera=camera_ng,
            recognizer=Mock(),
            logic=logic_ng,
            window=window_ng,
            clock=lambda: 50.0,
        )
        self.addCleanup(controller_ng.shutdown)

        self.assertIs(controller_ng.start(), False)
        window_ng.show()
        self.app.processEvents()

        QTest.keyClick(window_ng, Qt.Key_Return)
        logic_ng.start_game.assert_not_called()

    def test_req_006_req_007_shutdown_stops_timer_releases_resources_and_writes_no_files(self) -> None:
        """REQ-006 AC-006-4, REQ-007 AC-007-3 / DES-021: shutdown() がタイマー停止・リソース解放を行いファイルを一切保存しないことを確認する。"""
        from src.main import GameController

        camera = Mock()
        camera.open.return_value = True
        camera.read_frame.return_value = None
        recognizer = Mock()
        logic = GameLogic()
        window = self._create_window()

        controller = GameController(
            camera=camera,
            recognizer=recognizer,
            logic=logic,
            window=window,
        )
        self.assertIs(controller.start(), True)
        self.assertTrue(controller.timer.isActive())

        with tempfile.TemporaryDirectory() as tmpdir:
            prev_cwd = os.getcwd()
            os.chdir(tmpdir)
            try:
                controller.shutdown()
                # 2回目の呼び出しも安全（冪等）であること
                controller.shutdown()
                created_files = list(Path(tmpdir).rglob("*"))
            finally:
                os.chdir(prev_cwd)

        self.assertFalse(controller.timer.isActive())
        camera.release.assert_called_once_with()
        recognizer.close.assert_called_once_with()
        self.assertEqual(created_files, [])

    def test_req_007_q_key_triggers_shutdown_and_closes_window(self) -> None:
        """REQ-007 AC-007-3 / DES-018, DES-021: Q キー押下で shutdown() とウィンドウクローズが行われることを確認する。"""
        from PyQt5.QtCore import Qt
        from PyQt5.QtTest import QTest
        from src.main import GameController

        camera = Mock()
        camera.open.return_value = True
        camera.read_frame.return_value = None
        recognizer = Mock()
        logic = GameLogic()
        window = self._create_window()

        controller = GameController(
            camera=camera,
            recognizer=recognizer,
            logic=logic,
            window=window,
        )
        self.assertIs(controller.start(), True)
        window.show()
        self.app.processEvents()
        self.assertTrue(window.isVisible())

        QTest.keyClick(window, Qt.Key_Q)
        self.app.processEvents()

        self.assertFalse(controller.timer.isActive())
        camera.release.assert_called_once_with()
        recognizer.close.assert_called_once_with()
        self.assertFalse(window.isVisible())

    def test_req_007_nfr_001_main_runs_lifecycle_and_returns_exit_code(self) -> None:
        """REQ-007, NFR-001 / DES-022: main() が生成・start・show・イベントループ・shutdown を行い終了コードを返すことを確認する。"""
        import src.main as main_mod

        fake_app = Mock()
        fake_app.exec_.return_value = 0
        fake_camera = Mock()
        fake_recognizer = Mock()
        fake_logic = Mock()
        fake_window = Mock()
        fake_controller = Mock()
        fake_controller.start.return_value = True

        with (
            patch.object(main_mod, "QApplication") as mock_qapp_cls,
            patch.object(main_mod, "CameraCapture", return_value=fake_camera) as mock_cam_cls,
            patch.object(main_mod, "GestureRecognizer", return_value=fake_recognizer) as mock_rec_cls,
            patch.object(main_mod, "GameLogic", return_value=fake_logic) as mock_logic_cls,
            patch.object(main_mod, "GameWindow", return_value=fake_window) as mock_win_cls,
            patch.object(main_mod, "GameController", return_value=fake_controller) as mock_ctrl_cls,
        ):
            mock_qapp_cls.instance.return_value = None
            mock_qapp_cls.return_value = fake_app

            exit_code = main_mod.main()

        self.assertEqual(exit_code, 0)
        mock_qapp_cls.assert_called_once_with(sys.argv)
        mock_cam_cls.assert_called_once_with()
        mock_rec_cls.assert_called_once_with()
        mock_logic_cls.assert_called_once_with()
        mock_win_cls.assert_called_once_with()
        mock_ctrl_cls.assert_called_once_with(
            camera=fake_camera,
            recognizer=fake_recognizer,
            logic=fake_logic,
            window=fake_window,
        )
        fake_controller.start.assert_called_once_with()
        fake_window.show.assert_called_once_with()
        fake_app.exec_.assert_called_once_with()
        fake_controller.shutdown.assert_called_once_with()

    def test_req_007_main_camera_error_still_shows_window_and_shuts_down(self) -> None:
        """REQ-007 AC-007-1 / DES-022: カメラエラー時でもエラー表示のため window.show() と終了時 shutdown() が呼ばれることを確認する。"""
        import src.main as main_mod

        fake_app = Mock()
        fake_app.exec_.return_value = 0
        fake_window = Mock()
        fake_controller = Mock()
        fake_controller.start.return_value = False

        with (
            patch.object(main_mod, "QApplication") as mock_qapp_cls,
            patch.object(main_mod, "CameraCapture"),
            patch.object(main_mod, "GestureRecognizer"),
            patch.object(main_mod, "GameLogic"),
            patch.object(main_mod, "GameWindow", return_value=fake_window),
            patch.object(main_mod, "GameController", return_value=fake_controller),
        ):
            mock_qapp_cls.instance.return_value = fake_app

            exit_code = main_mod.main()

        self.assertEqual(exit_code, 0)
        mock_qapp_cls.assert_not_called()
        fake_controller.start.assert_called_once_with()
        fake_window.show.assert_called_once_with()
        fake_app.exec_.assert_called_once_with()
        fake_controller.shutdown.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
