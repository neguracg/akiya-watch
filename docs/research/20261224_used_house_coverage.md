# 中古戸建て収集網羅性の再点検・拡充案（2026-12-24）
調査記録・変更提案。URL追加・設定変更・本番反映の承認ではない。現行正本は docs/SPEC.md、urls.yaml、CLAUDE.md。対象は現行中古戸建て9市町（函南・伊豆の国・三島・沼津・清水・長泉・裾野・熱海・伊豆）。既決の伊東・御殿場・富士の追加除外は維持。土地・賃貸・campの既存機能は変更しない。本人の今回の指示は中古一戸建ての収集充実を優先すること。価格・面積の既定値変更は別途判断。

## 現状の根拠
- GitHub main ec32d2db（2026-12-24 12:31 JST）、Actions run 51489044901、Pages run 51501062664 成功。ローカル main b94f6c47 は fetch 後45コミット遅れ、未追跡 AGENTS.md あり。作業ツリーは変更していない。
- SOURCES.md の稼働対象144 URL: adapter 101、ハッシュ8、403=17、ERROR=10、404=1、500=1、未実行6。成功扱いは全件取得保証ではない。
- SUUMO中古戸建8検索URL=566抽出行、LIFULL中古戸建9URL中5完了=407抽出行、長泉・裾野・熱海・伊豆は未実行。12/24 Actionsは202を受けて300秒休止する動作を反復、全体80分上限付近で終了し残り6URLを未実行。制限回避は不可。
- reports/20261224.csv で種別中古戸建907行（camp等を含む）、判定適合133、不適合601、数値不明173。重複排除後のレポート行であり現行homeの表示件数ではない。土地330㎡以上254行、3000万円以下618行。現行home既定フィルタは330㎡以上・中古戸建3000万円以下。
- 11/10以降のコード・URL・SPECの変更なし。前回のLIFULL全ページ化を本番実測で再評価する。

## 第一段階の変更候補
下記はローカル PowerShell Invoke-WebRequest でHTTP 200を実測した（2026-12-24 JST）。初回時点ではWeb検索確認を実施していなかったため、後述の追補で公開一覧のWeb確認結果を区別する。現行urls.yamlに該当の一覧URLなし。既存ドメインを含む。HTTP200は巡回許諾、全ページ抽出、Actions上の成功、独自物件数を保証しない。robots.txt・利用条件・ページング・対象地域・重複差分を確認し、適合したものだけ承認案にする。ログイン必須・会員限定は取得しない。

| ID | 候補 | URL | HTTP | 備考 |
|---|---|---|---|---|
| H01 | ニフティ不動産 函南 | https://myhome.nifty.com/chuko-ikkodate/shizuoka/tagatagunkannamicho_ct/ | 200 | 横断型。at home由来掲載もある。正規の公開取得条件を確認 |
| H02 | Yahoo!不動産 函南 | https://realestate.yahoo.co.jp/used/house/search/05/22/22325/ | 200 | 横断型 |
| H03 | 家っち 中古一戸建て | https://www.snjhkk.com/list/1-9/0-7/ | 200 | 既存土地アダプタ流用可否確認、対象外地域を区分 |
| H04 | ハウスドゥ柿田川 新着一覧 | https://kakitagawa-housedo.com/new/list/ | 200 | 新着のみ。全件一覧の導線を調査するまで本採用しない |
| H05 | しずなび 函南中古住宅 | https://buy.s-est.co.jp/house/?area%5B%5D=tagatagun | 200 | 既存土地アダプタ流用可否確認 |
| H06 | U2JAPAN 三島中古戸建 | https://www.u2japan-mishima-k.com/mishimausedhouse/ | 200 | 公開物件のみ、既存土地アダプタ流用可否 |
| H07 | イーズ 戸建・テラスハウス | https://www.e-z.co.jp/sale/ez_sale_kodate.html | 200 | 既存土地・特徴一覧の補完 |
| H08 | 伊豆太陽ホーム 戸建て熱海 | https://www.izutaiyo.co.jp/kodateatami/ | 200 | おすすめ一覧のため全件導線・地域を別途確認 |
| H09 | 不動産創研 函南一戸建て | https://www.fudosansoken.jp/kodate/shizuoka/result/tagata_kannami-city.html | 200 | 既存全物件一覧と重複検証、新築混在 |
| H10 | スマイティ 伊豆の国 | https://sumaity.com/house/used/shizuoka/izunokuni/ | 200 | 横断型・検索本文に0件表記もあるため実在件数を精査 |

## 次工程の提案
1. 現行LIFULL未実行解消：他用途を飢餓させず、制限を尊重した実行時間・公平な順序を設計。単純な優先順位変更のみでは他用途に欠落が移るため不可。実行時間の延長はActions利用枠等を確認して判断。取得失敗時は前回の取得成功分を鮮度明示付きで表示する案を検討し、正常0件・失敗・部分取得・未実行を区別する。既存消滅・★・非表示の契約を維持。
2. 9市町×公開ポータル・地場業者・個人直・公的空き家バンクのマトリクスを作る。自治体・宅建/全日会員名簿・現物掲載元・検索から地場業者を特定。候補、利用条件、対象市町、全件数、抽出件数、追加ユニーク件数、未確認理由を記録。URLを推測生成しない。
3. 未取得のアットホーム・ハトマーク・スマイミー等は正規の公開経路を調査。制限・robots・利用規約を尊重、ブロック回避なし。
4. 全ページ照合、価格/所在地/土地・建物面積等、種別分類、保守的重複排除の確認。現行既定絞り込みはユーザー判断まで維持。全件収集を優先し、物件条件はクライアント側で変更可能にする。
5. 完了基準：対象マトリクスの未確認を解消し、巡回可能な全ソースで公開一覧との件数差を説明、未実行ゼロ、取得不能は明示、外部検索による独立サンプル照合で未知物件・未知ソースを検査。非公開流通は対象外。「ほぼ全部」は検証範囲と限界を添える。
6. URL追加・修正・削除はプロジェクトCLAUDE.mdの(a)IWR実測・(b)Web確認・本人明示承認を経る。今回の候補は未承認。新標準に従いCC設計→外部RV→実装・独立試験・回帰。既存の土地・camp・賃貸・本番承認境界を維持。

## 12/24 23:26以降の追加調査（第2波）
H01〜H10のWeb検索再確認：H01/H02/H03/H04/H06/H07/H10は指定URLで公開物件一覧または新着一覧を確認。H05/H08/H09は指定URLのWeb取得不能、IWR 200のみであり未確認。H08はH21の別導線を確認。H03の会員限定行は取得対象外、H06にも会員限定あり。掲載件数はWeb取得時点の画面値であり現在のユニーク中古戸建件数ではない。H11〜H31は実際のWeb検索結果の公開URL、H11〜H24はIWR 200確認済み。H25〜H29はIWR 200、H30〜H31はIWR 404（Web検索表示と実測不一致のため保留）。サイトの利用条件・robots・ページング・収集品質・追加ユニーク件数・明示承認は未了。

