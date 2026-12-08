"""PyQt5 を用いたジェスチャー記憶ゲームの GUI ウィンドウモジュール（design.md DES-015, DES-016, DES-017）。"""

from pathlib import Path
from typing import Callable

import numpy as np
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage, QKeyEvent, QPixmap
from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.game_logic import (
    INITIAL_PROMPT_COUNT,
    GameOverReason,
    GamePhase,
    GameSnapshot,
    GestureType,
)

_SHORTCUT_GUIDANCE_TEXT = "Enter: 開始・再挑戦 / Q: 終了"
_CAMERA_UNAVAILABLE_TEXT = "映像を取得できません"
_DEFAULT_CAMERA_ERROR_TEXT = (
    "カメラを使用できません。接続・権限を確認して Q キーで終了してください。"
)

_GAME_OVER_REASON_TEXTS: dict[GameOverReason, str] = {
    GameOverReason.WRONG_ANSWER: "誤答",
    GameOverReason.TIMEOUT: "時間切れ",
}

_GESTURE_FINGER_DESCRIPTIONS: dict[GestureType, str] = {
    GestureType.ROCK: "すべての指を曲げる",
    GestureType.ONE: "人差し指のみを伸ばす",
    GestureType.TWO: "人差し指・中指",
    GestureType.THREE: "人差し指・中指・薬指",
    GestureType.FOUR: "親指以外を伸ばす",
    GestureType.FIVE: "すべての指を伸ばす",
}

_BANNER_THEMES: dict[str, tuple[str, str, str, str]] = {
    "idle": ("#f1f5f9", "#cbd5e1", "#0f172a", "#475569"),
    "prompt": ("#334155", "#1e293b", "#ffffff", "#e2e8f0"),
    "answering": ("#dbeafe", "#93c5fd", "#1d4ed8", "#1e293b"),
    "cooldown": ("#fee2e2", "#fca5a5", "#b91c1c", "#7f1d1d"),
    "clear": ("#dcfce7", "#86efac", "#15803d", "#166534"),
    "game_over": ("#fef2f2", "#f87171", "#b91c1c", "#334155"),
    "error": ("#fef2f2", "#ef4444", "#b91c1c", "#7f1d1d"),
}


def _build_fallback_text(gesture: GestureType) -> str:
    """お題画像が欠損・破損している場合の代替表示テキストを生成する。"""
    finger_desc = _GESTURE_FINGER_DESCRIPTIONS[gesture]
    return f"{gesture.display_name}：{finger_desc}（画像なし）"


