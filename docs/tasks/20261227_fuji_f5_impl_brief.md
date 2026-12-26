# 富士山可視度 F5 の実装の指示書（FUJI-20261227-HO03）

約束は [F5 の契約](20261227_fuji_f5_contract.md)、方式は [F5 の設計](20261226_fuji_f5_design.md)（§4・§6・§8）、要件は [SPEC §14](../SPEC.md)、判定は [RV02](../review/20261227_fuji_f5_RV02.md)。食い違えば契約が先。決まらない所は推測で埋めず統括へ返す。

**重大領域**: 当たらない。ただし「見逃し」は本人の最優先。推定が広い範囲の表示・状態・既定の絞り込みを狭める道を作らない。
**置かない物**: 番地の表・丁目の略の一覧・資料の行を、リポジトリ・ブリッジ・試験の入力に置かない（登記所備付地図データの規約の本文が未確認。設計§6）。作った表は `C:\Claude\tmp\akiya-fuji-lots\` だけに置く。
**壊してはいけない物**: `data/`・`reports/`・`SOURCES.md`・`urls.yaml`・`C:\Claude\31_fujimap`・`C:\Claude\tmp\akiya-fuji-f4`・`C:\Claude\tmp\akiya-fuji-table`（どれも読むだけ）。通信しない。main に触らない。
**枝**: `akiya-fuji-f5`（作業フォルダ `akiya-fuji-f5`）。独立試験は変えない（直すべきだと思えば、根拠を添えて返す）。

## 順番
1. **B（表を作る側）** `fuji_table/lots.py`。依存は F1 だけ。独立試験 `fuji_table/tests/test_lots.py`。
2. **L（読み取りと推定）** `fujilot.py`。F2 の `fujiplace.py` の合流の後（統括が連絡する）。名前のゆれの扱いは `fujiplace` の関数を使い、写さない。独立試験 `tests/test_fujilot.py`。
3. **V（項目・画面・CSV）** `fujiview.py`・`listrows.py` の項目名・`watch.py` の既存の行の書き換えだけ（行数を増やさない）。F3 の合流と、独立試験の後半の確定の後。
4. **実物の表**: 統括が「重い計算を始めてよい」と連絡した後に、並列6で1回作る。途中の結果を作業フォルダに残し、止まっても続きから始められるようにする。先に1市町（函南町）だけで所要を測り、全部の見込みを返してから全部を流す。
5. **確かめ（Y8・Y9・Y10）**: 設計§5。12-23 と最新のページの全行で前→後。範囲・細かさ・状態が変わった行0（契約 V10 の例外だけ）・値が下がった行0を数で示す。明細はリポジトリの外。

## 資料（読むだけ）
- 番地の一覧と代表点: `C:\Claude\tmp\akiya-fuji-f4\all\`（45市町。`mt_parcel_city*.csv.zip`・`mt_parcel_pos_city*.csv.zip`。版 2026-02-25・2026-06-23。泉南市 `272281` は Y8 用で、対象の市町ではない）
- 街区: `C:\Claude\tmp\akiya-fuji-f4\isj\`
- 参考にしてよい書き方: `docs/research/20261226_fuji_f4/`（`prep.py`・`locate.py`・`duplicate.py`）。写さず、契約の口に合わせて書き直す。import しない。

## 実行
- F1・B の環境 `C:\Claude\tmp\akiya-fuji-verify\.venv\Scripts\python.exe`、本体の環境 `C:\Claude\30_akiya-watch\.venv\Scripts\python.exe`。`PYTHONUTF8=1`。
- 空きメモリが少ない PC で、ほかの担当も試験を流す。pytest は一度に1つ、1回2分以内に分ける。子プロセスは窓を出さない。並列は既定6・上限10。起動した物は終わりに止める。
- 区切りごとに、変えたファイルを名指しでステージしてコミット・push（まとめてのステージは禁止）。件名の末尾 `[FUJI-20261227-HO03]`。`docs/WORKLOG.md` は統括が書く。バグは `docs/BUGLOG.md` に1行。