| ID | 候補 | 公開URL（Web確認済） | 地域 | IWR | 現行マスタとの照合 | 注意 |
|---|---|---|---|---|---|---|
| H11 | めぐみ不動産 | https://www.megumi-estate.jp/chukokodate | 沼津・三島・清水・長泉・裾野 | 200 | 新規ドメイン | 中古戸建カテゴリ。会員限定除外、全件導線確認 |
| H12 | さくら不動産 | https://www.sakura-re.com/ | 三島・沼津・函南・伊豆の国・裾野・清水・長泉 | 200 | 新規ドメイン | トップに売戸建あり、全件一覧特定要 |
| H13 | あおば／イエステーション沼津 | https://realestate.aoba-numazu.com/contents/search_result?type%5B%5D=2 | 沼津・三島など | 200 | 新規ドメイン | 戸建一覧18件表示、新築混在確認 |
| H14 | マツキ不動産 | https://m5125.com/house.html | 対象9市町のうち長泉以外の8市町が一覧導線に明示 | 200 | 新規ドメイン | 戸建一覧、地域別リンクあり |
| H15 | 家っち 函南 | https://www.snjhkk.com/list/1-4-9/0-208-7/ | 函南 | 200 | 既存/保留ドメイン | H03の市町別導線、公開物件のみ |
| H16 | リアルター（リアルタ） | https://www.rialta.co.jp/sale/sale_kodate.html | 熱海ほか | 200 | 新規ドメイン | 戸建・テラスハウス一覧、地域絞り込み要 |
| H17 | 三栄ホーム | https://saneihome-k.co.jp/?sanei=buy | 函南・三島・伊豆周辺 | 200 | 新規ドメイン | 売買一覧、地場物件が実際に掲載 |
| H18 | ワンストップ | https://www.one-s-top.co.jp/sales/house?areas=atami | 熱海ほか | 200 | 新規ドメイン | 103/155件と表示、伊東の混在を確認したため地域判定必須 |
| H19 | 尾崎ランド | https://www.ozakiland.co.jp/sp-kodate/shizuoka/result/atami-city.html | 熱海 | 200 | 新規ドメイン | 57件表示、過去camp除外判断を中古戸建用途では別評価 |
| H20 | マルショウ不動産 | https://www.marushou.jp/kodate/shizuoka/result/izunokuni-city.html | 伊豆の国 | 200 | 新規ドメイン | 40件表示、新築混在 |
| H21 | 伊豆太陽ホーム 熱海売買一覧 | https://www.izutaiyo.co.jp/atami/ | 熱海 | 200 | 新規ドメイン | H08の別導線、土地・店舗混在 |
| H22 | サンクス不動産 | https://www.thanks-estate.com/baibai/list/?city_cd=22205&kensu=20&page=1&sort_mode=3 | 熱海 | 200 | 新規ドメイン | 642件表示は全売買種別、戸建専用条件特定要 |
| H23 | ルーム・アシスト | https://www.room-assist.co.jp/kodate/shizuoka/result/izunokuni-city.html | 伊豆の国（三島の業者） | 200 | 新規ドメイン | 39件表示、新築混在、同一配信基盤の重複確認 |
| H24 | 韮山不動産取引所 | https://www.nirafu.co.jp/kodate/shizuoka/result/izunokuni-city.html | 伊豆の国 | 200 | 新規ドメイン | 7件表示、地場業者 |
| H25 | センチュリー21 沼津 | https://www.century21.jp/kodate/shizuoka/a_22203 | 沼津 | 200 | 新規ドメイン | 公開一覧、新築混在・市町展開候補 |
| H26 | ハウスドゥ 沼津原 | https://numazuhara-housedo.com/ | 沼津 | 200 | 新規ドメイン | トップ、全件中古戸建導線確認要 |
| H27 | ハウスドゥ 沼津香貫 三島 | https://numazukanuki-housedo.com/city/%E9%9D%99%E5%B2%A1%E7%9C%8C%E4%B8%89%E5%B3%B6%E5%B8%82/list/ | 三島 | 200 | 新規ドメイン | 全種別の一覧、戸建分離要 |
| H28 | ハウスドゥ.com 沼津 | https://www.housedo.com/used_ikkodate/%E6%B2%BC%E6%B4%A5%E5%B8%82/list | 沼津 | 200 | 既存/保留ドメイン | 既存camp用別URLが403だった。正規の取得可否を再確認、迂回不可 |
| H29 | ココネスト・スルガ | https://www.suruga-coconest.jp/kodate/shizuoka/result/susono-city.html?page=1 | 裾野 | 200 | 新規ドメイン | 41件表示、新築混在 |
| H30 | 東名地産 おすすめ売買 | https://www.tomeichisan.co.jp/osusume_b/ | 裾野 | 404（保留） | 既存/保留ドメイン | 旧保留先の新しい公開導線、全件ではない |
| H31 | 東名地産 新着売買 | https://www.tomeichisan.co.jp/new_b/ | 裾野 | 404（保留） | 既存/保留ドメイン | H30と同一業者、新着のみ補完 |

### 網羅性調査の次の入口
- 静岡県宅地建物取引業協会会員検索 https://www.shizuoka-takken.or.jp/search/ （Webで地域検索の存在確認、IWR 200）を9市町で利用し、地場業者の母集団を作る。事務所所在地と取扱地域を区別。公開物件ページの有無、売買種別、重複、取得可能性を追跡。全日会員名簿・自治体空き家情報・ポータルの掲載会社一覧で補完。
- 横断ポータルはニフティ、Yahoo!、スマイティ、センチュリー21、ハウスドゥ等の市町別公開一覧を展開。正規の公開リンクで特定し、Web・IWR実測と利用条件を記録する。会員限定やブロックを回避しない。
- 旧見送りの尾崎ランド、東名地産は今回の中古戸建用途と旧camp用途を分けて評価。既存の対象地域や取得制限は維持。

### CCへの着手状況
本人の新規起動・並行候補調査指示に基づき、2026-12-24 23:26以降、通常のCLI背景起動をOpus Mediumで1回試行。対象cwdのWorkspace not trustedでexit 1、受領・新規セッション未成立。信頼設定を無断変更せず、本人確認待ち。CC指示の要旨は本書の次工程1・2（LIFULL漏れ解消、全ページ検証、既存アダプタ再利用・設計、外部RV、独立試験、回帰）。現行のURL承認関門を維持する。

## 12/24 23:36以降の追加調査（第3波）
本人がフォルダ信頼承認後に新規起動を再指示。CC起動成功（CLI exit0、412fbb2d-66a8-4cab-83a0-5c2955792b95、初回本文SHA256 63ccc86ebcf9b7ac49e412744f842b8eee32911a20263be698ebc042a6c338cf 一致、RC接続、Opus 5.6実ログ、Medium指定、稼働中）。本人の信頼承認用idleセッションは操作していない。CCは独立worktreeを作成し作業中。製品実装・外部RV・URL承認は未完。
H32〜H47の16候補はWeb検索の実ページで用途と掲載内容を確認し、IWR実測15件200、1件503。掲載数は検索結果の表示値（取得時点に依存）、中古戸建のみの数とは限らない。候補累計47URL、44件200、2件404、1件503。HTTP成功のみで採用・抽出成功としない。H47は自治体の補完経路。

