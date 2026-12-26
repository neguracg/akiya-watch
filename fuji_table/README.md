# 富士山可視度の表を作る道具（F1）

キャンプ場土地の45市町（`urls.yaml` の `filters.camp.tiers`）の町丁・大字・市町ごとに、富士山がどれだけ見えるかの表を、PCで1回作る。
要件は [SPEC §14](../docs/SPEC.md)、方式は [設計](../docs/tasks/20261226_fuji_design.md) §3、入出力は [契約](../docs/tasks/20261226_fuji_contract.md) の T。
巡回（`watch.py`）はここを import しない。`requirements.txt`（リポジトリの根）にも足さない。

## 作り方

```
python -m fuji_table.build --fujimap C:\Claude\31_fujimap --work C:\Claude\tmp\akiya-fuji-work --out C:\Claude\tmp\akiya-fuji-table\fuji_scores.json
```

- 環境: `fuji_table/requirements.txt`（この PC では `C:\Claude\tmp\akiya-fuji-verify\.venv`）。`PYTHONUTF8=1`。リポジトリの根で流す。
- `--out` は必須（既定の場所は持たない）。本番の読み先 `data/fujimap/fuji_scores.json` へは、この道具からは書かない（契約 T7）。
- `--workers N`: 並列の数（既定6、上限10）。子1本の作業メモリは約100MB（標高の1枚は共有）。
- 通信しない。窓を出さない（Git Bash から流した時に、親も子も見える窓が無い事を確かめた。ほかの起動のしかたは未確認）。

## 入力（読むだけ）
| 物 | 中身 |
|---|---|
| `<fujimap>/data/dem/14/{x}/{y}.txt`・`.404` | 国土地理院 標高タイル（DEM10B、z14）。`.404` は提供の無い所（海） |
| `<fujimap>/data/boundary/estat_{14,19,22}.zip` | e-Stat 国勢調査2020 小地域境界（神奈川・山梨・静岡） |
| `urls.yaml` | 対象の市町 |

## 出る物
- `--out`: 表（JSON）。版・作成日時・格子・計算の定数・出典（取得日はファイルの日付）・行。行の項目は契約 T4。
- `--work`: `dem_*.npy`（標高の1枚。約430MB。入力が同じなら使い回す）と、確かめ用の `points.npz`・`points_regions.json`（点ごとの値。表には入らない）。
- 画面の出力: 点の数、未評価の点を持つ小地域と理由（用意の無い範囲／陸の穴）、点の無い小地域、陸の穴の画素の数、表の大きさ、所要。

## 計算の要点
- 点数 = 100 × 見えている標高差の合計 ÷（山体の頂上 − 麓）。曲率と屈折（k=0.13）を地形と山の両方に入れる。見える所が少しでもあれば最低1点。
- 山体は剣ヶ峰から外へたどり、5kmより外で50m以上の登り返しが出たらその手前の最低点まで。先に海に出たらその手前まで（麓は0m）。
- 小地域の点数の最大が0の時だけ、剣ヶ峰の左右±250m・±500mの線でも確かめる。
- 欠損（用意の無い範囲・陸の穴）に線が触れる点は「未評価」。0点にしない。
- 陸の穴は、町丁境界の中（画素の中央が中にある）の値の無い画素のうち、境界の外の値の無い画素と8方向でつながらない物。
- 0.1m刻みの標高を線形に補う。`0` は50mおきの点での推定で、点の間は確かめていない。木・建物・天気は見ない。

## 所要（この PC・6並列）
- 2026-12-26 の実測: 248万点で全体1,243秒（うち点の計算1,138秒）。ほかの作業が動いている状態で、空いていれば短くなる見込み（未測定）。
- 標高の1枚を作るのは初回だけ約110秒（上の1,243秒には含まない）。

## 試験
リポジトリの根で `python -m pytest fuji_table/tests -m "not realdem"` と `python -m pytest fuji_table/tests -m realdem`（実物の標高が要る）。

## 出典
「国土地理院 標高タイル」と「e-Stat 国勢調査2020 小地域境界」を加工して作成。

## 31_fujimap の古い計算との関係
- 古い計算（`31_fujimap/analyze/viewshed.py`・`oaza_scores.py`。200m格子の「見える割合」）と地図は、そのまま残る。
- akiya-watch の `data/fujimap/oaza_scores.json`（古い表）は、別荘地の判定（`villa.py`）と純増の照合（`tools/net_gain.py`）が大字名の辞書として使うので、変えない。
- 可視度の以後の正はこの表。古い数字とは計算の方法が違うので、直接は比べない。
