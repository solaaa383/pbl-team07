"""PyQt5 を用いたジェスチャー記憶ゲームの GUI ウィンドウモジュール（design.md DES-015, DES-017）。"""

from pathlib import Path
from typing import Callable

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeyEvent, QPixmap
from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from src.game_logic import GestureType

_SHORTCUT_GUIDANCE_TEXT = "Enter: 開始・再挑戦 / Q: 終了"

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