| ID | 候補 | 公開URL（Web確認済） | 地域 | IWR | 照合 | 注意 |
|---|---|---|---|---|---|---|
| H32 | やつぼホーム | https://yatubohome.com/ | 東部広域 | 503・保留 | 新規ドメイン | 売買取扱をWeb確認、全件一覧・再測要 |
| H33 | ベリー不動産 裾野 | https://www.very-e.jp/kodate/shizuoka/result/susono-city.html | 裾野 | 200 | 新規ドメイン | 新築中古混合25件、汎用テンプレート |
| H34 | 庭彦 | https://www.niwahiko-baikyaku.jp/bknlist/ | 沼津・裾野・清水等 | 200 | 新規ドメイン | 全売買42件、2頁以上、地場独自物件を検証 |
| H35 | オフィスクボタ | https://www.office-kubota.jp/kodate/shizuoka/result/susono-city.html | 裾野・沼津周辺 | 200 | 新規ドメイン | 新築中古43件、複数頁 |
| H36 | 伊豆太陽ホーム 伊豆の国 | https://www.izutaiyo.co.jp/izunokuni/ | 伊豆の国 | 200 | 既出候補ドメイン | 全種別33件、中古戸建あり、H08/H21の同社 |
| H37 | ルーム・アシスト 三島 | https://www.room-assist.co.jp/kodate/shizuoka/result/mishima-city.html | 三島 | 200 | 既出候補ドメイン | 新築中古35件、H23の市町展開 |
| H38 | 不動産Style | https://www.fudousanstyle.jp/kodate/shizuoka/result/mishima-city.html?page=1 | 三島・函南等 | 200 | 新規ドメイン | 三島36件、新築混在 |
| H39 | ベリー不動産 三島 | https://www.very-e.jp/sp-chuko-jutaku/shizuoka/result/mishima-city.html | 三島 | 200 | 新規ドメイン | 中古住宅・マンション5件、H33同社 |
| H40 | センチュリー21 長泉中古専用 | https://www.century21.jp/usedkodate/shizuoka/a_22342 | 長泉 | 200 | 既出候補ドメイン | 中古専用2件、H25市町展開時は中古専用を優先 |
| H41 | スマイティ 三島 | https://sumaity.com/house/used/shizuoka/mishima/ | 三島 | 200 | 既出候補ドメイン | 中古専用、H10市町展開 |
| H42 | ハウスドゥ沼津原 函南中古専用 | https://numazuhara-housedo.com/type/used_ikkodate/city/%E9%9D%99%E5%B2%A1%E7%9C%8C%E7%94%B0%E6%96%B9%E9%83%A1%E5%87%BD%E5%8D%97%E7%94%BA/list/ | 函南 | 200 | 既出候補ドメイン | 中古専用、H26具体化 |
| H43 | 伊豆太陽ホーム 函南 | https://www.izutaiyo.co.jp/kannami/ | 函南 | 200 | 既出候補ドメイン | 全種別、塚本など定住用戸建も掲載 |
| H44 | ルーム・アシスト 清水 | https://www.room-assist.co.jp/kodate/shizuoka/result/sunto_shimizu-city.html | 清水 | 200 | 既出候補ドメイン | 新築中古31件、H23市町展開 |
| H45 | ホームパートナーズ | https://www.homepartners-shizuoka.co.jp/kodate/shizuoka/result/sunto_shimizu-city.html | 清水・三島周辺 | 200 | 新規ドメイン | 新築中古38件、同型サイトの重複に注意 |
| H46 | 伊豆恋人の里不動産 | https://izukoi2103.com/sale.html | 伊豆市等 | 200 | 新規ドメイン | 独自の中古・古家掲載、土地等混在、対象市町確認 |
| H47 | いずぐらし（伊豆市） | https://iju.city.izu.shizuoka.jp/query1.html?c1=2 | 伊豆市 | 200 | 新規ドメイン | 自治体の移住・定住売買情報、戸建の有無・更新・種別確認 |

### 地場業者の母集団形成の追加根拠
- 静岡県宅建協会の会員検索（https://www.shizuoka-takken.or.jp/search/）は地域・地区・住所による絞り込みを公式フォームで確認。全日本不動産協会の会員検索（https://www.zennichi.or.jp/member_search/）も併用し、片方の非加盟業者を補う。静岡県内の全日検索結果には863件表示があるが、対象9市町の件数ではない。9市町全件の抽出・照合は未完。
- 公開名簿は商号・事務所市町・公開サイト有無に限り調査し、個人名・電話・メール等の不要な情報は公開リポジトリへ収録しない。
- 同型の地場業者サイトが複数あり、既存/新規パーサ共通化と実際の掲載集合差分の評価が有効。重複多い場合も独自掲載がないと断定しない。

## 12/24 23:40以降の追加調査（第4波）
H48〜H63：公式サイトの市町別公開検索結果および公式HTMLの近隣リンクから16の新規URLを特定。推測生成なし。全16件をローカルInvoke-WebRequestでHTTP 200実測。現行urls.yamlとH01〜H47のURL完全一致は0。掲載件数は確認時点の画面値であり取得可能数・純増ではない。H25は中古専用H50を優先評価する（両方の採用はしない）。候補累計63URL、HTTP 200=60、404=2、503=1。robots、利用条件、全ページの実抽出・追加ユニーク件数、本人明示承認は未了。

