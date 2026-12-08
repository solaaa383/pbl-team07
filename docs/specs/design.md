# 設計書: ジェスチャー記憶ゲーム

- バージョン: v1.4
- 対応する要求仕様書: docs/specs/requirements.md v1.1

## 1. 全体構成（モジュール構成図）

本アプリケーションは、カメラ入力・画像認識・ゲームロジック・GUI表示・全体制御の5モジュールで構成する。3人での分担開発を想定し、各モジュール間の依存を一方向（非循環）に保ち、モックや静止画を用いた独立テストが可能な構成とする。

```mermaid
flowchart LR
    CAM["src/camera.py<br/>カメラ入力<br/>担当者: 牧平"]
    REC["src/gesture_recognizer.py<br/>ジェスチャー認識<br/>担当者: 牧平"]
    LOG["src/game_logic.py<br/>ゲーム進行・判定<br/>担当者: 桑内"]
    GUI["src/gui.py<br/>GUI表示・キー入力<br/>担当者: 太田"]
    MAIN["src/main.py<br/>アプリ統合・制御ループ<br/>担当者: 太田"]

    CAM -- "BGR画像 (np.ndarray)" --> MAIN
    MAIN -- "BGR画像" --> REC
    REC -- "RecognitionResult" --> MAIN
    MAIN -- "now, RecognitionResult" --> LOG
    LOG -- "GameSnapshot" --> MAIN
    MAIN -- "GameSnapshot, BGR画像" --> GUI
    GUI -- "Enter / Q イベント" --> MAIN
```

- `src/camera.py`（担当者: 牧平）: OpenCV による Web カメラの初期化・フレーム取得・解放を行う。
- `src/gesture_recognizer.py`（担当者: 牧平）: MediaPipe Hands を用いて手のランドマークを抽出し、複数手追跡と6種ジェスチャー判定を行う。
- `src/game_logic.py`（担当者: 桑内）: お題の生成・追加、ポーズ維持（0.5秒）・受付停止（0.5秒）の判定、正誤判定、制限時間・スコア・状態遷移を管理する。
- `src/gui.py`（担当者: 太田）: PyQt5 による画面部品の描画、お題 PNG 画像の読み込み、キーボードイベント（Enter / Q）の受け付けを行う。
- `src/main.py`（担当者: 太田）: 各モジュールを結合し、`QTimer` による周期更新ループとアプリ起動・終了制御を行う。

※ データ型（`GestureType`, `GamePhase`, `RecognitionResult`, `GameSnapshot` 等）は外部ライブラリ非依存の `src/game_logic.py` に集約し、`gesture_recognizer.py` および `gui.py` は型定義のみを参照する。
※ Windows 環境（NFR-001）では `mediapipe==0.10.21` より先に `PyQt5==5.15.11` を import すると DLL 読み込みエラー（`ImportError: DLL load failed while importing _framework_bindings`）が発生するため、`src/main.py` 等で両者を読み込む際は `gesture_recognizer`（`mediapipe`）を `gui`（`PyQt5`）より先に import する。

## 2. モジュールと責務

| モジュール（ファイル） | 責務 | 担当者 | 依存してよいもの |
|------------------------|------|--------|------------------|
| `src/camera.py` | カメラのオープン・640×480 解像度設定・フレーム取得（BGR）・解放・使用可否判定（Windows/macOS 対応） | 牧平 | `cv2`, `numpy`, Python 標準ライブラリ |
| `src/gesture_recognizer.py` | MediaPipe Hands による手検出・ランドマーク抽出、複数手検出時の追跡対象手選択（追跡優先・先頭選択）、幾何学的アルゴリズムによる 6 種＋規定外判定 | 牧平 | `src/game_logic.py`（型定義のみ）, `cv2`, `mediapipe`, `numpy`, Python 標準ライブラリ |
| `src/game_logic.py` | データ構造定義、状態遷移管理、お題生成・追加（初期3個・連続許可・上限なし）、0.5秒維持／0.5秒受付停止の確定判定、正誤判定、制限時間（お題数×3秒）・スコア管理 | 桑内 | Python 標準ライブラリ（`enum`, `dataclasses`, `random`, `typing`）のみ |
| `src/gui.py` | PyQt5 ウィンドウ・画面部品①〜⑩の構築と更新、`assets/images/` のお題 PNG 読み込み、カメラ映像表示、Enter / Q キー入力通知、エラー表示 | 太田 | `src/game_logic.py`（型定義のみ）, `PyQt5`, `numpy`, Python 標準ライブラリ |
| `src/main.py` | 各モジュールの生成・結合、起動時カメラエラー時のゲーム開始抑止、周期更新ループ（`QTimer`）による各フェーズ連携、安全な終了処理（Windows 環境での `gesture_recognizer` 先行 import 制御を含む） | 太田 | `src/camera.py`, `src/gesture_recognizer.py`（`gui`/`PyQt5` より先に import）, `src/game_logic.py`, `src/gui.py`, `PyQt5`, Python 標準ライブラリ |

## 3. データ構造

### 3.1 画像・座標系の表現
- **カメラ／認識入力画像**: `numpy.ndarray`
  - 形状: `(height, width, 3)`（既定解像度は `(480, 640, 3)`）
  - データ型: `numpy.uint8`
  - 色配列: `BGR`（OpenCV 標準）
  - 変換方針: `GestureRecognizer` 内部で MediaPipe 入力用に `RGB` へ変換し、`GameWindow` 内部で PyQt5 表示用に `RGB888` (`QImage`) へ変換する。他モジュール間は `BGR` で統一する。
- **座標系**:
  - 画像座標: 左上原点 `(x, y)` ピクセル単位（`0 <= x < width`, `0 <= y < height`）
  - ランドマーク座標: MediaPipe Hands が出力する 21 点の正規化座標 `(x, y, z)`（`x, y` は画像幅・高さで正規化された `[0.0, 1.0]`、`z` は手首基準の相対深度）

