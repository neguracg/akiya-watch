# 収集先の小分け追加 第1便・第2便（SPEC §13 R13-02 の実施方針）

状態: **第1便は承認待ち（消込表 #1356）。`urls.yaml` は未変更・通信なし。** 読み取り処理 `kodate_result.py`（契約E。独立試験・独立判定済み）は実装済みで、コードの追加は要らない。

## 第1便（8社10ページ・#1356 の10本と同じ）
承認後に `urls.yaml` の `sites:` の末尾へ、この10件だけを足す。共通の項目: `status: verified`・`channel: "③-B"`・`kind: 中古戸建`・`filter_keywords: [伊豆の国市, 函南町, 三島市, 沼津市, 裾野市, 清水町, 長泉町, 熱海市, 伊豆市]`（市町は住所の行で決める＝設計の決定5）。

| id | name | url |
|---|---|---|
| kodate_result_ozaki_atami | 尾崎ランド 熱海市 | https://www.ozakiland.co.jp/sp-kodate/shizuoka/result/atami-city.html |
| kodate_result_room_izunokuni | ルーム・アシスト 伊豆の国市 | https://www.room-assist.co.jp/kodate/shizuoka/result/izunokuni-city.html |
| kodate_result_room_mishima | ルーム・アシスト 三島市 | https://www.room-assist.co.jp/kodate/shizuoka/result/mishima-city.html |
| kodate_result_room_shimizu | ルーム・アシスト 清水町 | https://www.room-assist.co.jp/kodate/shizuoka/result/sunto_shimizu-city.html |
| kodate_result_nirafu_izunokuni | 韮山不動産取引所 伊豆の国市 | https://www.nirafu.co.jp/kodate/shizuoka/result/izunokuni-city.html |
| kodate_result_coconest_susono | ココネスト・スルガ 裾野市 | https://www.suruga-coconest.jp/kodate/shizuoka/result/susono-city.html?page=1 |
| kodate_result_very_susono | ベリー不動産 裾野市 | https://www.very-e.jp/kodate/shizuoka/result/susono-city.html |
| kodate_result_kubota_susono | オフィスクボタ 裾野市 | https://www.office-kubota.jp/kodate/shizuoka/result/susono-city.html |
| kodate_result_fstyle_mishima | 不動産Style 三島市 | https://www.fudousanstyle.jp/kodate/shizuoka/result/mishima-city.html?page=1 |
| kodate_result_homepartners_shimizu | ホームパートナーズ 清水町 | https://www.homepartners-shizuoka.co.jp/kodate/shizuoka/result/sunto_shimizu-city.html |

### 保存済みの1ページ目での結果（2026-12-24 取得・8ページ。`tools/net_gain.py` で照合）
| 収集先 | 宣言 | 1頁目 | 中古 | 新築（対象外） | 読めない | 続きの頁 | 初期条件に合う |
|---|---|---|---|---|---|---|---|
| 尾崎ランド | 58 | 30 | 30 | 0 | 0 | あり | 4 |
| ルーム・アシスト 伊豆の国 | 39 | 30 | 14 | 16 | 0 | あり | 5 |
| 韮山不動産取引所 | 6 | 6 | 6 | 0 | 0 | なし | 1 |
| ココネスト・スルガ | 45 | 30 | 25 | 5 | 0 | あり | 6 |
| ベリー不動産 | 30 | 30 | 8 | 22 | 0 | なし | 3 |
| オフィスクボタ | 45 | 30 | 25 | 5 | 0 | あり | 6 |
| 不動産Style | 35 | 30 | 14 | 16 | 0 | あり | 0 |
| ホームパートナーズ | 41 | 30 | 12 | 18 | 0 | あり | 1 |

- 中古の合計134件（業者どうしの同じ物件を束ねると98件）。そのうち、既存と同じらしい46件、**純増候補52件**（裾野16・伊豆の国14・熱海13・清水5・三島4）。
- 画面の初期条件（330㎡以上・3,000万円以下）に合う**純増候補は12件**。
- 「純増候補」は、市町・大字・土地面積などの照合で既存に無かったという意味で、確認済みの純増ではない。既存側にも比べられない物がある（三島17・函南11・伊豆の国10・伊豆5件ほか）。
- ルーム・アシストの三島・清水は保存ページが無く未測定。2ページ目以降も未測定。

### 承認の後にする事（1つでも欠けたURLは入れない）
①利用規約の確認 ②robotsの確認（三島・清水の2ページと、全社の2ページ目以降）③Actions からの到達と、宣言件数・取得件数の一致 ④前後の一覧の比較（既存の代表・★・非表示が替わらない）。403・拒否は回避せず、そのURLを外して記録する。

## 第2便の候補（同じ形のページで、読み取り処理の追加が要らない見込み）
| 台帳 | 業者 | URL | 公称 |
|---|---|---|---|
| H123 | アスナロカン 三島 | https://www.asunarokan.com/kodate/shizuoka/result/mishima-city.html | 3 |
| H124 | マルワ 沼津 | https://www.maruwa8006.co.jp/kodate/shizuoka/result/numazu-city.html | 84 |
| H125 | R不動産 沼津 | https://www.r-fudousan5.com/kodate/shizuoka/result/numazu-city.html | 87（2か月前の値） |
| H127 | 鶴亀不動産 静岡県 | https://www.turukame-fudosan.com/kodate/shizuoka/result/ | 2 |

第1便に入っていない沼津を埋める。ページの中身は未取得なので、同じ形という見込みはURLの形だけが根拠。第1便の実際の取得結果を見てから承認を取る。
保留: H126 三陽住宅（H124・H125 と同じ詳細IDの例があり、市町別のURLが未確定）、H20 マルショウ（保存ページで物件0枚・未解明）、H09 不動産創研（純増0件）、H39・H100・H120（区分の違う一覧で、同じ処理で読めるかは未確認）。