| ID | 候補 | URL | 市町 | IWR | 根拠・注意 |
|---|---|---|---|---|---|
| H48 | センチュリー21 | https://www.century21.jp/usedkodate/shizuoka/a_22225 | 伊豆の国市 | 200 | 公開一覧・7件表示 |
| H49 | センチュリー21 | https://www.century21.jp/usedkodate/shizuoka/a_22325 | 函南町 | 200 | 公式近隣リンク・別page=1一覧で11件 |
| H50 | センチュリー21 | https://www.century21.jp/usedkodate/shizuoka/a_22203 | 沼津市 | 200 | H25の中古専用導線 |
| H51 | センチュリー21 | https://www.century21.jp/usedkodate/shizuoka/a_22205 | 熱海市 | 200 | 公式近隣リンク |
| H52 | センチュリー21 | https://www.century21.jp/usedkodate/shizuoka/a_22206 | 三島市 | 200 | 公式近隣リンク |
| H53 | センチュリー21 | https://www.century21.jp/usedkodate/shizuoka/a_22220 | 裾野市 | 200 | 公式近隣リンク |
| H54 | センチュリー21 | https://www.century21.jp/usedkodate/shizuoka/a_22341 | 清水町 | 200 | 公式近隣リンク |
| H55 | Yahoo!不動産 | https://realestate.yahoo.co.jp/used/house/search/05/22/22206/ | 三島市 | 200 | 公開一覧 |
| H56 | Yahoo!不動産 | https://realestate.yahoo.co.jp/used/house/search/05/22/22203/ | 沼津市 | 200 | 公開一覧 |
| H57 | Yahoo!不動産 | https://realestate.yahoo.co.jp/used/house/search/05/22/22225/ | 伊豆の国市 | 200 | 公開一覧 |
| H58 | Yahoo!不動産 | https://realestate.yahoo.co.jp/used/house/search/05/22/22220/ | 裾野市 | 200 | 公開一覧 |
| H59 | Yahoo!不動産 | https://realestate.yahoo.co.jp/used/house/search/05/22/22205/ | 熱海市 | 200 | 公開一覧 |
| H60 | Yahoo!不動産 | https://realestate.yahoo.co.jp/used/house/search/05/22/22222/ | 伊豆市 | 200 | 公開一覧 |
| H61 | ニフティ不動産 | https://myhome.nifty.com/chuko-ikkodate/shizuoka/izushi_ct/ | 伊豆市 | 200 | 107件・40件/頁・3頁、at home提供行を確認 |
| H62 | ニフティ不動産 | https://myhome.nifty.com/chuko-ikkodate/shizuoka/susonoshi_ct/ | 裾野市 | 200 | 公式近隣リンク |
| H63 | ニフティ不動産 | https://myhome.nifty.com/chuko-ikkodate/shizuoka/izunokunishi_ct/ | 伊豆の国市 | 200 | 公式近隣リンク |

### 市町別展開の確認マトリクス（候補ID。自動取得成功ではない）
| 市町 | ニフティ | Yahoo! | センチュリー21中古専用 |
|---|---|---|---|
| 函南 | H01 | H02 | H49 |
| 伊豆の国 | H63 | H57 | H48 |
| 三島 | 未特定 | H55 | H52 |
| 沼津 | 未特定 | H56 | H50 |
| 清水 | 未特定 | 未特定 | H54 |
| 長泉 | 未特定 | 未特定 | H40 |
| 裾野 | H62 | H58 | H53 |
| 熱海 | 未特定 | H59 | H51 |
| 伊豆 | H61 | H60 | 未特定 |
根拠となる公式導線： https://www.century21.jp/usedkodate/shizuoka/a_22225 、 https://myhome.nifty.com/chuko-ikkodate/shizuoka/izushi_ct/ 、 https://realestate.yahoo.co.jp/used/house/05/22/city/ 。未特定は0件とは異なる。市町別の検索一覧・登録可能性を引き続き確認する。

### 地場事業所の母集団：宅建協会9市町全ページ取得
公式 https://www.shizuoka-takken.or.jp/search/ の地域検索フォーム（area_cd、MODE、page、sortの実HTML/JSに基づく正規検索）を使用。robots.txtは404で取得できなかった。14ページを2秒間隔で取得し、各ページの表示範囲・行数・市町別総件数の連続性を照合した。2026-12-24 JST。

| 市町 | 名簿事業所数 | HPリンク有り |
|---|---:|---:|
| 函南 |20|16|
| 伊豆の国 |21|20|
| 三島 |117|108|
| 沼津 |188|174|
| 清水 |31|30|
| 長泉 |28|26|
| 裾野 |26|26|
| 熱海 |35|30|
| 伊豆 |14|11|
| 合計 |480|441|

全480行の商号・事務所市町・公開HPリンク・出典・未調査状態を [別紙CSV](20261224_takken_roster.csv) に保存。コミット cc93a9da7846b0b80f708a3faf5e855dba29d43e、SHA256 2b042410f9775e763d05f6bbfb1e2fbda868eb898a96be3e32f6f71b07967eb7、保存後バイト一致。代表者欄・電話/FAX・所在地番地などは収録せず。441リンク中429完全一致URL、283ホスト。ホストにはハトマーク等共通サイトも含むため独自業者数ではない。480事業所はこの協会の掲載範囲のみ。全日会員名簿との突合は未完。各事業所の中古戸建公開一覧の有無を調査し、建設・賃貸専業・既存登録等を分類する。候補URL台帳とは役割を分け、母集団のHPリンクを巡回マスタにそのまま投入しない。

## 12/25 01:08以降の追加調査（第5波）
大手3ポータルの静岡県公式市町別検索導線から残り8件を実リンクで確認し、全件ローカルInvoke-WebRequestで200実測。H64〜H71は既存候補・urls.yamlとの完全一致なし。累計71候補URL（68件200、2件404、1件503）。これで3ポータル×9市町の27セル全ての候補URLを特定。採用・利用許諾・全ページ抽出・Actions到達・純増件数・本人承認は未完。転載・自動取得の許可を確認するまで実運用へ追加しない。

| ID | サイト | 市町 | URL | IWR |
|---|---|---|---|---|
| H64 | ニフティ不動産 | 沼津 | https://myhome.nifty.com/chuko-ikkodate/shizuoka/numazushi_ct/ | 200 |
| H65 | ニフティ不動産 | 熱海 | https://myhome.nifty.com/chuko-ikkodate/shizuoka/atamishi_ct/ | 200 |
| H66 | ニフティ不動産 | 三島 | https://myhome.nifty.com/chuko-ikkodate/shizuoka/mishimashi_ct/ | 200 |
| H67 | ニフティ不動産 | 清水 | https://myhome.nifty.com/chuko-ikkodate/shizuoka/suntogunshimizucho_ct/ | 200 |
| H68 | ニフティ不動産 | 長泉 | https://myhome.nifty.com/chuko-ikkodate/shizuoka/suntogunnagaizumicho_ct/ | 200 |
| H69 | Yahoo!不動産 | 清水 | https://realestate.yahoo.co.jp/used/house/search/05/22/22341/ | 200 |
| H70 | Yahoo!不動産 | 長泉 | https://realestate.yahoo.co.jp/used/house/search/05/22/22342/ | 200 |
| H71 | センチュリー21 | 伊豆 | https://www.century21.jp/usedkodate/shizuoka/a_22222 | 200 |

### 更新後の候補URLマトリクス（取得成功の保証ではない）
| 市町 | ニフティ | Yahoo! | センチュリー21中古専用 |
|---|---|---|---|
| 函南 | H01 | H02 | H49 |
| 伊豆の国 | H63 | H57 | H48 |
| 三島 | H66 | H55 | H52 |
| 沼津 | H64 | H56 | H50 |
| 清水 | H67 | H69 | H54 |
| 長泉 | H68 | H70 | H40 |
| 裾野 | H62 | H58 | H53 |
| 熱海 | H65 | H59 | H51 |
| 伊豆 | H61 | H60 | H71 |
根拠: https://myhome.nifty.com/chuko-ikkodate/shizuoka/ （12/19表示、9市町の物件数は合計1286件、県一覧の公称重複統合後件数。現時点の件数や他サイトからの純増とは異なる）、 https://realestate.yahoo.co.jp/used/house/05/22/city/ 、 https://www.century21.jp/usedkodate/shizuoka/sch_city 。ニフティはSUUMO・LIFULL・Yahoo!・at home等の複数の提供元を表示。掲載元の転載許可をニフティの公開ページだけで推定しない。

