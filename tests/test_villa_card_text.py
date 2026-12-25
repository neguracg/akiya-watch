# @owns 別荘地の判定の、カードの説明文の空白の扱い（契約L13）の独立試験
"""docs/tasks/20261225_r13_contract.md の L13（根拠の略号 L13-1〜4・L13-7・L13-8。ほかは L6・L9〜L12）。
L13-3 の続きの形と L13-7 の2・3項目は、L13-8（空白の前の語が1つ残らず許す語）に置き換わった。

カード全文は見出し・価格・所在地・説明を空白でつないだ文字で、judge の description に渡る。
辞書は一時ファイルで、名称は架空。
所在地・見出しの期待値は L13-1「1件も変わらない」に従い、是正前（e6a149d0）の実測値を固定した。
"""
import pytest

from test_villa import OLD_VERSION, SYN_ROWS, make, villa, write_dict  # noqa: F401  (villa は fixture)

N = "星見台高原"            # T001。掲載の市町は函南町
M = "風待ちの丘"            # T100。L13-4 の例の「三島市」に合わせた項目
HOUSE = N + "内の中古戸建"
# L13-1: 元の空白は改行以外（全角・連続を含む）。
SPACES = [" ", "　", "  ", " 　 ", "\t", "\u00a0"]


@pytest.fixture
def dic(villa, tmp_path):
    rows = SYN_ROWS + [("T100", M, "", "三島市", "確認済")]
    return villa.load(write_dict(tmp_path / "card.csv", rows=rows))


def judged_cards(villa, dic, parts, machi="函南町"):
    """空白の種類ごとに parts をつないだ説明文で判定する。所在地欄と見出しには名前を入れない。"""
    for space in SPACES:
        text = space.join(parts)
        record = make(villa, dic, machi=machi, location=machi, description=text)
        yield text, villa.level(dic, record), record


def not_confirmed_by_description(villa, dic, parts, area_id="T001", machi="函南町"):
    expected = [{"id": area_id, "basis": "B", "where": "説明"}]
    return [(t, level, r["villa"]) for t, level, r in judged_cards(villa, dic, parts, machi)
            if level != "確定" or r["villa"] != expected]


def not_unknown(villa, dic, parts, area_id="T001", machi="函南町"):
    return [(t, level, r["villa"]) for t, level, r in judged_cards(villa, dic, parts, machi)
            if level != "不明" or [v["id"] for v in r["villa"]] != [area_id]]


def ids(cases):
    return ["/".join(c).replace("\n", "<改行>") for c in cases]


# ---------------------------------------------------------------- L13-4 の例

L13_4_CONFIRMED = [
    ["売地", "980万円", M + "内に位置する物件です"],
    ["中古戸建", "三島市", M + "内の中古戸建"],
    ["売地", "当物件は" + M + "内に位置します"],
]
L13_4_UNKNOWN = [
    ["当社は", M + "内の中古戸建"],
    ["姉妹物件は", "静岡県", "三島市", M + "内の中古戸建"],
    ["最寄りの", M + "内の戸建"],
    ["バス停まで徒歩5分", M + "内の戸建"],
    ["近隣物件", M + "内の売地"],
    [M + "まで車5分"],
    ["売地", "980万円", M + "まで車5分"],
]


# L13-4: 確定の例。
@pytest.mark.parametrize("parts", L13_4_CONFIRMED, ids=ids(L13_4_CONFIRMED))
def test_contract_examples_confirmed(villa, dic, parts):
    assert not_confirmed_by_description(villa, dic, parts, "T100", "三島市") == []


# L13-4: 不明の例（L13-2: 名前だけか N は付く）。
@pytest.mark.parametrize("parts", L13_4_UNKNOWN, ids=ids(L13_4_UNKNOWN))
def test_contract_examples_unknown(villa, dic, parts):
    assert not_unknown(villa, dic, parts, "T100", "三島市") == []


# ---------------------------------------------------------------- L13-3・L13-8 空白が文の頭になる（カードの形）

