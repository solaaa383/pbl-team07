# タスクリスト: ジェスチャー記憶ゲーム

- バージョン: v0.7
- 対応: requirements.md v1.1 / design.md v1.4

## 記入ルール
- 1タスクは30分以内で終わり、テストで完了を確認できる大きさにする
- 1タスクの中で「テストを先に書く → 失敗（Red）を確認 → 実装 → テスト成功（Green）」の順に進める
- 1タスク = 1ブランチ = 1PR
- 完了（PR がマージされた）したら [ ] を [x] にする

## 並行作業の前に必要な共通タスク（Phase 0）
※ `T-001`〜`T-002`（特に共有型定義 `T-002`）を最初に完了させることで、各モジュール（`camera.py`, `gesture_recognizer.py`, `game_logic.py`, `gui.py`）の並行開発が可能になります。

- [ ] T-001 開発環境定義（`requirements.txt`）と基本ディレクトリ構成の作成
  - 担当者: 太田（リポジトリ管理）
  - ブランチ: `T-001-setup-env`
  - 対応: NFR-001 / `requirements.md` D-21
  - 先に完了する必要があるタスク: なし
  - 作業内容: `requirements.txt`（`opencv-python`, `mediapipe`, `numpy`, `PyQt5` のバージョン固定）、`src/__init__.py`、`tests/__init__.py`、`assets/images/.gitkeep`、`data/test_images/.gitkeep` を作成し、環境構築とテスト起動を確認する。
  - 完了条件: `pip install -r requirements.txt` 後の環境で 4 ライブラリが import でき、`python -m unittest discover -s tests -v` がエラーなく終了すること。
  - 確認方法: 自動テスト（ライブラリ import 確認および `python -m unittest discover -s tests -v`）
  - ファイル: `requirements.txt`, `src/__init__.py`, `tests/__init__.py`, `assets/images/.gitkeep`, `data/test_images/.gitkeep`

- [ ] T-002 共有型定義（`GestureType`, `GamePhase`, `RecognitionResult`, `GameSnapshot` 等）のテスト作成〜実装（並行作業の前提タスク）
  - 担当者: 桑内
  - ブランチ: `T-002-shared-types`
  - 対応: REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007 / `design.md` 3.3
  - 先に完了する必要があるタスク: T-001
  - 作業内容: 先に `tests/test_game_logic_types.py` に `GestureType`（6種と値・表示名/画像名対応）、`RecognitionStatus`、`RecognitionResult`（frozen）、`GamePhase`（8状態）、`GameOverReason`、`GameSnapshot`（frozen）のテストを書いて失敗（Red）を確認し、その後 `src/game_logic.py` に標準ライブラリ（`enum`, `dataclasses`, `typing`）のみで型定義を実装してテスト成功（Green）にする。
  - 完了条件: `python -m unittest tests/test_game_logic_types.py -v` が全件パスし、`src/game_logic.py` が外部ライブラリを import していないこと。
  - 確認方法: 自動テスト（`python -m unittest tests/test_game_logic_types.py -v`）
  - ファイル: `tests/test_game_logic_types.py`, `src/game_logic.py`

## 担当者別タスク（モジュール別：Phase 1）
※ `T-002` 完了後、`牧平`（`camera`・`gesture_recognizer`）、`桑内`（`game_logic`）、`太田`（`gui`）が並行作業できます（`T-003` は `T-001` 完了直後から着手可）。

### カメラ入力モジュール（`src/camera.py`／担当: 牧平）
- [ ] T-003 `CameraCapture`（オープン・640×480設定・フレーム取得・解放）のテスト作成〜実装
  - 担当者: 牧平
  - ブランチ: `T-003-camera`
  - 対応: REQ-002, REQ-007 (AC-007-1, AC-007-3), NFR-001, NFR-002 / DES-001, DES-002, DES-003, DES-004
  - 先に完了する必要があるタスク: T-001
  - 作業内容: 先に `tests/test_camera.py`（`cv2.VideoCapture` モックで `__init__` 引数検証 `ValueError`、`open()` 成功時640×480設定と失敗時 `False`・ハンドル解放、`read_frame()` の配列形式・未オープン/失敗時 `None`、`release()` 冪等性を検証）を書いて失敗（Red）を確認し、その後 `src/camera.py` に `CameraCapture` を実装してテスト成功（Green）にする。
  - 完了条件: `python -m unittest tests/test_camera.py -v` が全件パスすること。
  - 確認方法: 自動テスト（`python -m unittest tests/test_camera.py -v`）
  - ファイル: `tests/test_camera.py`, `src/camera.py`