### 3.2 ジェスチャーの幾何学的判定アルゴリズム（概要）
1. **前処理・複数手対応**: 検出された全手のうち、前フレームで追跡中の手中心座標 `hand_center`（21点の `x, y` 平均）と正規化ユークリッド距離が閾値以内（初期設計値: `0.25`）で最も近い手を選択する。追跡中の手がない場合、または閾値以内の手が見つからない場合は検出リスト先頭（インデックス 0）を選択する（REQ-002 AC-002-6）。
2. **指の曲げ伸ばし判定（右手・左手共通）**:
   - **人差し指・中指・薬指・小指**: 手首（ランドマーク 0）から指先（TIP: 8, 12, 16, 20）までの距離が、手首から第2関節（PIP: 6, 10, 14, 18）までの距離を一定倍率（例: `1.1` 倍）上回り、かつ PIP 関節角度が伸びている場合に「伸ばし」と判定する。
   - **親指**: 親指先端（4）と小指付け根（17）との距離が、親指付け根（2）と小指付け根（17）との距離より大きく、かつ人差し指付け根（5）から十分に離れている（手のひら幅基準の比率以上）かつ IP 関節（3）が伸びている場合に「伸ばし」と判定する（左右手どちらでも向きに依存せず判定可能）。
3. **6種＋規定外の分類（REQ-002 AC-002-7）**:
   - 5本指の `(親指, 人差し指, 中指, 薬指, 小指)` の真偽タプルを以下に照合する。
     - `(False, False, False, False, False)` → `ROCK`（グー / 0本）
     - `(False, True,  False, False, False)` → `ONE`（1本指）
     - `(False, True,  True,  False, False)` → `TWO`（2本指）
     - `(False, True,  True,  True,  False)` → `THREE`（3本指）
     - `(False, True,  True,  True,  True )` → `FOUR`（4本指）
     - `(True,  True,  True,  True,  True )` → `FIVE`（5本指）
   - 上記以外の組み合わせ → `INVALID_POSE`（規定外）

### 3.3 共有型定義（`src/game_logic.py`）
- `GestureType(IntEnum)`:
  - `ROCK = 0`（表示名: `"グー"`、画像: `"gesture_0.png"`）
  - `ONE = 1`（表示名: `"1本指"`、画像: `"gesture_1.png"`）
  - `TWO = 2`（表示名: `"2本指"`、画像: `"gesture_2.png"`）
  - `THREE = 3`（表示名: `"3本指"`、画像: `"gesture_3.png"`）
  - `FOUR = 4`（表示名: `"4本指"`、画像: `"gesture_4.png"`）
  - `FIVE = 5`（表示名: `"5本指"`、画像: `"gesture_5.png"`）
- `RecognitionStatus(Enum)`:
  - `VALID` / `INVALID_POSE` / `NO_HAND`
- `RecognitionResult(dataclass, frozen=True)`:
  - `status: RecognitionStatus`
  - `gesture: GestureType | None`（`VALID` のときのみ `GestureType`、それ以外は `None`）
  - `hand_center: tuple[float, float] | None`（手検出時は正規化中心座標、未検出時は `None`）
- `GamePhase(Enum)`:
  - `IDLE`（開始前）
  - `SHOWING_PROMPT`（お題提示中：1.0秒）
  - `PROMPT_BLANK`（お題間空白：0.5秒）
  - `ANSWERING`（回答受付中）
  - `COOLDOWN`（回答確定後の受付停止中：0.5秒）
  - `ROUND_CLEAR`（全問正解「クリア！」表示中：2.0秒）
  - `GAME_OVER`（ゲームオーバー）
  - `CAMERA_ERROR`（カメラ利用不可エラー）
- `GameOverReason(Enum)`:
  - `NONE` / `WRONG_ANSWER` / `TIMEOUT`
- `GameSnapshot(dataclass, frozen=True)`:
  - `phase: GamePhase`
  - `prompts_count: int`（現在ラウンドのお題数）
  - `current_prompt: GestureType | None`（`SHOWING_PROMPT` 中のみ提示中ジェスチャー、それ以外は `None`）
  - `current_prompt_index: int`（提示中のインデックス 0-based）
  - `answer_index: int`（回答中の位置 0-based）
  - `remaining_time: float`（回答計時中 `ANSWERING`・`COOLDOWN` は残り秒数 `>= 0.0`、それ以外の非回答フェーズは一律 `0.0`）
  - `total_time_limit: float`（現在ラウンドの制限時間 = `prompts_count * 3.0`）
  - `score: int`（確定スコア＝最後に全問正解したお題数、初期値 `0`）
  - `game_over_reason: GameOverReason`
  - `error_message: str`（エラー時メッセージ、通常は `""`）

## 4. 公開インタフェース

### DES-001: `CameraCapture.__init__`（`src/camera.py`）
- シグネチャ: `def __init__(self, device_index: int = 0, width: int = 640, height: int = 480) -> None`
- 入力 / 出力:
  - 入力: `device_index`（カメラデバイス番号）, `width`（要求幅px）, `height`（要求高さpx）
  - 出力: なし
- 事前条件 / 事後条件:
  - 事前条件: `device_index >= 0`, `width > 0`, `height > 0`
  - 事後条件: 設定値を保持した未オープン状態のインスタンスを生成する。
- 例外: `ValueError`（引数が正の範囲外の場合）
- 担当者: 牧平
- 対応REQ: REQ-002, REQ-007, NFR-001

### DES-002: `CameraCapture.open`（`src/camera.py`）
- シグネチャ: `def open(self) -> bool`
- 入力 / 出力:
  - 入力: なし
  - 出力: `bool`（オープンおよび初期フレーム読込可なら `True`、使用不可なら `False`）
- 事前条件 / 事後条件:
  - 事前条件: なし
  - 事後条件: `True` の場合、`width × height`（既定 640×480）を設定したカメラが利用可能状態となる。`False` の場合、開いたハンドルは解放する。
- 例外: 送出しない（OpenCV の失敗は `False` で返す）
- 担当者: 牧平
- 対応REQ: REQ-002, REQ-007 (AC-007-1), NFR-001, NFR-002

### DES-003: `CameraCapture.read_frame`（`src/camera.py`）
- シグネチャ: `def read_frame(self) -> np.ndarray | None`
- 入力 / 出力:
  - 入力: なし
  - 出力: `np.ndarray`（`shape=(H, W, 3)`, `dtype=np.uint8`, `BGR`）または取得失敗時 `None`
- 事前条件 / 事後条件:
  - 事前条件: なし（未オープン時は `None` を返す）
  - 事後条件: カメラの現在フレームを返す。失敗時は `None` を返す。
- 例外: 送出しない
- 担当者: 牧平
- 対応REQ: REQ-002, NFR-001, NFR-002

### DES-004: `CameraCapture.release`（`src/camera.py`）
- シグネチャ: `def release(self) -> None`
- 入力 / 出力:
  - 入力: なし
  - 出力: なし
- 事前条件 / 事後条件:
  - 事前条件: なし
  - 事後条件: オープン済みカメラリソースを解放する。複数回呼んでも安全（冪等）。