## 12/25 01:45以降 第6波：母集団の反証・芋づる・直接販売経路

調査範囲は既決9市町（函南、伊豆の国、三島、沼津、清水、長泉、裾野、熱海、伊豆）の中古戸建・古家付き・別荘。業者所在地は区域外でも対象物件があれば調査する。価格・面積はUIの選択条件、収集ハード除外ではない。現行承認関門を変更しない。

### 1. 業者名簿の交差監査（12/25 JST）

- 全日本不動産協会公式 https://www.zennichi.or.jp/member_search/ の実フォームから9市町を検索。合計表示123件と収集123行を照合。ページ送りの href の HTML 解釈問題・重複ページを確認して、生の正規リンクを同じ意味でURLエンコードし、全ページを完了。個人名・住所番地・電話等は収録しない。
- [全日名簿CSV](20261225_zennichi_roster.csv) 123行、commit e959e0cd4abb97649c08e62d8ae8e90b0a8d2990、SHA256 ad1c8778804d71ddbc3106725f69dc8a8ba48de4b6d5a5bc62ff14838013ba02。
- [2協会603名簿行の一次照合CSV](20261225_roster_coverage_audit.csv) commit 5f87112e8c651561530457469971f4e3e6b313ac、SHA256 fc544cf9d7eac27d34b9a5fc829dcf9174c53b9557863602a9d061965903f587。両ファイルとも保存後バイト一致。市町＋商号のNFKC・法人格・空白正規化による2名簿完全一致0。法人の一意数や全免許業者数と解釈しない。
- 基準は現行urls.yaml（稼働・停止候補を含む）およびH01〜H71のURLホストからwww.のみ正規化した一致。実際の掲載・取扱・監視可否ではない。新候補H72以降追加前の基準で固定。

| 市町 | 宅建協会 | 全日 | 名簿行合計 | 既知ホスト | 未照合独自HP | 団体紹介ページ | HPリンクなし・未抽出 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 函南 |20|5|25|1|11|4|9|
| 伊豆の国 |21|4|25|1|15|5|4|
| 三島 |117|27|144|6|66|39|33|
| 沼津 |188|47|235|5|122|51|57|
| 清水 |31|8|39|0|22|8|9|
| 長泉 |28|6|34|3|14|9|8|
| 裾野 |26|5|31|1|17|9|4|
| 熱海 |35|18|53|5|20|7|21|
| 伊豆 |14|3|17|2|7|2|6|
| 合計 |480|123|603|24|294|134|151|

独自HP未照合294行・272ホスト（www.正規化）。全日リンク抽出11件、未登録または未抽出112件。未照合＝未監視確定でも中古戸建取扱確定でもない。国交省の免許検索 https://etsuran2.mlit.go.jp/TAKKEN/takkenKensaku.do は別の照合原典だが、9市町全免許業者の抽出・比較は未実施。名簿の飽和ではない。

### 2. 芋づる探索結果と追加URL

既存71候補と現行urls.yamlへのURL完全一致なし。下表20件のWeb公開導線確認およびローカルIWR実測（12/25 01:59〜02:00）を実施。HTTP200=18（うちトップ転送1）、403=2。200を巡回可・許諾済・有効在庫・抽出成功とみなさない。H72〜H91累計91候補、HTTP200=86（転送含む）、404=2、503=1、403=2。下位一覧、トップ、準備中を独立した物件供給源として加算しない。

| ID | サイト | URL | 対象地域 | IWR | 判定根拠・注意 |
|---|---|---|---|---|---|
| H72 | 南箱根ダイヤランド | https://dialand.life/list | 函南 | 200 | 管理地の直接販売一覧・土地含む70件表示。最優先 |
| H73 | ナベティブライフ | https://nabetivelife.jp/property_information/ | 函南・伊豆の国 | 200（転送） | 最終URLは https://nabetivelife.jp/ 。現行一覧の再特定まで保留 |
| H74 | 伊豆天城リゾート | https://amagi-resort.jp/used/used_vintage_selection | 伊豆 | 200 | 別荘地運営側の中古別荘一覧。最優先 |
| H75 | アップタウン伊豆 | https://www.uptown-izu.com/listbyqsearch/qkodate | 熱海・南箱根等 | 200 | 公開戸建検索一覧。市町判定要 |
| H76 | エンゼル不動産 熱海 | https://www.angel-f.com/atami/besso | 熱海・南箱根等 | 200 | 広域別荘戸建一覧。下位H90等と包含関係検証 |
| H77 | ロイヤルリゾート 熱海 | https://www.royal-resort.co.jp/atami/estate_list_atami/sell/ | 熱海・南箱根等 | 200 | 全種別広域一覧。戸建・地域分離。下位H89/H91との二重取得回避 |
| H78 | あおばリゾート 伊豆市 | https://www.aoba-resort.com/area-b2/bknarea-ao22222/ | 伊豆 | 200 | 区域外に拠点を置く仲介業者の対象市内物件。検索結果16戸は旧クロール値 |
| H79 | アキタ | https://www.akita-fudousan.net/sp-kyojuuyou/ | 伊豆の国・三島等 | 200 | 居住用全種別。中古戸建抽出要 |
| H80 | アースホーム | https://www.earthhome.co.jp/search.php?param%5Bproperty_type%5D=1 | 熱海・南箱根等 | 200 | 戸建系検索、成約済混在注意 |
| H81 | カチタス 沼津店 | https://katitas.jp/buyers_search/shop/2952 | 東部広域 | 200 | 買取再販会社の自社販売。店舗範囲と市町選別 |
| H82 | さくらパートナーズ 売買 | https://www.ito-fudosan.jp/sale_feature/result/100417 | 伊豆の国・伊豆等 | 200 | 賃貸サイトの売買リンクを追跡。区域外仲介の対象市内物件を確認 |
| H83 | スムストック | https://sumstock.jp/search/shizuoka/ | 県全域 | 200 | 住宅メーカー系既存住宅流通。対象市町に限定 |
| H84 | リプライス | https://reprice.co.jp/search/index.cgi?pref_cd=22 | 県全域 | 200 | 買取再販。在庫全種別・対象市町と掲載状態確認 |
| H85 | 大和ハウス Livness | https://www.daiwahouse.co.jp/stock/kounyu/shizuoka | 県全域 | 403 | 公式Webでは伊豆の国等の住宅表示。ローカル拒否、保留・迂回不可 |
| H86 | イエルモ 伊豆の国 | https://ierumo.com/sell-area/izunokunishi/ | 伊豆の国 | 200 | 個人間譲渡経路。募集記事・広告と現物販売を区別。実在庫件数未確定 |
| H87 | 伊豆富士見ニュータウン 公式 | https://izu-fujimi-newtown.com/ | 伊豆の国 | 403 | 管理会社。Web原文で中古別荘欄は準備中。新着導線候補のみ。ローカル拒否・保留 |
| H88 | リゾートライフ | https://www.resort-life.co.jp/ | 函南等 | 200 | 区域外の仲介。トップページ、対象市内物件の存在をWeb確認、全一覧再特定要 |
| H89 | ロイヤルリゾート 多賀網代戸建 | https://www.royal-resort.co.jp/atami/estate_list_atami/sell/?area=16&kind_code=2 | 熱海 | 200 | 戸建絞込。H77の部分集合候補 |
| H90 | エンゼル不動産 南箱根戸建 | https://www.angel-f.com/minami-hakone/besso | 函南・伊豆の国等 | 200 | 対象区域別戸建一覧。H76との重複確認 |
| H91 | ロイヤルリゾート その他熱海戸建 | https://www.royal-resort.co.jp/atami/estate_list_atami/sell/?area=15&direction=asc&kind_code=2 | 熱海・南箱根等 | 200 | 戸建絞込。H77の部分集合候補 |

