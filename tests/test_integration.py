"""T-015 全モジュール結合確認・トレーサビリティ整合テスト（REQ-001〜REQ-008, NFR-001, NFR-002 / DES-001〜DES-022）。"""

import ast
import os
from pathlib import Path
import random
import re
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from src.camera import CameraCapture
from src.game_logic import (
    GameLogic,
    GameOverReason,
    GamePhase,
    GestureType,
)
# Windows 環境制約（NFR-001）: PyQt5 より先に gesture_recognizer（mediapipe）を読み込む。
from src.gesture_recognizer import GestureRecognizer

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_IMAGES_DIR = ROOT_DIR / "assets" / "images"
DATA_IMAGES_DIR = ROOT_DIR / "data" / "test_images"
DOCS_SPECS_DIR = ROOT_DIR / "docs" / "specs"
TESTS_DIR = ROOT_DIR / "tests"


def _ensure_qapplication():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt5.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _load_bgr_image(filename: str) -> np.ndarray:
    path = DATA_IMAGES_DIR / filename
    frame = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise AssertionError(f"テスト画像を読み込めません: {path}")
    return frame


class _SequenceRandom(random.Random):
    """結合テスト用にお題生成順を決定論的に制御する乱数生成器。"""

    def __init__(self, gestures: list[GestureType]) -> None:
        super().__init__(0)
        self._gestures = list(gestures)
        self._pos = 0

    def choice(self, seq):  # type: ignore[override]
        gesture = self._gestures[self._pos % len(self._gestures)]
        self._pos += 1
        return gesture


