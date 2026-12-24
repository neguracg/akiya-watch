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
