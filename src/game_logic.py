"""ジェスチャー記憶ゲームの共有型定義（design.md 3.3）。"""

from dataclasses import dataclass
from enum import Enum, IntEnum, auto
import random


INITIAL_PROMPT_COUNT = 3
PROMPT_DISPLAY_SECONDS = 1.0
PROMPT_BLANK_SECONDS = 0.5
HOLD_SECONDS = 0.5
COOLDOWN_SECONDS = 0.5
ROUND_CLEAR_SECONDS = 2.0
TIME_LIMIT_PER_PROMPT_SECONDS = 3.0
_TIME_EPSILON = 1e-9


class GestureType(IntEnum):
    """ゲームで使用する6種類のジェスチャー。"""

    ROCK = 0
    ONE = 1
    TWO = 2
    THREE = 3
    FOUR = 4
    FIVE = 5

    @property
    def display_name(self) -> str:
        """画面表示用のジェスチャー名を返す。"""
        return _GESTURE_DISPLAY_NAMES[self]

    @property
    def image_filename(self) -> str:
        """お題PNG画像のファイル名を返す。"""
        return f"gesture_{self.value}.png"


_GESTURE_DISPLAY_NAMES: dict[GestureType, str] = {
    GestureType.ROCK: "グー",
    GestureType.ONE: "1本指",
    GestureType.TWO: "2本指",
    GestureType.THREE: "3本指",
    GestureType.FOUR: "4本指",
    GestureType.FIVE: "5本指",
}


class RecognitionStatus(Enum):
    """ジェスチャー認識の判定状態。"""

    VALID = auto()
    INVALID_POSE = auto()
    NO_HAND = auto()


@dataclass(frozen=True)
class RecognitionResult:
    """1フレーム分のジェスチャー認識結果。"""

    status: RecognitionStatus
    gesture: GestureType | None = None
    hand_center: tuple[float, float] | None = None


class GamePhase(Enum):
    """ゲーム全体の現在フェーズ。"""

    IDLE = auto()
    SHOWING_PROMPT = auto()
    PROMPT_BLANK = auto()
    ANSWERING = auto()
    COOLDOWN = auto()
    ROUND_CLEAR = auto()
    GAME_OVER = auto()
    CAMERA_ERROR = auto()


class GameOverReason(Enum):
    """ゲームオーバーとなった理由。"""

    NONE = auto()
    WRONG_ANSWER = auto()
    TIMEOUT = auto()


@dataclass(frozen=True)
class GameSnapshot:
    """GUI描画用に渡すゲーム状態の不変スナップショット。"""

    phase: GamePhase
    prompts_count: int
    current_prompt: GestureType | None
    current_prompt_index: int
    answer_index: int
    remaining_time: float
    total_time_limit: float
    score: int
    game_over_reason: GameOverReason
    error_message: str = ""