### ゲームロジックモジュール（`src/game_logic.py`／担当: 桑内）
- [ ] T-004 `GameLogic` 基本状態管理・お題提示フローのテスト作成〜実装
  - 担当者: 桑内
  - ブランチ: `T-004-logic-prompt`
  - 対応: REQ-001 (AC-001-1〜AC-001-4), REQ-004 (AC-004-2, AC-004-4), REQ-007 (AC-007-1, AC-007-2) / DES-010, DES-011, DES-012, DES-013, DES-014
  - 先に完了する必要があるタスク: T-002
  - 作業内容: 先に `tests/test_game_logic.py` に `__init__`、`start_game`（初期3個・同種連続許可・`CAMERA_ERROR`/プレイ中無視）、`get_snapshot`、`set_camera_error`、`SHOWING_PROMPT`(1.0秒)→`PROMPT_BLANK`(0.5秒)→最終お題後即 `ANSWERING` 遷移および非回答中 `remaining_time=0.0` のテストを書いて失敗（Red）を確認し、その後 `src/game_logic.py` に実装してテスト成功（Green）にする。
  - 完了条件: `python -m unittest tests/test_game_logic.py -v` が全件パスすること。
  - 確認方法: 自動テスト（`python -m unittest tests/test_game_logic.py -v`）
  - ファイル: `tests/test_game_logic.py`, `src/game_logic.py`

- [ ] T-005 `GameLogic` 回答判定・維持/受付停止・制限時間・スコアのテスト作成〜実装
  - 担当者: 桑内
  - ブランチ: `T-005-logic-answer`
  - 対応: REQ-002 (AC-002-2〜AC-002-4, AC-002-7), REQ-003 (AC-003-1〜AC-003-4), REQ-004 (AC-004-1〜AC-004-5), REQ-005 (AC-005-1〜AC-005-7), REQ-006 (AC-006-1〜AC-006-3), REQ-008 (AC-008-1) / DES-012, DES-013
  - 先に完了する必要があるタスク: T-004
  - 作業内容: 先に `tests/test_game_logic.py` に `ANSWERING` 0.5秒連続維持確定、変化/`NO_HAND`/`INVALID_POSE`/`None` での維持リセット（制限時間継続・復帰時再計測）、`COOLDOWN`(0.5秒・状態非持ち越し)、最終回答後の `ROUND_CLEAR`(2.0秒後末尾1個追加・上限なし)、誤答/時間切れ(`remaining_time <= 0.0`)の `GAME_OVER`、非回答中 `remaining_time=0.0`、`recognition=None` 単独で非ゲームオーバー、スコア更新（初回未クリア時 `0`）のテストを追加して失敗（Red）を確認し、その後 `src/game_logic.py` に実装してテスト成功（Green）にする。
  - 完了条件: `python -m unittest tests/test_game_logic.py -v` が全件パスすること。
  - 確認方法: 自動テスト（`python -m unittest tests/test_game_logic.py -v`）
  - ファイル: `tests/test_game_logic.py`, `src/game_logic.py`

### ジェスチャー認識モジュール（`src/gesture_recognizer.py`／担当: 牧平）
- [ ] T-006 ランドマーク分類関数 `classify_hand_landmarks` のテスト作成〜実装
  - 担当者: 牧平
  - ブランチ: `T-006-classify-landmarks`
  - 対応: REQ-002 (AC-002-1, AC-002-7), NFR-002 / DES-007
  - 先に完了する必要があるタスク: T-002
  - 作業内容: 先に `tests/test_gesture_recognizer.py` に合成 21 点正規化ランドマーク座標を用いた 6 種（右手・左手・傾きバリエーション）と規定外ポーズ（親指のみ・小指のみ・OKサイン相当等）の判定および要素数 21 以外での `ValueError` 送出テストを書いて失敗（Red）を確認し、その後 `src/gesture_recognizer.py` に `classify_hand_landmarks`（`design.md` 3.2 の幾何学的曲げ伸ばし判定）を実装してテスト成功（Green）にする。
  - 完了条件: `python -m unittest tests/test_gesture_recognizer.py -v` が全件パスすること。
  - 確認方法: 自動テスト（`python -m unittest tests/test_gesture_recognizer.py -v`）
  - ファイル: `tests/test_gesture_recognizer.py`, `src/gesture_recognizer.py`

