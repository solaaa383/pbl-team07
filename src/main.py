"""ジェスチャー記憶ゲームの全体制御モジュール（design.md DES-018〜DES-022）。"""

from collections.abc import Callable
import sys
import time

# Windows 環境対策（NFR-001）: PyQt5 より先に gesture_recognizer（mediapipe）を読み込む。
from src.camera import CameraCapture
from src.game_logic import GameLogic, GamePhase, RecognitionResult
from src.gesture_recognizer import GestureRecognizer
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication
from src.gui import GameWindow

_CAMERA_ERROR_MESSAGE = (
    "カメラを使用できません。接続・権限を確認して Q キーで終了してください。"
)


class GameController:
    """カメラ・認識器・ゲームロジック・GUI を統合制御するコントローラ。"""

    def __init__(
        self,
        camera: CameraCapture,
        recognizer: GestureRecognizer,
        logic: GameLogic,
        window: GameWindow,
        clock: Callable[[], float] = time.monotonic,
        tick_interval_ms: int = 33,
    ) -> None:
        """DES-018: コールバックと更新用 QTimer（未開始）を接続する。"""
        self._camera = camera
        self._recognizer = recognizer
        self._logic = logic
        self._window = window
        self._clock = clock
        self._started = False
        self._shutdown_done = False
        self._round_tracking_reset = False

        self._window._on_start = self._handle_start
        self._window._on_quit = self._handle_quit

        self._timer = QTimer()
        self._timer.setInterval(tick_interval_ms)
        self._timer.timeout.connect(self.step)

    @property
    def timer(self) -> QTimer:
        """更新周期制御用の QTimer を返す。"""
        return self._timer

    def start(self) -> bool:
        """DES-019: カメラを初期化し、成否に応じて初期画面を描画・タイマーを制御する。"""
        self._shutdown_done = False
        if not self._camera.open():
            self._started = False
            snapshot = self._logic.set_camera_error(_CAMERA_ERROR_MESSAGE)
            self._window.render(snapshot, None)
            return False

        self._started = True
        self._round_tracking_reset = False
        snapshot = self._logic.get_snapshot()
        self._window.render(snapshot, self._camera.read_frame())
        self._timer.start()
        return True

    def step(self) -> None:
        """DES-020: 1周期分の制御（フレーム取得・認識・状態更新・画面描画）を実行する。"""
        frame_bgr = self._camera.read_frame()
        current_phase = self._logic.get_snapshot().phase

        recognition: RecognitionResult | None = None
        if current_phase in (GamePhase.ANSWERING, GamePhase.COOLDOWN):
            if frame_bgr is not None:
                if not self._round_tracking_reset:
                    self._recognizer.reset_tracking()
                    self._round_tracking_reset = True
                recognition = self._recognizer.recognize(frame_bgr)
        else:
            self._round_tracking_reset = False

        snapshot = self._logic.update(self._clock(), recognition)
        if snapshot.phase not in (GamePhase.ANSWERING, GamePhase.COOLDOWN):
            self._round_tracking_reset = False
        self._window.render(snapshot, frame_bgr)

    def shutdown(self) -> None:
        """DES-021: タイマーを停止し、カメラ・認識器を安全に解放する。"""
        self._timer.stop()
        self._started = False
        if self._shutdown_done:
            return
        self._shutdown_done = True
        self._camera.release()
        self._recognizer.close()

    def _handle_start(self) -> None:
        """Enter キー押下時に開始可能な状態であれば新しいゲームを開始する。"""
        if not self._started:
            return
        self._round_tracking_reset = False
        snapshot = self._logic.start_game(self._clock())
        self._window.render(snapshot, self._camera.read_frame())

    def _handle_quit(self) -> None:
        """Q キー押下時にリソースを解放してウィンドウを閉じる。"""
        self.shutdown()
        self._window.close()


def main() -> int:
    """DES-022: アプリケーションを起動し、終了後にリソース解放を行う。"""
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)

    camera = CameraCapture()
    recognizer = GestureRecognizer()
    logic = GameLogic()
    window = GameWindow()
    controller = GameController(
        camera=camera,
        recognizer=recognizer,
        logic=logic,
        window=window,
    )

    try:
        controller.start()
        window.show()
        return app.exec_()
    finally:
        controller.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
