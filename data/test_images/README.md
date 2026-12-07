# T-013: NFR-002 テスト静止画像

- 6 種類 × 5 枚 = 30 枚。左右各15枚（左右反転していない画像として目視判定）。
- `labels.csv` は UTF-8。`filename` は画像名、`label` は GestureType の整数値、`handedness` は left/right、`source_filename` は元画像名。
- ラベル: 0=ROCK（グー）、1=ONE、2=TWO、3=THREE、4=FOUR、5=FIVE（design.md 3.2、3.3）。
- 元画像を縦横比を維持して 480×640 px の JPEG に縮小。EXIF 等の元画像メタデータを引き継がず再保存。切り抜き、左右反転、合成なし。
- 撮影距離 40〜80cm は撮影者が確認すること。静止画像の認識精度は T-014 で評価する。

## 確認方法

リポジトリのルートから、プロジェクトの Python 仮想環境で実行する。

```powershell
.\.venv\Scripts\python.exe data/test_images/validate_dataset.py
```

画像の枚数、ラベル対応、左右の内訳、OpenCV による読み込みを確認する。認識精度や実際の撮影条件を判定するものではない。