CARDS = [
    ["売地", "980万円", "函南町平井", HOUSE],
    ["中古戸建", "980万円", "静岡県", "田方郡", "函南町", N + "内の土地"],
    ["中古戸建", "980万円", "静岡県田方郡函南町平井", N + "内に建つ住宅"],
    ["売地", "函南町", "平井", HOUSE],
    ["売地", "b", N + "内に位置する物件です"],          # L13 の原因の実測の形
    ["中古戸建", "3LDK", N + "内の平屋"],
    ["ログハウス", HOUSE],
    ["売地", "980万円", N + "に建つ中古住宅"],
    ["売地", "980万円", N + "別荘地内の戸建"],
    ["売地", "980万円", "こちらは" + HOUSE],
    ["売地", "980万円", "緑豊かで閑静な高台、" + HOUSE + "です。"],   # L12-3 の飾りの句
]


# L13-3・L9-1: 見出し＋価格＋所在地＋説明のカードは、名前の前の空白を文の頭とみなして B。
@pytest.mark.parametrize("parts", CARDS, ids=ids(CARDS))
def test_card_is_confirmed(villa, dic, parts):
    assert not_confirmed_by_description(villa, dic, parts) == []


# L13-8: 種別の語（L8-3 と L9-1・L10-3 の名詞。「物件」「家」を除く）は許す語。
@pytest.mark.parametrize("word", [
    "中古戸建", "売戸建", "戸建", "一戸建て", "中古住宅", "住宅", "中古別荘", "別荘", "土地", "売地",
    "売土地", "更地", "古家", "平屋", "ログハウス", "区画", "平坦地", "空き家", "古家付き土地",
])
def test_type_word_before_space(villa, dic, word):
    assert not_confirmed_by_description(villa, dic, [word, HOUSE]) == []


ALLOWED = [
    # 価格
    ["売地", "980万円", HOUSE],
    ["売地", "1,200万円", HOUSE],
    ["売地", "1億2,000万円", HOUSE],
    ["売地", "９８０万円", HOUSE],
    # 面積・間取り
    ["売地", "330㎡", HOUSE],
    ["売地", "100坪", HOUSE],
    ["中古戸建", "4LDK", HOUSE],
    # ラベル
    ["価格", "980万円", HOUSE],
    ["土地面積", "330㎡", "建物面積", "88.09㎡", HOUSE],
    ["間取り", "4LDK", HOUSE],
    ["所在地", "函南町平井", HOUSE],
    # 県・郡・掲載と同じ市町・大字だけの語
    ["売地", "静岡県", "田方郡", "函南町", "丹那", HOUSE],
    # 英数字と記号だけの語
    ["売地", "b", "NEW", "No.12", "55-361", "(12)", "|", "/", "-", HOUSE],
    # 語の数は問わない
    ["中古戸建", "価格", "1,200万円", "土地面積", "330㎡", "建物面積", "88.09㎡", "間取り", "4LDK",
     "所在地", "静岡県", "田方郡", "函南町", "平井", HOUSE],
]


# L13-8: 空白の前の語が全部許す語なら確定。
@pytest.mark.parametrize("parts", ALLOWED, ids=ids(ALLOWED))
def test_only_allowed_words(villa, dic, parts):
    assert not_confirmed_by_description(villa, dic, parts) == []


CHANGED_TO_UNKNOWN = [
    ["陽当たり良好です", HOUSE],                  # L13-8: 「です」で終わる語は許す語にない
    ["眺望を楽しめます", HOUSE],                  # L13-8: 「ます」で終わる語は許す語にない
    ["改装しました", HOUSE],                      # L13-8: 「ました」で終わる語も許す語にない
    ["眺望絶佳地", HOUSE],                        # L13-8: 5字以上でも許す語でない
    ["エアコン付", HOUSE],                        # L13-8: 漢字・カナ混じりの語も許す語でない
    ["ウッドテラス", HOUSE],                      # L13-8: 6字のカナ語も許す語でない
    ["高台", "売地", HOUSE],                      # L13-8: 2語目の「高台」も見る
    ["徒歩圏", "中古戸建", "980万円", HOUSE],     # L13-8: 語の数は問わず、3語前の「徒歩圏」も見る
    ["近郊", "売地", "980万円", HOUSE],           # L13-8: 3語前の「近郊」も見る
    ["車10分圏", "中古戸建", "980万円", HOUSE],   # L13-8: 3語前の「車10分圏」は許す語でない
    ["徒歩圏", "中古戸建", "980万円", "静岡県", "函南町", HOUSE],   # L13-8: 地名を挟んでも見る
    ["人気の", "中古戸建", "980万円", HOUSE],     # L13-8: 「の」で終わる語は3語前でも許す語でない
]