class GameLogic:
    """ゲームの進行状態・回答判定・スコア管理を行うロジッククラス。"""

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng if rng is not None else random.Random()
        self._phase = GamePhase.IDLE
        self._prompts: list[GestureType] = []
        self._current_prompt_index = 0
        self._answer_index = 0
        self._remaining_time = 0.0
        self._score = 0
        self._game_over_reason = GameOverReason.NONE
        self._error_message = ""
        self._phase_started_at = 0.0
        self._answering_started_at = 0.0
        self._candidate_gesture: GestureType | None = None
        self._hold_started_at: float | None = None

    def _reset_hold(self) -> None:
        """ポーズ維持計測の状態を初期化する。"""
        self._candidate_gesture = None
        self._hold_started_at = None

    def start_game(self, now: float) -> GameSnapshot:
        """開始可能な状態であれば初期3個のお題を生成してゲームを開始する。"""
        if self._phase not in (GamePhase.IDLE, GamePhase.GAME_OVER):
            return self.get_snapshot()

        gestures = list(GestureType)
        self._prompts = [self._rng.choice(gestures) for _ in range(INITIAL_PROMPT_COUNT)]
        self._phase = GamePhase.SHOWING_PROMPT
        self._current_prompt_index = 0
        self._answer_index = 0
        self._remaining_time = 0.0
        self._score = 0
        self._game_over_reason = GameOverReason.NONE
        self._error_message = ""
        self._phase_started_at = now
        self._answering_started_at = 0.0
        self._reset_hold()
        return self.get_snapshot()

    def update(self, now: float, recognition: RecognitionResult | None = None) -> GameSnapshot:
        """経過時刻と認識結果に応じてゲーム状態を更新する。"""
        if self._phase == GamePhase.SHOWING_PROMPT:
            if (now - self._phase_started_at) + _TIME_EPSILON >= PROMPT_DISPLAY_SECONDS:
                if self._current_prompt_index >= len(self._prompts) - 1:
                    self._phase = GamePhase.ANSWERING
                    self._answer_index = 0
                    self._remaining_time = len(self._prompts) * TIME_LIMIT_PER_PROMPT_SECONDS
                    self._phase_started_at = now
                    self._answering_started_at = now
                    self._reset_hold()
                else:
                    self._phase = GamePhase.PROMPT_BLANK
                    self._remaining_time = 0.0
                    self._phase_started_at = now
        elif self._phase == GamePhase.PROMPT_BLANK:
            if (now - self._phase_started_at) + _TIME_EPSILON >= PROMPT_BLANK_SECONDS:
                self._current_prompt_index += 1
                self._phase = GamePhase.SHOWING_PROMPT
                self._remaining_time = 0.0
                self._phase_started_at = now
        elif self._phase == GamePhase.ANSWERING:
            if not self._check_timeout(now):
                self._evaluate_answering(now, recognition)
        elif self._phase == GamePhase.COOLDOWN:
            if (
                not self._check_timeout(now)
                and (now - self._phase_started_at) + _TIME_EPSILON >= COOLDOWN_SECONDS
            ):
                self._phase = GamePhase.ANSWERING
                self._phase_started_at = now
                self._reset_hold()
                self._evaluate_answering(now, recognition)
        elif self._phase == GamePhase.ROUND_CLEAR:
            if (now - self._phase_started_at) + _TIME_EPSILON >= ROUND_CLEAR_SECONDS:
                self._prompts.append(self._rng.choice(list(GestureType)))
                self._phase = GamePhase.SHOWING_PROMPT
                self._current_prompt_index = len(self._prompts) - 1
                self._answer_index = 0
                self._remaining_time = 0.0
                self._phase_started_at = now
                self._answering_started_at = 0.0
                self._reset_hold()

        return self.get_snapshot()

    def _check_timeout(self, now: float) -> bool:
        """残り時間を更新し、0秒到達時は GAME_OVER(TIMEOUT) へ遷移して True を返す。"""
        total_limit = len(self._prompts) * TIME_LIMIT_PER_PROMPT_SECONDS
        elapsed = max(0.0, now - self._answering_started_at)
        remaining = total_limit - elapsed
        if remaining <= _TIME_EPSILON:
            self._phase = GamePhase.GAME_OVER
            self._game_over_reason = GameOverReason.TIMEOUT
            self._remaining_time = 0.0
            self._phase_started_at = now
            self._reset_hold()
            return True
        self._remaining_time = remaining
        return False

    def _evaluate_answering(self, now: float, recognition: RecognitionResult | None) -> None:
        """ANSWERING 中の認識結果を評価し、0.5秒維持確定で正誤判定を行う。"""
        if (
            recognition is None
            or recognition.status != RecognitionStatus.VALID
            or recognition.gesture is None
        ):
            self._reset_hold()
            return

        gesture = recognition.gesture
        if gesture != self._candidate_gesture or self._hold_started_at is None:
            self._candidate_gesture = gesture
            self._hold_started_at = now
            return

        if (now - self._hold_started_at) + _TIME_EPSILON < HOLD_SECONDS:
            return

        # 0.5秒連続維持で回答確定
        self._reset_hold()
        expected = self._prompts[self._answer_index]
        if gesture == expected:
            if self._answer_index < len(self._prompts) - 1:
                self._answer_index += 1
                self._phase = GamePhase.COOLDOWN
                self._phase_started_at = now
            else:
                self._score = len(self._prompts)
                self._phase = GamePhase.ROUND_CLEAR
                self._remaining_time = 0.0
                self._phase_started_at = now
        else:
            self._phase = GamePhase.GAME_OVER
            self._game_over_reason = GameOverReason.WRONG_ANSWER
            self._remaining_time = 0.0
            self._phase_started_at = now

    def get_snapshot(self) -> GameSnapshot:
        """現在のゲーム状態の不変スナップショットを返す。"""
        current_prompt = (
            self._prompts[self._current_prompt_index]
            if self._phase == GamePhase.SHOWING_PROMPT
            else None
        )
        remaining_time = (
            max(0.0, self._remaining_time)
            if self._phase in (GamePhase.ANSWERING, GamePhase.COOLDOWN)
            else 0.0
        )
        return GameSnapshot(
            phase=self._phase,
            prompts_count=len(self._prompts),
            current_prompt=current_prompt,
            current_prompt_index=self._current_prompt_index,
            answer_index=self._answer_index,
            remaining_time=remaining_time,
            total_time_limit=len(self._prompts) * TIME_LIMIT_PER_PROMPT_SECONDS,
            score=self._score,
            game_over_reason=self._game_over_reason,
            error_message=self._error_message,
        )

    def set_camera_error(self, message: str) -> GameSnapshot:
        """カメラ利用不可エラー状態へ遷移しエラーメッセージを保持する。"""
        self._phase = GamePhase.CAMERA_ERROR
        self._error_message = message
        self._remaining_time = 0.0
        return self.get_snapshot()