- [ ] T-007 `GestureRecognizer` クラス（MediaPipe 連携・複数手追跡）のテスト作成〜実装
  - 担当者: 牧平
  - ブランチ: `T-007-gesture-recognizer`
  - 対応: REQ-002 (AC-002-1, AC-002-6, AC-002-7), REQ-007 (AC-007-3), NFR-002 / DES-005, DES-006, DES-008, DES-009
  - 先に完了する必要があるタスク: T-006
  - 作業内容: 先に `tests/test_gesture_recognizer.py` に MediaPipe Hands モックによる `__init__` 信頼度検証、`recognize()` 入力画像検証（`ValueError`）、手未検出時 `NO_HAND`、複数手検出時の追跡対象優先（距離閾値 `0.25`）と見失い後の先頭選択、`reset_tracking()`、`close()` のテストを追加して失敗（Red）を確認し、その後 `src/gesture_recognizer.py` に `GestureRecognizer` を実装して全テスト成功（Green）にする。
  - 完了条件: `python -m unittest tests/test_gesture_recognizer.py -v` が全件パスすること。
  - 確認方法: 自動テスト（`python -m unittest tests/test_gesture_recognizer.py -v`）
  - ファイル: `tests/test_gesture_recognizer.py`, `src/gesture_recognizer.py`

### お題アセット・GUIモジュール（`assets/images/`, `src/gui.py`／担当: 太田）
- [ ] T-008 お題用ジェスチャー PNG イラスト画像（6種）の準備
  - 担当者: 太田
  - ブランチ: `T-008-gesture-assets`
  - 対応: REQ-001 / `requirements.md` 5章, D-16, D-28, `design.md` 3.3
  - 先に完了する必要があるタスク: T-001
  - 作業内容: 規定の指組み合わせ（D-28）と一致する 6 種のイラスト PNG 画像（`gesture_0.png` 〜 `gesture_5.png`）を `assets/images/` に配置し、画像読み込み検証を行う。
  - 完了条件: 6 つの PNG ファイルが `assets/images/` に存在し、壊れず有効な PNG として読み込めること。
  - 確認方法: 自動テストまたは検証コマンド（ファイル存在・画像読込確認）
  - ファイル: `assets/images/gesture_0.png`, `assets/images/gesture_1.png`, `assets/images/gesture_2.png`, `assets/images/gesture_3.png`, `assets/images/gesture_4.png`, `assets/images/gesture_5.png`

- [ ] T-009 `GameWindow` ウィンドウ基盤・画像読込・キー入力のテスト作成〜実装
  - 担当者: 太田
  - ブランチ: `T-009-gui-layout-input`
  - 対応: REQ-001, REQ-007 (AC-007-2, AC-007-3, AC-007-4), NFR-001 / DES-015, DES-017
  - 先に完了する必要があるタスク: T-002, T-008
  - 作業内容: 先に `tests/test_gui.py`（`QT_QPA_PLATFORM=offscreen`）に部品①〜⑩の構築、操作案内「Enter: 開始・再挑戦 / Q: 終了」常時表示、6種 PNG 読込および欠損・破損時でもクラッシュせず代替テキスト表示準備ができること、`Qt.Key_Return`/`Qt.Key_Enter`/`Qt.Key_Q` 押下時コールバック呼び出しのテストを書いて失敗（Red）を確認し、その後 `src/gui.py` に `GameWindow.__init__` と `keyPressEvent` を実装してテスト成功（Green）にする。
  - 完了条件: `QT_QPA_PLATFORM=offscreen python -m unittest tests/test_gui.py -v` が全件パスすること。
  - 確認方法: 自動テスト（`QT_QPA_PLATFORM=offscreen python -m unittest tests/test_gui.py -v`）
  - ファイル: `tests/test_gui.py`, `src/gui.py`