- 例外: 送出しない
- 担当者: 牧平
- 対応REQ: REQ-007 (AC-007-3), NFR-001

### DES-005: `GestureRecognizer.__init__`（`src/gesture_recognizer.py`）
- シグネチャ: `def __init__(self, static_image_mode: bool = False, min_detection_confidence: float = 0.7, min_tracking_confidence: float = 0.5) -> None`
- 入力 / 出力:
  - 入力: `static_image_mode`（静止画評価時は `True`、連続映像時は `False`）, `min_detection_confidence`, `min_tracking_confidence`
  - 出力: なし
- 事前条件 / 事後条件:
  - 事前条件: 信頼度は `0.0 <= c <= 1.0`
  - 事後条件: MediaPipe Hands（`max_num_hands=2`）と追跡状態を初期化する。
- 例外: `ValueError`（信頼度が範囲外の場合）
- 担当者: 牧平
- 対応REQ: REQ-002, NFR-002

### DES-006: `GestureRecognizer.recognize`（`src/gesture_recognizer.py`）
- シグネチャ: `def recognize(self, frame_bgr: np.ndarray) -> RecognitionResult`
- 入力 / 出力:
  - 入力: `frame_bgr: np.ndarray`（`shape=(H, W, 3)`, `dtype=np.uint8`, `BGR`）
  - 出力: `RecognitionResult`（`status`, `gesture`, `hand_center`）
- 事前条件 / 事後条件:
  - 事前条件: `frame_bgr` は空でない 3 チャンネル `uint8` 画像であり、`close()` 前であること。
  - 事後条件: 手検出・複数手からの追跡手選択（追跡優先、新規時はインデックス 0）・6 種＋規定外判定を行い、`hand_center` 追跡状態を更新して結果を返す。
- 例外: `ValueError`（画像配列の次元・型・空チェック違反時）
- 担当者: 牧平
- 対応REQ: REQ-002 (AC-002-1, AC-002-6, AC-002-7), NFR-002

### DES-007: `classify_hand_landmarks`（`src/gesture_recognizer.py`）
- シグネチャ: `def classify_hand_landmarks(landmarks: Sequence[tuple[float, float, float]]) -> tuple[RecognitionStatus, GestureType | None]`
- 入力 / 出力:
  - 入力: `landmarks`（MediaPipe 形式の 21 点正規化座標 `(x, y, z)` のシーケンス）
  - 出力: `(RecognitionStatus.VALID, GestureType)` または `(RecognitionStatus.INVALID_POSE, None)`
- 事前条件 / 事後条件:
  - 事前条件: `len(landmarks) == 21`
  - 事後条件: 左右手不問の幾何学的判定により 6 種のジェスチャーまたは規定外を返す（副作用なし）。
- 例外: `ValueError`（ランドマーク数が 21 でない場合）
- 担当者: 牧平
- 対応REQ: REQ-002 (AC-002-1, AC-002-7), NFR-002

### DES-008: `GestureRecognizer.reset_tracking`（`src/gesture_recognizer.py`）
- シグネチャ: `def reset_tracking(self) -> None`
- 入力 / 出力:
  - 入力: なし
  - 出力: なし
- 事前条件 / 事後条件:
  - 事前条件: なし
  - 事後条件: 保持している追跡対象手の座標情報を破棄し、次回検出時に新規選択（インデックス 0 優先）を行う状態にする。
- 例外: なし
- 担当者: 牧平
- 対応REQ: REQ-002 (AC-002-6)

### DES-009: `GestureRecognizer.close`（`src/gesture_recognizer.py`）
- シグネチャ: `def close(self) -> None`
- 入力 / 出力:
  - 入力: なし
  - 出力: なし
- 事前条件 / 事後条件:
  - 事前条件: なし
  - 事後条件: MediaPipe Hands の内部リソースを解放する。
- 例外: なし
- 担当者: 牧平
- 対応REQ: REQ-007 (AC-007-3)

### DES-010: `GameLogic.__init__`（`src/game_logic.py`）
- シグネチャ: `def __init__(self, rng: random.Random | None = None) -> None`
- 入力 / 出力:
  - 入力: `rng`（任意。テスト再現性用の乱数生成器）
  - 出力: なし
- 事前条件 / 事後条件:
  - 事前条件: なし
  - 事後条件: フェーズを `GamePhase.IDLE`、スコアを `0`、お題リストを空で初期化する。
- 例外: なし
- 担当者: 桑内
- 対応REQ: REQ-001, REQ-004, REQ-006, REQ-007

### DES-011: `GameLogic.start_game`（`src/game_logic.py`）
- シグネチャ: `def start_game(self, now: float) -> GameSnapshot`
- 入力 / 出力:
  - 入力: `now: float`（開始時の単調増加時刻[秒]）
  - 出力: `GameSnapshot`
- 事前条件 / 事後条件:
  - 事前条件: `now >= 0.0`
  - 事後条件: 現在フェーズが `IDLE` または `GAME_OVER` の場合のみ、ランダムな 3 個のお題（同種連続許可）を生成し、スコアを `0` にリセットして `SHOWING_PROMPT` へ遷移する。それ以外のフェーズ（`CAMERA_ERROR` やプレイ中）では状態を変更しない。
- 例外: なし
- 担当者: 桑内
- 対応REQ: REQ-001 (AC-001-1), REQ-004 (AC-004-2), REQ-006 (AC-006-3), REQ-007 (AC-007-2)

### DES-012: `GameLogic.update`（`src/game_logic.py`）
- シグネチャ: `def update(self, now: float, recognition: RecognitionResult | None = None) -> GameSnapshot`
- 入力 / 出力:
  - 入力: `now: float`（現在時刻[秒]）, `recognition: RecognitionResult | None`（最新の認識結果）
  - 出力: `GameSnapshot`