# L13-8: 以前の条件（直前の1〜2語だけ）では確定だった形。
@pytest.mark.parametrize("parts", CHANGED_TO_UNKNOWN, ids=ids(CHANGED_TO_UNKNOWN))
def test_no_longer_confirmed(villa, dic, parts):
    assert not_unknown(villa, dic, parts) == []


VERDICT = [
    ["徒歩圏の", "中古戸建", "1,200万円", N + "内に位置します"],
    ["近隣物件", "売地", "980万円", N + "内に位置する物件です"],
    ["姉妹物件はこちら", "中古戸建", "980万円", HOUSE],
    ["現地案内所", N + "内にあります"],
    ["成約済み事例", HOUSE],
]


# L13-8: 独立判定（d857062c の B-1）の反例は全部、不明。
@pytest.mark.parametrize("parts", VERDICT, ids=ids(VERDICT))
def test_verdict_counterexamples(villa, dic, parts):
    assert not_unknown(villa, dic, parts) == []


BASE = ["売地", "980万円", "330㎡", "4LDK"]          # ALLOWED と同じ、許す語だけの並び
ONE_WORD_OFF = [BASE[:i] + ["高台"] + BASE[i + 1:] + [HOUSE] for i in range(len(BASE))] + [
    ["チェック"] + BASE + [HOUSE],                   # 何語も前の1語
    ["物件"] + BASE + [HOUSE],                       # 種別の語から除く「物件」
    ["家", "980万円", HOUSE],                        # 種別の語から除く「家」
    ["築年数", "30年", HOUSE],                       # 挙げていないラベル
    ["販売価格", "980万円", HOUSE],                  # 挙げていないラベル
    ["三島市"] + BASE + [HOUSE],                     # 掲載（函南町）と違う市町
]


# L13-8: 許す語でない語が1つでも混じれば不明。
def test_base_of_one_word_off_is_confirmed(villa, dic):
    assert not_confirmed_by_description(villa, dic, BASE + [HOUSE]) == []


@pytest.mark.parametrize("parts", ONE_WORD_OFF, ids=ids(ONE_WORD_OFF))
def test_one_word_off(villa, dic, parts):
    assert not_unknown(villa, dic, parts) == []


# L13-8 で許す語にない語。L13-3・L12-6・L11-3 で挙げた語、ほかの漢字・カナの語、ひらがな・記号で終わる語。
BANNED = [
    "眺望は良好", "静けさが自慢", "別棟も完備", "南口から平坦", "南口まで平坦", "南東へ開放",
    "所要5分", "徒歩圏", "車移動圏", "近郊", "隣地", "弊社管理", "当社管理", "物件番号",
    "参考価格", "姉妹店", "目の前",
    "向かい側", "裏手", "裏側", "手前側", "正面側", "並び区画", "先端部", "奥地", "外れ地",
    "入口側", "横側", "そば処", "至近立地",
]
FACILITIES = ["管理事務所", "管理センター", "温泉施設", "バス停", "ホテル"]
OTHER_WORDS = [
    "高台", "チェック", "物件", "熱川", "第二", "グランド", "眺望良好", "成約済み", "事例",
    "好評分譲中", "車庫付", "先着順", "あの", "人気の", "おすすめ", "話題の", "弟と",
    "詳細（", "詳細(", "通称「",
]
NOT_ALLOWED = BANNED + FACILITIES + OTHER_WORDS


# L13-8: 空白のすぐ前にあれば不明。
@pytest.mark.parametrize("word", NOT_ALLOWED)
def test_word_right_before_space(villa, dic, word):
    assert not_unknown(villa, dic, [word, HOUSE]) == []


# L13-8: 許す語を何語か挟んだ前にあっても不明。
@pytest.mark.parametrize("word", NOT_ALLOWED)
def test_word_far_before_space(villa, dic, word):
    assert not_unknown(villa, dic, [word, "中古戸建", "980万円", "4LDK", HOUSE]) == []