- [ ] T-010 `GameWindow.render` 状態描画・カメラ映像・代替表示のテスト作成〜実装
  - 担当者: 太田
  - ブランチ: `T-010-gui-render`
  - 対応: REQ-001 (AC-001-2〜AC-001-4), REQ-003 (AC-003-3), REQ-004 (AC-004-3), REQ-005 (AC-005-2), REQ-006 (AC-006-2, AC-006-3), REQ-007 (AC-007-1), REQ-008 (AC-008-1), NFR-001 / DES-016
  - 先に完了する必要があるタスク: T-009
  - 作業内容: 先に `tests/test_gui.py` に `SHOWING_PROMPT` でのお題画像/名前表示（PNG欠損時は「2本指：人差し指・中指（画像なし）」等のテキスト表示）、回答中のお題・代替テキスト非表示、認識中ジェスチャー名非表示、`ANSWERING`/`COOLDOWN` のみ残り時間数値・バー表示（非回答時は非表示）、`GAME_OVER` の状態/理由に基づくスコア・結果表示（`remaining_time == 0.0` のみで時間切れ扱いしない）、`CAMERA_ERROR` 表示、`BGR` 映像描画と `frame_bgr=None` 時の「映像を取得できません」表示のテストを追加して失敗（Red）を確認し、その後 `src/gui.py` に `GameWindow.render` を実装してテスト成功（Green）にする。
  - 完了条件: `QT_QPA_PLATFORM=offscreen python -m unittest tests/test_gui.py -v` が全件パスすること。
  - 確認方法: 自動テスト（`QT_QPA_PLATFORM=offscreen python -m unittest tests/test_gui.py -v`）
  - ファイル: `tests/test_gui.py`, `src/gui.py`

### 全体制御モジュール（`src/main.py`／担当: 太田）
- [ ] T-011 `GameController` 起動・終了・`main` のテスト作成〜実装
  - 担当者: 太田
  - ブランチ: `T-011-main-lifecycle`
  - 対応: REQ-006 (AC-006-4), REQ-007 (AC-007-1〜AC-007-3), REQ-008, NFR-001 / DES-018, DES-019, DES-021, DES-022
  - 先に完了する必要があるタスク: T-003, T-005, T-007, T-010
  - 作業内容: 先に `tests/test_main.py` にモック/オフスクリーン構成を用いた `__init__`（コールバック・`QTimer` 接続）、`start()` のカメラ正常時（タイマー開始・`True`）と失敗時（`set_camera_error`＋`render(..., None)`＋タイマー非開始・`False`）、`shutdown()`（タイマー停止・`camera.release()`・`recognizer.close()`・ファイル非保存）、Enter/Q コールバック動作のテストを書いて失敗（Red）を確認し、その後 `src/main.py` に `GameController.__init__`, `start`, `shutdown`, `main` を実装してテスト成功（Green）にする。
  - 完了条件: `QT_QPA_PLATFORM=offscreen python -m unittest tests/test_main.py -v` が全件パスすること。
  - 確認方法: 自動テスト（`QT_QPA_PLATFORM=offscreen python -m unittest tests/test_main.py -v`）
  - ファイル: `tests/test_main.py`, `src/main.py`

- [ ] T-012 `GameController.step` 制御ループのテスト作成〜実装
  - 担当者: 太田
  - ブランチ: `T-012-main-step`
  - 対応: REQ-002 (AC-002-6), REQ-005, REQ-008 (AC-008-1), NFR-002 / DES-020
  - 先に完了する必要があるタスク: T-011
  - 作業内容: 先に `tests/test_main.py` に `step()` の制御（`ANSWERING`/`COOLDOWN` のみ `recognize()` 実行、各ラウンド回答開始後最初の `recognize()` 直前に1回だけ `reset_tracking()` 呼び出し、`COOLDOWN`→`ANSWERING` ではリセットしない、`frame_bgr=None` 時は `recognize()` を呼ばず `recognition=None` を渡し復帰後に通常処理へ戻る、1周期 `< 200ms` で `render` まで完了）のテストを追加して失敗（Red）を確認し、その後 `src/main.py` に `GameController.step` を実装して全テスト成功（Green）にする。
  - 完了条件: `QT_QPA_PLATFORM=offscreen python -m unittest tests/test_main.py -v` が全件パスすること。
  - 確認方法: 自動テスト（`QT_QPA_PLATFORM=offscreen python -m unittest tests/test_main.py -v`）
  - ファイル: `tests/test_main.py`, `src/main.py`