- 事前条件 / 事後条件:
  - 事前条件: 前回呼び出し時刻以上の `now` が渡されること。
  - 事後条件:
    - `SHOWING_PROMPT`: 1.0 秒経過後、最終お題（`current_prompt_index == お題数 - 1`）なら空白なしで即座に `ANSWERING` へ遷移し制限時間（蓄積された全お題数 × 3.0 秒）を `now` から開始する（2ラウンド目以降は末尾の 1 個のみ提示するため、1.0 秒経過後に空白なしで即座に `ANSWERING` へ遷移する）。最終お題でなければ `PROMPT_BLANK`（0.5 秒）へ遷移する。
    - `PROMPT_BLANK`: 0.5 秒経過後、次のお題の `SHOWING_PROMPT` へ遷移する。
    - `ANSWERING`: まず制限時間（`remaining_time <= 0.0`）を確認し、到達時は `GAME_OVER(TIMEOUT)` へ遷移する。未到達なら `recognition` を評価し、同一の有効ジェスチャーが 0.5 秒連続維持された時点で回答を確定（変化・`NO_HAND`・`INVALID_POSE`・`None` で維持時間を 0.0 秒にリセットし、合計制限時間は進め続ける）。映像・認識結果復帰時は維持時間を 0.0 秒から再計測する。正解かつ残問ありなら `answer_index += 1` して `COOLDOWN`（0.5 秒）へ、全問正解なら `score = prompts_count` に更新し `ROUND_CLEAR`（2.0 秒）へ、誤答なら `GAME_OVER(WRONG_ANSWER)` へ遷移する。
    - `COOLDOWN`: 制限時間到達時は `GAME_OVER(TIMEOUT)`。0.5 秒経過後、`ANSWERING` へ遷移し維持時間・候補ジェスチャーをゼロ初期化する（受付停止中の状態は持ち越さない）。
    - `ROUND_CLEAR`: 2.0 秒経過後、既存お題リスト末尾にランダムなジェスチャーを 1 個追加（連続許可・上限なし）し、制限時間上限を `新お題数 × 3.0` 秒に更新の上、追加した末尾のお題（`current_prompt_index = 新お題数 - 1`）のみを提示するため `SHOWING_PROMPT` へ遷移する（回答時は先頭 `answer_index = 0` から全お題を実施）。
    - `remaining_time`: `ANSWERING`・`COOLDOWN` 中は `0.0` 以上の残り秒数を返し、それ以外のフェーズでは `0.0` とする。
    - いずれのフェーズ（回答フェーズ以外を含む）においても、`recognition=None`（カメラ取得失敗）だけを理由にゲームオーバーにはしない。
- 例外: なし
- 担当者: 桑内
- 対応REQ: REQ-001 (AC-001-2, AC-001-3, AC-001-4), REQ-002 (AC-002-2, AC-002-3, AC-002-4, AC-002-7), REQ-003 (AC-003-1, AC-003-2, AC-003-4), REQ-004 (AC-004-1, AC-004-2, AC-004-3, AC-004-4, AC-004-5), REQ-005 (AC-005-1, AC-005-3, AC-005-4, AC-005-5, AC-005-6, AC-005-7), REQ-006 (AC-006-1), REQ-008 (AC-008-1), NFR-002

### DES-013: `GameLogic.get_snapshot`（`src/game_logic.py`）
- シグネチャ: `def get_snapshot(self) -> GameSnapshot`
- 入力 / 出力:
  - 入力: なし
  - 出力: `GameSnapshot`
- 事前条件 / 事後条件:
  - 事前条件: なし
  - 事後条件: 現在のゲーム状態の不変スナップショットを返す（副作用なし）。
- 例外: なし
- 担当者: 桑内
- 対応REQ: REQ-001, REQ-003 (AC-003-3), REQ-005 (AC-005-2), REQ-006 (AC-006-2, AC-006-3)

### DES-014: `GameLogic.set_camera_error`（`src/game_logic.py`）
- シグネチャ: `def set_camera_error(self, message: str) -> GameSnapshot`
- 入力 / 出力:
  - 入力: `message: str`（表示用エラーメッセージ）
  - 出力: `GameSnapshot`
- 事前条件 / 事後条件:
  - 事前条件: `message` は空でない文字列
  - 事後条件: フェーズを `GamePhase.CAMERA_ERROR` に設定し、`error_message` を保持する。
- 例外: なし
- 担当者: 桑内
- 対応REQ: REQ-007 (AC-007-1)

### DES-015: `GameWindow.__init__`（`src/gui.py`）
- シグネチャ: `def __init__(self, assets_dir: Path | str = "assets/images", on_start: Callable[[], None] | None = None, on_quit: Callable[[], None] | None = None) -> None`
- 入力 / 出力:
  - 入力: `assets_dir`（お題 PNG 画像ディレクトリ）, `on_start`（Enter 押下時コールバック）, `on_quit`（Q 押下時コールバック）
  - 出力: なし
- 事前条件 / 事後条件:
  - 事前条件: `QApplication` インスタンスが生成済みであること。
  - 事後条件: 画面部品①〜⑩を以下のレイアウトで配置し、`assets_dir` から 6 種の PNG 画像を読み込む。
    - **上部ヘッダ（3列）**: 左にスコア表示領域（タイトル「スコア」＋スコア数値）、中央に大きな状態説明と短い補足を表示する状態バナーおよびカメラエラー表示領域、右に提示・回答の進行表示領域。
    - **中央領域（2列）**: 左にカメラ映像表示領域（最小 640×480）、右にヘッダ「お題」付きのお題ボックス（枠と配置を常時維持）。
    - **下部領域**: 残り時間数値とプログレスバーを格納する残り時間領域（固定高さを確保し、非回答フェーズ中は数値とバーを非表示にしてレイアウトの揺れを防ぐ）。
    - **最下部領域**: 「Enter: 開始・再挑戦 / Q: 終了」を常時表示する操作案内。
    - 文字切れや重なりを防ぐため、適切な最小ウィンドウサイズ（例: 1020×740 以上）・折り返し（`wordWrap`）・余白を設定する。画像が欠損・破損している場合もクラッシュさせず、お題提示時のフォールバックテキスト（ジェスチャー名と指定の指の組み合わせ、および「画像なし」注記）で表示できるよう扱う（通常のテスト・デモ用には 6 種の画像を別途 `assets/images/` にそろえる前提とし、代替表示のみで正常時の画像表示要件を満たしたことにはしない）。
- 例外: なし
- 担当者: 太田
- 対応REQ: REQ-001, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007 (AC-007-4), NFR-001

### DES-016: `GameWindow.render`（`src/gui.py`）
- シグネチャ: `def render(self, snapshot: GameSnapshot, frame_bgr: np.ndarray | None) -> None`
- 入力 / 出力:
  - 入力: `snapshot: GameSnapshot`, `frame_bgr: np.ndarray | None`（`shape=(H, W, 3)`, `dtype=np.uint8`, `BGR` または `None`）
  - 出力: なし
