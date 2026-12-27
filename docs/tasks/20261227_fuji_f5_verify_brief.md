# 富士山可視度 F5 の独立判定の指示書（FUJI-20261227-HO04）

判定の担当（F5 の実装も試験の設計もしていない文脈）が使う。標準は 101 `a1390275` の `docs/standard/40.md` §1・§4 と `41.md`（`C:\Claude\_work\standard-current`）。深さは通常領域。ただし「見逃し」は本人の最優先なので、**推定が、広い範囲の表示・細かさ・状態・並べ替えの値・既定の絞り込みを狭める道**、**別の筆・別の丁目の数字を出す道**、**番地の表の障害が巡回・保存・ほかの列・終了値へ波及する道**を中心に反例を探す。

## 原文（食い違えば上が先）
要件 [SPEC §14](../SPEC.md)（AKIYA-FUJI-01〜03）→ [F5 の契約](20261227_fuji_f5_contract.md)（末尾の裁定を含む）→ [F5 の設計](20261226_fuji_f5_design.md) §4・§5・§6・§8 → 判定 [RV01](../review/20261226_fuji_f5_RV01.md)・[RV02](../review/20261227_fuji_f5_RV02.md)。土台は [F1〜F3 の契約](20261226_fuji_contract.md)。言い換えと原文が食い違えば原文を優先し、先頭に報告する。

## 対象と基準
- 対象の差分: **`3c685db749dbe54fe1ed17499f356ce9f552efae`（F1〜F3 の統合の版。判定済み）→ 統括が渡す版**の全部。製品は `fujilot.py`・`fuji_table/lots.py`（新設）、`fujiview.py`・`fujiplace.py`・`listrows.py`・`watch.py`・`fuji_table/{build,regions,viewscore}.py`（変更）。
- 独立試験の基準は3つ: F5 `8ab71da37096234c10f3ce9c836ff0bc426e585a`、F1 `0de478f6ce5836a1913d9fe2ce0616875d5ba9c6`、F2・F3 `b01fe9d94ce593226efe32b2dd3571c899012784`。対象の版の固定資産（`tests/`・`fuji_table/tests/`・補助の部品）を、それぞれの持ち主の基準と突き合わせ、未承認の差が0かを見る（`8ab71da3` は F1 の `0de478f6` の追加より前なので、`fuji_table/tests/test_t3_regions.py` の23行の差は、`0de478f6` と一致するかで判断する）。F2・F3 の既存の試験の期待が変わった所は、契約 V の「期待値が変わる既存の試験」（項目の数・`snapOf` の一覧・CSVの右端の列）だけかを見る。
- 実装担当の自己試験: `tests/test_fujilot_self.py`・`fuji_table/test_own_lots.py`・`fuji_table/test_own.py`・`tests/test_fuji_place_self.py`。独立の件数に数えない。
- 直前の直し `2ad619b4`（狭い画面で列が広がる件。折り返し点2つ）は、まだ誰も独立に見ていない。**1280・390・375px は自分で測る**。

## 番地の表（リポジトリの外。作り直さない）
`C:\Claude\tmp\akiya-fuji-lots\full\out`（46ファイル・4,021,254バイト・1,016,731番地。`cd` して `sha256sum * | sort -k2 | sha256sum` が `395b68e44ec87ca066dce803b563936dabc5adefae9c2b2b084a4df5fce45ffb`）。作った版 `85723fe2`（`fuji_table/`・`fujiplace.py` が対象の版と同じ事を先に確かめる）。点数の表は `C:\Claude\tmp\akiya-fuji-table\fuji_scores.json`（sha256 `02fd7df5…`）。
- 契約 L3・B に合うかを、**自分で書いた検査で全行**について見る（項目の数・0〜100・`lo≦hi`・大きい半径の範囲が小さい半径を含むか・同じ番地の重複・`index.json` の行の数・`guess` が `chomes` に含まれるか・座標や所有者などの余計な項目が無いか・出典と版の日付）。
- 数件ではなく、市町の違う40〜60番地を自分で選び、F1 の計算から1件ずつ素直に計算した値と一致するかを見る（標高の1枚は `C:\Claude\tmp\akiya-fuji-lots\try\work` に在る。読むだけ。メモリに全部を載せず、`mmap` で開く）。

## 実物（Y8〜Y10）
- 要約は [README](../research/20261227_fuji_f5/README.md)。明細と使った部品は `C:\Claude\tmp\akiya-fuji-lots\` の `y8`・`y9`・`y10`。要約の数字を、明細と自分の数え直しで照合する。
- **Y9 は自分で書いた照合**で、12-23（`53afd87d`）と 12-26（`b3857f41`）の公開ページのキャンプ場土地タブの全行を、番地の表が無い時→在る時で比べる: 1段目・細かさ・状態・`fuji` が変わった行、推定が付いた行の読み違い、画面の実際の関数で既定・オフとも落ちる行。集め方は `docs/research/20261226_fuji_x11/compare.py`。
- 下田市で大字の名前が「1丁目」の行に番地の推定が付いている。名前の読みと、資料の側の大字・番地の対応が正しいかを、資料の行まで戻って見る。
- **Y10 は自分で測る**: 使い捨ての複製 `y10\app_with`・`y10\app_without` は、製品のファイルが対象の版と同じ事を確かめてから使ってよい（違えば自分の作業フォルダに複製を作る）。横幅・列の幅・切れ・JS のエラー・4タブの件数・2段目が読めるか。

## 約束
- 読むだけ。直さない・コミットしない・push しない。`data/`・`reports/`・`urls.yaml`・`C:\Claude\31_fujimap`・`C:\Claude\tmp\akiya-fuji-lots`（`y10` の複製の `reports/` を除く）・`akiya-fuji-f4`・`akiya-fuji-table`・main に書かない。通信しない。番地の表の行・丁目の略の一覧・所在地の生の一覧は、報告に書かない（件数と、必要なら1〜2件の要点だけ）。
- 作業フォルダは `akiya-fuji-judge`（統括が対象の版に合わせてある）。環境: 本体 `C:\Claude\30_akiya-watch\.venv\Scripts\python.exe`、`fuji_table` は `C:\Claude\tmp\akiya-fuji-verify\.venv\Scripts\python.exe`。`PYTHONUTF8=1`・`-p no:cacheprovider`。
- **空きメモリが少ない PC で、ほかの担当も試験を流す**。pytest と Chrome と標高の計算は、この担当の中では一度に1つ。始める前に空きが1.2GB以上かを見て、足りなければ短く待つ。1回は2分以内に分ける。起動した物は止める。ほかの人の処理は止めない。
- **上限や停止で失われないように**、1つ終わるごとに結果（見た物・コマンド・終了値・件数・指摘）を `C:\Claude\tmp\akiya-fuji-judge\f5\result.md` に書き足してから次へ進む。
- 返す物: 判定（合格／是正が要る／保留）、要件・Y1〜Y10 ごとの満たす・一部・満たさない・判定不能と所在、止める指摘（A・重大なB）とほかを分けた一覧（反例の入力と実際の結果つき）、G3 の件数・終了値・基準と版の SHA、固定資産の改変の有無、見た変更ファイルの一覧、見ていない所、検証の前後の `git status`、残った物。