SKIPPED = [
    ["最寄りの", "静岡県", "函南町", HOUSE],
    ["あの", "函南町平井", HOUSE],
    ["近隣物件", "函南町", HOUSE],
    ["徒歩圏", "中古戸建", "静岡県", "田方郡", "函南町", "平井", HOUSE],
]


# L13-8: 県・郡・市町・大字の語は許すが、その前の許さない語は残る。
@pytest.mark.parametrize("parts", SKIPPED, ids=ids(SKIPPED))
def test_place_words_do_not_hide_earlier_word(villa, dic, parts):
    assert not_unknown(villa, dic, parts) == []


OTHER_TOWN = [
    ["中古戸建", "三島市", HOUSE],
    ["中古戸建", "静岡県三島市", HOUSE],
    ["中古戸建", "静岡県", "三島市", HOUSE],
    ["中古戸建", "三島市谷田", HOUSE],
    ["中古戸建", "熱海市", "980万円", HOUSE],
]


# L13-8: 掲載の市町（函南町）と違う市町の語は許す語でない。
@pytest.mark.parametrize("parts", OTHER_TOWN, ids=ids(OTHER_TOWN))
def test_other_town_before_space(villa, dic, parts):
    assert not_unknown(villa, dic, parts) == []


OTHER_SENTENCE = [
    ["徒歩圏。", "売地", "980万円", HOUSE],
    ["当社は分譲。", "売地", HOUSE],
    ["徒歩圏！", "売地", HOUSE],
    ["最寄りの\n売地", HOUSE],
    ["姉妹物件は\n売地", "980万円", HOUSE],
    ["徒歩圏？", "売地", HOUSE],           # L13-9: 「同じ文」は句点・！・？・改行だけで切る
    ["弟は？", "中古戸建", "980万円", HOUSE],
    ["チェック", "高台。", "売地", "980万円", HOUSE],
    ["陽当たり良好です。", "中古戸建", HOUSE],
]


# L13-8・L13-9: 見るのは同じ文の中の語だけ。
@pytest.mark.parametrize("parts", OTHER_SENTENCE, ids=ids(OTHER_SENTENCE))
def test_previous_sentence_is_not_seen(villa, dic, parts):
    assert not_confirmed_by_description(villa, dic, parts) == []


SYMBOL_DOES_NOT_CUT = [
    ["徒歩圏★", "売地", HOUSE],                  # L13-9: ★では切らないので「徒歩圏」を見る
    ["徒歩圏☆", "売地", HOUSE],                  # L13-9: ☆も同じ
    ["姉妹物件は★", "売地", "980万円", HOUSE],   # L13-9: ★の前の「姉妹物件は」を見る
    ["成約済み事例★", "中古戸建", HOUSE],        # L13-9: 契約の例
    ["【近隣物件】", "売地", HOUSE],             # L13-9: 契約の例（【】でも切らない）
    ["近隣物件", "【価格】", "980万円", HOUSE],  # L13-9: 【】の前の「近隣物件」を見る
]


# L13-9: 空白の道で語を調べる範囲は、☆★【】などの記号では切らない。
@pytest.mark.parametrize("parts", SYMBOL_DOES_NOT_CUT, ids=ids(SYMBOL_DOES_NOT_CUT))
def test_symbol_does_not_cut_sentence(villa, dic, parts):
    assert not_unknown(villa, dic, parts) == []


# L13-8（対）: 切れ目の後ろの同じ文にある許さない語は見る。
def test_word_after_sentence_end_is_seen(villa, dic):
    assert not_unknown(villa, dic, ["売地。", "高台", "980万円", HOUSE]) == []


# ---------------------------------------------------------------- L13-1 空白で文の範囲は切れない

SAME_SENTENCE = [
    # L11-2・L9-1: 名前より前の遠い語でも、同じ文なら効く。
    ["当社", "売地", "980万円", HOUSE],
    ["弊社管理", "売地", "980万円", HOUSE],
    ["区域外", "売地", "980万円", HOUSE],
    # L11-2・L10-5: 名詞より後ろの離れた語。
    ["売地", HOUSE + "です", "高価買取も受付中"],
    ["売地", HOUSE + "です", "ほか多数"],
    ["売地", HOUSE + "です", "会員募集中"],
    ["売地", HOUSE + "です", "弊社売主"],
    ["売地", HOUSE + "です", "区域外"],
    ["売地", HOUSE + "です", "区画内かは要確認"],
    ["売地", HOUSE, "と思われがち"],
    ["売地", HOUSE, "ではありません"],
    # L9-1・L9-2・L7-2: 名前の後ろの条件は空白を詰めたまま。
    ["売地", N, "ではありません"],
    ["売地", N, "の近くの家"],
    ["売地", N + "内の", "管理事務所"],
    # L7-2: 名前の直前の打ち消し。
    ["売地", "近くの", N + "内の戸建"],
    ["売地", "隣の", N + "内の戸建"],
    ["売地", "他の物件", N + "内の戸建"],
]