- 事前条件 / 事後条件:
  - 事前条件: なし
  - 事後条件: `snapshot` に応じて上部・中央・下部の表示を更新する。色だけでなく文言でも状態を区別し、認識中のジェスチャー名は一切表示しない。
    - `SHOWING_PROMPT`（お題提示中）: お題ボックスに画像・ジェスチャー名・必要な指の説明を表示する（PNG 欠損・破損時は「2本指：人差し指・中指（画像なし）」のようにテキスト表示）。上部中央バナーは暗色背景で、初回（`prompts_count <= 3`）は「お題を覚えてください」、2ラウンド目以降（`prompts_count > 3`）は「追加のお題を覚えてください」と案内し、上部右は「提示：{index+1} / {count}」を表示する。
    - `PROMPT_BLANK`（お題間空白）: お題ボックスから直前のお題（画像・名前・指の説明・注記）をすべて消去して残さず、次のお題切替中であることを案内する。
    - `ANSWERING`（回答受付中）: 上部中央バナーを青色で大きく「回答してください。」、補足を「回答受付中：ポーズを0.5秒キープ」とし、上部右に「回答：{answer_index+1} / {count}」を表示する。お題ボックスの枠と配置は維持したまま画像・名前・指の説明を隠し、ボックス内に「覚えた順番で回答してください」を表示する。
    - `COOLDOWN`（受付停止中）: 上部中央バナーを赤色で大きく「次のポーズを準備」、補足を「受付停止中：次の回答に切り替えています」とし、上部右に次に回答する番号が分かる「次の回答：{answer_index+1} / {count}」を表示する。お題ボックスは回答受付中と同様に正解のヒントを隠す。
    - 残り時間表示: `ANSWERING`・`COOLDOWN` のみ残り時間数値および残り時間割合に応じたバーを表示し、非回答フェーズ中は非表示にする。
    - その他の状態（`IDLE`, `ROUND_CLEAR`, `GAME_OVER`, `CAMERA_ERROR`）: 開始前案内、クリア表示（「クリア！」とスコア更新）、ゲームオーバーと理由・スコア表示（`remaining_time == 0.0` のみで時間切れと判断せず、`snapshot.phase` と `snapshot.game_over_reason` に従う）、カメラエラー表示を維持する。
    - カメラ映像表示: `frame_bgr` が有効な場合はカメラ映像領域に描画し、`frame_bgr` が `None` の場合（取得失敗中）はカメラ映像領域に「映像を取得できません」と表示する。
- 例外: なし
- 担当者: 太田
- 対応REQ: REQ-001 (AC-001-2, AC-001-3, AC-001-4), REQ-003 (AC-003-3), REQ-004 (AC-004-3), REQ-005 (AC-005-2), REQ-006 (AC-006-2, AC-006-3), REQ-007 (AC-007-1, AC-007-4), REQ-008 (AC-008-1), NFR-001

### DES-017: `GameWindow.keyPressEvent`（`src/gui.py`）
- シグネチャ: `def keyPressEvent(self, event: QKeyEvent) -> None`
- 入力 / 出力:
  - 入力: `event: QKeyEvent`
  - 出力: なし
- 事前条件 / 事後条件:
  - 事前条件: なし
  - 事後条件: `Qt.Key_Return` / `Qt.Key_Enter` 押下時は `on_start` を、`Qt.Key_Q` 押下時は `on_quit` を呼び出す。
- 例外: なし
- 担当者: 太田
- 対応REQ: REQ-007 (AC-007-2, AC-007-3)

※ `src/main.py` の実装制約（NFR-001）: `mediapipe==0.10.21` と `PyQt5==5.15.11` を同一プロセスで使用する Windows 環境では、`PyQt5` を `mediapipe` より先に import すると `ImportError: DLL load failed while importing _framework_bindings` が発生する。そのため、`src/main.py` 等で両者を読み込む際は `gesture_recognizer`（`mediapipe`）を `gui`（`PyQt5`）より先に import する。

### DES-018: `GameController.__init__`（`src/main.py`）
- シグネチャ: `def __init__(self, camera: CameraCapture, recognizer: GestureRecognizer, logic: GameLogic, window: GameWindow, clock: Callable[[], float] = time.monotonic, tick_interval_ms: int = 33) -> None`
- 入力 / 出力:
  - 入力: 各モジュールインスタンス、時刻関数 `clock`、更新間隔 `tick_interval_ms`
  - 出力: なし
- 事前条件 / 事後条件:
  - 事前条件: `tick_interval_ms > 0`
  - 事後条件: `window` の開始・終了コールバックおよび `QTimer`（`tick_interval_ms` 間隔）を接続する。
- 例外: なし
- 担当者: 太田
- 対応REQ: REQ-007, REQ-008, NFR-001

### DES-019: `GameController.start`（`src/main.py`）
- シグネチャ: `def start(self) -> bool`
- 入力 / 出力:
  - 入力: なし
  - 出力: `bool`（正常開始時 `True`、カメラエラー時 `False`）
- 事前条件 / 事後条件:
  - 事前条件: なし
  - 事後条件: `camera.open()` を呼び、失敗時は `logic.set_camera_error(...)` と `window.render(..., None)` を実行してタイマーを起動せず `False` を返す（ゲームを開始しない）。成功時は初期画面を描画し更新タイマーを開始して `True` を返す。
- 例外: なし
- 担当者: 太田
- 対応REQ: REQ-007 (AC-007-1), NFR-001

### DES-020: `GameController.step`（`src/main.py`）
- シグネチャ: `def step(self) -> None`
- 入力 / 出力:
  - 入力: なし
  - 出力: なし
- 事前条件 / 事後条件:
  - 事前条件: カメラがオープン済みであること。
  - 事後条件: 1周期分の制御を実行する。
    1. `camera.read_frame()` で `frame_bgr` を取得。
    2. `frame_bgr` が `None` でなく、かつ現在のフェーズが `ANSWERING` または `COOLDOWN` のとき `recognizer.recognize(frame_bgr)` を実行する。各ラウンドの回答受付開始後、最初の `recognize()` を呼ぶ直前に 1 回だけ `recognizer.reset_tracking()` を呼び出し、同一ラウンド内で `COOLDOWN` から `ANSWERING` へ戻るときはリセットしない。`frame_bgr` が `None` の場合は `recognize()` を呼ばず `recognition = None` とする。映像が復帰したら通常処理へ戻る。
    3. `logic.update(clock(), recognition)` でゲーム状態を更新。
    4. `window.render(snapshot, frame_bgr)` で画面を更新（推論＋UI更新で 200ms 以内を維持）。
- 例外: なし
- 担当者: 太田
- 対応REQ: REQ-002, REQ-005, REQ-008 (AC-008-1), NFR-002

### DES-021: `GameController.shutdown`（`src/main.py`）
- シグネチャ: `def shutdown(self) -> None`
- 入力 / 出力:
  - 入力: なし
  - 出力: なし
