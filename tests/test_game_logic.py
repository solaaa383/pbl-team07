"""T-004 GameLogic 基本状態管理・お題提示フローの仕様テスト（REQ-001, REQ-004, REQ-007 / DES-010〜DES-014）。"""

import random
import unittest

from src.game_logic import (
    GameLogic,
    GameOverReason,
    GamePhase,
    GameSnapshot,
    GestureType,
)


class _ConstantGestureRandom(random.Random):
    """常に同一のジェスチャーを返すテスト用乱数生成器。"""

    def __init__(self, index: int = 2) -> None:
        super().__init__(0)
        self._index = index

    def choice(self, seq):  # type: ignore[override]
        return seq[self._index]

    def choices(self, population, weights=None, *, cum_weights=None, k=1):  # type: ignore[override]
        return [population[self._index] for _ in range(k)]


class TestGameLogicPromptFlow(unittest.TestCase):
    """T-004: GameLogic の初期化・開始制御・エラー設定・お題提示フローの単体テスト。"""

    def _collect_three_prompts(
        self, logic: GameLogic, start_time: float = 0.0
    ) -> tuple[list[GestureType], GameSnapshot]:
        """お題3個の提示シーケンスを最後まで進め、提示されたジェスチャー一覧と ANSWERING 遷移直後のスナップショットを返す。"""
        shown: list[GestureType] = []
        t = start_time
        snap = logic.get_snapshot()
        self.assertEqual(snap.phase, GamePhase.SHOWING_PROMPT)
        assert snap.current_prompt is not None
        shown.append(snap.current_prompt)

        # 1個目 (1.0s) -> 空白 (0.5s) -> 2個目 (1.0s) -> 空白 (0.5s) -> 3個目 (1.0s) -> ANSWERING
        for i in range(2):
            t += 1.0
            snap = logic.update(t)
            self.assertEqual(snap.phase, GamePhase.PROMPT_BLANK, msg=f"prompt {i} blank")
            self.assertIsNone(snap.current_prompt)
            self.assertEqual(snap.remaining_time, 0.0)

            t += 0.5
            snap = logic.update(t)
            self.assertEqual(snap.phase, GamePhase.SHOWING_PROMPT, msg=f"prompt {i + 1}")
            assert snap.current_prompt is not None
            shown.append(snap.current_prompt)

        t += 1.0
        snap = logic.update(t)
        return shown, snap

    def test_req_001_006_007_init_and_get_snapshot_in_idle(self) -> None:
        """REQ-001, REQ-006, REQ-007 / DES-010, DES-013: 初期状態が IDLE で非回答フェーズ remaining_time=0.0 であること。"""
        logic = GameLogic()
        snap = logic.get_snapshot()

        self.assertIsInstance(snap, GameSnapshot)
        self.assertEqual(snap.phase, GamePhase.IDLE)
        self.assertEqual(snap.prompts_count, 0)
        self.assertIsNone(snap.current_prompt)
        self.assertEqual(snap.current_prompt_index, 0)
        self.assertEqual(snap.answer_index, 0)
        self.assertEqual(snap.remaining_time, 0.0)
        self.assertEqual(snap.total_time_limit, 0.0)
        self.assertEqual(snap.score, 0)
        self.assertEqual(snap.game_over_reason, GameOverReason.NONE)
        self.assertEqual(snap.error_message, "")

        # get_snapshot は副作用がなく、IDLE 中の update でも状態が変化しないこと
        self.assertEqual(logic.get_snapshot(), snap)
        self.assertEqual(logic.update(5.0), snap)

    def test_req_001_004_start_game_generates_three_prompts_with_rng_and_allows_repeats(self) -> None:
        """REQ-001 AC-001-1, REQ-004 AC-004-2 / DES-010, DES-011: start_game が初期3個のお題を生成し同種連続を許可すること。"""
        logic_a = GameLogic(rng=random.Random(42))
        logic_b = GameLogic(rng=random.Random(42))

        snap_a = logic_a.start_game(10.0)
        snap_b = logic_b.start_game(10.0)
        self.assertEqual(snap_a, snap_b)
        self.assertEqual(snap_a.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(snap_a.prompts_count, 3)
        self.assertEqual(snap_a.current_prompt_index, 0)
        self.assertEqual(snap_a.answer_index, 0)
        self.assertEqual(snap_a.remaining_time, 0.0)
        self.assertEqual(snap_a.total_time_limit, 9.0)
        self.assertEqual(snap_a.score, 0)
        self.assertEqual(snap_a.game_over_reason, GameOverReason.NONE)
        self.assertEqual(snap_a.error_message, "")
        self.assertIsInstance(snap_a.current_prompt, GestureType)

        # 同種ジェスチャーの連続が許可されること
        constant_logic = GameLogic(rng=_ConstantGestureRandom(index=2))
        constant_snap = constant_logic.start_game(0.0)
        self.assertEqual(constant_snap.prompts_count, 3)
        shown, answering_snap = self._collect_three_prompts(constant_logic, start_time=0.0)
        self.assertEqual(shown, [GestureType.TWO, GestureType.TWO, GestureType.TWO])
        self.assertEqual(answering_snap.phase, GamePhase.ANSWERING)

    def test_req_007_set_camera_error_blocks_start_game(self) -> None:
        """REQ-007 AC-007-1 / DES-011, DES-014: set_camera_error で CAMERA_ERROR となり start_game を受け付けないこと。"""
        logic = GameLogic(rng=random.Random(1))
        message = "カメラを使用できません。接続・権限を確認してください。"
        error_snap = logic.set_camera_error(message)

        self.assertEqual(error_snap.phase, GamePhase.CAMERA_ERROR)
        self.assertEqual(error_snap.error_message, message)
        self.assertIsNone(error_snap.current_prompt)
        self.assertEqual(error_snap.remaining_time, 0.0)
        self.assertEqual(logic.get_snapshot(), error_snap)

        # CAMERA_ERROR 中に start_game や update を呼んでも状態が変わらないこと
        after_start = logic.start_game(1.0)
        self.assertEqual(after_start, error_snap)
        self.assertEqual(after_start.prompts_count, 0)

        after_update = logic.update(2.0)
        self.assertEqual(after_update, error_snap)

    def test_req_001_007_start_game_ignored_while_playing(self) -> None:
        """REQ-001, REQ-007 / DES-011: SHOWING_PROMPT・PROMPT_BLANK・ANSWERING 中は start_game を無視すること。"""
        logic = GameLogic(rng=random.Random(7))
        initial_snap = logic.start_game(1.0)
        self.assertEqual(initial_snap.phase, GamePhase.SHOWING_PROMPT)

        # SHOWING_PROMPT 中
        self.assertEqual(logic.start_game(1.2), initial_snap)

        # PROMPT_BLANK 中
        blank_snap = logic.update(2.0)
        self.assertEqual(blank_snap.phase, GamePhase.PROMPT_BLANK)
        self.assertEqual(logic.start_game(2.1), blank_snap)

        # ANSWERING 中
        logic.update(2.5)  # prompt 1
        logic.update(3.5)  # blank
        logic.update(4.0)  # prompt 2
        answering_snap = logic.update(5.0)
        self.assertEqual(answering_snap.phase, GamePhase.ANSWERING)
        self.assertEqual(logic.start_game(5.2), answering_snap)

    def test_req_001_004_prompt_timing_and_immediate_transition_to_answering(self) -> None:
        """REQ-001 AC-001-1〜AC-001-4, REQ-004 AC-004-4 / DES-012: 1.0秒表示・0.5秒空白・最終お題後空白なしで ANSWERING へ遷移すること。"""
        logic = GameLogic(rng=random.Random(123))
        s0 = logic.start_game(10.0)
        self.assertEqual(s0.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(s0.current_prompt_index, 0)
        self.assertIsNotNone(s0.current_prompt)
        self.assertEqual(s0.remaining_time, 0.0)
        p0 = s0.current_prompt

        # 1.0秒未満は1個目のまま
        s0_before = logic.update(10.99)
        self.assertEqual(s0_before.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(s0_before.current_prompt_index, 0)
        self.assertEqual(s0_before.current_prompt, p0)
        self.assertEqual(s0_before.remaining_time, 0.0)

        # 1.0秒経過で空白へ遷移し、お題を隠す
        b0 = logic.update(11.00)
        self.assertEqual(b0.phase, GamePhase.PROMPT_BLANK)
        self.assertIsNone(b0.current_prompt)
        self.assertEqual(b0.remaining_time, 0.0)

        # 0.5秒未満は空白のまま
        b0_before = logic.update(11.49)
        self.assertEqual(b0_before.phase, GamePhase.PROMPT_BLANK)
        self.assertIsNone(b0_before.current_prompt)
        self.assertEqual(b0_before.remaining_time, 0.0)

        # 0.5秒経過で2個目を表示
        s1 = logic.update(11.50)
        self.assertEqual(s1.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(s1.current_prompt_index, 1)
        self.assertIsNotNone(s1.current_prompt)
        self.assertEqual(s1.remaining_time, 0.0)

        # 2個目も 1.0秒未満は継続、1.0秒で空白へ
        self.assertEqual(logic.update(12.49).phase, GamePhase.SHOWING_PROMPT)
        b1 = logic.update(12.50)
        self.assertEqual(b1.phase, GamePhase.PROMPT_BLANK)
        self.assertIsNone(b1.current_prompt)
        self.assertEqual(b1.remaining_time, 0.0)

        # 空白 0.5秒未満は継続、0.5秒で3個目（最後）を表示
        self.assertEqual(logic.update(12.99).phase, GamePhase.PROMPT_BLANK)
        s2 = logic.update(13.00)
        self.assertEqual(s2.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(s2.current_prompt_index, 2)
        self.assertIsNotNone(s2.current_prompt)
        self.assertEqual(s2.remaining_time, 0.0)

        # 3個目 1.0秒未満は継続
        s2_before = logic.update(13.99)
        self.assertEqual(s2_before.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(s2_before.current_prompt_index, 2)
        self.assertEqual(s2_before.remaining_time, 0.0)

        # 最後のお題表示終了時は空白なしで即 ANSWERING へ遷移し、お題を隠し制限時間を開始する
        ans = logic.update(14.00)
        self.assertEqual(ans.phase, GamePhase.ANSWERING)
        self.assertIsNone(ans.current_prompt)
        self.assertEqual(ans.prompts_count, 3)
        self.assertEqual(ans.answer_index, 0)
        self.assertEqual(ans.total_time_limit, 9.0)
        self.assertEqual(ans.remaining_time, 9.0)
        self.assertEqual(ans.score, 0)
        self.assertEqual(ans.game_over_reason, GameOverReason.NONE)

    def test_req_001_prompt_timing_handles_float_precision(self) -> None:
        """REQ-001 AC-001-2, AC-001-3 / DES-012: 浮動小数点の丸め誤差を含む時刻でも 1.0秒・0.5秒で遷移すること。"""
        logic = GameLogic(rng=random.Random(99))
        # 2.3 + 1.0 = 3.3（3.3 - 2.3 == 0.9999999999999996）
        logic.start_game(2.3)
        blank0 = logic.update(3.3)
        self.assertEqual(blank0.phase, GamePhase.PROMPT_BLANK)
        self.assertEqual(blank0.remaining_time, 0.0)

        # 1.2 + 0.5 = 1.7（1.7 - 1.2 == 0.4999999999999999）
        logic2 = GameLogic(rng=random.Random(99))
        logic2.start_game(0.2)
        self.assertEqual(logic2.update(1.2).phase, GamePhase.PROMPT_BLANK)
        prompt1 = logic2.update(1.7)
        self.assertEqual(prompt1.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(prompt1.current_prompt_index, 1)

    def test_req_001_005_update_with_recognition_none_does_not_fail_during_prompts(self) -> None:
        """REQ-001, REQ-005 / DES-012: お題提示中に recognition=None が渡されてもエラーやゲームオーバーにならないこと。"""
        logic = GameLogic(rng=random.Random(5))
        logic.start_game(0.0)

        for t in (0.5, 1.0, 1.5, 2.5, 3.0, 4.0):
            snap = logic.update(t, recognition=None)
            self.assertNotEqual(snap.phase, GamePhase.GAME_OVER)
            self.assertNotEqual(snap.phase, GamePhase.CAMERA_ERROR)

        self.assertEqual(logic.get_snapshot().phase, GamePhase.ANSWERING)


if __name__ == "__main__":
    unittest.main()