### 3. 反証と次回の評価単位

- 別荘地名→管理主体→売買一覧：ダイヤランド70件表示（土地を含む）、天城高原の管理主体の中古一覧。富士見ニュータウンは管理会社サイトの中古欄が準備中であり、販売会社一覧と区別。原典 https://nippon-themepark.co.jp/service/villa_business/index.html → https://izu-fujimi-newtown.com/ 。親会社・管理会社・別荘地名で芋づるする。
- 区域外業者：あおばリゾートの伊豆市一覧、さくらパートナーズの伊豆の国市韮山多田の販売を確認。所在地が対象外という理由で業者を除外すると漏れる。
- 同一住宅の重複反証例：エンゼル https://www.angel-f.com/atami/besso/5820.html とさくらパートナーズ https://www.ito-fudosan.jp/ の富士見周辺の790万円・土地333㎡・建物110.02㎡の掲載は同一物件の強い候補。住所・建物・写真等照合前に確定しない。サイト数・表示件数を純増としない。既存収集物件との全件突合は未実施。
- 売主直接の流通：買取再販カチタス・リプライス、住宅メーカー系スムストック・Livness、個人間譲渡イエルモ。一般仲介ポータルの網羅を仮定せず別経路として評価。個人間サイトの広告のみ・譲渡済みは除く。
- 残作業の固定台帳：未照合272ホストを公開売買一覧あり／賃貸専業／建設・管理のみ／休止／不明に分類。団体紹介134行は公式リンクや商号で追い、HPリンクなし151行も商号検索する。重複を除き、対象物件の実在、全ページ範囲、robots・規約、取得可否、純増ユニーク数を確認。所在地外の仲介、別荘地単位の販売、自治体・空き家・競売等の一次経路は別母集団で確認。非公開REINS・未公開売主物件等は一般公開検索だけでは網羅保証不能。取得制限を回避しない。
- 芋づるMCP作業領域 topic=akiya-coverage-20261225（原典保存・リンク追跡）。この波の調査は母集団特定と20URLの実測まで。全603行の個別分類・利用条件・物件単位照合・独立した飽和判定は未完。外部有料ツールは課金承認なく起動しない。URLマスタ・本番・CC実装は変更なし。

## 第7波 12/25 02:35：別荘地除外要件に伴う一般住宅優先・公式自治体経路

- 対象：SPEC §13 R13-01〜04、D1/D4。別荘地販売専門を住宅探索で優先しない。既存候補や名簿は削除しない。
- M2（空き家バンク403）: 県協会運営の公式 https://akiya-bank.shizuoka.fudohsan.jp/html/site100.html は協会の移住定住推奨物件と自治体登録物件を集約。Web公開検索では物件が存在するが、403を迂回して取得しない。県版から別の公式サイトへの移行が成立したとは確認していない。函南町公式 https://www.town.kannami.shizuoka.jp/kurashi_tetsuzuki/sumai/2303.html は県版と全国版を紹介（検索結果確認、本文取得不可）。裾野市公式 https://www.city.susono.shizuoka.jp/soshiki/6/1/5/vacant_house/16743.html は市直営バンクなし・協会2系統を紹介。熱海市公式 https://www.city.atami.lg.jp/kurashi/sumai/1005144/1004788.html と伊豆の国市公式 https://www.city.izunokuni.shizuoka.jp/tiiki/akiya.html も県版を紹介。清水町 https://www.town.shimizu.shizuoka.jp/toshi/toshi00191.html は「ふじのくに空き家バンク」の新規登録受付が2025-03-31で終了と記載（県協会版と別制度）。伊豆市・長泉町は公式直接一覧を確認した。他市の直営一覧の有無・利用条件・完全性は未確認。
- 地場業者の調査: 室内不動産 https://www.murouchi.co.jp/ は売戸建・売土地がアットホーム外部リンク（独立した自社一覧は未確認）。アシスト伊豆は https://iqrafudosan.com/companies/9539 にat home掲載の説明あり（第三者情報、自社一覧未確認）。寺山居住は外部ポータルに売土地の実掲載を確認 https://kaitochi.chintaistyle.jp/result/detail_322000687591.html （自社一覧未確認）。南箱根ダイヤランド販売ページH72の運営はパスコ不動産販売と公式会社概要で確認 https://dialand.life/company_overview 。管理会社と販売会社を同一視しない。

| ID | サイト | URL | 対象地域 | IWR | 判定根拠・注意 |
|---|---|---|---|---|---|
| H92 | アーキ・サポートプラン住宅 | https://archi-support.com/kodate/ | 函南・三島・伊豆の国・伊豆・長泉・清水 | 200 | 中古戸建・他住宅混在、公開導線と実カード確認 |
| H93 | アーキ・サポートプラン土地 | https://archi-support.com/tochi/ | 東部 | 200 | 更地・古家付きの区別要 |
| H94 | フィールズ・コーポレーション戸建 | https://www.fields-cp.jp/kodate/ | 東部 | 200 | 公式検索リンク確認、Web本文取得不可。実カード未確認 |
| H95 | フィールズ・コーポレーション土地 | https://www.fields-cp.jp/uri-tochi/ | 東部 | 200 | 公式検索リンク確認、Web本文取得不可。実カード未確認 |
| H96 | 長泉町公式空き家等情報バンク | https://www.town.nagaizumi.lg.jp/moving/3/10122.html | 長泉 | 200 | 自治体の物件情報ページ。最新掲載件数未確認 |
| H97 | 伊豆市公式いずぐらし 空き家バンク | https://iju.city.izu.shizuoka.jp/akiya.html | 伊豆 | 200 | 市直営一覧・公開本文に売買表示。H47との包含関係確認 |
| H98 | 日新ホーム 伊豆市物件 | https://nissin-home.com/amagi_menu.html | 伊豆 | 200 | 土地・住宅等混在。地域内一般住宅の独立経路候補 |
| H99 | 日新ホーム パサディナタウン | https://nissin-home.com/pasa_menu.html | 函南・三島 | 200 | 住宅地の一覧、既存NGと整合。H98と対象別 |
| H100 | ルーム・アシスト 伊豆の国売買 | https://www.room-assist.co.jp/sp-baibaibukken/shizuoka/result/izunokuni-city.html | 伊豆の国 | 200 | 80件中1〜30件表示の検索結果を確認。H23と部分重複、新築・土地混在 |

