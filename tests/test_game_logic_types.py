import ast
from dataclasses import FrozenInstanceError, fields, is_dataclass
from enum import Enum, IntEnum
from pathlib import Path
import sys
import unittest

ROOT_DIR = Path(__file__).resolve().parent.parent
GAME_LOGIC_PATH = ROOT_DIR / "src" / "game_logic.py"


class TestGameLogicSharedTypes(unittest.TestCase):
    """T-002: 共有型定義（design.md 3.3）の仕様テスト（REQ-001〜REQ-007）。"""

    def test_req_001_002_gesture_type_members_values_and_metadata(self) -> None:
        """REQ-001 / REQ-002: GestureType(IntEnum) の6種・整数値・表示名・画像名を確認する。"""
        from src.game_logic import GestureType

        self.assertTrue(issubclass(GestureType, IntEnum))
        self.assertEqual(
            [(member.name, member.value) for member in GestureType],
            [
                ("ROCK", 0),
                ("ONE", 1),
                ("TWO", 2),
                ("THREE", 3),
                ("FOUR", 4),
                ("FIVE", 5),
            ],
        )

        expected_metadata = {
            GestureType.ROCK: ("グー", "gesture_0.png"),
            GestureType.ONE: ("1本指", "gesture_1.png"),
            GestureType.TWO: ("2本指", "gesture_2.png"),
            GestureType.THREE: ("3本指", "gesture_3.png"),
            GestureType.FOUR: ("4本指", "gesture_4.png"),
            GestureType.FIVE: ("5本指", "gesture_5.png"),
        }
        for gesture, (display_name, image_filename) in expected_metadata.items():
            with self.subTest(gesture=gesture.name):
                self.assertEqual(gesture.display_name, display_name)
                self.assertEqual(gesture.image_filename, image_filename)

    def test_req_002_recognition_status_members(self) -> None:
        """REQ-002: RecognitionStatus(Enum) が規定の3状態を持つことを確認する。"""
        from src.game_logic import RecognitionStatus

        self.assertTrue(issubclass(RecognitionStatus, Enum))
        self.assertEqual(
            [member.name for member in RecognitionStatus],
            ["VALID", "INVALID_POSE", "NO_HAND"],
        )

    def test_req_002_recognition_result_fields_and_frozen(self) -> None:
        """REQ-002: RecognitionResult が不変 dataclass であり規定フィールドを持つことを確認する。"""
        from src.game_logic import GestureType, RecognitionResult, RecognitionStatus

        self.assertTrue(is_dataclass(RecognitionResult))
        self.assertEqual(
            [f.name for f in fields(RecognitionResult)],
            ["status", "gesture", "hand_center"],
        )

        valid_result = RecognitionResult(
            status=RecognitionStatus.VALID,
            gesture=GestureType.TWO,
            hand_center=(0.5, 0.4),
        )
        self.assertEqual(valid_result.status, RecognitionStatus.VALID)
        self.assertEqual(valid_result.gesture, GestureType.TWO)
        self.assertEqual(valid_result.hand_center, (0.5, 0.4))

        no_hand_result = RecognitionResult(
            status=RecognitionStatus.NO_HAND,
            gesture=None,
            hand_center=None,
        )
        self.assertIsNone(no_hand_result.gesture)
        self.assertIsNone(no_hand_result.hand_center)

        with self.assertRaises(FrozenInstanceError):
            valid_result.gesture = GestureType.ROCK  # type: ignore[misc]

    def test_req_001_to_007_game_phase_members(self) -> None:
        """REQ-001〜REQ-007: GamePhase(Enum) が規定の8状態を持つことを確認する。"""
        from src.game_logic import GamePhase

        self.assertTrue(issubclass(GamePhase, Enum))
        self.assertEqual(
            [member.name for member in GamePhase],
            [
                "IDLE",
                "SHOWING_PROMPT",
                "PROMPT_BLANK",
                "ANSWERING",
                "COOLDOWN",
                "ROUND_CLEAR",
                "GAME_OVER",
                "CAMERA_ERROR",
            ],
        )

    def test_req_003_005_game_over_reason_members(self) -> None:
        """REQ-003 / REQ-005: GameOverReason(Enum) が規定の3値を持つことを確認する。"""
        from src.game_logic import GameOverReason

        self.assertTrue(issubclass(GameOverReason, Enum))
        self.assertEqual(
            [member.name for member in GameOverReason],
            ["NONE", "WRONG_ANSWER", "TIMEOUT"],
        )

    def test_req_001_to_007_game_snapshot_fields_and_frozen(self) -> None:
        """REQ-001〜REQ-007: GameSnapshot が不変 dataclass であり規定の10フィールドを持つことを確認する。"""
        from src.game_logic import GameOverReason, GamePhase, GameSnapshot, GestureType

        self.assertTrue(is_dataclass(GameSnapshot))
        self.assertEqual(
            [f.name for f in fields(GameSnapshot)],
            [
                "phase",
                "prompts_count",
                "current_prompt",
                "current_prompt_index",
                "answer_index",
                "remaining_time",
                "total_time_limit",
                "score",
                "game_over_reason",
                "error_message",
            ],
        )

        snapshot = GameSnapshot(
            phase=GamePhase.SHOWING_PROMPT,
            prompts_count=3,
            current_prompt=GestureType.ROCK,
            current_prompt_index=0,
            answer_index=0,
            remaining_time=0.0,
            total_time_limit=9.0,
            score=0,
            game_over_reason=GameOverReason.NONE,
            error_message="",
        )
        self.assertEqual(snapshot.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(snapshot.prompts_count, 3)
        self.assertEqual(snapshot.current_prompt, GestureType.ROCK)
        self.assertEqual(snapshot.current_prompt_index, 0)
        self.assertEqual(snapshot.answer_index, 0)
        self.assertEqual(snapshot.remaining_time, 0.0)
        self.assertEqual(snapshot.total_time_limit, 9.0)
        self.assertEqual(snapshot.score, 0)
        self.assertEqual(snapshot.game_over_reason, GameOverReason.NONE)
        self.assertEqual(snapshot.error_message, "")

        with self.assertRaises(FrozenInstanceError):
            snapshot.score = 3  # type: ignore[misc]

    def test_req_001_to_007_game_logic_uses_only_standard_library(self) -> None:
        """REQ-001〜REQ-007: src/game_logic.py が標準ライブラリのみを import していることを確認する。"""
        self.assertTrue(GAME_LOGIC_PATH.is_file(), "src/game_logic.py が存在しません。")
        tree = ast.parse(GAME_LOGIC_PATH.read_text(encoding="utf-8"))

        imported_top_modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported_top_modules.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                imported_top_modules.add(node.module.split(".")[0])

        allowed_stdlib = sys.stdlib_module_names
        for mod_name in imported_top_modules:
            with self.subTest(module=mod_name):
                self.assertIn(
                    mod_name,
                    allowed_stdlib,
                    f"外部ライブラリまたは非標準モジュールを import しています: {mod_name}",
                )


if __name__ == "__main__":
    unittest.main()