# L13-1: 疑い・否定・打ち消し・呼びかけの語は、空白の向こうにあっても効く。
@pytest.mark.parametrize("parts", SAME_SENTENCE, ids=ids(SAME_SENTENCE))
def test_space_does_not_cut_sentence(villa, dic, parts):
    assert not_unknown(villa, dic, parts) == []


# ---------------------------------------------------------------- L13-2 名前の直前の空白

ONE_KANJI = [["東", HOUSE], ["新", HOUSE], ["売地", "東", HOUSE], ["函南町", "東", HOUSE]]


# L13-2: 直前の語が漢字1字なら今のまま（別の名前の一部とみなし、当てない）。
@pytest.mark.parametrize("parts", ONE_KANJI, ids=ids(ONE_KANJI))
def test_single_kanji_before_space(villa, dic, parts):
    bad = [(t, level, r["villa"]) for t, level, r in judged_cards(villa, dic, parts)
           if level != "" or r["villa"] != []]
    assert bad == []


# L13-2・L9-1: 空白の後の名前が述語を持たなければ不明。
def test_name_alone_after_space(villa, dic):
    assert not_unknown(villa, dic, ["売地", "980万円", "函南町平井", N]) == []


# ---------------------------------------------------------------- L13-7 裁定

# 空白を詰めた文で今の条件を満たす物。空白の道の条件（L13-8）は掛からない。
KEPT = [
    ["眺望、", HOUSE],
    ["売地,", HOUSE],
    ["緑豊かな高台、", HOUSE],
    ["本物件は", HOUSE],
    ["当物件は", HOUSE],
    ["こちらは", HOUSE],
    ["物件は", HOUSE],
    ["函南町", HOUSE],
    ["函南町", "平井", HOUSE],
    ["静岡県", "田方郡", "函南町", HOUSE],
    ["本物件は", "函南町", HOUSE],
    ["南向き。", "本物件は", HOUSE],
]


# L13-7: 今の確定は減らさない。
@pytest.mark.parametrize("parts", KEPT, ids=ids(KEPT))
def test_confirmed_today_stays_confirmed(villa, dic, parts):
    assert not_confirmed_by_description(villa, dic, parts) == []


NO_OR_WA = [
    ["最寄りの", "中古戸建", HOUSE],
    ["人気の", "売地", HOUSE],
    ["人気の", "980万円", HOUSE],
    ["人気の", "中古戸建", "静岡県", "函南町", HOUSE],
    ["弟は", "売地", HOUSE],
    ["姉妹物件は", "中古戸建", "980万円", HOUSE],
    ["本物件は", "中古戸建", "980万円", HOUSE],
    ["弟は", "中古戸建", "980万円", HOUSE],
    ["弟は", "中古戸建", "静岡県", "函南町", "980万円", HOUSE],
    ["学校は", "中古戸建", "平屋", "3LDK", "980万円", HOUSE],
]


# L13-8: 「の」「は」で終わる語は許す語でない（名前から離れた「本物件は」も同じ。詰めた文では今も満たさない）。
@pytest.mark.parametrize("parts", NO_OR_WA, ids=ids(NO_OR_WA))
def test_no_and_wa_endings(villa, dic, parts):
    assert not_unknown(villa, dic, parts) == []


# ---------------------------------------------------------------- L6 名前の中の空白の違い

INNER_SPACE = [
    ["売地", "980万円", "星見台 高原内の中古戸建"],
    ["売地", "980万円", "星見　台高原内の中古戸建"],
    ["売地", "980万円", "星 見台高原内の中古戸建"],
    ["売地", "980万円", "星の 丘内の中古戸建"],
    ["星見台 高原内の中古戸建"],
    ["売地", N + " 内の中古戸建"],
    ["売地", N + "内の　中古戸建"],
]


