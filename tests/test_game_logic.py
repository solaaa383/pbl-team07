"""T-004 GameLogic 基本状態管理・お題提示フローの仕様テスト（REQ-001, REQ-004, REQ-007 / DES-010〜DES-014）。"""

import random
import unittest

from src.game_logic import (
    GameLogic,
    GameOverReason,
    GamePhase,
    GameSnapshot,
    GestureType,
    RecognitionResult,
    RecognitionStatus,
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


class _SequenceGestureRandom(random.Random):
    """テスト用に指定した順序でジェスチャーを返す乱数生成器。"""

    def __init__(self, gestures: list[GestureType]) -> None:
        super().__init__(0)
        self._gestures = list(gestures)
        self._pos = 0

    def choice(self, seq):  # type: ignore[override]
        gesture = self._gestures[self._pos % len(self._gestures)]
        self._pos += 1
        return gesture


def _valid(gesture: GestureType, hand_center: tuple[float, float] = (0.5, 0.5)) -> RecognitionResult:
    return RecognitionResult(status=RecognitionStatus.VALID, gesture=gesture, hand_center=hand_center)


def _no_hand() -> RecognitionResult:
    return RecognitionResult(status=RecognitionStatus.NO_HAND, gesture=None, hand_center=None)


def _invalid_pose(hand_center: tuple[float, float] = (0.5, 0.5)) -> RecognitionResult:
    return RecognitionResult(status=RecognitionStatus.INVALID_POSE, gesture=None, hand_center=hand_center)


class TestGameLogicAnswerFlow(unittest.TestCase):
    """T-005: GameLogic の回答判定・維持/受付停止・制限時間・スコアの単体テスト。"""

    def _advance_prompts_to_answering(
        self, logic: GameLogic, start_time: float
    ) -> tuple[list[GestureType], float, GameSnapshot]:
        """SHOWING_PROMPT の現在提示開始位置から ANSWERING 開始直後まで時刻を進める。"""
        t = start_time
        snap = logic.get_snapshot()
        self.assertEqual(snap.phase, GamePhase.SHOWING_PROMPT)
        count = snap.prompts_count
        start_idx = snap.current_prompt_index
        shown: list[GestureType] = []

        for idx in range(start_idx, count):
            self.assertEqual(snap.current_prompt_index, idx)
            assert snap.current_prompt is not None
            shown.append(snap.current_prompt)
            t += 1.0
            snap = logic.update(t)
            if idx < count - 1:
                self.assertEqual(snap.phase, GamePhase.PROMPT_BLANK)
                self.assertEqual(snap.remaining_time, 0.0)
                t += 0.5
                snap = logic.update(t)
                self.assertEqual(snap.phase, GamePhase.SHOWING_PROMPT)

        self.assertEqual(snap.phase, GamePhase.ANSWERING)
        return shown, t, snap

    def test_req_002_003_confirm_answer_after_half_second_continuous_hold(self) -> None:
        """REQ-002 AC-002-2, REQ-003 AC-003-1, AC-003-2 / DES-012: 同一有効ジェスチャー0.5秒連続維持で回答確定すること。"""
        prompts = [GestureType.ONE, GestureType.TWO, GestureType.THREE]
        logic = GameLogic(rng=_SequenceGestureRandom(prompts))
        logic.start_game(0.0)
        shown, t, ans_snap = self._advance_prompts_to_answering(logic, 0.0)
        self.assertEqual(shown, prompts)
        self.assertEqual(ans_snap.answer_index, 0)

        # 0.0秒から維持開始: 0.49秒では確定しない
        s1 = logic.update(t + 0.1, _valid(GestureType.ONE))
        self.assertEqual(s1.phase, GamePhase.ANSWERING)
        self.assertEqual(s1.answer_index, 0)

        s2 = logic.update(t + 0.59, _valid(GestureType.ONE))
        self.assertEqual(s2.phase, GamePhase.ANSWERING)
        self.assertEqual(s2.answer_index, 0)

        # 0.50秒到達 (t + 0.1 + 0.5 = t + 0.6) で確定し、残問ありのため COOLDOWN へ遷移
        s3 = logic.update(t + 0.6, _valid(GestureType.ONE))
        self.assertEqual(s3.phase, GamePhase.COOLDOWN)
        self.assertEqual(s3.answer_index, 1)
        self.assertEqual(s3.score, 0)
        self.assertIsNone(s3.current_prompt)

    def test_req_002_hold_duration_resets_on_change_no_hand_invalid_pose_and_none(self) -> None:
        """REQ-002 AC-002-2, AC-002-7, REQ-005 AC-005-3 / DES-012: 変化・NO_HAND・INVALID_POSE・Noneで維持時間リセットかつ誤答にせず制限時間は進むこと。"""
        prompts = [GestureType.ONE, GestureType.TWO, GestureType.THREE]
        logic = GameLogic(rng=_SequenceGestureRandom(prompts))
        logic.start_game(0.0)
        _, t, _ = self._advance_prompts_to_answering(logic, 0.0)  # t = 4.0, limit = 9.0

        # 1) ジェスチャー変化でリセット (ONE を0.4秒 -> TWO に変化 -> ONE に戻る -> さらに0.5秒維持で確定)
        logic.update(t + 0.1, _valid(GestureType.ONE))
        logic.update(t + 0.5, _valid(GestureType.TWO))  # TWO に変化（ONE の維持リセット、即誤答にはならない）
        self.assertEqual(logic.get_snapshot().phase, GamePhase.ANSWERING)

        # NO_HAND でリセット
        s_no_hand = logic.update(t + 0.7, _no_hand())
        self.assertEqual(s_no_hand.phase, GamePhase.ANSWERING)
        self.assertAlmostEqual(s_no_hand.remaining_time, 8.3, places=6)

        # INVALID_POSE でリセット
        logic.update(t + 0.8, _valid(GestureType.ONE))
        logic.update(t + 1.2, _valid(GestureType.ONE))  # 0.4秒維持
        s_invalid = logic.update(t + 1.3, _invalid_pose())
        self.assertEqual(s_invalid.phase, GamePhase.ANSWERING)
        self.assertEqual(s_invalid.answer_index, 0)
        self.assertAlmostEqual(s_invalid.remaining_time, 7.7, places=6)

        # 復帰後に0.4秒だけでは確定しない (1.3 の時点でリセットされたので 1.4 から再計測)
        logic.update(t + 1.4, _valid(GestureType.ONE))
        s_before = logic.update(t + 1.6, _valid(GestureType.ONE))
        self.assertEqual(s_before.phase, GamePhase.ANSWERING)

        # None でリセット
        s_none = logic.update(t + 1.7, None)
        self.assertEqual(s_none.phase, GamePhase.ANSWERING)
        self.assertAlmostEqual(s_none.remaining_time, 7.3, places=6)

        # None 復帰後、0.49秒では未確定、0.50秒で確定
        logic.update(t + 1.8, _valid(GestureType.ONE))
        self.assertEqual(logic.update(t + 2.29, _valid(GestureType.ONE)).phase, GamePhase.ANSWERING)
        s_confirmed = logic.update(t + 2.30, _valid(GestureType.ONE))
        self.assertEqual(s_confirmed.phase, GamePhase.COOLDOWN)
        self.assertEqual(s_confirmed.answer_index, 1)
        self.assertAlmostEqual(s_confirmed.remaining_time, 6.7, places=6)

    def test_req_003_006_wrong_answer_triggers_game_over_with_zero_score_before_first_clear(self) -> None:
        """REQ-003 AC-003-4, REQ-006 AC-006-3 / DES-012: 誤答確定で GAME_OVER(WRONG_ANSWER)、初回未クリア時スコア0となること。"""
        prompts = [GestureType.ONE, GestureType.TWO, GestureType.THREE]
        logic = GameLogic(rng=_SequenceGestureRandom(prompts))
        logic.start_game(0.0)
        _, t, _ = self._advance_prompts_to_answering(logic, 0.0)

        # お題は ONE だが FIVE を維持
        logic.update(t + 0.1, _valid(GestureType.FIVE))
        still_answering = logic.update(t + 0.59, _valid(GestureType.FIVE))
        self.assertEqual(still_answering.phase, GamePhase.ANSWERING)

        game_over = logic.update(t + 0.60, _valid(GestureType.FIVE))
        self.assertEqual(game_over.phase, GamePhase.GAME_OVER)
        self.assertEqual(game_over.game_over_reason, GameOverReason.WRONG_ANSWER)
        self.assertEqual(game_over.score, 0)
        self.assertEqual(game_over.remaining_time, 0.0)
        self.assertIsNone(game_over.current_prompt)

        # GAME_OVER 後の update でも状態が変わらないこと
        self.assertEqual(logic.update(t + 2.0, _valid(GestureType.ONE)), game_over)

    def test_req_001_006_007_restart_from_game_over_resets_prompts_score_and_timers(self) -> None:
        """REQ-001 AC-001-1, REQ-006, REQ-007 AC-007-2 / DES-011: GAME_OVER から再開始するとお題3個・スコア0・計時状態が初期化されること。"""
        prompts = [
            GestureType.ONE,
            GestureType.TWO,
            GestureType.THREE,
            GestureType.FOUR,
            GestureType.FIVE,
            GestureType.ROCK,
        ]
        logic = GameLogic(rng=_SequenceGestureRandom(prompts))
        logic.start_game(0.0)
        _, t, _ = self._advance_prompts_to_answering(logic, 0.0)

        # 誤答で GAME_OVER にする
        logic.update(t + 0.1, _valid(GestureType.FIVE))
        go_snap = logic.update(t + 0.6, _valid(GestureType.FIVE))
        self.assertEqual(go_snap.phase, GamePhase.GAME_OVER)

        # 再開始（次の3個は FOUR, FIVE, ROCK）
        restart_t = t + 5.0
        restarted = logic.start_game(restart_t)
        self.assertEqual(restarted.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(restarted.prompts_count, 3)
        self.assertEqual(restarted.current_prompt, GestureType.FOUR)
        self.assertEqual(restarted.current_prompt_index, 0)
        self.assertEqual(restarted.answer_index, 0)
        self.assertEqual(restarted.score, 0)
        self.assertEqual(restarted.game_over_reason, GameOverReason.NONE)
        self.assertEqual(restarted.remaining_time, 0.0)
        self.assertEqual(restarted.total_time_limit, 9.0)

        # 再開始後の回答で前回の維持状態や時間制限が残っていないこと
        shown2, t2, ans2 = self._advance_prompts_to_answering(logic, restart_t)
        self.assertEqual(shown2, [GestureType.FOUR, GestureType.FIVE, GestureType.ROCK])
        self.assertEqual(ans2.remaining_time, 9.0)

        # 0.49秒維持では確定せず、0.50秒維持で確定して COOLDOWN へ進む
        logic.update(t2 + 0.1, _valid(GestureType.FOUR))
        self.assertEqual(logic.update(t2 + 0.59, _valid(GestureType.FOUR)).phase, GamePhase.ANSWERING)
        self.assertEqual(logic.update(t2 + 0.60, _valid(GestureType.FOUR)).phase, GamePhase.COOLDOWN)

    def test_req_002_003_cooldown_prevents_carryover_and_resumes_after_half_second(self) -> None:
        """REQ-002 AC-002-3, AC-002-4, REQ-007 / DES-011, DES-012: 受付停止中は回答を確定せず状態を持ち越さず、0.5秒後に再開すること。"""
        prompts = [GestureType.ONE, GestureType.TWO, GestureType.THREE]
        logic = GameLogic(rng=_SequenceGestureRandom(prompts))
        logic.start_game(0.0)
        _, t, _ = self._advance_prompts_to_answering(logic, 0.0)

        # 1問目確定 -> COOLDOWN へ (cd_start = t + 0.6)
        logic.update(t + 0.1, _valid(GestureType.ONE))
        cd_snap = logic.update(t + 0.6, _valid(GestureType.ONE))
        self.assertEqual(cd_snap.phase, GamePhase.COOLDOWN)
        self.assertEqual(cd_snap.answer_index, 1)
        cd_start = t + 0.6

        # COOLDOWN 中は start_game も無視される
        self.assertEqual(logic.start_game(cd_start + 0.1), cd_snap)

        # COOLDOWN 中 (0.49秒まで) に次の正解 TWO を出し続けても確定せず、維持も持ち越さない
        s_mid1 = logic.update(cd_start + 0.2, _valid(GestureType.TWO))
        self.assertEqual(s_mid1.phase, GamePhase.COOLDOWN)
        self.assertEqual(s_mid1.answer_index, 1)
        s_mid2 = logic.update(cd_start + 0.49, _valid(GestureType.TWO))
        self.assertEqual(s_mid2.phase, GamePhase.COOLDOWN)
        self.assertEqual(s_mid2.answer_index, 1)

        # 0.50秒経過で ANSWERING へ戻る
        resume_t = cd_start + 0.5
        s_resume = logic.update(resume_t, _valid(GestureType.TWO))
        self.assertEqual(s_resume.phase, GamePhase.ANSWERING)
        self.assertEqual(s_resume.answer_index, 1)

        # 再開から 0.49秒ではまだ確定しない (COOLDOWN 中の 0.3秒は持ち越されない)
        s_wait = logic.update(resume_t + 0.49, _valid(GestureType.TWO))
        self.assertEqual(s_wait.phase, GamePhase.ANSWERING)
        self.assertEqual(s_wait.answer_index, 1)

        # 再開から 0.50秒で2問目が確定し、再び COOLDOWN へ遷移
        s_next = logic.update(resume_t + 0.50, _valid(GestureType.TWO))
        self.assertEqual(s_next.phase, GamePhase.COOLDOWN)
        self.assertEqual(s_next.answer_index, 2)

    def test_req_002_004_consecutive_same_gesture_confirmed_after_cooldown(self) -> None:
        """REQ-002 AC-002-4, REQ-004 AC-004-2 / DES-012: 同じポーズを保持したままでも、受付再開後の新たな0.5秒維持で次回答が確定すること。"""
        logic = GameLogic(rng=_ConstantGestureRandom(index=2))  # [TWO, TWO, TWO]
        logic.start_game(0.0)
        _, t, _ = self._advance_prompts_to_answering(logic, 0.0)

        # 1問目: t ~ t+0.5 で TWO 確定 -> COOLDOWN
        logic.update(t, _valid(GestureType.TWO))
        s1 = logic.update(t + 0.5, _valid(GestureType.TWO))
        self.assertEqual(s1.phase, GamePhase.COOLDOWN)
        self.assertEqual(s1.answer_index, 1)

        # COOLDOWN 中もずっと TWO を出し続ける
        self.assertEqual(logic.update(t + 0.75, _valid(GestureType.TWO)).phase, GamePhase.COOLDOWN)
        self.assertEqual(logic.update(t + 0.99, _valid(GestureType.TWO)).phase, GamePhase.COOLDOWN)

        # t+1.0 で受付再開、そのまま TWO を保持して t+1.49 では未確定、t+1.50 で2問目確定
        self.assertEqual(logic.update(t + 1.0, _valid(GestureType.TWO)).phase, GamePhase.ANSWERING)
        self.assertEqual(logic.update(t + 1.49, _valid(GestureType.TWO)).phase, GamePhase.ANSWERING)
        s2 = logic.update(t + 1.50, _valid(GestureType.TWO))
        self.assertEqual(s2.phase, GamePhase.COOLDOWN)
        self.assertEqual(s2.answer_index, 2)

    def test_req_005_answering_timeout_at_zero_and_priority_over_answer_confirmation(self) -> None:
        """REQ-005 AC-005-1, AC-005-3, AC-005-4, AC-005-6, AC-005-7 / DES-012: 0秒到達で TIMEOUT となり、回答確定と同時境界では時間切れ優先となること。"""
        prompts = [GestureType.ONE, GestureType.TWO, GestureType.THREE]
        logic = GameLogic(rng=_SequenceGestureRandom(prompts))
        # 浮動小数点丸め誤差を含む開始時刻 0.2 -> ANSWERING 開始 4.2 -> 制限時間 13.2
        logic.start_game(0.2)
        _, t, ans_snap = self._advance_prompts_to_answering(logic, 0.2)
        self.assertAlmostEqual(t, 4.2, places=9)
        self.assertEqual(ans_snap.total_time_limit, 9.0)
        self.assertAlmostEqual(ans_snap.remaining_time, 9.0, places=9)

        # 8.99秒経過 (remaining = 0.01) ではまだ時間切れにならない
        before_limit = logic.update(t + 8.5, _valid(GestureType.ONE))
        self.assertEqual(before_limit.phase, GamePhase.ANSWERING)
        self.assertAlmostEqual(before_limit.remaining_time, 0.5, places=6)

        almost_limit = logic.update(t + 8.99, _valid(GestureType.ONE))
        self.assertEqual(almost_limit.phase, GamePhase.ANSWERING)
        self.assertAlmostEqual(almost_limit.remaining_time, 0.01, places=6)

        # 制限時間0秒到達と、0.5秒維持完了 (t+8.5 -> t+9.0) が同時になる境界: 時間切れ優先で GAME_OVER(TIMEOUT)
        timeout_snap = logic.update(t + 9.0, _valid(GestureType.ONE))
        self.assertEqual(timeout_snap.phase, GamePhase.GAME_OVER)
        self.assertEqual(timeout_snap.game_over_reason, GameOverReason.TIMEOUT)
        self.assertEqual(timeout_snap.remaining_time, 0.0)
        self.assertEqual(timeout_snap.score, 0)

    def test_req_005_cooldown_timeout_at_zero_and_priority_over_resume(self) -> None:
        """REQ-005 AC-005-4, AC-005-7 / DES-012: COOLDOWN 中も残り時間を減らし、0秒到達時（再開と同時含む）は TIMEOUT となること。"""
        prompts = [GestureType.ONE, GestureType.TWO, GestureType.THREE]

        # ケース1: COOLDOWN 途中に0秒到達
        logic1 = GameLogic(rng=_SequenceGestureRandom(prompts))
        logic1.start_game(0.0)
        _, t1, _ = self._advance_prompts_to_answering(logic1, 0.0)  # t1=4.0, limit=13.0
        logic1.update(t1 + 8.2, _valid(GestureType.ONE))
        cd1 = logic1.update(t1 + 8.7, _valid(GestureType.ONE))  # remaining = 0.3, COOLDOWN (8.7 ~ 9.2)
        self.assertEqual(cd1.phase, GamePhase.COOLDOWN)
        self.assertAlmostEqual(cd1.remaining_time, 0.3, places=6)

        cd1_mid = logic1.update(t1 + 8.9, _no_hand())
        self.assertEqual(cd1_mid.phase, GamePhase.COOLDOWN)
        self.assertAlmostEqual(cd1_mid.remaining_time, 0.1, places=6)

        cd1_timeout = logic1.update(t1 + 9.0, _no_hand())
        self.assertEqual(cd1_timeout.phase, GamePhase.GAME_OVER)
        self.assertEqual(cd1_timeout.game_over_reason, GameOverReason.TIMEOUT)
        self.assertEqual(cd1_timeout.remaining_time, 0.0)

        # ケース2: COOLDOWN 終了 (0.5秒経過) と制限時間0秒到達が同時 (t2 + 8.5 で確定 -> t2 + 9.0)
        logic2 = GameLogic(rng=_SequenceGestureRandom(prompts))
        logic2.start_game(0.0)
        _, t2, _ = self._advance_prompts_to_answering(logic2, 0.0)
        logic2.update(t2 + 8.0, _valid(GestureType.ONE))
        cd2 = logic2.update(t2 + 8.5, _valid(GestureType.ONE))
        self.assertEqual(cd2.phase, GamePhase.COOLDOWN)
        self.assertAlmostEqual(cd2.remaining_time, 0.5, places=6)

        cd2_timeout = logic2.update(t2 + 9.0, _valid(GestureType.TWO))
        self.assertEqual(cd2_timeout.phase, GamePhase.GAME_OVER)
        self.assertEqual(cd2_timeout.game_over_reason, GameOverReason.TIMEOUT)
        self.assertEqual(cd2_timeout.remaining_time, 0.0)

    def test_req_005_remaining_time_is_zero_in_non_answering_phases(self) -> None:
        """REQ-005 / design.md 3.3, DES-012: 非回答フェーズでは常に remaining_time=0.0 となること。"""
        prompts = [GestureType.ONE, GestureType.TWO, GestureType.THREE]
        logic = GameLogic(rng=_SequenceGestureRandom(prompts))
        # IDLE
        self.assertEqual(logic.get_snapshot().remaining_time, 0.0)
        # SHOWING_PROMPT / PROMPT_BLANK
        self.assertEqual(logic.start_game(0.0).remaining_time, 0.0)
        blank = logic.update(1.0)
        self.assertEqual(blank.phase, GamePhase.PROMPT_BLANK)
        self.assertEqual(blank.remaining_time, 0.0)
        # 2個目以降を進めて ANSWERING へ
        self.assertEqual(logic.update(1.5).remaining_time, 0.0)  # prompt 1
        self.assertEqual(logic.update(2.5).remaining_time, 0.0)  # blank 1
        self.assertEqual(logic.update(3.0).remaining_time, 0.0)  # prompt 2
        ans = logic.update(4.0)
        self.assertEqual(ans.phase, GamePhase.ANSWERING)
        self.assertEqual(ans.remaining_time, 9.0)
        # GAME_OVER (TIMEOUT)
        go = logic.update(13.0, _no_hand())
        self.assertEqual(go.phase, GamePhase.GAME_OVER)
        self.assertEqual(go.remaining_time, 0.0)
        # CAMERA_ERROR
        err = logic.set_camera_error("error")
        self.assertEqual(err.phase, GamePhase.CAMERA_ERROR)
        self.assertEqual(err.remaining_time, 0.0)

    def _answer_all_prompts(
        self, logic: GameLogic, prompts: list[GestureType], start_t: float
    ) -> tuple[float, GameSnapshot]:
        """ANSWERING 開始状態から全問を順番どおり 0.5秒維持で正解し、ROUND_CLEAR 直後の時刻とスナップショットを返す。"""
        t = start_t
        snap = logic.get_snapshot()
        for idx, gesture in enumerate(prompts):
            self.assertEqual(snap.phase, GamePhase.ANSWERING)
            self.assertEqual(snap.answer_index, idx)
            logic.update(t, _valid(gesture))
            snap = logic.update(t + 0.5, _valid(gesture))
            t += 0.5
            if idx < len(prompts) - 1:
                self.assertEqual(snap.phase, GamePhase.COOLDOWN)
                t += 0.5
                snap = logic.update(t, None)
        return t, snap

    def test_req_002_004_006_round_clear_updates_score_skips_cooldown_and_appends_prompt(self) -> None:
        """REQ-002 AC-002-4, REQ-004 AC-004-1〜AC-004-5, REQ-005 AC-005-1, AC-005-5, REQ-006 AC-006-1 / DES-012: 全問正解で COOLDOWN なし ROUND_CLEAR、2秒後に末尾1個追加し追加1個のみ提示、回答は先頭から全お題を実施すること。"""
        # 末尾に直前 (THREE) と同じ THREE が追加されるケースも含める
        sequence = [GestureType.ONE, GestureType.TWO, GestureType.THREE, GestureType.THREE]
        logic = GameLogic(rng=_SequenceGestureRandom(sequence))
        logic.start_game(0.0)
        shown1, t1, _ = self._advance_prompts_to_answering(logic, 0.0)
        self.assertEqual(shown1, [GestureType.ONE, GestureType.TWO, GestureType.THREE])

        # 全問正解: 最終回答確定時は COOLDOWN を挟まず即座に ROUND_CLEAR へ
        clear_t, clear_snap = self._answer_all_prompts(logic, shown1, t1)
        self.assertEqual(clear_snap.phase, GamePhase.ROUND_CLEAR)
        self.assertEqual(clear_snap.score, 3)
        self.assertEqual(clear_snap.prompts_count, 3)
        self.assertEqual(clear_snap.remaining_time, 0.0)
        self.assertIsNone(clear_snap.current_prompt)

        # ROUND_CLEAR 中は start_game を無視し、1.99秒時点では ROUND_CLEAR を維持
        self.assertEqual(logic.start_game(clear_t + 0.5), clear_snap)
        still_clear = logic.update(clear_t + 1.99, _valid(GestureType.FIVE))
        self.assertEqual(still_clear.phase, GamePhase.ROUND_CLEAR)
        self.assertEqual(still_clear.remaining_time, 0.0)

        # 2.00秒経過で既存お題の末尾に1個追加され、追加された末尾の1個のみ SHOWING_PROMPT へ
        round2_start_t = clear_t + 2.0
        round2_snap = logic.update(round2_start_t)
        self.assertEqual(round2_snap.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(round2_snap.prompts_count, 4)
        self.assertEqual(round2_snap.current_prompt_index, 3)
        self.assertEqual(round2_snap.current_prompt, GestureType.THREE)
        self.assertEqual(round2_snap.total_time_limit, 12.0)
        self.assertEqual(round2_snap.remaining_time, 0.0)
        self.assertEqual(round2_snap.score, 3)

        # 0.99秒ではまだ追加お題を表示中であり、PROMPT_BLANK を挟まず 1.00秒で即 ANSWERING へ遷移する
        before_ans2 = logic.update(round2_start_t + 0.99)
        self.assertEqual(before_ans2.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(before_ans2.current_prompt_index, 3)
        self.assertEqual(before_ans2.current_prompt, GestureType.THREE)

        shown2, t2, ans2 = self._advance_prompts_to_answering(logic, round2_start_t)
        self.assertEqual(shown2, [GestureType.THREE])
        self.assertEqual(t2, round2_start_t + 1.0)
        self.assertEqual(ans2.prompts_count, 4)
        self.assertEqual(ans2.answer_index, 0)
        self.assertEqual(ans2.total_time_limit, 12.0)
        self.assertAlmostEqual(ans2.remaining_time, 12.0, places=9)

        # 回答は先頭から蓄積された全4個を順番に行い、全問正解でスコア4になること
        _, clear2_snap = self._answer_all_prompts(
            logic,
            [GestureType.ONE, GestureType.TWO, GestureType.THREE, GestureType.THREE],
            t2,
        )
        self.assertEqual(clear2_snap.phase, GamePhase.ROUND_CLEAR)
        self.assertEqual(clear2_snap.score, 4)
        self.assertEqual(clear2_snap.prompts_count, 4)

    def test_req_004_005_006_multiple_rounds_unlimited_and_keeps_last_cleared_score_on_fail(self) -> None:
        """REQ-004 AC-004-1, AC-004-4, AC-004-5, REQ-005 AC-005-5, REQ-006 AC-006-1, AC-006-2 / DES-012: 連続クリアで制限時間・お題数が増え（各回追加1個のみ提示）、次ラウンド失敗時は前回クリア時のスコアを保持すること。"""
        logic = GameLogic(rng=_ConstantGestureRandom(index=2))  # 常に TWO
        logic.start_game(0.0)

        # Round 1 (3問) クリア
        shown1, t1, _ = self._advance_prompts_to_answering(logic, 0.0)
        self.assertEqual(len(shown1), 3)
        clear1_t, clear1 = self._answer_all_prompts(logic, shown1, t1)
        self.assertEqual(clear1.score, 3)

        # Round 2 (お題数4: 追加1個のみ提示、回答は先頭から4問) へ
        r2_start = clear1_t + 2.0
        r2_snap = logic.update(r2_start)
        self.assertEqual(r2_snap.prompts_count, 4)
        self.assertEqual(r2_snap.current_prompt_index, 3)
        shown2, t2, ans2 = self._advance_prompts_to_answering(logic, r2_start)
        self.assertEqual(len(shown2), 1)
        self.assertEqual(ans2.prompts_count, 4)
        self.assertEqual(ans2.total_time_limit, 12.0)

        # Round 2 全4問クリア -> スコア4
        clear2_t, clear2 = self._answer_all_prompts(logic, [GestureType.TWO] * 4, t2)
        self.assertEqual(clear2.phase, GamePhase.ROUND_CLEAR)
        self.assertEqual(clear2.score, 4)

        # Round 3 (お題数5, 制限時間15秒: 追加1個のみ提示) へ
        r3_start = clear2_t + 2.0
        r3_snap = logic.update(r3_start)
        self.assertEqual(r3_snap.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(r3_snap.prompts_count, 5)
        self.assertEqual(r3_snap.current_prompt_index, 4)
        self.assertEqual(r3_snap.total_time_limit, 15.0)

        shown3, t3, ans3 = self._advance_prompts_to_answering(logic, r3_start)
        self.assertEqual(len(shown3), 1)
        self.assertAlmostEqual(ans3.remaining_time, 15.0, places=9)

        # Round 3 で誤答 -> GAME_OVER となりスコアは前回クリアの 4 を保持
        logic.update(t3, _valid(GestureType.ROCK))
        go_snap = logic.update(t3 + 0.5, _valid(GestureType.ROCK))
        self.assertEqual(go_snap.phase, GamePhase.GAME_OVER)
        self.assertEqual(go_snap.game_over_reason, GameOverReason.WRONG_ANSWER)
        self.assertEqual(go_snap.score, 4)
        self.assertEqual(go_snap.remaining_time, 0.0)

        # 再開始するとお題3個・スコア0に戻る
        restarted = logic.start_game(t3 + 2.0)
        self.assertEqual(restarted.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(restarted.prompts_count, 3)
        self.assertEqual(restarted.current_prompt_index, 0)
        self.assertEqual(restarted.score, 0)
        self.assertEqual(restarted.total_time_limit, 9.0)

    def test_req_001_004_007_restart_after_round2_presents_three_new_prompts_sequentially(self) -> None:
        """REQ-001 AC-001-1, REQ-004 AC-004-4, AC-004-5, REQ-007 AC-007-2 / DES-011, DES-012: 2ラウンド目以降で失敗後に再挑戦すると初期状態に戻り新しいお題3個をすべて順番に提示すること。"""
        sequence = [
            GestureType.ROCK,
            GestureType.ONE,
            GestureType.TWO,
            GestureType.FOUR,  # Round 2 で末尾に追加
            GestureType.FIVE,
            GestureType.ROCK,
            GestureType.THREE,  # 再挑戦時の新規3個
        ]
        logic = GameLogic(rng=_SequenceGestureRandom(sequence))
        logic.start_game(0.0)

        shown1, t1, _ = self._advance_prompts_to_answering(logic, 0.0)
        self.assertEqual(shown1, [GestureType.ROCK, GestureType.ONE, GestureType.TWO])
        clear1_t, _ = self._answer_all_prompts(logic, shown1, t1)

        # Round 2: 追加お題 FOUR のみ提示し、回答は先頭 ROCK -> ONE の順で進める
        r2_start = clear1_t + 2.0
        r2_snap = logic.update(r2_start)
        self.assertEqual(r2_snap.prompts_count, 4)
        self.assertEqual(r2_snap.current_prompt_index, 3)
        self.assertEqual(r2_snap.current_prompt, GestureType.FOUR)
        shown2, t2, ans2 = self._advance_prompts_to_answering(logic, r2_start)
        self.assertEqual(shown2, [GestureType.FOUR])
        self.assertEqual(ans2.answer_index, 0)

        # 1問目 ROCK 正解 -> COOLDOWN -> 2問目 ONE に対して誤答 FIVE で GAME_OVER
        logic.update(t2, _valid(GestureType.ROCK))
        cd_snap = logic.update(t2 + 0.5, _valid(GestureType.ROCK))
        self.assertEqual(cd_snap.phase, GamePhase.COOLDOWN)
        self.assertEqual(cd_snap.answer_index, 1)
        logic.update(t2 + 1.0, None)
        logic.update(t2 + 1.1, _valid(GestureType.FIVE))
        go_snap = logic.update(t2 + 1.6, _valid(GestureType.FIVE))
        self.assertEqual(go_snap.phase, GamePhase.GAME_OVER)
        self.assertEqual(go_snap.score, 3)

        # 再挑戦時は新しい3個 [FIVE, ROCK, THREE] をすべて順番に提示する
        restart_t = t2 + 3.0
        restarted = logic.start_game(restart_t)
        self.assertEqual(restarted.phase, GamePhase.SHOWING_PROMPT)
        self.assertEqual(restarted.prompts_count, 3)
        self.assertEqual(restarted.current_prompt_index, 0)
        self.assertEqual(restarted.score, 0)
        self.assertEqual(restarted.total_time_limit, 9.0)

        shown_retry, _, ans_retry = self._advance_prompts_to_answering(logic, restart_t)
        self.assertEqual(shown_retry, [GestureType.FIVE, GestureType.ROCK, GestureType.THREE])
        self.assertEqual(ans_retry.prompts_count, 3)
        self.assertEqual(ans_retry.total_time_limit, 9.0)
        self.assertAlmostEqual(ans_retry.remaining_time, 9.0, places=9)


if __name__ == "__main__":
    unittest.main()
