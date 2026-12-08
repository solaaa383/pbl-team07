"""T-011・T-012 GameController ライフサイクルおよび step 制御ループの仕様テスト（REQ-002, REQ-005, REQ-006, REQ-007, REQ-008, NFR-001, NFR-002 / DES-018〜DES-022）。"""

import ast
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import numpy as np

from src.game_logic import (
    GameLogic,
    GameOverReason,
    GamePhase,
    GestureType,
    RecognitionResult,
    RecognitionStatus,
)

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


class TestMainStep(unittest.TestCase):
    """T-012: GameController.step 制御ループの単体テスト（REQ-002, REQ-005, REQ-008, NFR-002 / DES-020）。"""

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

    @staticmethod
    def _make_dummy_frame() -> np.ndarray:
        return np.zeros((480, 640, 3), dtype=np.uint8)

    def _advance_prompts_via_step(
        self,
        controller,
        logic: GameLogic,
        set_now,
        start_now: float,
    ) -> tuple[float, list[GestureType]]:
        """お題提示フェーズを step() で進め、提示されたお題列と ANSWERING 到達時刻を返す。"""
        now = start_now
        prompts: list[GestureType] = []
        last_prompt_index = -1

        for _ in range(50):
            snap = logic.get_snapshot()
            if snap.phase == GamePhase.ANSWERING:
                return now, prompts
            if (
                snap.phase == GamePhase.SHOWING_PROMPT
                and snap.current_prompt is not None
                and snap.current_prompt_index != last_prompt_index
            ):
                prompts.append(snap.current_prompt)
                last_prompt_index = snap.current_prompt_index

            now += 0.5
            set_now(now)
            controller.step()

        self.fail("お題提示フェーズから ANSWERING へ遷移しませんでした。")

    def test_req_002_req_005_step_skips_recognize_outside_answering_and_cooldown(self) -> None:
        """REQ-002, REQ-005 / DES-020: ANSWERING と COOLDOWN 以外のフェーズでは recognize() と reset_tracking() を呼ばないことを確認する。"""
        from src.main import GameController

        frame = self._make_dummy_frame()
        non_answering_phases = (
            GamePhase.IDLE,
            GamePhase.SHOWING_PROMPT,
            GamePhase.PROMPT_BLANK,
            GamePhase.ROUND_CLEAR,
            GamePhase.GAME_OVER,
            GamePhase.CAMERA_ERROR,
        )

        for phase in non_answering_phases:
            with self.subTest(phase=phase):
                now = 10.0
                camera = Mock()
                camera.read_frame.return_value = frame
                recognizer = Mock()
                logic = Mock()
                current_snap = Mock(phase=phase)
                next_snap = Mock(phase=phase)
                logic.get_snapshot.return_value = current_snap
                logic.update.return_value = next_snap
                window = Mock()

                controller = GameController(
                    camera=camera,
                    recognizer=recognizer,
                    logic=logic,
                    window=window,
                    clock=lambda: now,
                )
                controller.step()

                camera.read_frame.assert_called_once_with()
                recognizer.reset_tracking.assert_not_called()
                recognizer.recognize.assert_not_called()
                logic.update.assert_called_once_with(10.0, None)
                window.render.assert_called_once_with(next_snap, frame)

    def test_req_002_req_005_step_resets_tracking_once_per_round_and_recognizes_in_answering_and_cooldown(
        self,
    ) -> None:
        """REQ-002 AC-002-6, REQ-005 / DES-020: 各ラウンド最初の recognize() 直前に1回だけ reset_tracking() を呼び、COOLDOWN→ANSWERING ではリセットしないことを確認する。"""
        from src.main import GameController

        now = 0.0
        frame = self._make_dummy_frame()
        camera = Mock()
        camera.open.return_value = True
        camera.read_frame.return_value = frame

        call_log: list[str] = []
        current_recognition = RecognitionResult(RecognitionStatus.NO_HAND)

        recognizer = Mock()
        recognizer.reset_tracking.side_effect = lambda: call_log.append("reset_tracking")

        def _fake_recognize(img: np.ndarray) -> RecognitionResult:
            self.assertIs(img, frame)
            call_log.append("recognize")
            return current_recognition

        recognizer.recognize.side_effect = _fake_recognize

        logic = GameLogic(rng=random.Random(42))
        window = self._create_window()
        controller = GameController(
            camera=camera,
            recognizer=recognizer,
            logic=logic,
            window=window,
            clock=lambda: now,
        )
        self.addCleanup(controller.shutdown)
        self.assertIs(controller.start(), True)

        # ゲーム開始（Round 1: 3問）
        def _set_now(val: float) -> None:
            nonlocal now
            now = val

        logic.start_game(now)
        now, prompts_r1 = self._advance_prompts_via_step(controller, logic, _set_now, now)
        self.assertEqual(len(prompts_r1), 3)
        self.assertEqual(call_log, [], "お題提示中は reset_tracking/recognize を呼ばないこと")

        # Round 1 ANSWERING の最初の step(): reset_tracking -> recognize の順に1回ずつ呼ばれる
        current_recognition = RecognitionResult(
            RecognitionStatus.VALID, prompts_r1[0], (0.5, 0.5)
        )
        now += 0.1
        controller.step()
        self.assertEqual(call_log, ["reset_tracking", "recognize"])

        # 0.5秒維持完了で 1問目確定 -> COOLDOWN へ遷移（reset_tracking は増えない）
        now += 0.5
        controller.step()
        self.assertEqual(logic.get_snapshot().phase, GamePhase.COOLDOWN)
        self.assertEqual(recognizer.reset_tracking.call_count, 1)

        # COOLDOWN 中も recognize() は呼ばれるが reset_tracking() は呼ばれない
        call_count_before_cooldown = len(call_log)
        now += 0.2
        controller.step()
        self.assertEqual(logic.get_snapshot().phase, GamePhase.COOLDOWN)
        self.assertEqual(call_log[call_count_before_cooldown:], ["recognize"])
        self.assertEqual(recognizer.reset_tracking.call_count, 1)

        # COOLDOWN 終了 -> 同一ラウンド内で ANSWERING へ戻る（reset_tracking() は呼ばない）
        current_recognition = RecognitionResult(
            RecognitionStatus.VALID, prompts_r1[1], (0.5, 0.5)
        )
        now += 0.3
        controller.step()
        self.assertEqual(logic.get_snapshot().phase, GamePhase.ANSWERING)
        self.assertEqual(recognizer.reset_tracking.call_count, 1)

        # 2問目・3問目を正解して ROUND_CLEAR へ
        now += 0.5
        controller.step()
        self.assertEqual(logic.get_snapshot().phase, GamePhase.COOLDOWN)
        now += 0.5
        controller.step()
        self.assertEqual(logic.get_snapshot().phase, GamePhase.ANSWERING)

        current_recognition = RecognitionResult(
            RecognitionStatus.VALID, prompts_r1[2], (0.5, 0.5)
        )
        now += 0.1
        controller.step()
        now += 0.5
        controller.step()
        self.assertEqual(logic.get_snapshot().phase, GamePhase.ROUND_CLEAR)
        self.assertEqual(recognizer.reset_tracking.call_count, 1)

        # ROUND_CLEAR 待機中は recognize() / reset_tracking() を呼ばない
        count_at_clear = len(call_log)
        now += 0.5
        controller.step()
        self.assertEqual(len(call_log), count_at_clear)

        # 2.0秒経過 -> Round 2 (お題数4: 追加された4個目のみ提示) 開始
        now += 1.5
        controller.step()
        r2_snap = logic.get_snapshot()
        self.assertEqual(r2_snap.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(r2_snap.prompts_count, 4)
        self.assertEqual(r2_snap.current_prompt_index, 3)

        now, prompts_r2 = self._advance_prompts_via_step(controller, logic, _set_now, now)
        self.assertEqual(len(prompts_r2), 1)
        self.assertEqual(recognizer.reset_tracking.call_count, 1)

        # Round 2 ANSWERING の最初の step() で 2回目の reset_tracking -> recognize が呼ばれる（回答は先頭 prompts_r1[0] から）
        before_r2_answer = len(call_log)
        current_recognition = RecognitionResult(
            RecognitionStatus.VALID, prompts_r1[0], (0.5, 0.5)
        )
        now += 0.1
        controller.step()
        self.assertEqual(call_log[before_r2_answer:], ["reset_tracking", "recognize"])
        self.assertEqual(recognizer.reset_tracking.call_count, 2)

    def test_req_002_req_005_step_handles_none_frame_and_resumes_normal_processing(self) -> None:
        """REQ-002, REQ-005 / DES-020: frame_bgr=None 時は recognize() を呼ばず recognition=None を渡し、復帰後は通常処理へ戻ることを確認する。"""
        from src.main import GameController

        now = 0.0
        valid_frame = self._make_dummy_frame()
        camera = Mock()
        camera.open.return_value = True
        camera.read_frame.return_value = valid_frame

        call_log: list[str] = []
        recognizer = Mock()
        recognizer.reset_tracking.side_effect = lambda: call_log.append("reset_tracking")
        logic = GameLogic(rng=random.Random(7))
        window = self._create_window()

        controller = GameController(
            camera=camera,
            recognizer=recognizer,
            logic=logic,
            window=window,
            clock=lambda: now,
        )
        self.addCleanup(controller.shutdown)
        self.assertIs(controller.start(), True)

        def _set_now(val: float) -> None:
            nonlocal now
            now = val

        logic.start_game(now)
        now, prompts = self._advance_prompts_via_step(controller, logic, _set_now, now)

        def _recognize_first(img: np.ndarray) -> RecognitionResult:
            call_log.append("recognize")
            return RecognitionResult(RecognitionStatus.VALID, prompts[0], (0.5, 0.5))

        recognizer.recognize.side_effect = _recognize_first

        # 1. ANSWERING 突入直後に frame_bgr=None: recognize/reset_tracking は呼ばれず、UI に欠損案内が出る
        camera.read_frame.return_value = None
        now += 0.2
        with patch.object(logic, "update", wraps=logic.update) as update_spy:
            controller.step()

        update_spy.assert_called_once_with(now, None)
        recognizer.recognize.assert_not_called()
        recognizer.reset_tracking.assert_not_called()
        self.assertEqual(logic.get_snapshot().phase, GamePhase.ANSWERING)
        self.assertEqual(window.camera_label.text(), "映像を取得できません")

        # 2. 映像復帰後の最初の有効フレーム: reset_tracking -> recognize が1回だけ実行される
        camera.read_frame.return_value = valid_frame
        now += 0.1
        controller.step()
        self.assertEqual(call_log, ["reset_tracking", "recognize"])

        # 3. 回答途中で再度 frame_bgr=None（0.3秒維持後に欠落）: recognize されず維持時間のみリセット、残り時間は進む
        now += 0.3
        controller.step()
        prev_remaining = logic.get_snapshot().remaining_time

        camera.read_frame.return_value = None
        now += 0.2
        with patch.object(logic, "update", wraps=logic.update) as update_spy:
            controller.step()

        update_spy.assert_called_once_with(now, None)
        self.assertEqual(recognizer.recognize.call_count, 2)
        self.assertLess(logic.get_snapshot().remaining_time, prev_remaining)
        self.assertEqual(logic.get_snapshot().phase, GamePhase.ANSWERING)
        self.assertEqual(window.camera_label.text(), "映像を取得できません")

        # 4. 再復帰後は同一ラウンド内のため追加の reset_tracking なしで通常処理に戻り、0.5秒維持で確定する
        camera.read_frame.return_value = valid_frame
        now += 0.1
        controller.step()
        self.assertEqual(recognizer.reset_tracking.call_count, 1)
        self.assertEqual(recognizer.recognize.call_count, 3)

        # 欠落前に 0.3秒維持していてもリセットされているため、復帰後 0.3秒時点ではまだ確定しない
        now += 0.3
        controller.step()
        self.assertEqual(logic.get_snapshot().phase, GamePhase.ANSWERING)

        # 復帰から 0.5秒維持で確定して COOLDOWN へ遷移する
        now += 0.2
        controller.step()
        self.assertEqual(logic.get_snapshot().phase, GamePhase.COOLDOWN)

    def test_req_002_req_007_step_resets_tracking_again_after_game_over_restart(self) -> None:
        """REQ-002 AC-002-6, REQ-007 AC-007-2 / DES-020: ゲームオーバー後の再挑戦でも最初の recognize() 直前に reset_tracking() が呼ばれることを確認する。"""
        from src.main import GameController

        now = 0.0
        frame = self._make_dummy_frame()
        camera = Mock()
        camera.open.return_value = True
        camera.read_frame.return_value = frame

        recognizer = Mock()
        logic = GameLogic(rng=random.Random(1))
        window = self._create_window()
        controller = GameController(
            camera=camera,
            recognizer=recognizer,
            logic=logic,
            window=window,
            clock=lambda: now,
        )
        self.addCleanup(controller.shutdown)
        self.assertIs(controller.start(), True)

        def _set_now(val: float) -> None:
            nonlocal now
            now = val

        # 1ゲーム目: 誤答で GAME_OVER
        logic.start_game(now)
        now, prompts_1 = self._advance_prompts_via_step(controller, logic, _set_now, now)
        wrong_gesture = next(g for g in GestureType if g != prompts_1[0])
        recognizer.recognize.return_value = RecognitionResult(
            RecognitionStatus.VALID, wrong_gesture, (0.5, 0.5)
        )

        now += 0.1
        controller.step()
        self.assertEqual(recognizer.reset_tracking.call_count, 1)
        now += 0.5
        controller.step()
        self.assertEqual(logic.get_snapshot().phase, GamePhase.GAME_OVER)
        self.assertEqual(logic.get_snapshot().game_over_reason, GameOverReason.WRONG_ANSWER)

        # Enter 再挑戦コールバック経由で 2ゲーム目開始
        now += 1.0
        controller._handle_start()
        now, prompts_2 = self._advance_prompts_via_step(controller, logic, _set_now, now)
        recognizer.recognize.return_value = RecognitionResult(
            RecognitionStatus.VALID, prompts_2[0], (0.5, 0.5)
        )

        now += 0.1
        controller.step()
        self.assertEqual(recognizer.reset_tracking.call_count, 2)

    def test_req_008_nfr_002_step_completes_within_200ms_and_updates_ui_on_confirmation(self) -> None:
        """REQ-008 AC-008-1, NFR-002 / DES-020: 回答確定時の step() が 200ms 以内に render まで完了し次フェーズを画面反映することを確認する。"""
        from src.main import GameController

        now = 0.0
        frame = self._make_dummy_frame()
        camera = Mock()
        camera.open.return_value = True
        camera.read_frame.return_value = frame

        recognizer = Mock()
        logic = GameLogic(rng=random.Random(123))
        window = self._create_window()
        controller = GameController(
            camera=camera,
            recognizer=recognizer,
            logic=logic,
            window=window,
            clock=lambda: now,
        )
        self.addCleanup(controller.shutdown)
        self.assertIs(controller.start(), True)

        def _set_now(val: float) -> None:
            nonlocal now
            now = val

        logic.start_game(now)
        now, prompts = self._advance_prompts_via_step(controller, logic, _set_now, now)
        recognizer.recognize.return_value = RecognitionResult(
            RecognitionStatus.VALID, prompts[0], (0.5, 0.5)
        )

        # ポーズ維持開始
        now += 0.1
        controller.step()
        self.assertEqual(logic.get_snapshot().phase, GamePhase.ANSWERING)

        # 0.5秒経過による回答確定〜UI描画までの1周期が 200ms 未満であること
        now += 0.5
        t_start = time.perf_counter()
        controller.step()
        elapsed_ms = (time.perf_counter() - t_start) * 1000.0

        self.assertLess(elapsed_ms, 200.0)
        self.assertEqual(logic.get_snapshot().phase, GamePhase.COOLDOWN)
        self.assertIn("次のポーズを準備", window.guidance_label.text())
        self.assertIn("受付停止中", window.guidance_sub_label.text())
        self.assertIn("2 / 3", window.progress_label.text())


if __name__ == "__main__":
    unittest.main()