# L6・L13-1: 名前の中と後ろの空白は、今までどおり詰めて照合する。
@pytest.mark.parametrize("parts", INNER_SPACE, ids=ids(INNER_SPACE))
def test_space_inside_name_still_matches(villa, dic, parts):
    assert not_confirmed_by_description(villa, dic, parts) == []


# L6・L7-1: 空白を挟んだ長い「未確認」の名前の一部に、短い確認済の名前を当てない。
def test_longer_unused_name_across_space(villa, dic):
    for text, level, record in judged_cards(villa, dic, ["売地", "若葉台", "パークタウン内の中古戸建"]):
        assert (level, record["villa"]) == ("", []), text


# L6: 空白を詰めると長い方の名前になる時は、長い方を採る。
def test_longer_confirmed_name_across_space(villa, dic):
    assert not_confirmed_by_description(villa, dic, ["売地", "奥", HOUSE], "T007") == []


# ---------------------------------------------------------------- L13-1 所在地・見出しは1件も変わらない

NOT_MATCHED = ("", [])
NAME_ONLY = ("不明", [("T001", "名前だけ")])
BY_PREDICATE = ("確定", [("T001", "B")])
BY_ADDRESS = ("確定", [("T001", "A")])

# (文, 見出しに入れた時, 所在地に入れた時)。是正前の実測値。
UNCHANGED = [
    ("売地 980万円 " + HOUSE, NOT_MATCHED, NOT_MATCHED),
    ("売地 b " + N + "内に位置する物件です", NOT_MATCHED, NOT_MATCHED),
    ("徒歩圏 中古戸建 980万円 " + HOUSE, NOT_MATCHED, NOT_MATCHED),
    ("熱川 " + HOUSE, NOT_MATCHED, NOT_MATCHED),
    ("東 " + HOUSE, NOT_MATCHED, NOT_MATCHED),
    ("近隣物件 " + N + "内の売地", NOT_MATCHED, NOT_MATCHED),
    ("売地 " + N, NOT_MATCHED, NOT_MATCHED),
    ("中古戸建 函南町 " + HOUSE, NAME_ONLY, NAME_ONLY),
    ("売地 当物件は" + N + "内に位置します", NAME_ONLY, NAME_ONLY),
    ("南向きです " + HOUSE, NAME_ONLY, NAME_ONLY),
    ("当社は " + HOUSE, NAME_ONLY, NAME_ONLY),
    ("最寄りの " + HOUSE, NAME_ONLY, NAME_ONLY),
    ("姉妹物件は 函南町 " + HOUSE, NAME_ONLY, NAME_ONLY),
    ("売地　980万円　函南町平井　" + N, NAME_ONLY, NAME_ONLY),
    ("函南町 " + HOUSE, BY_PREDICATE, NAME_ONLY),
    ("静岡県 田方郡 函南町 " + HOUSE, BY_PREDICATE, NAME_ONLY),
    ("函南町平井 " + N, NAME_ONLY, BY_ADDRESS),
    ("静岡県　函南町　平井　" + N, NAME_ONLY, BY_ADDRESS),
]


# L13-1: 同じ文を見出し・所在地に入れた時の結果は変わらない。
@pytest.mark.parametrize("field,column", [("headline", 1), ("location", 2)])
@pytest.mark.parametrize("case", UNCHANGED, ids=[c[0] for c in UNCHANGED])
def test_headline_and_location_unchanged(villa, dic, case, field, column):
    record = make(villa, dic, **{field: case[0]})
    got = (villa.level(dic, record), [(v["id"], v["basis"]) for v in record["villa"]])
    assert got == case[column]


# L13-1・L3: 版の違う保存は見出しと所在地だけで判定し直すので、空白の扱いは変わらない。
@pytest.mark.parametrize("text", ["売地 980万円 " + HOUSE, "売地 b " + HOUSE, "当社は " + HOUSE])
def test_stale_headline_unchanged(villa, dic, text):
    record = {"machi": "函南町", "location": "函南町平井", "text": text,
              "villa": [], "villa_dict": OLD_VERSION, "villa_unnamed": False}
    assert villa.level(dic, record) == "未再判定"