- 事前条件 / 事後条件:
  - 事前条件: なし
  - 事後条件: タイマーを停止し、`camera.release()` と `recognizer.close()` を呼び出し、ファイル保存を一切行わずにアプリを終了する。
- 例外: なし
- 担当者: 太田
- 対応REQ: REQ-006 (AC-006-4), REQ-007 (AC-007-3)

### DES-022: `main`（`src/main.py`）
- シグネチャ: `def main() -> int`
- 入力 / 出力:
  - 入力: なし
  - 出力: `int`（プロセス終了コード）
- 事前条件 / 事後条件:
  - 事前条件: Windows 環境対策（NFR-001）として、モジュール読み込み時に `gesture_recognizer`（`mediapipe`）が `gui`（`PyQt5`）より先に import されていること。
  - 事後条件: `QApplication` と各モジュールを生成して `GameController.start()` と `window.show()` を呼び、イベントループ終了後に `shutdown()` を実行して終了コードを返す。
- 例外: なし
- 担当者: 太田
- 対応REQ: REQ-007, NFR-001

## 5. 画面の状態遷移

| 現在の状態 | イベント | 次の状態 | 備考 |
|------------|----------|----------|------|
| （起動直後） | カメラオープン成功 | `IDLE` | カメラプレビュー表示、「Enterで開始」案内表示 |
| （起動直後） | カメラオープン失敗 | `CAMERA_ERROR` | ⑩エラー表示、ゲーム開始不可（Q で終了のみ有効） |
| `IDLE` | Enter キー押下 | `SHOWING_PROMPT` | お題3個生成、スコア=0、1個目（1.0秒）を表示 |
| `SHOWING_PROMPT` | 1.0秒経過（最後のお題でない） | `PROMPT_BLANK` | お題非表示（0.5秒空白） |
| `SHOWING_PROMPT` | 1.0秒経過（最後のお題） | `ANSWERING` | お題非表示、即座に制限時間（お題数×3秒）計時開始 |
| `PROMPT_BLANK` | 0.5秒経過 | `SHOWING_PROMPT` | 次のお題（1.0秒）を表示 |
| `ANSWERING` | 制限時間 `<= 0.0` 秒到達 | `GAME_OVER` | `GameOverReason.TIMEOUT`、現在スコア表示 |
| `ANSWERING` | 同一有効ジェスチャー 0.5秒維持＆正解＆残問あり | `COOLDOWN` | 回答位置 +1、維持計測リセット |
| `ANSWERING` | 同一有効ジェスチャー 0.5秒維持＆正解＆全問完了 | `ROUND_CLEAR` | スコアを現在お題数 N に更新、「クリア！」表示 |
| `ANSWERING` | 同一有効ジェスチャー 0.5秒維持＆誤答 | `GAME_OVER` | `GameOverReason.WRONG_ANSWER`、現在スコア表示 |
| `ANSWERING` | ジェスチャー変化／手未検出／規定外ポーズ | `ANSWERING` | ポーズ維持時間のみ 0.0 秒にリセット（制限時間は継続） |
| `COOLDOWN` | 制限時間 `<= 0.0` 秒到達 | `GAME_OVER` | `GameOverReason.TIMEOUT` |
| `COOLDOWN` | 0.5秒経過 | `ANSWERING` | 維持計測を 0.0 秒から新規開始（持ち越しなし） |
| `ROUND_CLEAR` | 2.0秒経過 | `SHOWING_PROMPT` | 末尾にランダム1個追加（上限なし）、追加した末尾の1個のみ提示開始（1.0秒後に `ANSWERING` へ遷移し先頭から全お題を回答） |
| `GAME_OVER` | Enter キー押下 | `SHOWING_PROMPT` | お題3個を新規生成、スコア=0 で再挑戦 |
| 任意の状態 | Q キー押下／ウィンドウ閉じ | （アプリ終了） | カメラ・MediaPipe を解放して終了 |

## 6. エラー処理の方針

- **起動時カメラ利用不可（REQ-007 AC-007-1）**:
  - `CameraCapture.open()` が `False` を返した場合、`GameController.start()` はタイマーやゲームロジックを開始せず、`GameLogic.set_camera_error(...)` を呼んで `GameWindow` の⑩エラー表示領域にエラーメッセージ（「カメラを使用できません。接続・権限を確認して Q キーで終了してください。」等）を表示する。この状態では Enter キーによるゲーム開始を受け付けず、Q キーでの終了のみ受け付ける。
- **お題画像ファイル（`assets/images/*.png`）の読込失敗**:
  - ファイル欠損・破損時は例外でアプリを強制終了せず、お題提示中（`SHOWING_PROMPT`）のみお題表示領域に「2本指：人差し指・中指（画像なし）」のようにジェスチャー名と指定の指の組み合わせをテキスト表示してゲームを続行し、回答中はお題と同様に隠す（追加の警告画面は設けない）。ただし代替表示は正常時の画像表示要件（`AC-001-2`）を満たしたことにはせず、通常のテスト・デモ用には 6 種類の画像を別途 `assets/images/` にそろえる前提とする。
- **ゲーム中のカメラフレーム取得失敗（`read_frame() -> None`）**:
  - 一時欠落・連続失敗を問わず即クラッシュや `CAMERA_ERROR` 遷移は行わず、`recognizer.recognize()` を呼ばずに `recognition = None` として `GameLogic.update()` へ渡す。回答受付中はポーズ維持時間を 0.0 秒にリセットし合計制限時間は進め続け、回答フェーズ以外ではカメラ取得失敗だけを理由にゲームオーバーにしない。カメラ映像領域には「映像を取得できません」と表示し（直前画像を残す場合も同表示を併記）、映像が復帰したら通常処理へ戻って維持時間を最初から計測する。
- **ファイル出力を行わない（REQ-006 AC-006-4, D-19）**:
  - スコア・映像・ログのファイル書き出しを行わないため、ファイル書き込み権限エラーは発生しない。

## 7. テスト方針

- **テスト実行コマンド**: `python -m unittest discover -s tests -v`
- **Windows 環境における `mediapipe` と `PyQt5` の import 順序制約（NFR-001）**:
  - `mediapipe==0.10.21` と `PyQt5==5.15.11` を同一プロセスで使用する Windows 環境では、`PyQt5` を `mediapipe` より先に import すると `ImportError: DLL load failed while importing _framework_bindings` が発生する。
  - そのため、テストコード（`tests/test_*.py`）では `python -m unittest discover -s tests -v` 実行時に `tests/test_env.py` の `mediapipe` 検証より先に `PyQt5` が読み込まれないよう、`PyQt5` の import はテストメソッド内で行うか `mediapipe` 読み込み後に実行する構成とする。