class GameWindow(QWidget):
    """ジェスチャー記憶ゲームのメインウィンドウ（画面部品①〜⑩）。"""

    def __init__(
        self,
        assets_dir: Path | str = "assets/images",
        on_start: Callable[[], None] | None = None,
        on_quit: Callable[[], None] | None = None,
    ) -> None:
        """ウィンドウ部品①〜⑩を構築し、お題 PNG 画像と代替テキストを準備する。"""
        super().__init__()
        self._assets_dir = Path(assets_dir)
        self._on_start = on_start
        self._on_quit = on_quit
        self._current_banner_theme: str | None = None

        self.gesture_pixmaps: dict[GestureType, QPixmap | None] = {}
        self.gesture_fallback_texts: dict[GestureType, str] = {}

        self._init_ui()
        self._load_gesture_assets()
        self._apply_banner_theme("idle")

    def _init_ui(self) -> None:
        """画面部品②〜⑧・⑩をレイアウトに配置する。"""
        self.setWindowTitle("ジェスチャー記憶ゲーム")
        self.setMinimumSize(1040, 740)
        self.resize(1080, 760)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setStyleSheet("GameWindow { background-color: #f8fafc; }")

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(16, 12, 16, 12)
        root_layout.setSpacing(12)

        self._init_header(root_layout)
        self._init_center_content(root_layout)
        self._init_footer(root_layout)

    def _init_header(self, root_layout: QVBoxLayout) -> None:
        """上部ヘッダ（左: スコア、中央: 状態説明と補足、右: 進行表示）を構築する。"""
        header_layout = QHBoxLayout()
        header_layout.setSpacing(12)

        # 上部左: スコアカード
        self.score_frame = QFrame(self)
        self.score_frame.setObjectName("score_frame")
        self.score_frame.setFixedWidth(136)
        self.score_frame.setMinimumHeight(96)
        self.score_frame.setStyleSheet(
            "QFrame#score_frame {"
            " background-color: #ffffff;"
            " border: 1.5px solid #94a3b8;"
            " border-radius: 10px;"
            "}"
        )
        score_layout = QVBoxLayout(self.score_frame)
        score_layout.setContentsMargins(10, 8, 10, 8)
        score_layout.setSpacing(2)

        self.score_title_label = QLabel("スコア", self.score_frame)
        self.score_title_label.setObjectName("score_title_label")
        self.score_title_label.setAlignment(Qt.AlignCenter)
        self.score_title_label.setStyleSheet(
            "color: #334155; font-size: 13px; font-weight: bold;"
        )

        self.result_label = QLabel("0", self.score_frame)
        self.result_label.setObjectName("result_label")
        self.result_label.setAlignment(Qt.AlignCenter)
        self.result_label.setStyleSheet(
            "color: #0f172a; font-size: 30px; font-weight: bold;"
        )

        score_layout.addWidget(self.score_title_label)
        score_layout.addWidget(self.result_label, stretch=1)
        header_layout.addWidget(self.score_frame)

        # 上部中央: 大きな状態説明と短い補足＋エラー表示
        self.status_banner_frame = QFrame(self)
        self.status_banner_frame.setObjectName("status_banner_frame")
        self.status_banner_frame.setMinimumHeight(96)
        self.status_banner_frame.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Preferred
        )
        banner_layout = QVBoxLayout(self.status_banner_frame)
        banner_layout.setContentsMargins(16, 10, 16, 10)
        banner_layout.setSpacing(4)

        self.guidance_label = QLabel("開始待機中", self.status_banner_frame)
        self.guidance_label.setObjectName("guidance_label")
        self.guidance_label.setAlignment(Qt.AlignCenter)
        self.guidance_label.setWordWrap(True)

        self.guidance_sub_label = QLabel(
            "Enter キーを押すとゲームを開始します", self.status_banner_frame
        )
        self.guidance_sub_label.setObjectName("guidance_sub_label")
        self.guidance_sub_label.setAlignment(Qt.AlignCenter)
        self.guidance_sub_label.setWordWrap(True)

        self.error_label = QLabel("", self.status_banner_frame)
        self.error_label.setObjectName("error_label")
        self.error_label.setAlignment(Qt.AlignCenter)
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet(
            "color: #b91c1c; font-size: 13px; font-weight: bold;"
        )
        self.error_label.hide()

        banner_layout.addWidget(self.guidance_label)
        banner_layout.addWidget(self.guidance_sub_label)
        banner_layout.addWidget(self.error_label)
        header_layout.addWidget(self.status_banner_frame, stretch=1)

        # 上部右: 提示・回答の進行カード
        self.progress_frame = QFrame(self)
        self.progress_frame.setObjectName("progress_frame")
        self.progress_frame.setMinimumWidth(196)
        self.progress_frame.setMaximumWidth(230)
        self.progress_frame.setMinimumHeight(96)
        self.progress_frame.setStyleSheet(
            "QFrame#progress_frame {"
            " background-color: #ffffff;"
            " border: 1.5px solid #94a3b8;"
            " border-radius: 10px;"
            "}"
        )
        progress_layout = QVBoxLayout(self.progress_frame)
        progress_layout.setContentsMargins(12, 8, 12, 8)

        self.progress_label = QLabel("待機中", self.progress_frame)
        self.progress_label.setObjectName("progress_label")
        self.progress_label.setAlignment(Qt.AlignCenter)
        self.progress_label.setWordWrap(True)
        self.progress_label.setStyleSheet(
            "color: #0f172a; font-size: 19px; font-weight: bold;"
        )
        progress_layout.addWidget(self.progress_label, stretch=1)
        header_layout.addWidget(self.progress_frame)

        root_layout.addLayout(header_layout)

    def _init_center_content(self, root_layout: QVBoxLayout) -> None:
        """中央領域（左: カメラ映像、右: お題ボックス）を構築する。"""
        content_layout = QHBoxLayout()
        content_layout.setSpacing(14)

        # 中央左: ③ カメラ映像領域
        self.camera_label = QLabel("カメラ待機中", self)
        self.camera_label.setObjectName("camera_label")
        self.camera_label.setAlignment(Qt.AlignCenter)
        self.camera_label.setMinimumSize(640, 480)
        self.camera_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.camera_label.setStyleSheet(
            "QLabel#camera_label {"
            " background-color: #1e293b;"
            " color: #f8fafc;"
            " font-size: 18px;"
            " font-weight: bold;"
            " border: 1.5px solid #64748b;"
            " border-radius: 10px;"
            "}"
        )
        content_layout.addWidget(self.camera_label, stretch=1)

        # 中央右: ② お題ボックス（枠・配置を全フェーズで維持）
        self.prompt_frame = QFrame(self)
        self.prompt_frame.setObjectName("prompt_frame")
        self.prompt_frame.setFixedWidth(340)
        self.prompt_frame.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.prompt_frame.setStyleSheet(
            "QFrame#prompt_frame {"
            " background-color: #ffffff;"
            " border: 1.5px solid #94a3b8;"
            " border-radius: 10px;"
            "}"
        )
        prompt_outer_layout = QVBoxLayout(self.prompt_frame)
        prompt_outer_layout.setContentsMargins(0, 0, 0, 0)
        prompt_outer_layout.setSpacing(0)

        self.prompt_box_header_label = QLabel("お題", self.prompt_frame)
        self.prompt_box_header_label.setObjectName("prompt_box_header_label")
        self.prompt_box_header_label.setAlignment(Qt.AlignCenter)
        self.prompt_box_header_label.setFixedHeight(40)
        self.prompt_box_header_label.setStyleSheet(
            "QLabel#prompt_box_header_label {"
            " background-color: #e2e8f0;"
            " color: #1e293b;"
            " font-size: 17px;"
            " font-weight: bold;"
            " border-top-left-radius: 8px;"
            " border-top-right-radius: 8px;"
            " border-bottom: 1px solid #cbd5e1;"
            "}"
        )
        prompt_outer_layout.addWidget(self.prompt_box_header_label)

        prompt_body = QWidget(self.prompt_frame)
        prompt_body_layout = QVBoxLayout(prompt_body)
        prompt_body_layout.setContentsMargins(16, 16, 16, 14)
        prompt_body_layout.setSpacing(12)

        prompt_body_layout.addStretch(1)

        # 提示中のメイン表示（左: PNG画像 / 右: 名前＋指の説明）
        prompt_detail_layout = QHBoxLayout()
        prompt_detail_layout.setSpacing(12)

        self.prompt_image_label = QLabel("", prompt_body)
        self.prompt_image_label.setObjectName("prompt_image_label")
        self.prompt_image_label.setAlignment(Qt.AlignCenter)
        self.prompt_image_label.setMinimumSize(128, 128)
        self.prompt_image_label.setMaximumSize(148, 148)
        self.prompt_image_label.hide()
        prompt_detail_layout.addWidget(self.prompt_image_label)

        prompt_text_layout = QVBoxLayout()
        prompt_text_layout.setSpacing(6)
        prompt_text_layout.addStretch(1)

        self.prompt_name_label = QLabel("", prompt_body)
        self.prompt_name_label.setObjectName("prompt_name_label")
        self.prompt_name_label.setAlignment(Qt.AlignCenter)
        self.prompt_name_label.setWordWrap(True)
        self.prompt_name_label.setStyleSheet(
            "color: #1d4ed8; font-size: 26px; font-weight: bold;"
        )
        self.prompt_name_label.hide()

        self.prompt_finger_label = QLabel("", prompt_body)
        self.prompt_finger_label.setObjectName("prompt_finger_label")
        self.prompt_finger_label.setAlignment(Qt.AlignCenter)
        self.prompt_finger_label.setWordWrap(True)
        self.prompt_finger_label.setStyleSheet(
            "color: #1e293b; font-size: 14px; font-weight: bold;"
        )
        self.prompt_finger_label.hide()

        prompt_text_layout.addWidget(self.prompt_name_label)
        prompt_text_layout.addWidget(self.prompt_finger_label)
        prompt_text_layout.addStretch(1)
        prompt_detail_layout.addLayout(prompt_text_layout, stretch=1)
        prompt_body_layout.addLayout(prompt_detail_layout)

        # 非提示時（待機・空白・回答受付中・受付停止中など）の案内テキスト
        self.prompt_hint_label = QLabel("Enter キーを押すと\nお題が表示されます", prompt_body)
        self.prompt_hint_label.setObjectName("prompt_hint_label")
        self.prompt_hint_label.setAlignment(Qt.AlignCenter)
        self.prompt_hint_label.setWordWrap(True)
        self.prompt_hint_label.setStyleSheet(
            "color: #1e293b; font-size: 20px; font-weight: bold; line-height: 1.4;"
        )
        prompt_body_layout.addWidget(self.prompt_hint_label)

        prompt_body_layout.addStretch(1)

        # ボックス下部の補足注記（2ラウンド目以降の提示中など）
        self.prompt_note_label = QLabel("", prompt_body)
        self.prompt_note_label.setObjectName("prompt_note_label")
        self.prompt_note_label.setAlignment(Qt.AlignCenter)
        self.prompt_note_label.setWordWrap(True)
        self.prompt_note_label.setStyleSheet(
            "color: #334155;"
            " font-size: 13px;"
            " font-weight: bold;"
            " border-top: 1px solid #cbd5e1;"
            " padding-top: 10px;"
        )
        self.prompt_note_label.hide()
        prompt_body_layout.addWidget(self.prompt_note_label)

        prompt_outer_layout.addWidget(prompt_body, stretch=1)
        content_layout.addWidget(self.prompt_frame)
        root_layout.addLayout(content_layout, stretch=1)

    def _init_footer(self, root_layout: QVBoxLayout) -> None:
        """下部（残り時間とバー）および最下部（操作案内）を構築する。"""
        # 下部: ⑤ 残り時間コンテナ（固定高さでフェーズ間のレイアウト揺れを防ぐ）
        self.time_frame = QFrame(self)
        self.time_frame.setObjectName("time_frame")
        self.time_frame.setFixedHeight(48)
        self.time_frame.setStyleSheet(
            "QFrame#time_frame {"
            " background-color: #ffffff;"
            " border: 1.5px solid #94a3b8;"
            " border-radius: 10px;"
            "}"
        )
        time_layout = QHBoxLayout(self.time_frame)
        time_layout.setContentsMargins(16, 8, 16, 8)
        time_layout.setSpacing(14)

        self.remaining_time_label = QLabel("", self.time_frame)
        self.remaining_time_label.setObjectName("remaining_time_label")
        self.remaining_time_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.remaining_time_label.setMinimumWidth(180)
        self.remaining_time_label.setStyleSheet(
            "color: #1d4ed8; font-size: 19px; font-weight: bold;"
        )
        self.remaining_time_label.hide()

        self.remaining_time_bar = QProgressBar(self.time_frame)
        self.remaining_time_bar.setObjectName("remaining_time_bar")
        self.remaining_time_bar.setTextVisible(False)
        self.remaining_time_bar.setRange(0, 1000)
        self.remaining_time_bar.setValue(0)
        self.remaining_time_bar.setFixedHeight(16)
        self.remaining_time_bar.setStyleSheet(
            "QProgressBar#remaining_time_bar {"
            " background-color: #e2e8f0;"
            " border: none;"
            " border-radius: 8px;"
            "}"
            "QProgressBar#remaining_time_bar::chunk {"
            " background-color: #1d70e3;"
            " border-radius: 8px;"
            "}"
        )
        self.remaining_time_bar.hide()

        time_layout.addWidget(self.remaining_time_label)
        time_layout.addWidget(self.remaining_time_bar, stretch=1)
        root_layout.addWidget(self.time_frame)

        # 最下部: ⑧ 操作案内（常時表示）
        self.shortcut_label = QLabel(_SHORTCUT_GUIDANCE_TEXT, self)
        self.shortcut_label.setObjectName("shortcut_label")
        self.shortcut_label.setAlignment(Qt.AlignCenter)
        self.shortcut_label.setStyleSheet(
            "color: #1e293b; font-size: 14px; font-weight: bold; padding-top: 2px;"
        )
        root_layout.addWidget(self.shortcut_label)

    def _apply_banner_theme(self, theme_key: str) -> None:
        """状態バナーの背景色・文字色を状態別に切り替える。"""
        if self._current_banner_theme == theme_key:
            return
        self._current_banner_theme = theme_key
        bg, border, title_color, sub_color = _BANNER_THEMES[theme_key]
        self.status_banner_frame.setStyleSheet(
            "QFrame#status_banner_frame {"
            f" background-color: {bg};"
            f" border: 1.5px solid {border};"
            " border-radius: 10px;"
            "}"
        )
        self.guidance_label.setStyleSheet(
            f"color: {title_color}; font-size: 24px; font-weight: bold;"
        )
        self.guidance_sub_label.setStyleSheet(
            f"color: {sub_color}; font-size: 14px; font-weight: bold;"
        )

    def _load_gesture_assets(self) -> None:
        """6種類の PNG 画像を読み込み、欠損・破損時は代替テキスト表示に備える。"""
        for gesture in GestureType:
            self.gesture_fallback_texts[gesture] = _build_fallback_text(gesture)
            image_path = self._assets_dir / gesture.image_filename
            if not image_path.is_file():
                self.gesture_pixmaps[gesture] = None
                continue

            pixmap = QPixmap(str(image_path))
            if pixmap.isNull():
                self.gesture_pixmaps[gesture] = None
            else:
                self.gesture_pixmaps[gesture] = pixmap

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Return/Enter キーで開始コールバック、Q キーで終了コールバックを呼び出す。"""
        key = event.key()
        if key in (Qt.Key_Return, Qt.Key_Enter):
            if self._on_start is not None:
                self._on_start()
            event.accept()
            return

        if key == Qt.Key_Q:
            if self._on_quit is not None:
                self._on_quit()
            event.accept()
            return

        super().keyPressEvent(event)

    def render(self, snapshot: GameSnapshot, frame_bgr: np.ndarray | None) -> None:
        """ゲーム状態スナップショットとカメラ映像（BGR）に応じて画面表示を更新する。"""
        self._render_prompt(snapshot)
        self._render_status_and_guidance(snapshot)
        self._render_remaining_time(snapshot)
        self._render_error(snapshot)
        self._render_camera_frame(frame_bgr)

    def _render_prompt(self, snapshot: GameSnapshot) -> None:
        """お題提示中のみ画像・名前・指の説明を表示し、空白中や回答中などは隠す。"""
        phase = snapshot.phase
        if phase == GamePhase.SHOWING_PROMPT and snapshot.current_prompt is not None:
            gesture = snapshot.current_prompt
            pixmap = self.gesture_pixmaps.get(gesture)
            self.prompt_hint_label.setText("")
            self.prompt_hint_label.hide()

            if pixmap is not None and not pixmap.isNull():
                self.prompt_name_label.setText(gesture.display_name)
                self.prompt_name_label.setStyleSheet(
                    "color: #1d4ed8; font-size: 26px; font-weight: bold;"
                )
                self.prompt_name_label.show()

                self.prompt_finger_label.setText(_GESTURE_FINGER_DESCRIPTIONS[gesture])
                self.prompt_finger_label.show()

                target_size = self.prompt_image_label.size()
                if (
                    target_size.width() < self.prompt_image_label.minimumWidth()
                    or target_size.height() < self.prompt_image_label.minimumHeight()
                ):
                    target_size = self.prompt_image_label.minimumSize()
                scaled = pixmap.scaled(
                    target_size, Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
                self.prompt_image_label.setText("")
                self.prompt_image_label.setPixmap(scaled)
                self.prompt_image_label.show()
            else:
                fallback_text = self.gesture_fallback_texts.get(
                    gesture, _build_fallback_text(gesture)
                )
                self.prompt_name_label.setText(fallback_text)
                self.prompt_name_label.setStyleSheet(
                    "color: #1d4ed8; font-size: 18px; font-weight: bold;"
                )
                self.prompt_name_label.show()
                self.prompt_finger_label.setText("")
                self.prompt_finger_label.hide()
                self.prompt_image_label.clear()
                self.prompt_image_label.hide()

            if snapshot.prompts_count > INITIAL_PROMPT_COUNT:
                self.prompt_note_label.setText("追加されたお題だけを表示")
                self.prompt_note_label.show()
            else:
                self.prompt_note_label.setText("")
                self.prompt_note_label.hide()
            return

        # 空白中・回答受付中・受付停止中・その他では直前のお題や正解ヒントを残さない
        self.prompt_name_label.setText("")
        self.prompt_name_label.hide()
        self.prompt_finger_label.setText("")
        self.prompt_finger_label.hide()
        self.prompt_image_label.clear()
        self.prompt_image_label.hide()
        self.prompt_note_label.setText("")
        self.prompt_note_label.hide()

        if phase in (GamePhase.ANSWERING, GamePhase.COOLDOWN):
            self.prompt_hint_label.setText("覚えた順番で回答してください")
        elif phase == GamePhase.PROMPT_BLANK:
            self.prompt_hint_label.setText("次のお題を準備しています...")
        elif phase == GamePhase.ROUND_CLEAR:
            self.prompt_hint_label.setText("全問正解！\n次のラウンドを準備しています")
        elif phase == GamePhase.GAME_OVER:
            self.prompt_hint_label.setText("Enter キーで再挑戦できます")
        elif phase == GamePhase.CAMERA_ERROR:
            self.prompt_hint_label.setText("カメラを確認してください")
        else:
            self.prompt_hint_label.setText("Enter キーを押すと\nお題が表示されます")
        self.prompt_hint_label.show()

    def _render_status_and_guidance(self, snapshot: GameSnapshot) -> None:
        """スコア・進行表示・状態バナーをフェーズと終了理由に従って更新する。"""
        phase = snapshot.phase
        self.result_label.setText(str(snapshot.score))

        if phase == GamePhase.IDLE:
            self._apply_banner_theme("idle")
            self.progress_label.setText("待機中")
            self.guidance_label.setText("開始待機中")
            self.guidance_sub_label.setText("Enter キーを押すとゲームを開始します")
            return

        if phase == GamePhase.SHOWING_PROMPT:
            self._apply_banner_theme("prompt")
            self.progress_label.setText(
                f"提示：{snapshot.current_prompt_index + 1} / {snapshot.prompts_count}"
            )
            if snapshot.prompts_count > INITIAL_PROMPT_COUNT:
                self.guidance_label.setText("追加のお題を覚えてください")
                self.guidance_sub_label.setText("追加されたお題を末尾に覚えてください")
            else:
                self.guidance_label.setText("お題を覚えてください")
                self.guidance_sub_label.setText("順番どおりにポーズを覚えてください")
            return

        if phase == GamePhase.PROMPT_BLANK:
            self._apply_banner_theme("prompt")
            next_idx = min(snapshot.prompts_count, snapshot.current_prompt_index + 2)
            self.progress_label.setText(
                f"次の提示：{next_idx} / {snapshot.prompts_count}"
            )
            if snapshot.prompts_count > INITIAL_PROMPT_COUNT:
                self.guidance_label.setText("追加のお題を覚えてください")
            else:
                self.guidance_label.setText("お題を覚えてください")
            self.guidance_sub_label.setText("次のお題に切り替えています...")
            return

        if phase == GamePhase.ANSWERING:
            self._apply_banner_theme("answering")
            self.progress_label.setText(
                f"回答：{snapshot.answer_index + 1} / {snapshot.prompts_count}"
            )
            self.guidance_label.setText("回答してください。")
            self.guidance_sub_label.setText("回答受付中：ポーズを0.5秒キープ")
            return

        if phase == GamePhase.COOLDOWN:
            self._apply_banner_theme("cooldown")
            self.progress_label.setText(
                f"次の回答：{snapshot.answer_index + 1} / {snapshot.prompts_count}"
            )
            self.guidance_label.setText("次のポーズを準備")
            self.guidance_sub_label.setText("受付停止中：次の回答に切り替えています")
            return

        if phase == GamePhase.ROUND_CLEAR:
            self._apply_banner_theme("clear")
            self.progress_label.setText(
                f"全問正解：{snapshot.prompts_count} / {snapshot.prompts_count}"
            )
            self.guidance_label.setText("クリア！")
            self.guidance_sub_label.setText("次のラウンドを準備しています...")
            return

        if phase == GamePhase.GAME_OVER:
            self._apply_banner_theme("game_over")
            reason_text = _GAME_OVER_REASON_TEXTS.get(snapshot.game_over_reason)
            reason_suffix = f"（{reason_text}）" if reason_text else ""
            progress_text = (
                f"終了（お題数：{snapshot.prompts_count}）"
                if snapshot.prompts_count > 0
                else "終了"
            )
            self.progress_label.setText(progress_text)
            self.guidance_label.setText(f"ゲームオーバー{reason_suffix}")
            self.guidance_sub_label.setText(
                f"今回のスコア：{snapshot.score}  /  Enter キーで再挑戦 / Q キーで終了"
            )
            return

        if phase == GamePhase.CAMERA_ERROR:
            self._apply_banner_theme("error")
            self.progress_label.setText("エラー")
            self.guidance_label.setText("カメラエラー")
            self.guidance_sub_label.setText(
                "カメラを確認して Q キーで終了してください"
            )

    def _render_remaining_time(self, snapshot: GameSnapshot) -> None:
        """回答計時中（ANSWERING / COOLDOWN）のみ残り時間とバーを表示する。"""
        if snapshot.phase in (GamePhase.ANSWERING, GamePhase.COOLDOWN):
            remaining = max(0.0, snapshot.remaining_time)
            total = snapshot.total_time_limit
            ratio = max(0.0, min(1.0, remaining / total)) if total > 0.0 else 0.0
            self.remaining_time_bar.setValue(int(round(ratio * 1000)))
            self.remaining_time_bar.show()
            self.remaining_time_label.setText(f"残り時間  {remaining:.1f} 秒")
            self.remaining_time_label.show()
            return

        self.remaining_time_bar.setValue(0)
        self.remaining_time_bar.hide()
        self.remaining_time_label.setText("")
        self.remaining_time_label.hide()

    def _render_error(self, snapshot: GameSnapshot) -> None:
        """カメラエラー時のみエラー表示領域にメッセージを表示する。"""
        if snapshot.phase == GamePhase.CAMERA_ERROR:
            message = snapshot.error_message or _DEFAULT_CAMERA_ERROR_TEXT
            self.error_label.setText(message)
            self.error_label.show()
            return

        self.error_label.setText("")
        self.error_label.hide()

    def _render_camera_frame(self, frame_bgr: np.ndarray | None) -> None:
        """BGR カメラ映像を RGB888 変換して描画し、無効時は代替メッセージを表示する。"""
        if (
            frame_bgr is None
            or frame_bgr.ndim != 3
            or frame_bgr.shape[2] != 3
            or frame_bgr.dtype != np.uint8
            or frame_bgr.size == 0
        ):
            self.camera_label.clear()
            self.camera_label.setText(_CAMERA_UNAVAILABLE_TEXT)
            return

        height, width, _ = frame_bgr.shape
        rgb = np.ascontiguousarray(frame_bgr[:, :, ::-1])
        qimage = QImage(rgb.data, width, height, 3 * width, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(qimage)

        target_size = self.camera_label.size()
        if (
            target_size.width() >= self.camera_label.minimumWidth()
            and target_size.height() >= self.camera_label.minimumHeight()
        ):
            pixmap = pixmap.scaled(
                target_size, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )

        self.camera_label.setText("")
        self.camera_label.setPixmap(pixmap)
