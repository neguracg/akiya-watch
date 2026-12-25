# 第2便の実物確認（2026-12-25 17:49 JST）
対象: H123/H124/H125/H127（第2便候補、R13-02逐次拡充）。第1便とは別の調査。URL追加・定期巡回・公開は未実施。第1便の結果を踏まえて投入判断する。

## 現物確認
本人の調査依頼に基づき、各ホストで robots.txt → サイトポリシー → 既知の一覧1頁を、通常HTTPS、AkiyaWatchResearch/1.0、転送なし、ホスト内3秒以上（指定があれば長い方）で取得。4ホストともrobots.txt・ポリシー・一覧HTTP200。該当robots群の禁止パターンを保守的に確認した。実行時のUA・Actions環境の条件は別途照合する。第2頁を取得していない。

| ID | 業者 | 一覧URL | 宣言件数（全種別） | 1頁カード | 売戸建住宅 | 新築売戸建住宅 | 次頁 |
|---|---|---|---:|---:|---:|---:|---|
| H123 | アスナロカン | https://www.asunarokan.com/kodate/shizuoka/result/mishima-city.html | 3 | 3 | 3 | 0 | なし（page=1自己） |
| H124 | マルワ | https://www.maruwa8006.co.jp/kodate/shizuoka/result/numazu-city.html | 82 | 30 | 12 | 18 | page=2リンクあり |
| H125 | R不動産 | https://www.r-fudousan5.com/kodate/shizuoka/result/numazu-city.html | 81 | 30 | 10 | 20 | page=2リンクあり |
| H127 | 鶴亀不動産 | https://www.turukame-fudosan.com/kodate/shizuoka/result/ | 2 | 2 | 2 | 0 | なし（page=1自己） |
| 合計（重複未控除） | | | 168 | 65 | 27 | 38 | |

全65カードに div.article-object、td.cell5 の種別、td.cell4、/kodate/detail- のリンクがあり、既存 kodate_result のDOM構造と整合する見込みを実物で確認（アダプタ全項目の独立試験・全頁取得・対象市町・純増は未確認）。H124/H125の実nextリンクは確認時のrobots判定で許容、未取得。H123/H127の1頁終了の宣言一致は確認。28候補等の古い検索表示の件数と混同しない。27は各サイトの「売戸建住宅」カードの合計で、住所・土地面積・価格・既存物件との重複・別荘地除外後の純増ではない。

## 利用条件
- https://www.asunarokan.com/sitepolicy/
- https://www.maruwa8006.co.jp/sitepolicy/
- https://www.r-fudousan5.com/sitepolicy/
- https://www.turukame-fudosan.com/sitepolicy/

4社の公式ポリシーをローカル実取得。営利目的利用の禁止、法令で許容される範囲を超える著作物の無断利用禁止を確認。自動収集関連の用語（スクレイピング、クローリング、自動取得等）は本文に見当たらないが、これだけで許可とは判断しない。現在の公開GitHub/Pagesの運用との適合を確認し、写真・説明文等の著作物の再配布は避け、必要最小限の事実・リンクの扱いを確認する。利用条件への適合・定期取得・公開の承認、実行時robots・ページ終端・Actions到達を満たすまで本番投入しない。拒否・遮断は迂回しない。

## 次
第1便の実際の巡回結果を待つ必要のない調査を先行。H123/H127は1頁終了、H124/H125はページング・相互重複の照合が必要。候補台帳は136件のまま。今回の作業は新規URL発見ではなく既知4件の実物精査である。