- **単体テスト（自動テスト）の範囲**:
  - `tests/test_env.py`（開発環境）: `requirements.txt` のバージョン固定と必須 4 ライブラリ（`cv2`, `mediapipe`, `numpy`, `PyQt5`）の import 可否等を検証（NFR-001）。
  - `tests/test_camera.py`（`src/camera.py`）: `cv2.VideoCapture` をモックし、正常オープン・640×480設定・失敗時 `False`・`read_frame()` の配列形式／失敗時 `None`・`release()` 冪等性を検証（REQ-002, REQ-007, NFR-001）。
  - `tests/test_gesture_recognizer.py`（`src/gesture_recognizer.py`）:
    - 合成ランドマーク座標を用いた `classify_hand_landmarks` の全 6 種（右手・左手・回転バリエーション）および規定外ポーズ（親指のみ等）の判定テスト（REQ-002 AC-002-1, AC-002-7）。
    - 複数手検出時の追跡対象優先と先頭インデックス 0 選択、見失い後の再選択テスト（REQ-002 AC-002-6）。
    - 不正な画像入力に対する `ValueError` 送出テスト。
  - `tests/test_game_logic.py`（`src/game_logic.py`）:
    - 初期お題数 3 個（再挑戦時も新規 3 個を全提示）、ランダム追加（連続許可・上限なし）、`SHOWING_PROMPT` 1.0 秒・`PROMPT_BLANK` 0.5 秒・最終お題後空白なしで `ANSWERING` 遷移、2 ラウンド目以降は追加した末尾 1 個のみを提示し全お題を先頭から回答（REQ-001, REQ-004）。
    - ポーズ維持 0.5 秒確定、変化・`NO_HAND`・`INVALID_POSE` によるリセット、0.5 秒 `COOLDOWN` 中の持ち越し禁止、最終回答後の `COOLDOWN` なし遷移（REQ-002, REQ-003）。
    - 制限時間 `N * 3.0` 秒の計時開始タイミング・タイムアウト境界（`remaining_time == 0.0`）・誤答時終了・スコア更新および 3 問未満終了時スコア `0`（REQ-003, REQ-005, REQ-006）。
    - 状態遷移・`CAMERA_ERROR` 時開始不可・`Enter`/`start_game` 許可状態の境界テスト（REQ-007, REQ-008）。
  - `tests/test_gui.py` / `tests/test_main.py`（`src/gui.py`, `src/main.py`）:
    - `QT_QPA_PLATFORM=offscreen` またはモックを用いて、`render()` の各状態表示（回答中お題隠し・認識中ジェスチャー名非表示・常時操作案内表示）、Enter/Q キーイベント、`GameController.start()` のカメラ不可時非開始、`step()` の応答時間（< 200ms）を検証（REQ-001, REQ-006, REQ-007, REQ-008, NFR-001）。`PyQt5` の import は上記制約に従いテストメソッド内または `mediapipe` 読み込み後に実行する。
- **認識性能テスト（NFR-002）**:
  - **テスト画像の置き場所と正解の決め方**: `data/test_images/` に 6 種類のジェスチャー × 各 5 枚 = 計 30 枚の静止画像（右手・左手を含む、屋内通常照明・シンプル背景・カメラ距離 40〜80cm）を配置し、ファイル名または正解ラベル定義ファイル（例: `labels.csv` / JSON）で正解ラベルを管理する。`GestureRecognizer(static_image_mode=True)` で 30 枚を推論し、24 枚以上（80% 以上）一致で合格、種類別正解率も記録する。
  - **推論処理遅延テスト**: 解像度 640×480 の手が映った映像 100 フレームに対し、`recognize(frame_bgr)` 単体の平均処理時間を計測し、100ms 以内であることを確認する（使用 OS・CPU 等を記録）。
- **手動テスト（システム結合・動的テスト）**:
  - Windows および macOS の実機 Web カメラを用い、起動時カメラ未接続エラー、Enter 開始、お題提示→空白→即回答開始、0.5 秒維持確定、0.5 秒受付停止中のポーズ切替、2 ラウンド目以降の追加1個のみ提示・先頭から全お題回答・制限時間更新、2 手同時映り込み時の追跡継続、誤答/時間切れ終了、スコア確認、再挑戦時の3個全提示、Q 終了を確認する（NFR-001, NFR-002 動的テスト）。

## 8. 要求との対応表

| REQ / NFR | DES | 備考 |
|-----------|-----|------|
| REQ-001（お題の提示） | DES-010, DES-011, DES-012, DES-013, DES-015, DES-016 | 初回・再挑戦時は3個生成・全提示（2ラウンド目以降は末尾追加1個のみ提示）、1.0秒表示・0.5秒空白、回答中非表示 |
| REQ-002（片手のジェスチャー認識） | DES-002, DES-003, DES-005, DES-006, DES-007, DES-008, DES-012, DES-020 | 6種＋規定外判定、0.5秒維持・0.5秒受付停止、複数手追跡優先 |
| REQ-003（回答の正誤判定） | DES-012, DES-013, DES-015, DES-016 | 位置別照合、進行位置表示、誤答時ゲームオーバー |
| REQ-004（お題の追加） | DES-010, DES-011, DES-012, DES-015, DES-016 | 末尾1個追加（連続許可・上限なし）、クリア2秒後に追加1個のみ提示・回答は先頭から全お題 |
| REQ-005（制限時間とゲーム終了） | DES-012, DES-013, DES-015, DES-016, DES-020 | 蓄積全お題数×3秒、最終お題非表示直後から計時、0秒到達で終了 |
| REQ-006（スコア表示） | DES-010, DES-011, DES-012, DES-013, DES-015, DES-016, DES-021 | 全問正解数N更新、初回未クリア0点、ファイル非保存 |
| REQ-007（操作とエラー処理） | DES-002, DES-004, DES-009, DES-010, DES-011, DES-014, DES-015, DES-016, DES-017, DES-018, DES-019, DES-021, DES-022 | カメラ不可時非開始、Enter開始/再挑戦（初期3個全提示）、Q終了、常時操作案内 |
| REQ-008（ジェスチャー確定後の応答速度） | DES-012, DES-016, DES-018, DES-020 | 33ms周期ループ＋推論100ms以内で200ms以内遷移を達成 |
| NFR-001（対応OS） | DES-002, DES-003, DES-004, DES-015, DES-016, DES-018, DES-019, DES-022 | Windows / macOS 両対応の OpenCV・PyQt5 構成（Windows 環境における `mediapipe` 先行 import 制御およびテスト構成を含む） |
| NFR-002（認識性能） | DES-002, DES-003, DES-005, DES-006, DES-007, DES-012, DES-020 | 640×480、静止画30枚80%以上、推論遅延100ms以内、0.5秒確定 |