上記9URLのローカルIWRは全200（2026-12-25 02:35:21終了）。URL完全一致がある場合は既存候補として再確認のみ。全頁・robots・利用条件・純増・Actions実行は未確認。候補追加のみ、正式URLマスタは不変。

## 第8波 12/25 02:45：伊豆市・伊豆の国市の地場事業者

| ID | サイト | URL | 対象地域 | IWR | 判定根拠・注意 |
|---|---|---|---|---|---|
| H101 | AMSTEC 戸建 | https://amstec.co.jp/search.php?param%5Bproperty_type%5D=1 | 伊豆・函南・伊豆の国等 | 200 | 公式一覧。対象外市町・商談中・事業用混在、物件単位分類要。Web表示総数41件（純増ではない） |
| H102 | AMSTEC 土地 | https://amstec.co.jp/search.php?param%5Bproperty_type%5D=3 | 伊豆・伊豆の国等 | 200 | 公式一覧。一般土地、農地、別荘地外も掲載 |
| H103 | AMSTEC 伊豆市戸建 | https://amstec.co.jp/search.php?btn_Submit=%E3%82%A8%E3%83%AA%E3%82%A2%E3%81%A7%E6%A4%9C%E7%B4%A2&param%5Bproperty_area%5D%5B1%5D=1&param%5Bproperty_type%5D=1 | 伊豆 | 200 | H101の部分集合。両方を純増として加算しない。Web表示総数16件（純増ではない） |
| H104 | 三島伊豆不動産 | https://mishima-izu.com/ | 伊豆の国・三島等 | 200 | 公式トップの物件一覧に中古住宅と土地。契約済・賃貸混在 |
| H105 | 伊豆ホーム | https://izuhome.com/ | 伊豆 | 200 | 公式トップに中古住宅の案内。掲載一覧・フレーム内の正規導線と鮮度を確認 |

全5URLのIWR200を02:45:41 JST終了で確認。業者の独自公開一覧を優先し、対象外・商談中・売却済み・別荘地と一般物件を区別。高野コミニュティー（https://www.takano-community.jp/）は公式サイトで売買仲介を明記するが公開ナビは賃貸・テナントのみ、独自売買一覧は未確認。島崎創建（https://shimazakisouken.jp/company/）は建設・宅建、外部ポータルの新築を確認、中古の独自一覧は未確認。大角建設は公式過去物件と業界団体の土地掲載（https://www.shizuoka.fudohsan.jp/%E4%B8%8D%E5%8B%95%E7%94%A3%E4%BC%9A%E7%A4%BE/4456/%E5%85%A8%E7%89%A9%E4%BB%B6/nav_id/P58998675）を確認、現行独自一覧は未確認。コーセイ産業は設備業（https://co-seisangiyou.jimdofree.com/about/）を確認、宅建の公開一覧は未確認。候補段階、利用条件・全頁・採用・本番は未確認。

## 第9波 12/25 03:11：公式免許名簿照合と地場サイトの実測

- 国交省公式検索の全3,661行・74頁を検算し、対象9市町633事務所を抽出。協会603行のうち同市町・商号等の照合候補579行（免許・商号一致119、商号・市町一致候補460）、公式側54行・協会側24行を要照合として残した。詳細は [国交省名簿照合](20261225_mlit_roster_method.md)。
- [254ホスト一次導線探索](20261225_roster_navigation_method.md) で124候補あり・59未確認・71保留、一覧候補N0001〜N0218を記録。今回のH候補はこの導線と個別Web検索を精査したもの。Nは未検証でありHへ重複加算しない。
- 17URLを調査、16 URLのIWR200、1件TLSエラー。最初の保守的なrobots判定で保留した平成建設・アトモ・四季はうすは原文を読み、一般群の対象一覧経路を確認、四季はうすのcrawl-delay15秒を守って実測。禁止された詳細・AJAXは取得しない。利用条件・全頁・最新物件数・純増・Actions実行は未確認。

| ID | サイト | URL | 対象地域 | IWR | 判定根拠・注意 |
|---|---|---|---|---|---|
| H106 | 朝日ハウジング建物 | https://www.asahi-hudousan.co.jp/sale-build/ | 伊豆の国・熱海等 | 200 | Web一覧はマンション掲載、戸建現行在庫未確認。土地一覧も別に存在 |
| H107 | 朝日ハウジング土地 | https://www.asahi-hudousan.co.jp/sale-land/ | 伊豆の国 | 200 | Web一覧4詳細リンク、公開時点の参考値。現在の在庫・全頁未確認 |
| H108 | 平成建設中古 | https://www.heiseikensetu.co.jp/realestate/existing.html | 沼津・三島・清水・函南等 | 200 | Webに中古住宅5件（対象外御殿場含む）。robots一般群では一覧禁止なし、個別詳細の禁止パスは取得しない |
| H109 | 平成建設土地 | https://www.heiseikensetu.co.jp/realestate/landinfo/ | 静岡県東部 | 200 | 公式分譲地一覧。robots一般群に一部個別詳細の禁止あり、一覧のみ到達 |
| H110 | アーネストおすすめ売買 | https://earnest-estate.jp/real-estate/ | 沼津・三島・裾野等 | 200 | 公式おすすめ一覧に中古住宅。全件サイトへの導線N0002は別途確認。おすすめを全件としない |
| H111 | 青木興業土地 | https://aokikougyo.com/estate | 伊豆 | 200 | 公式に自社分譲地情報、Web記載残7区画。個別区画の識別・在庫未確認 |
| H112 | トラスト中古 | https://www.trust-re.jp/house/ | 三島・裾野等 | 200 | Web確認時の裾野中古は売却済。同一物件のPC/SP二重表示あり。現行未売却物件は未確認、将来監視候補 |
| H113 | トラスト土地 | https://www.trust-re.jp/tochi/ | 沼津・三島・清水・函南等 | 200 | 公式売土地一覧、PC/SP重複・売却済・別荘地・区画単位に注意 |
| H114 | 四季はうす売買 | https://www.shiki-house.jp/sale/result | 三島・清水・伊豆等 | 200 | Web検索結果の公称4件。robots一般群crawl-delay15秒を尊重し待機後にIWR200。全頁・最新件数は未確認 |
| H115 | 住まいる中古 | https://www.sumairu-web.jp/chuko.html | 沼津・三島・裾野等 | 200 | 公式中古一戸建一覧、事務所・倉庫混在。掲載種別を確認して除外 |
| H116 | イーベストプランニング中古 | https://e-best-p.co.jp/property_category/used-house/ | 沼津等 | 200 | 中古物件一覧に完売御礼の掲載もあり、販売中との区別が必須 |
| H117 | STM企画売買 | https://stmkikaku.is-mine.net/baibai.html | 沼津・三島・長泉・裾野等 | 200 | 公式一覧に中古住宅・古家付き売土地など。販売状況と古い記事の区別が必要 |
| H118 | アトモ中古 | https://www.atomo.life/usedhouse/ | 静岡県広域 | 200 | Web公称132公開・131販売。対象外地域とマンション等混在、対象市町・種別絞り込み要。robots一般群の一覧経路可、禁止AJAXは取得しない |
| H119 | ティーズコーポレーション中古 | https://ts-jp.com/chuko/ | 東部9市町周辺 | TLSエラー | Web検索で中古住宅一覧の存在を確認。TLS失敗、IWR未実施。証明書検証を無効化しない |
| H120 | 荘苑土地中古 | https://www.souentochi.com/sp-chukojyutaku/shizuoka/result/ | 沼津・函南・長泉・清水等 | 200 | 市町横断中古検索結果。T1同型の可能性、正規の市町別リンク・全頁・実土地面積検証要 |
| H121 | 鈴木工務店不動産 | https://www.szki.co.jp/estate/ | 三島等 | 200 | 公式に売買・中古仲介を明記するが物件一覧の実カード未確認。問い合わせ導線だけを収集先にしない |
| H122 | アオノ建物管理売物件 | https://aonofudousan.com/sell.html | 三島等 | 200 | 公式売物件ページ存在、Web本文に実カード確認できず。空一覧とJS欠損は区別して検証 |

