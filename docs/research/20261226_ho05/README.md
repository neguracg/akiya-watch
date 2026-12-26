# AW-20261226-HO05 の測定と試作（使い捨て。製品から読まない）
通信なし。証拠の実ページと正解表は掲載の原文を含むため公開リポジトリに入れず、`C:\Claude\tmp\akiya-ho05-evidence`（git外・17MB。下の〈証拠〉）に置いた。

写しの作り方: `git archive db1139dc | tar -x -C <写し>` の後、`git apply --directory` か `patch -p1` で `prototype_villa.patch.txt`（単位1）または `prototype_refresh.patch.txt`（単位2）を当てる。**2つは別々の写しに当てる。**

| ファイル | 使い方 | 出る物 |
|---|---|---|
| `card_measure.py` | `<写し> <出力json> <証拠>` | 940枚の判定 |
| `card_compare.py` | `<前json> <後json>` | 判定が変わったカード |
| `truth_score.py`・`title_name.py` | `<写し> <証拠>`（リポジトリの直下で実行） | 正解表の採点／題名の先頭の名前の件数 |
| `counterexamples.py` | `<写し>` | 肯定8文と反例 |
| `refresh_sim.py` | `<写し> <証拠>/cand/H24.html [id…]` | 対象を選んだ更新の模擬。写しの中だけに書く |
| `refresh_ui_count.py` | `<写し> …`（playwright） | 4タブの行数 |
| `status_count.py` | リポジトリの直下で実行 | 収集先の区分ごとの件数 |
| `batch_id_overlap.py` | `<証拠>` | 第2・3便の詳細IDの重なり |