### 認識性能評価（NFR-002／担当: 牧平）
- [ ] T-013 NFR-002 用テスト静止画像（30枚）と正解ラベルの準備
  - 担当者: 牧平
  - ブランチ: `T-013-test-images`
  - 対応: NFR-002 / `design.md` 7章
  - 先に完了する必要があるタスク: T-001
  - 作業内容: 規定条件（屋内通常照明・シンプル背景・40〜80cm・右手/左手含む）で 6 種×各 5 枚＝計 30 枚の静止画像を `data/test_images/` に配置し、正解ラベル定義（ファイル名規約または `labels.csv` / JSON）を整備して枚数・対応を確認する。
  - 完了条件: 6 種×各 5 枚の計 30 枚が `data/test_images/` に揃い、全画像に正解ラベルが対応付けられていること。
  - 確認方法: 自動テストまたは検証スクリプト（画像 30 枚・ラベル整合確認）
  - ファイル: `data/test_images/*`

- [ ] T-014 NFR-002 認識精度（30枚・80%以上）と推論遅延（100ms以内）の評価テスト作成・計測
  - 担当者: 牧平
  - ブランチ: `T-014-nfr002-perf`
  - 対応: NFR-002 / DES-005, DES-006, DES-007
  - 先に完了する必要があるタスク: T-007, T-013
  - 作業内容: 先に `tests/test_recognition_performance.py` に `GestureRecognizer(static_image_mode=True)` による 30 枚推論（24/30 以上＝80% 以上正解・種類別正解率記録）および 640×480 手あり映像 100 フレームの平均推論時間 100ms 以内（使用PC・OS記録）の評価テストを作成して実行し、目標未達時は `src/gesture_recognizer.py` 内の幾何学判定閾値を調整してテスト成功（Green）にする。
  - 完了条件: `python -m unittest tests/test_recognition_performance.py -v` が全件パスし（24/30 以上正解・平均 100ms 以内）、種類別正解率と計測環境が記録されていること。
  - 確認方法: 自動テスト（`python -m unittest tests/test_recognition_performance.py -v`）
  - ファイル: `tests/test_recognition_performance.py`, `src/gesture_recognizer.py`（必要時の閾値調整）

## 統合と確認（Phase 2）
- [ ] T-015 全モジュールの結合確認・全自動テストの実行
  - 担当者: 太田（リポジトリ管理・統合確認）
  - ブランチ: `T-015-integration-test`
  - 対応: REQ-001〜REQ-008, NFR-001, NFR-002 / DES-001〜DES-022
  - 先に完了する必要があるタスク: T-012, T-014
  - 作業内容: 全モジュール結合状態で `python -m unittest discover -s tests -v`（`QT_QPA_PLATFORM=offscreen` 環境での実行、および実機カメラ計測時は `RUN_CAMERA_PERF=1` 指定での実行）を実施し、全自動テストのパスと `docs/specs/trace.md` への対応記録・抜け漏れ確認を行う。
  - 完了条件: 通常実行（`RUN_CAMERA_PERF` 未設定）で `test_REQ_002_NFR_002_camera_latency` を除く全自動テスト（103 件）が失敗なくパスし、`RUN_CAMERA_PERF=1` を指定した実機確認で全件（104 件）が失敗・スキップなくパスし、`docs/specs/trace.md` に抜けがないこと。
  - 確認方法: 自動テスト（`python -m unittest discover -s tests -v` および `RUN_CAMERA_PERF=1` 指定での実機実行）
  - ファイル: `docs/specs/trace.md`

