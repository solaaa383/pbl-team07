"""ジェスチャー記憶ゲームの共有型定義（design.md 3.3）。"""

from dataclasses import dataclass
from enum import Enum, IntEnum, auto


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