既存完全一致・正規化同一候補の再確認: なし。公称件数欄はWeb表示時点の参考値、物件の純増ではない。候補・保留のみ。正式URLマスタは変更なし。

## 第10波 12/25 13:09：218導線候補の照合と中古戸建優先の個別精査

- N0001〜N0218を既存H01〜H122および現行urls.yamlとURL正規化（scheme/www/末尾スラッシュ差のみ）で比較。既存候補・登録一致14行、別経路14行を個別精査（Web一覧又は公開導線の確認＋ローカルIWR）、残190行は個別精査未実施。対応台帳 [20261225_navigation_link_review.csv](20261225_navigation_link_review.csv)。全218行の個別調査完了ではない。
- IWRは対象14URLのrobots.txtを先に確認し、関連群の禁止・crawl-delayを確認、同一ホストを逐次・転送なしで実行。13件HTTP200、1件404。利用条件の許諾確認・全頁取得・現行在庫・純増は未完。候補11・保留3。実運用URLは変更しない。
- 同型T1の5一覧（アスナロカン、マルワ、R不動産、三陽住宅、鶴亀不動産）は共通アダプタ再利用候補。マルワと三陽住宅の同一詳細ID 6ad9fd14c3c8d56191f0136a は両サイトの物件URLで確認。同一物件の再掲載が存在し、公称件数を合算して純増としない。アダプタ適合・対象市町・全頁の独立確認は別途。
- Webの掲載数はクロール時点が異なる。R不動産87件は約2か月前、アスナロカン3件は約1か月前。IWR200はHTTP到達だけで現在の掲載数を保証しない。ココランドは対象外・別荘地・一般住宅・古家付き土地混在。別荘地扱い業者全体を除外しない。

| ID | サイト | URL | 対象地域 | IWR | 判定根拠・注意 |
|---|---|---|---|---|---|
| H123 | アスナロカン三島戸建 | https://www.asunarokan.com/kodate/shizuoka/result/mishima-city.html | 三島 | 200 | Webの3件表示、売戸建住宅を確認。元Nは検索入口、実一覧を採用 |
| H124 | マルワ沼津戸建 | https://www.maruwa8006.co.jp/kodate/shizuoka/result/numazu-city.html | 沼津 | 200 | Web公称84件。新築混在。三陽住宅と同一詳細IDの掲載例あり |
| H125 | R不動産沼津戸建 | https://www.r-fudousan5.com/kodate/shizuoka/result/numazu-city.html | 沼津 | 200 | Web公称87件（2か月前のキャッシュ）。現在の件数・純増は未確認 |
| H126 | 三陽住宅静岡戸建 | https://www.sanyo-34.co.jp/kodate/shizuoka/result/ | 静岡県東部ほか | 200 | 三島・沼津・裾野・長泉などの掲載確認。市町別導線の追加確認。沼津の別URLに公称87件 |
| H127 | 鶴亀不動産静岡戸建 | https://www.turukame-fudosan.com/kodate/shizuoka/result/ | 三島・沼津 | 200 | Web県一覧は2件。沼津市別一覧では1件確認。件数はWeb時点、純増未測定 |
| H128 | 誠政企画売買 | https://www.seiseikikaku.co.jp/buy/ | 清水・沼津ほか | 200 | 売買一覧を確認。Web時点では中古住宅は御殿場、沼津は売地。9市町中古の現行掲載は未確認 |
| H129 | アーネスト厳選中古 | https://earnestrealestate.co.jp/gensen/ | 三島・沼津・裾野・清水等 | 404 | Webでは対象地域の中古掲載を確認したがローカルIWR404。Webキャッシュと現物不一致、無理に取得しない |
| H130 | 第一開発売買 | https://daiichi-k.com/buy | 裾野・函南等 | 200 | 函南・裾野の中古戸建がWebに実掲載。種別と価格で分類。個別の純増未測定 |
| H131 | ココランド物件一覧 | https://www.coco-land.co.jp/property | 熱海・伊豆方面 | 200 | 熱海市の一般戸建・古家付き土地の掲載を確認。別荘地・地域外・マンション・新着枠と一覧の重複を区別 |
| H132 | リアライズ売買 | https://realize-estate.co.jp/buy/ | 熱海・伊東等 | 200 | Web一覧に実物件あり。伊東など対象外が中心、熱海の現行掲載は今回確認できず。別荘地中心で住宅の優先度低 |
| H133 | IRコモンズ売買導線 | https://www.ir-commons.com/ | 沼津・清水等 | 200 | トップの清水町中古住宅など実掲載確認。N0107のカテゴリ案内から戸建・土地の各一覧へ正規リンクあり。全件一覧は別途検証 |
| H134 | しずなび沼津中古 | https://buy.s-est.co.jp/house/?area%5B%5D=numazushi | 沼津 | 200 | Webで沼津中古住宅実掲載。N0146の別表記検索経路。同一サイトの既存H05・土地登録との重複は別途照合 |
| H135 | しずなび三島中古 | https://buy.s-est.co.jp/area/mishimashi/house/ | 三島 | 200 | Webで三島の中古住宅実掲載。H05と地域別。同一提供元で独立した新規業者ではない |
| H136 | 不動住建戸建 | https://fudoujyuken.com/estate1/ | 三島 | 200 | 公式戸建ページは物件情報準備中。実カードなし。ゼロ在庫確定とは扱わない |
