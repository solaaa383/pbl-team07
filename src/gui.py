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
    QVBoxLayout,
    QWidget,
)

from src.game_logic import GameOverReason, GamePhase, GameSnapshot, GestureType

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

        self.gesture_pixmaps: dict[GestureType, QPixmap | None] = {}
        self.gesture_fallback_texts: dict[GestureType, str] = {}

        self._init_ui()
        self._load_gesture_assets()

    def _init_ui(self) -> None:
        """画面部品②〜⑧・⑩をレイアウトに配置する。"""
        self.setWindowTitle("ジェスチャー記憶ゲーム")
        self.resize(960, 720)
        self.setFocusPolicy(Qt.StrongFocus)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(16, 12, 16, 12)
        root_layout.setSpacing(10)

        # 上部ヘッダ領域: 左（進行・スコア）、中央（入力案内・エラー）、右（お題表示）
        header_layout = QHBoxLayout()
        header_layout.setSpacing(12)

        status_panel = QVBoxLayout()
        status_panel.setSpacing(4)
        self.progress_label = QLabel("待機中", self)
        self.progress_label.setObjectName("progress_label")
        self.result_label = QLabel("", self)
        self.result_label.setObjectName("result_label")
        status_panel.addWidget(self.progress_label)
        status_panel.addWidget(self.result_label)
        header_layout.addLayout(status_panel, stretch=1)

        center_header = QVBoxLayout()
        center_header.setSpacing(4)
        self.guidance_label = QLabel("Enter キーで開始してください", self)
        self.guidance_label.setObjectName("guidance_label")
        self.guidance_label.setAlignment(Qt.AlignCenter)
        self.error_label = QLabel("", self)
        self.error_label.setObjectName("error_label")
        self.error_label.setAlignment(Qt.AlignCenter)
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet("color: #c62828; font-weight: bold;")
        self.error_label.hide()
        center_header.addWidget(self.guidance_label)
        center_header.addWidget(self.error_label)
        header_layout.addLayout(center_header, stretch=2)

        prompt_frame = QFrame(self)
        prompt_frame.setObjectName("prompt_frame")
        prompt_frame.setFrameShape(QFrame.StyledPanel)
        prompt_frame.setMinimumSize(200, 150)
        prompt_layout = QVBoxLayout(prompt_frame)
        prompt_layout.setContentsMargins(8, 8, 8, 8)
        prompt_layout.setSpacing(4)

        self.prompt_name_label = QLabel("", prompt_frame)
        self.prompt_name_label.setObjectName("prompt_name_label")
        self.prompt_name_label.setAlignment(Qt.AlignCenter)
        self.prompt_name_label.setWordWrap(True)
        self.prompt_name_label.hide()

        self.prompt_image_label = QLabel("", prompt_frame)
        self.prompt_image_label.setObjectName("prompt_image_label")
        self.prompt_image_label.setAlignment(Qt.AlignCenter)
        self.prompt_image_label.setMinimumSize(120, 110)
        self.prompt_image_label.hide()

        prompt_layout.addWidget(self.prompt_name_label)
        prompt_layout.addWidget(self.prompt_image_label, stretch=1)
        header_layout.addWidget(prompt_frame, stretch=1)

        root_layout.addLayout(header_layout)

        # 中央: ③ カメラ映像領域
        self.camera_label = QLabel("カメラ待機中", self)
        self.camera_label.setObjectName("camera_label")
        self.camera_label.setAlignment(Qt.AlignCenter)
        self.camera_label.setMinimumSize(640, 480)
        self.camera_label.setStyleSheet(
            "background-color: #1e1e1e; color: #f5f5f5; border: 1px solid #555;"
        )
        root_layout.addWidget(self.camera_label, stretch=1)

        # 下部: ⑤ 残り時間（回答・受付停止フェーズのみ表示）
        time_layout = QHBoxLayout()
        time_layout.setSpacing(8)
        self.remaining_time_bar = QProgressBar(self)
        self.remaining_time_bar.setObjectName("remaining_time_bar")
        self.remaining_time_bar.setTextVisible(False)
        self.remaining_time_bar.setRange(0, 1000)
        self.remaining_time_bar.setValue(0)
        self.remaining_time_bar.hide()

        self.remaining_time_label = QLabel("", self)
        self.remaining_time_label.setObjectName("remaining_time_label")
        self.remaining_time_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.remaining_time_label.hide()

        time_layout.addWidget(self.remaining_time_bar, stretch=1)
        time_layout.addWidget(self.remaining_time_label)
        root_layout.addLayout(time_layout)

        # 最下部: ⑧ 操作案内（常時表示）
        self.shortcut_label = QLabel(_SHORTCUT_GUIDANCE_TEXT, self)
        self.shortcut_label.setObjectName("shortcut_label")
        self.shortcut_label.setAlignment(Qt.AlignCenter)
        root_layout.addWidget(self.shortcut_label)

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
        """お題提示中のみ画像・名前（または代替テキスト）を表示し、それ以外は隠す。"""
        if snapshot.phase == GamePhase.SHOWING_PROMPT and snapshot.current_prompt is not None:
            gesture = snapshot.current_prompt
            pixmap = self.gesture_pixmaps.get(gesture)
            if pixmap is not None and not pixmap.isNull():
                self.prompt_name_label.setText(gesture.display_name)
                self.prompt_name_label.show()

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
                self.prompt_name_label.show()
                self.prompt_image_label.clear()
                self.prompt_image_label.hide()
            return

        self.prompt_name_label.setText("")
        self.prompt_name_label.hide()
        self.prompt_image_label.clear()
        self.prompt_image_label.hide()

    def _render_status_and_guidance(self, snapshot: GameSnapshot) -> None:
        """進行表示・入力案内・結果表示をフェーズと終了理由に従って更新する。"""
        phase = snapshot.phase

        if phase == GamePhase.IDLE:
            self.progress_label.setText("待機中")
            self.guidance_label.setText("Enter キーで開始してください")
            self.result_label.setText("")
            return

        if phase == GamePhase.SHOWING_PROMPT:
            self.progress_label.setText(
                f"お題数: {snapshot.prompts_count} / "
                f"提示中: {snapshot.current_prompt_index + 1} / {snapshot.prompts_count}"
            )
            self.guidance_label.setText("お題を覚えてください")
            self.result_label.setText(f"スコア: {snapshot.score}")
            return

        if phase == GamePhase.PROMPT_BLANK:
            self.progress_label.setText(
                f"お題数: {snapshot.prompts_count} / 次のお題を準備中..."
            )
            self.guidance_label.setText("お題を覚えてください")
            self.result_label.setText(f"スコア: {snapshot.score}")
            return

        if phase == GamePhase.ANSWERING:
            self.progress_label.setText(
                f"お題数: {snapshot.prompts_count} / "
                f"回答中: {snapshot.answer_index + 1} / {snapshot.prompts_count} 問目"
            )
            self.guidance_label.setText(
                "回答受付中：同じポーズを 0.5 秒維持してください"
            )
            self.result_label.setText(f"スコア: {snapshot.score}")
            return

        if phase == GamePhase.COOLDOWN:
            self.progress_label.setText(
                f"お題数: {snapshot.prompts_count} / "
                f"回答中: {snapshot.answer_index + 1} / {snapshot.prompts_count} 問目"
            )
            self.guidance_label.setText(
                "受付停止中：次のポーズを準備してください"
            )
            self.result_label.setText(f"スコア: {snapshot.score}")
            return

        if phase == GamePhase.ROUND_CLEAR:
            self.progress_label.setText(
                f"お題数: {snapshot.prompts_count} / 全問正解！"
            )
            self.guidance_label.setText("クリア！次のラウンドを準備しています...")
            self.result_label.setText(f"クリア！ スコア: {snapshot.score}")
            return

        if phase == GamePhase.GAME_OVER:
            reason_text = _GAME_OVER_REASON_TEXTS.get(snapshot.game_over_reason)
            reason_suffix = f"（{reason_text}）" if reason_text else ""
            progress_text = (
                f"お題数: {snapshot.prompts_count} / 終了"
                if snapshot.prompts_count > 0
                else "終了"
            )
            self.progress_label.setText(progress_text)
            self.guidance_label.setText("Enter キーで再挑戦 / Q キーで終了")
            self.result_label.setText(
                f"ゲームオーバー{reason_suffix} スコア: {snapshot.score}"
            )
            return

        if phase == GamePhase.CAMERA_ERROR:
            self.progress_label.setText("エラー")
            self.guidance_label.setText("カメラを確認して Q キーで終了してください")
            self.result_label.setText("")

    def _render_remaining_time(self, snapshot: GameSnapshot) -> None:
        """回答計時中（ANSWERING / COOLDOWN）のみ残り時間とバーを表示する。"""
        if snapshot.phase in (GamePhase.ANSWERING, GamePhase.COOLDOWN):
            remaining = max(0.0, snapshot.remaining_time)
            total = snapshot.total_time_limit
            ratio = max(0.0, min(1.0, remaining / total)) if total > 0.0 else 0.0
            self.remaining_time_bar.setValue(int(round(ratio * 1000)))
            self.remaining_time_bar.show()
            self.remaining_time_label.setText(f"残り時間: {remaining:.1f} 秒")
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