## 9. 設計判断の記録

| 論点 | 採用案 | 却下案 | 理由 |
|------|--------|--------|------|
| モジュール分割数と共有型の配置 | 5モジュール構成とし、共有データ型を外部ライブラリ非依存の `src/game_logic.py` に配置する | 共有型専用の6つ目のファイルを作る／`gesture_recognizer.py` に置く | モジュール数を 3〜5 個に収めつつ、他モジュールが MediaPipe や PyQt5 に依存せずに型を参照できるため |
| ゲームループの実行方式 | `QTimer`（約 33ms 間隔）によるシングルスレッド周期実行 | ワーカースレッドでカメラ・推論を並列実行する | NFR-002 の推論目標が 100ms 以内であり単一スレッドでも 200ms 応答（REQ-008）を満たせること、またマルチスレッドによる OS 間競合や Qt シグナル複雑化を避けられるため |
| 時間管理のテスト容易性 | `GameLogic` が内部で `time.monotonic()` を直接呼ばず、引数 `now: float` で受け取る | `GameLogic` 内で `time.time()` 等を直接呼ぶ | 0.5 秒維持・0.5 秒受付停止・`N * 3.0` 秒境界の単体テストを `sleep` なしで決定論的かつ高速に実行できるため |
| 複数手検出時の追跡方式 | 前フレームの追跡手中心座標との距離最小（閾値以内）を手掛かりに追跡する | 毎フレーム検出リスト先頭を使う／複雑なオプティカルフローを導入する | MediaPipe Hands のリスト順序はフレーム間で入れ替わるため距離ベースの追跡が必要であり、かつ実装を軽量に保てるため（AC-002-6） |
| 静止画評価と動的処理の切替 | `GestureRecognizer` に `static_image_mode` 引数と `reset_tracking()` を設ける | 映像専用（`static_image_mode=False` 固定）にする | NFR-002 の静止画 30 枚精度テストでは前フレーム追跡を無効化して各画像を独立評価する必要があるため |
| Windows 環境における `mediapipe` と `PyQt5` の import 順序（NFR-001） | `src/main.py` 等で両者を読み込む際は `gesture_recognizer`（`mediapipe`）を `gui`（`PyQt5`）より先に import し、テストコード（`tests/test_*.py`）では `unittest discover` 実行時に `test_env.py` の `mediapipe` 検証より先に `PyQt5` が読み込まれないよう、テストメソッド内または `mediapipe` 読み込み後に `PyQt5` を import する | モジュールやテストファイルの先頭で無条件に `PyQt5` を先読みする／`requirements.txt` のライブラリ構成を独断で変更する | `mediapipe==0.10.21` と `PyQt5==5.15.11` を同一プロセスで使用する Windows 環境では、`PyQt5` を `mediapipe` より先に import すると `ImportError: DLL load failed while importing _framework_bindings` が発生するため |
| 2ラウンド目以降の追加1個のみ提示における `GameSnapshot` と提示開始位置の設計（CR-001） | `self._prompts` は全ラウンド分を保持し、`ROUND_CLEAR` 後の `current_prompt_index` を `len(self._prompts) - 1` に設定して末尾 1 個のみを提示する | 2ラウンド目以降のお題リストを1個だけに置き換える／`GameSnapshot` のフィールドを追加変更する | `prompts_count`・`total_time_limit`・`score`・回答進行を蓄積全お題数基準に保ったまま、既存の公開インタフェースおよび `gui.py`・`main.py` への変更を不要にできるため |
| GUIレイアウト改善におけるラウンド判定と残り時間領域の扱い（CR-002） | `GameWindow` 側で `snapshot.prompts_count > 3` により初回・2ラウンド目以降の案内文言を切り替え、残り時間コンテナ枠の固定高さを保ったまま非回答フェーズ中は `remaining_time_label` と `remaining_time_bar` を非表示にする | `GameSnapshot` に `round_number` 等を追加する／残り時間コンテナごと非表示にしてウィンドウ高さを変化させる | `src/game_logic.py` の公開インタフェースを変更せずに `src/gui.py` 単独で改善でき、かつフェーズ遷移時のカメラ映像・お題ボックスの位置ずれを防げるため |

## 10. 変更履歴

| バージョン | 日付 | 変更内容 |
|------------|------|----------|
| v0.1 | | 初版 |
| v0.2 | 2026-12-01 | requirements.md v1.0 に基づき、5モジュール分割案、データ構造、公開インタフェース（DES-001〜DES-022）、状態遷移、エラー方針、テスト方針、要求対応表、設計判断を作成 |
| v1.0 | 2026-12-01 | 担当者を決定 |
| v1.1 | 2026-12-01 | 第1章・第4章の担当者表記を統一。お題PNG欠損時フォールバックテキスト表示、フレーム取得失敗時（`frame_bgr=None` / `recognition=None`）の扱い、非回答フェーズ中 `remaining_time=0.0` 統一、`reset_tracking()` 呼び出しタイミングを確定 |
| v1.2 | 2026-12-07 | Windows 環境における `mediapipe==0.10.21` と `PyQt5==5.15.11` の import 順序制約（NFR-001）および `tests/test_*.py` の構成方針を全体構成・モジュール責務・`src/main.py` 公開インタフェース・テスト方針・要求対応表・設計判断の記録に追記 |
| v1.3 | 2026-12-08 | CR-001（requirements.md v1.1）を反映。`DES-012`・第5章・第7章・第8章・第9章を更新し、2ラウンド目以降は `ROUND_CLEAR` 2.0秒後に末尾へ追加したお題1個のみ（`current_prompt_index = 新お題数 - 1`）を提示して即 `ANSWERING` へ遷移し、回答・制限時間・スコアは蓄積全お題数基準を維持する設計を確定 |
| v1.4 | 2026-12-08 | CR-002（GUIレイアウト・文字サイズ・状態表示改善）を反映。`DES-015`・`DES-016`・第9章を更新し、上段3列・中段2列・下部時間バー・最下部操作案内の構成、3状態の配色・文言・進行表示、空白中クリア・回答/停止中のお題ボックス非表示維持、最小サイズ・折り返し設計を追記 |