- [x] T-016 実機手動テストの実施（Windows・動的テスト）
  - 担当者: 牧平・桑内・太田（Windows 実機を分担確認）
  - ブランチ: `T-016-manual-test`
  - 対応: REQ-001〜REQ-008, NFR-001, NFR-002 / DES-001〜DES-022
  - 先に完了する必要があるタスク: T-015
  - 作業内容: Windows の実機 Web カメラ環境で `python -m src.main` を起動し、下記「手動テスト項目（M-01〜M-15）」をすべて実施して結果を本ファイルへ記録する。macOS での実機テストは、チーム合意により今回の完了条件対象外とする。
  - 完了条件: Windows 実機で M-01〜M-15 の結果がすべて OK として本ファイルに記録され、M-09 の確認内容・測定結果・未確認事項が補足されていること。macOS での実機テストは完了条件に含めない。
  - 確認方法: 手動テスト（Windows 実機操作確認）。M-09 は実機での画面遷移の目視確認と、実施済みの GUI・制御処理の自動テストおよび結合テストの測定結果を併記する。
  - 確認範囲: 今回の完了判断は Windows 実機の確認に限定する。NFR-001 の両 OS 対応要件および `design.md` 7章の両 OS 実機確認方針は変更しておらず、macOS での動作互換性を保証するものではない。
  - ファイル: `docs/specs/tasks.md`

## 仕様変更対応（CR-001）
- [ ] T-017 CR-001（2ラウンド目以降の追加お題1個のみ提示）のテスト更新・実装・結合確認
  - 担当者: 桑内・太田
  - ブランチ: `change/latest-prompt-only`
  - 対応: CR-001 / REQ-001 (AC-001-1), REQ-004 (AC-004-4, AC-004-5), REQ-005 (AC-005-1, AC-005-5), REQ-007 (AC-007-2) / DES-012
  - 先に完了する必要があるタスク: T-015
  - 作業内容: `tests/test_game_logic.py`・`tests/test_gui.py`・`tests/test_main.py`・`tests/test_integration.py` に CR-001 の仕様（初回・再挑戦時は3個全提示、2ラウンド目以降は追加末尾1個のみ提示し空白なしで即 `ANSWERING`、回答は先頭から全お題、制限時間は蓄積全お題数×3秒）を検証するテストを追加・修正して失敗（Red）を確認し、`src/game_logic.py` を更新して全テスト成功（Green）および `docs/specs/trace.md`・手動テスト項目更新を完了する。
  - 完了条件: `QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v` で実機カメラ遅延テスト（`test_REQ_002_NFR_002_camera_latency`）を除く全自動テストが失敗なくパスし、`docs/specs/trace.md` に抜けがないこと。
  - 確認方法: 自動テスト（`QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v`）
  - ファイル: `docs/specs/change_requests.md`, `docs/specs/requirements.md`, `docs/specs/design.md`, `docs/specs/tasks.md`, `docs/specs/trace.md`, `src/game_logic.py`, `tests/test_game_logic.py`, `tests/test_gui.py`, `tests/test_main.py`, `tests/test_integration.py`

## 仕様変更対応（CR-002）
- [ ] T-018 CR-002（GUIレイアウト・文字サイズ・状態表示改善）のテスト更新・実装・結合確認
  - 担当者: 太田
  - ブランチ: `improve/gui-layout`
  - 対応: CR-002 / REQ-001〜REQ-008, NFR-001 / DES-015, DES-016
  - 先に完了する必要があるタスク: T-017
  - 作業内容: 先に `tests/test_gui.py`・`tests/test_main.py`・`tests/test_integration.py` に CR-002 のGUI仕様（上段3列・中段2列・下部時間バー・最下部操作案内、提示中の画像・名前・指説明および初回/2ラウンド目以降案内、空白中の直前お題消去、回答受付中青色バナーとお題ボックス隠し案内、受付停止中赤色バナーと次回答番号表示、文字切れ・重なり防止）を検証するテストを追加・更新して失敗（Red）を確認し、その後 `src/gui.py` を実装して全自動テスト成功（Green）および `docs/specs/trace.md`・手動テスト項目更新を完了する。
  - 完了条件: `QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v` で実機カメラ遅延テスト（`test_REQ_002_NFR_002_camera_latency`）を除く全自動テストが失敗なくパスし、`docs/specs/trace.md` に抜けがないこと。
  - 確認方法: 自動テスト（`QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v`）
  - ファイル: `docs/specs/change_requests.md`, `docs/specs/design.md`, `docs/specs/tasks.md`, `docs/specs/trace.md`, `src/gui.py`, `tests/test_gui.py`, `tests/test_main.py`, `tests/test_integration.py`