class TestFullModuleIntegration(unittest.TestCase):
    """T-015: CameraCapture / GestureRecognizer / GameLogic / GameWindow / GameController の結合テスト。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = _ensure_qapplication()
        cls.frames = {
            GestureType.ROCK: _load_bgr_image("gesture_0_right_01.jpg"),
            GestureType.ONE: _load_bgr_image("gesture_1_right_01.jpg"),
            GestureType.TWO: _load_bgr_image("gesture_2_right_01.jpg"),
            GestureType.FOUR: _load_bgr_image("gesture_4_right_01.jpg"),
        }

    def tearDown(self) -> None:
        self.app.processEvents()

    def _build_integrated_system(
        self,
        prompts_sequence: list[GestureType],
        initial_frame: np.ndarray,
        camera_available: bool = True,
    ):
        from src.gui import GameWindow
        from src.main import GameController

        now = 0.0
        capture_mock = Mock()
        capture_mock.isOpened.return_value = camera_available
        capture_mock.set.return_value = True
        capture_mock.read.return_value = (True, initial_frame)

        with patch("cv2.VideoCapture", return_value=capture_mock):
            camera = CameraCapture()
            recognizer = GestureRecognizer(static_image_mode=False)
            logic = GameLogic(rng=_SequenceRandom(prompts_sequence))
            window = GameWindow(assets_dir=ASSETS_IMAGES_DIR)
            controller = GameController(
                camera=camera,
                recognizer=recognizer,
                logic=logic,
                window=window,
                clock=lambda: now,
            )
            started = controller.start()

        self.addCleanup(controller.shutdown)
        self.addCleanup(window.close)
        self.addCleanup(window.deleteLater)

        def set_now(value: float) -> None:
            nonlocal now
            now = value

        def get_now() -> float:
            return now

        return controller, camera, recognizer, logic, window, capture_mock, get_now, set_now, started

    def _advance_prompts(self, controller, logic, get_now, set_now) -> None:
        """お題提示フェーズを step() 経由で ANSWERING まで進める。"""
        for _ in range(40):
            if logic.get_snapshot().phase == GamePhase.ANSWERING:
                return
            set_now(get_now() + 0.5)
            controller.step()
        self.fail("お題提示フェーズから ANSWERING に到達しませんでした。")

    def test_req_001_to_008_nfr_001_full_module_integration_round_clear_and_quit(self) -> None:
        """REQ-001〜REQ-008, NFR-001 / DES-001〜DES-022: 全5モジュール結合で開始→お題提示→実画像認識回答→クリア→次ラウンド→Q終了まで通貫動作すること。"""
        from PyQt5.QtCore import Qt
        from PyQt5.QtTest import QTest

        prompts = [GestureType.ROCK, GestureType.ONE, GestureType.FOUR, GestureType.TWO]
        (
            controller,
            _camera,
            _recognizer,
            logic,
            window,
            capture_mock,
            get_now,
            set_now,
            started,
        ) = self._build_integrated_system(prompts, self.frames[GestureType.ROCK])

        self.assertIs(started, True)
        window.show()
        self.app.processEvents()
        self.assertEqual(logic.get_snapshot().phase, GamePhase.IDLE)
        self.assertEqual(window.shortcut_label.text(), "Enter: 開始・再挑戦 / Q: 終了")
        self.assertIsNotNone(window.camera_label.pixmap())

        # Enter キーでゲーム開始（初期3個、お題画像表示）
        QTest.keyClick(window, Qt.Key_Return)
        snap = logic.get_snapshot()
        self.assertEqual(snap.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(snap.prompts_count, 3)
        self.assertEqual(snap.current_prompt, GestureType.ROCK)
        self.assertTrue(window.prompt_image_label.isVisible())

        # お題提示（1.0秒表示 + 0.5秒空白）を経て即 ANSWERING へ遷移（お題非表示、9.0秒計時開始）
        self._advance_prompts(controller, logic, get_now, set_now)
        ans_snap = logic.get_snapshot()
        self.assertEqual(ans_snap.phase, GamePhase.ANSWERING)
        self.assertAlmostEqual(ans_snap.remaining_time, 9.0, places=6)
        self.assertTrue(window.prompt_image_label.isHidden())
        self.assertTrue(window.remaining_time_label.isVisible())

        gesture_names = tuple(g.display_name for g in GestureType)
        ui_labels = (
            window.score_title_label,
            window.progress_label,
            window.result_label,
            window.guidance_label,
            window.guidance_sub_label,
            window.error_label,
            window.prompt_name_label,
            window.prompt_finger_label,
            window.prompt_hint_label,
            window.prompt_note_label,
            window.remaining_time_label,
            window.shortcut_label,
        )

        # 3問を実画像認識（GestureRecognizer）経由で連続正解する
        for idx, target in enumerate(prompts[:3]):
            capture_mock.read.return_value = (True, self.frames[target])
            set_now(get_now() + 0.1)
            controller.step()
            # 1フレーム目が切り替わり途中でも2フレーム目以降で安定認識し、0.5秒維持で確定する
            for label in ui_labels:
                for gname in gesture_names:
                    self.assertNotIn(gname, label.text())

            set_now(get_now() + 0.25)
            controller.step()
            self.assertEqual(logic.get_snapshot().phase, GamePhase.ANSWERING)

            set_now(get_now() + 0.25)
            t_start = time.perf_counter()
            controller.step()
            elapsed_ms = (time.perf_counter() - t_start) * 1000.0
            self.assertLess(elapsed_ms, 200.0)

            after_confirm = logic.get_snapshot()
            if idx < 2:
                self.assertEqual(after_confirm.phase, GamePhase.COOLDOWN)
                self.assertEqual(after_confirm.answer_index, idx + 1)
                # COOLDOWN 中に次の手へ切り替えても持ち越されないこと
                next_target = prompts[idx + 1]
                capture_mock.read.return_value = (True, self.frames[next_target])
                set_now(get_now() + 0.3)
                controller.step()
                self.assertEqual(logic.get_snapshot().phase, GamePhase.COOLDOWN)

                set_now(get_now() + 0.2)
                controller.step()
                self.assertEqual(logic.get_snapshot().phase, GamePhase.ANSWERING)
            else:
                self.assertEqual(after_confirm.phase, GamePhase.ROUND_CLEAR)
                self.assertEqual(after_confirm.score, 3)
                self.assertIn("クリア！", window.guidance_label.text())
                self.assertEqual(window.result_label.text(), "3")

        # クリア 2.0 秒経過で Round 2（お題数4・制限時間12.0秒）が追加した末尾1個のみ提示される
        set_now(get_now() + 2.0)
        controller.step()
        r2_snap = logic.get_snapshot()
        self.assertEqual(r2_snap.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(r2_snap.prompts_count, 4)
        self.assertEqual(r2_snap.current_prompt_index, 3)
        self.assertEqual(r2_snap.current_prompt, GestureType.TWO)
        self.assertEqual(r2_snap.total_time_limit, 12.0)
        self.assertEqual(window.guidance_label.text(), "追加のお題を覚えてください")
        self.assertEqual(window.progress_label.text(), "提示：4 / 4")

        # 1.0 秒表示後に空白なしで即 ANSWERING へ遷移し、先頭（1/4）から制限時間12.0秒で回答開始する
        set_now(get_now() + 1.0)
        controller.step()
        r2_ans_snap = logic.get_snapshot()
        self.assertEqual(r2_ans_snap.phase, GamePhase.ANSWERING)
        self.assertEqual(r2_ans_snap.prompts_count, 4)
        self.assertEqual(r2_ans_snap.answer_index, 0)
        self.assertAlmostEqual(r2_ans_snap.remaining_time, 12.0, places=6)
        self.assertEqual(window.progress_label.text(), "回答：1 / 4")
        self.assertIn("12.0", window.remaining_time_label.text())

        # Q キー終了時にリソース解放され、ファイルを保存しないこと
        with tempfile.TemporaryDirectory() as tmpdir:
            prev_cwd = os.getcwd()
            os.chdir(tmpdir)
            try:
                QTest.keyClick(window, Qt.Key_Q)
                self.app.processEvents()
                created_files = list(Path(tmpdir).rglob("*"))
            finally:
                os.chdir(prev_cwd)

        self.assertFalse(controller.timer.isActive())
        capture_mock.release.assert_called_once_with()
        self.assertFalse(window.isVisible())
        self.assertEqual(created_files, [])

    def test_req_003_005_006_007_integration_wrong_answer_frame_drop_restart_and_camera_error(self) -> None:
        """REQ-003, REQ-005, REQ-006, REQ-007 / DES-001〜DES-022: 誤答終了・一時映像欠落・再挑戦・タイムアウト・起動時カメラエラーの統合動作を確認する。"""
        from PyQt5.QtCore import Qt
        from PyQt5.QtTest import QTest

        prompts = [
            GestureType.ROCK,
            GestureType.ONE,
            GestureType.FOUR,
            GestureType.ONE,
            GestureType.FOUR,
            GestureType.ROCK,
        ]
        (
            controller,
            _camera,
            _recognizer,
            logic,
            window,
            capture_mock,
            get_now,
            set_now,
            started,
        ) = self._build_integrated_system(prompts, self.frames[GestureType.ROCK])
        self.assertIs(started, True)
        window.show()
        self.app.processEvents()

        # 1ゲーム目: 映像一時欠落の復帰後、誤答（ROCK に対して TWO）で GAME_OVER(WRONG_ANSWER), score=0
        QTest.keyClick(window, Qt.Key_Return)
        self._advance_prompts(controller, logic, get_now, set_now)

        capture_mock.read.return_value = (False, None)
        set_now(get_now() + 0.2)
        controller.step()
        self.assertEqual(logic.get_snapshot().phase, GamePhase.ANSWERING)
        self.assertEqual(window.camera_label.text(), "映像を取得できません")

        capture_mock.read.return_value = (True, self.frames[GestureType.TWO])
        set_now(get_now() + 0.1)
        controller.step()
        set_now(get_now() + 0.5)
        controller.step()

        go_wrong = logic.get_snapshot()
        self.assertEqual(go_wrong.phase, GamePhase.GAME_OVER)
        self.assertEqual(go_wrong.game_over_reason, GameOverReason.WRONG_ANSWER)
        self.assertEqual(go_wrong.score, 0)
        self.assertIn("ゲームオーバー", window.guidance_label.text())
        self.assertIn("誤答", window.guidance_label.text())
        self.assertEqual(window.result_label.text(), "0")

        # Enter で再挑戦し、手未検出のまま制限時間到達で GAME_OVER(TIMEOUT)
        QTest.keyClick(window, Qt.Key_Return)
        self.assertEqual(logic.get_snapshot().phase, GamePhase.SHOWING_PROMPT)
        self._advance_prompts(controller, logic, get_now, set_now)

        capture_mock.read.return_value = (False, None)
        set_now(get_now() + 9.0)
        controller.step()
        go_timeout = logic.get_snapshot()
        self.assertEqual(go_timeout.phase, GamePhase.GAME_OVER)
        self.assertEqual(go_timeout.game_over_reason, GameOverReason.TIMEOUT)
        self.assertIn("時間切れ", window.guidance_label.text())

        # 起動時カメラエラー時はゲームを開始しない
        (
            err_controller,
            _err_cam,
            _err_rec,
            err_logic,
            err_window,
            _err_cap,
            _get_now2,
            _set_now2,
            err_started,
        ) = self._build_integrated_system(
            prompts,
            self.frames[GestureType.ROCK],
            camera_available=False,
        )
        self.assertIs(err_started, False)
        self.assertEqual(err_logic.get_snapshot().phase, GamePhase.CAMERA_ERROR)
        self.assertFalse(err_controller.timer.isActive())
        err_window.show()
        self.app.processEvents()
        self.assertTrue(err_window.error_label.isVisible())

        QTest.keyClick(err_window, Qt.Key_Return)
        self.assertEqual(err_logic.get_snapshot().phase, GamePhase.CAMERA_ERROR)
        QTest.keyClick(err_window, Qt.Key_Q)
        self.app.processEvents()
        self.assertFalse(err_window.isVisible())


class TestTraceabilityCompleteness(unittest.TestCase):
    """T-015: docs/specs/trace.md に抜け漏れがないことを検証するテスト（REQ-001〜REQ-008, NFR-001, NFR-002）。"""

    def test_req_001_to_008_nfr_001_002_trace_md_has_no_gaps_and_references_valid_tests(self) -> None:
        """REQ-001〜REQ-008, NFR-001, NFR-002 / T-015: trace.md が未記入テンプレートでなく、全AC/DES/タスク/手動テストを網羅し実在テストを参照していること。"""
        trace_path = DOCS_SPECS_DIR / "trace.md"
        req_path = DOCS_SPECS_DIR / "requirements.md"
        design_path = DOCS_SPECS_DIR / "design.md"
        tasks_path = DOCS_SPECS_DIR / "tasks.md"

        trace_text = trace_path.read_text(encoding="utf-8")
        req_text = req_path.read_text(encoding="utf-8")
        design_text = design_path.read_text(encoding="utf-8")
        tasks_text = tasks_path.read_text(encoding="utf-8")

        # テンプレートの未記入プレースホルダが残っていないこと
        self.assertNotIn("〈アプリ名〉", trace_text)
        self.assertNotIn("〈x.x〉", trace_text)
        self.assertNotIn("test_req_001_...", trace_text)
        self.assertIn("- バージョン:", trace_text)
        self.assertIn("## 変更履歴", trace_text)

        # requirements.md の全 REQ / NFR / 有効 AC が trace.md に記録されていること
        expected_reqs = sorted(set(re.findall(r"\b(?:REQ-\d{3}|NFR-\d{3})\b", req_text)))
        expected_acs = sorted(
            ac
            for ac in set(re.findall(r"\bAC-\d{3}-\d+\b", req_text))
            if ac != "AC-002-5"  # 廃止済み
        )
        for req_id in expected_reqs:
            with self.subTest(req_id=req_id):
                self.assertIn(req_id, trace_text)
        for ac_id in expected_acs:
            with self.subTest(ac_id=ac_id):
                self.assertIn(ac_id, trace_text)

        # design.md の全 DES-001〜DES-022 が trace.md に記録されていること
        expected_des = sorted(set(re.findall(r"\bDES-\d{3}\b", design_text)))
        self.assertEqual(len(expected_des), 22)
        for des_id in expected_des:
            with self.subTest(des_id=des_id):
                self.assertIn(des_id, trace_text)

        # tasks.md の全タスク T-001〜T-018 と手動テスト M-01〜M-15 が trace.md に記録されていること
        expected_tasks = sorted(set(re.findall(r"^- \[[ x]\] (T-\d{3})\b", tasks_text, re.MULTILINE)))
        expected_manual = sorted(set(re.findall(r"^\| (M-\d{2})\b", tasks_text, re.MULTILINE)))
        self.assertEqual(len(expected_tasks), 18)
        self.assertEqual(len(expected_manual), 15)
        for task_id in expected_tasks:
            with self.subTest(task_id=task_id):
                self.assertIn(task_id, trace_text)
        for manual_id in expected_manual:
            with self.subTest(manual_id=manual_id):
                self.assertIn(manual_id, trace_text)

        # trace.md 末尾の「抜け・食い違いの確認」3項目が空欄のまま残っていないこと
        for heading in (
            "- 対応するテストがない AC:",
            "- どの REQ にも対応しないテスト・公開関数:",
            "- 仕様と実装が食い違っている可能性がある箇所:",
        ):
            idx = trace_text.find(heading)
            self.assertNotEqual(idx, -1, f"見出しが見つかりません: {heading}")
            line_end = trace_text.find("\n", idx)
            line_text = trace_text[idx : line_end if line_end != -1 else len(trace_text)]
            after_colon = line_text.split(":", 1)[1].strip()
            has_subbullet = (
                line_end != -1
                and trace_text[line_end + 1 :].lstrip(" ").startswith("-")
            )
            self.assertTrue(
                bool(after_colon) or has_subbullet,
                f"確認結果が未記入です: {heading}",
            )

        # trace.md に記載されたすべての test_* 関数名が tests/test_*.py に実在すること
        defined_tests: set[str] = set()
        for test_file in TESTS_DIR.glob("test_*.py"):
            tree = ast.parse(test_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    defined_tests.add(node.name)

        referenced_tests = set(re.findall(r"`(test_[A-Za-z0-9_]+)`", trace_text))
        self.assertGreater(len(referenced_tests), 0)
        for test_name in sorted(referenced_tests):
            with self.subTest(referenced_test=test_name):
                self.assertIn(
                    test_name,
                    defined_tests,
                    f"trace.md が存在しないテスト関数を参照しています: {test_name}",
                )


if __name__ == "__main__":
    unittest.main()