## 手動テスト項目
| No | AC | 手順 | 期待結果 | Windows | macOS |
|----|----|------|----------|---------|-------|
| M-01 | AC-007-1 | カメラ未接続（または権限オフ）状態でアプリを起動し、Enter キーを押す | エラーメッセージが表示され、ゲームが開始されない（Q キーで終了できる） | OK | 未実施（チーム合意により今回の完了条件対象外） |
| M-02 | AC-007-4 | カメラ接続状態でアプリを起動し、画面下方を確認する | 操作方法（「Enter: 開始・再挑戦 / Q: 終了」）が常時表示されている | OK | 未実施（チーム合意により今回の完了条件対象外） |
| M-03 | AC-001-1, AC-001-2, AC-001-3 | 待機画面で Enter キーを押す | 上部中央に「お題を覚えてください」、上部右に「提示：1 / 3」〜「提示：3 / 3」が表示され、3個のジェスチャーお題が1個ずつお題ボックスに画像・名前・必要な指の説明付きで1秒表示され、間の0.5秒空白中は直前のお題が残らない | OK | 未実施（チーム合意により今回の完了条件対象外） |
| M-04 | AC-001-4, AC-005-1, AC-005-6 | 最後のお題表示が終了する瞬間を観察する | 空白なしで即座に回答フェーズへ移行し、上部中央が青色「回答してください。」／補足「回答受付中：ポーズを0.5秒キープ」、上部右が「回答：1 / 3」となり、お題ボックスの枠・配置を維持したまま画像・名前・指の説明が隠されて「覚えた順番で回答してください」が表示され、残り時間 9.0 秒とバーの計時が始まる | OK | 未実施（チーム合意により今回の完了条件対象外） |
| M-05 | AC-002-1, AC-002-2, AC-003-1, AC-003-2, AC-003-3 | 回答中に右手または左手で1個目のお題を0.5秒維持する（途中で別ポーズや手外しも試す） | 途中変化・手外し時は確定せず、同じ正解を0.5秒維持で確定し進行表示が次へ進む（例: `回答：1 / 3` → `次の回答：2 / 3`）。認識中ジェスチャー名は表示されない | OK | 未実施（チーム合意により今回の完了条件対象外） |
| M-06 | AC-002-3, AC-002-4 | 1個目確定後（未回答あり）、0.5秒の受付停止中に手を切り替え、停止明けに同じまたは次のポーズを0.5秒維持する | 受付停止中の0.5秒間は上部中央が赤色「次のポーズを準備」／補足「受付停止中：次の回答に切り替えています」、上部右が「次の回答：2 / 3」等になりお題ボックスのヒントが隠されたまま次の回答として数えられず、停止明けから新規に0.5秒維持で次回答が確定する | OK | 未実施（チーム合意により今回の完了条件対象外） |
| M-07 | AC-002-7 | 回答中に規定外の指の組み合わせ（例: 親指のみ）を0.5秒以上提示する | 有効な回答として確定せず、即座に誤答にもならず、残り時間は減少し続ける | OK | 未実施（チーム合意により今回の完了条件対象外） |
| M-08 | AC-002-6 | 回答中にカメラへ2つ目の手を映り込ませる | エラーにならず、追跡中の片手（新規時は先頭の手）を優先して認識・回答が継続できる | OK | 未実施（チーム合意により今回の完了条件対象外） |
| M-09 | AC-008-1 | 正解ジェスチャーを0.5秒維持して確定した直後の画面切り替えを確認する | 確定から 200ms 以内に次状態（待機・クリア・ゲームオーバー）へ表示が遷移する | OK | 未実施（チーム合意により今回の完了条件対象外） |
| M-10 | AC-004-1〜AC-004-5, AC-005-5, AC-006-1 | 3問すべて正解し、次ラウンドの提示と回答開始を確認する | 「クリア！」が2秒表示され上部左のスコアが3になり、既存3個の末尾にランダム1個（同種連続あり得る）が追加される。2ラウンド目のお題提示では上部中央に「追加のお題を覚えてください」、上部右に「提示：4 / 4」が表示され、追加された4個目の1個だけが1秒表示されて空白なしで回答フェーズへ移行し、「回答：1 / 4」から全4個を回答でき、制限時間が12.0秒になる | OK | 未実施（チーム合意により今回の完了条件対象外） |
| M-11 | AC-003-4, AC-006-2, AC-006-3 | (a) 初回3問クリア前に誤答する、(b) 1回以上クリア後に誤答する | 即座にゲームオーバーとなり、(a)はスコア0、(b)は最後に全問正解したお題数が表示される | OK | 未実施（チーム合意により今回の完了条件対象外） |
| M-12 | AC-005-3, AC-005-4, AC-005-7 | 回答中に手を映さず放置し、残り時間が0秒になるまで待つ | 手未検出でも残り時間が減り続け、0秒到達時点でゲームオーバーになる | OK | 未実施（チーム合意により今回の完了条件対象外） |
| M-13 | AC-007-2, AC-001-1 | 初回または2ラウンド目以降でゲームオーバーになり、Enter キーを押す | 初期状態に戻り、「お題を覚えてください」の案内で新しいお題3個が1秒表示・0.5秒空白で順番にすべて提示され、スコア0・制限時間9.0秒で新しいゲームが開始される | OK | 未実施（チーム合意により今回の完了条件対象外） |
| M-14 | AC-006-4, AC-007-3, NFR-001 | Q キーを押してアプリを終了し、作業ディレクトリを確認する | アプリが正常終了し、自己ベスト・映像・認識結果・ログ等のファイルが保存されていない | OK | 未実施（チーム合意により今回の完了条件対象外） |
| M-15 | AC-001-2, AC-001-4, `design.md` 6章 | お題 PNG を一時的に退避した状態で起動し、お題提示〜回答フェーズを確認する（確認後は画像を戻す） | クラッシュせず「2本指：人差し指・中指（画像なし）」等のテキストで提示され、回答中は非表示になる | OK | 未実施（チーム合意により今回の完了条件対象外） |

M-09 補足（Windows）: 実機で画面遷移を目視確認し、GUI・制御処理の自動テストは成功した。結合テストでは初回 217.073ms で 200ms の基準を超過したが、単独での再測定3回はすべて 200ms 未満で成功した。初回超過の原因は未特定であり、実機画面の表示時間は直接計測していない。この OK 記録は目視確認と上記の自動テスト結果に基づくもので、実機画面の 200ms 以内の表示遷移を直接実測して保証したものではない。

## 変更履歴
| バージョン | 日付 | 変更内容 |
|------------|------|----------|
| v0.1 | | 初版 |
| v0.2 | 2026-12-01 | requirements.md v1.0 / design.md v0.2 に基づきタスク分解ドラフト（T-001〜T-022）を作成 |
| v0.3 | 2026-12-01 | design.md v0.3 の合意内容・担当者（牧平・桑内・太田）を反映し、テスト先行＋実装を同一タスクに統合および機能単位分割（T-001〜T-016、M-01〜M-15）へ再構成 |
| v0.4 | 2026-12-08 | T-015 の作業内容・完了条件・確認方法に `RUN_CAMERA_PERF=1` 指定での実機遅延計測条件を明記（案A反映） |
| v0.5 | 2026-12-08 | CR-001（requirements.md v1.1 / design.md v1.3）を反映。タスク `T-017` を追加し、手動テスト項目 `M-10`, `M-13` を更新 |
| v0.6 | 2026-12-08 | CR-002（design.md v1.4）を反映。タスク `T-018` を追加し、手動テスト項目 `M-03`, `M-04`, `M-05`, `M-06`, `M-10`, `M-13` を更新 |
| v0.7 | 2026-12-08 | Windows 実機手動テスト結果（M-01〜M-15）と M-09 の補足を記録。チーム合意に基づき T-016 の作業内容・完了条件・確認方法を Windows 実機確認に変更し、完了チェックを更新。macOS 実機テストは未実施・今回の完了条件対象外とし、macOS 互換性は未保証であることを明記 |
