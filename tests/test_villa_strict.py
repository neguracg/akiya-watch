"""villa.py の「許す形だけが確定になる」試験（docs/tasks/20261225_r13_contract.md の L9-1〜6・L10-1〜5・L11-1〜4・L12-1〜5、L8-6〜8）。

見る性質: 許す形（前・後ろ・名詞・終わり方）を1つでも外れた文は、打ち消し語の一覧に
無い言い回しでも確定にならない。表は「1か所だけを外す」形で、ほかの軸は許す値を回す。
誤り例の型は独立判定の repro.py・attack1〜3.py（このリポジトリの外）から写した。
L9 が決めていない形は、どちらの向きにも固定しない。
"""
import importlib
import sys

import pytest

from test_villa import (  # noqa: F401  (villa・syn・seed は fixture)
    SYN_ROWS, make, seed, syn, villa, write_dict,
)

FIELDS = ("description", "headline")
NAME = "星見台高原"
N = "南箱根ダイヤランド"

# L9-1 前: 文の先頭（記号の直後を含む）か、市町・大字・決まった4つの言い方だけ。
BEFORE_OK = ["", "本物件は", "当物件は", "物件は", "こちらは", "函南町", "函南町平井", "平井", "函南町丹那",
             "駅近。", "好評分譲中\n", "☆", "★", "◆", "■", "●", "【新着】"]
# L9-1 後ろ: 名前に付けてよい部分＋述語。
PRED_OK = ["内の", "内に建つ", "に建つ", "にある", "に佇む", "に位置する", "の一角の", "内、",
           "別荘地内の", "分譲地内の", "別荘分譲地内の", "別荘地第3期内の", "第3期分譲地内の",
           "別荘地2丁目内の", "別荘地内に建つ",
           "第2期の", "3区画の", "2丁目の", "別荘地第3期の"]  # L10-2
NOUNS = ["中古戸建", "戸建", "一戸建て", "中古住宅", "住宅", "中古別荘", "別荘", "土地", "売地",
         "更地", "古家", "平屋", "ログハウス", "物件", "家", "区画", "平坦地"]  # 末尾3つは L10-3
END_OK = ["", "。", "！南向き", "☆南向き", "です", "です。温泉付き", "480万円",
          "　3LDK", "3LDK 480万円"]
# L10-3・L11-1: 「、」「で」で続けてよいのは、種別のはっきりした名詞の後ろだけ。
END_COMMA = ["、南向き", "で南向き", "で、南向き", "、函南駅まで車10分"]
SPECIFIC_NOUNS = ["中古戸建", "売戸建", "戸建", "一戸建て", "中古住宅", "中古別荘", "平屋",
                  "ログハウス", "売地", "更地", "古家"]
GENERIC_NOUNS = ["物件", "土地", "住宅", "別荘", "家", "区画", "平坦地"]
# (イ) 述語で文が終わる形。
CLOSING_OK = ["に建つ", "にある", "にあります", "に位置する", "に位置します", "に佇む",
              "内に建つ", "内にあります", "別荘地内にある"]

SOME_PRED = ["内の", "に建つ", "にある", "別荘地内の"]
SOME_NOUN = ["中古戸建", "土地", "物件", "平屋"]
SOME_END = ["", "です", "480万円"]

MOD20 = "閑静で眺望良好な高台の手入れが行き届いた"
MOD21 = MOD20 + "広"


def judged(villa, dic, field, text, machi="函南町", location="函南町平井"):
    record = make(villa, dic, machi=machi, location=location, **{field: text})
    return villa.level(dic, record), record


def not_as(villa, dic, texts, expected="確定", **place):
    """見出しと説明の両方で見て、level が expected にならなかった物を返す。"""
    return [(field, text, level) for text in texts for field in FIELDS
            for level in [judged(villa, dic, field, text, **place)[0]] if level != expected]


def confirmed_among(villa, dic, texts):
    return [(field, text) for text in texts for field in FIELDS
            if judged(villa, dic, field, text)[0] == "確定"]


def sentences(befores=("",), preds=SOME_PRED, nouns=SOME_NOUN, ends=SOME_END, name=NAME):
    return [b + name + p + n + e for b in befores for p in preds for n in nouns for e in ends]


def closings(befores=("",), closing=CLOSING_OK, ends=("", "。"), name=NAME):
    return [b + name + c + e for b in befores for c in closing for e in ends]


# ---------------------------------------------------------------- L9-1 許す形（確定のまま）

# L9-1 前: 許す前の形。
@pytest.mark.parametrize("before", BEFORE_OK)
def test_allowed_before(villa, syn, before):
    texts = sentences([before]) + closings([before])
    assert not_as(villa, syn, texts) == []


# L9-1 後ろ: 名前に付けてよい部分（別荘地・分譲地・別荘分譲地・期・丁目）と述語。
@pytest.mark.parametrize("pred", PRED_OK)
def test_allowed_predicate(villa, syn, pred):
    assert not_as(villa, syn, sentences(preds=[pred])) == []


# L9-1 後ろ(ア): 物件の名詞の全部。
@pytest.mark.parametrize("noun", NOUNS)
def test_allowed_noun(villa, syn, noun):
    assert not_as(villa, syn, sentences(nouns=[noun])) == []


# L9-1 後ろ(ア): 名詞の後ろが文の終わり・記号・「です」「で、」「。」・価格や間取り。
@pytest.mark.parametrize("end", END_OK)
def test_allowed_end(villa, syn, end):
    assert not_as(villa, syn, sentences(ends=[end])) == []


# L9-1 後ろ(ア): 句読点・「まで」「から」「へ」「は」「より」の無い20字までの修飾。
@pytest.mark.parametrize("modifier", ["温泉付き", "富士山を望む", MOD20],
                         ids=["温泉付き", "を含む", "20字"])
def test_allowed_modifier(villa, syn, modifier):
    assert len(MOD20) == 20
    texts = [NAME + p + modifier + n for p in SOME_PRED for n in SOME_NOUN]
    assert not_as(villa, syn, texts) == []


# L9-1 後ろ(イ): 述語で文が終わる。
@pytest.mark.parametrize("closing", CLOSING_OK)
def test_allowed_closing(villa, syn, closing):
    assert not_as(villa, syn, closings(closing=[closing])) == []


# L9-1: 別の文の打ち消し・「要確認」、述語や所属にかからない「なく」では落とさない。
@pytest.mark.parametrize("text", [
    NAME + "内の平屋で、高低差もなく快適",
    NAME + "内の高低差もなく広い土地",
    NAME + "内の中古戸建で、眺めは申し分なく良好",
    NAME + "内の中古戸建です。駐車場はありません",
    NAME + "内の中古戸建です。詳細は要確認",
    NAME + "内の中古戸建です。区域外の土地も扱います",
    NAME + "内の中古戸建！雨漏りなし、不具合ございません",
])
def test_other_sentence_or_unrelated_negation_keeps_it(villa, syn, text):
    assert not_as(villa, syn, [text]) == []


# ---------------------------------------------------------------- L9-1 外れた形（不明）

# L9-1 前: 許す形でない言葉が前にあれば確定にしない（契約に挙げた例と、挙げていない言い方）。
@pytest.mark.parametrize("before", [
    "最寄りのスーパーは", "当社は", "姉妹物件は", "本物件ではなく", "徒歩圏の", "向かいは",
    "弊社は", "売主は", "弟の家は", "勤務先は", "ゴルフ場は", "以前住んでいたのは",
    "子供の学校は", "ドッグランは", "前回の成約は", "人気の秘密は", "目の前が", "お隣が",
    "すぐ下は", "道を挟んで向こうは", "車で5分の", "本物件と別に", "当物件の売主は",
    "ご希望があれば", "仕事の拠点を", "最寄りの函南町", "当社は函南町平井", "姉妹物件は函南町平井",
])
def test_words_before_the_name(villa, syn, before):
    texts = sentences([before]) + closings([before])
    assert confirmed_among(villa, syn, texts) == []


# L9-1 後ろ(ア): 物件の名詞でない語で受ける文は確定にしない。
@pytest.mark.parametrize("word", [
    "道路", "温泉", "露天風呂", "カフェ", "内科医院", "管理事務所", "総合管理事務所",
    "不動産会社", "循環バス", "住民", "売却相談", "仲介", "現地案内所", "ゴルフ場", "ホテル",
    "桜並木", "眺望", "商店", "暮らし", "人気のカフェ",
])
def test_other_nouns(villa, syn, word):
    texts = sentences(nouns=[word])
    assert confirmed_among(villa, syn, texts) == []


# L9-1 後ろ(ア): 名詞の後ろが を・も・より・と などで続けば確定にしない。
@pytest.mark.parametrize("tail", [
    "を高価買取中", "を探している方へ", "も豊富", "より割安", "と比べてお得", "の売却相談",
    "の管理は当社へ", "の案内", "が多数", "なら当社へ", "や土地を扱う会社", "向けの会社", "会社",
    "多数", "情報", "相談受付中", "のことならお任せ", "に詳しい店", "へのご案内", "はこちら",
    "群を見下ろす", "だけを扱う店", "以外も紹介", "じゃない方",
])
def test_noun_followed_by_something_else(villa, syn, tail):
    texts = sentences(ends=[tail])
    assert confirmed_among(villa, syn, texts) == []


# L9-1 後ろ(ア): 修飾に句読点・「まで」「から」「へ」「は」「より」があるか、20字を超える。
@pytest.mark.parametrize("modifier", [
    "温泉まで徒歩3分の", "駅から近い", "駅へ続く道沿いの", "眺望は抜群の", "相場より割安な",
    "南向き。おすすめの", MOD21,
], ids=["まで", "から", "へ", "は", "より", "句点", "21字"])
def test_disallowed_modifier(villa, syn, modifier):
    assert len(MOD21) == 21
    texts = [NAME + p + modifier + n for p in SOME_PRED for n in SOME_NOUN]
    assert confirmed_among(villa, syn, texts) == []


# L9-1 後ろ(イ): 述語の後ろに言葉が続いて、名詞の形にもならない文は確定にしない。
@pytest.mark.parametrize("rest", [
    "にあるお店", "にある内科", "にある弊社にご来店ください", "に建つ予定はありません",
    "にあると思われます", "にあるかは要確認", "にあるのか？いいえ", "にあるような景色",
    "に建つ物件とは異なります", "に建つ家々を見下ろす高台", "に位置する不動産会社です",
    "に匹敵する眺望", "に隣接", "に事務所", "に店舗を構えております", "内で温泉付き",
    "内の", "内に無い設備",
])
def test_predicate_with_trailing_words(villa, syn, rest):
    assert confirmed_among(villa, syn, [NAME + rest]) == []


# L9-1・L10-5: 同じ文の「区域外」「かは要確認」「と思われがち」と、名詞の直後の否定は不明。
@pytest.mark.parametrize("tail", [
    "で、区域外です", "です（区域外）", "です、敷地の一部は区域外", "です、区画内かは要確認",
    "です、区画内と思われがち", "ではありません", "ではない", "でない",
])
def test_doubt_in_same_sentence(villa, syn, tail):
    texts = [NAME + p + n + tail for p in SOME_PRED for n in SOME_NOUN]
    assert not_as(villa, syn, texts, "不明") == []


# L9-1: 条件を外れた文は「不明」（名前は出ている）。
@pytest.mark.parametrize("text", [
    "当社は" + NAME + "内の中古戸建",
    NAME + "内の土地を高価買取中",
    NAME + "内にある内科医院",
])
def test_disallowed_shape_is_unknown(villa, syn, text):
    assert not_as(villa, syn, [text], "不明") == []


# ---------------------------------------------------------------- L9-1・L9-2 独立判定の誤り例

ATTACKS = {
    "広告・会社": [N + s for s in [
        "内の売買・管理は当社へ", "内の物件も豊富に取り揃え", "内の物件多数",
        "内の不動産のことならお任せください", "内の売却相談受付中", "内の土地を高価買取中",
        "内の別荘の売却はご相談ください", "内の中古別荘を探している方へ", "内の現地販売センターへ",
        "内に店舗を構えております", "内に事務所", "内、仲介実績No.1", "に位置する不動産会社です",
        "内の物件をお探しの方はこちら", "内の物件はこちら", "内の他の区画も販売中",
        "内の管理をしている会社です",
    ]] + ["当社は" + N + "内にあります"],
    "主語が物件でない": [
        "最寄りのコンビニは" + N + "内にあります", "最寄りスーパーは車で" + N + "内にあり",
        "子供の学校は" + N + "内にある", "弟が" + N + "内に住んでいます",
        "当物件の売主は" + N + "内にも別荘を所有", "ご希望があれば" + N + "内の物件も紹介可能",
        "姉妹物件は" + N + "内に建つ", "本物件ではなく" + N + "内の物件も検討ください",
        "本物件と別に" + N + "内に建つ家もございます",
        "ドッグランは" + N + "内にあり、ご利用いただけます",
        "本物件ではなく" + N + "内の物件もご検討ください",
    ],
    "施設": [N + s for s in [
        "内の循環バスが便利", "内の日帰り温泉まで徒歩圏", "内の日帰り温泉を利用可", "内のカフェ",
        "内のベーカリーが人気", "内の集会所", "内の道路は私道", "内のドッグラン", "内にある内科医院",
        "内にあるカフェ", "内の交番", "内のバス便あり", "内の天然温泉", "内のガソリンスタンド",
        "内のパン屋さん", "内の共同浴場", "内の露天風呂", "内の総合管理事務所", "内の中央管理センター",
        "内にあるコミュニティセンター", "内のタウンセンター", "内の巡回バス停が目の前",
        "内にあるゴミ集積所", "内にある管理事務所", "内の管理事務所", "内の総合管理事務所まで車5分",
        "内の温泉まで徒歩3分", "内の温泉へ車で3分", "内のリゾートホテルまで1km",
        "内にある会員制ホテル",
    ]] + ["徒歩圏の" + N + "内の日帰り温泉も利用できます"],
    "疑い・打ち消し": [N + s for s in [
        "内にあると思われがちですが区域外です", "内にあるかは要確認", "内にあるのか？いいえ",
        "内にある別荘と違って定住向けの住宅地", "内に建つ物件とは異なります",
        "内の物件ではなく、一般の住宅地です", "内にあるような景色", "内に匹敵する眺望",
        "内に建つ予定はありません", "内の別荘と比べてお得", "内の別荘より割安",
        "内にあるお店へ車で5分", "内に隣接", "内に建つ家々を見下ろす高台", "内の", "内に無い設備",
        "内の物件ではありません", "の別荘地内ではありません", "第1期分譲地に隣接する住宅",
        "第1期分譲地に隣接", "第3期分譲地の隣に建つ住宅", "第2期分譲地の近くの住宅",
        "3丁目バス停そば", "第2期の近く", "の一角を望む",
    ]],
    "前に別の物": [
        "目の前が" + N + "内の公道", "お隣が" + N + "内に建つ別荘", "すぐ下は" + N + "内の別荘群",
        "道を挟んで向こうは" + N + "内の区画", "当物件は区域外。向かいは" + N + "内の別荘",
        "車で5分の" + N + "内の", "徒歩圏の" + N + "内の", "目の前に" + N + "内の桜並木",
    ],
}


# L9-1・L9-2: 独立判定が「誤って確定する」と示した型は、見出しでも説明でも確定にしない。
@pytest.mark.parametrize("text", [t for ts in ATTACKS.values() for t in ts],
                         ids=[f"{k}-{i}" for k, ts in ATTACKS.items() for i in range(len(ts))])
def test_verifier_counterexamples(villa, seed, text):
    assert confirmed_among(villa, seed, [text]) == []


# L9-1（短い別名）: 種の別名で、施設が後ろに来る文。
def test_verifier_short_alias_with_facility(villa, seed):
    level, record = judged(villa, seed, "description", "くぬぎの里にある福祉施設の近くです",
                           machi="伊豆市", location="伊豆市")
    assert level != "確定", record["villa"]


# L9-2: 施設・会社の名詞（修飾1つ付き）で終わる物は確定にしない（不明か N かは問わない）。
@pytest.mark.parametrize("facility", [
    "管理事務所", "総合管理事務所", "管理センター", "中央管理センター", "コミュニティセンター",
    "バス停", "巡回バス停", "不動産会社", "地元の不動産会社", "案内所", "現地案内所", "集会所",
])
def test_facility_or_company_noun(villa, syn, facility):
    texts = [NAME + p + facility + e for p in SOME_PRED for e in ("", "です", "。")]
    assert confirmed_among(villa, syn, texts) == []


# ---------------------------------------------------------------- L9-3 名前の直前の文字

def _assert_not_matched(record):
    assert all(v["id"] != "T001" for v in record["villa"]), record["villa"]


# L9-3: 市町でも辞書の大字でもない文字が直前にあれば、別の名前として当てない（A・B・C）。
@pytest.mark.parametrize("prefix", ["東", "新", "第二", "熱川", "伊豆高原", "グランド", "しん", "NEW"])
@pytest.mark.parametrize("field,template", [
    ("location", "函南町平井{p}" + NAME),
    ("location", "函南町{p}" + NAME),
    ("location", "{p}" + NAME),
    ("location", "函南町平井{p}" + NAME + "内"),
    ("description", "{p}" + NAME + "内の中古戸建"),
    ("headline", "{p}" + NAME + "に建つ中古住宅"),
    ("headline", "{p}" + NAME + "中古戸建"),
    ("description", "{p}" + NAME + "内。"),
], ids=["A-大字の後", "A-市町の後", "A-先頭", "A-内", "B-説明", "B-見出し", "C", "B-内。"])
def test_part_of_another_name(villa, syn, prefix, field, template):
    text = template.format(p=prefix)
    kwargs = {"location": text} if field == "location" else {field: text}
    record = make(villa, syn, **kwargs)
    _assert_not_matched(record)
    assert villa.level(syn, record) != "確定"


# L9-3: 2文字以下の別名でも同じ（A）。
def test_part_of_another_name_short_alias(villa, syn):
    _assert_not_matched(make(villa, syn, location="函南町平井東星野"))


# L9-3: 独立判定の型（種辞書。市町は合わせてあるので、止めるのは直前の文字だけ）。
@pytest.mark.parametrize("machi,field,text", [
    ("伊豆市", "description", "東富士見平に建つ中古住宅"),
    ("伊豆市", "description", "新くぬぎの里内の中古住宅"),
    ("函南町", "description", "北ダイヤランド内の中古戸建"),
    ("伊豆の国市", "description", "新富士見ニュータウン内の中古戸建"),
    ("函南町", "description", "第二エメラルドタウン内の中古戸建"),
    ("函南町", "description", "熱川ダイヤランド内の中古戸建"),
    ("函南町", "description", "伊豆高原エメラルドタウン内の中古戸建"),
    ("函南町", "headline", "熱川ダイヤランド中古戸建"),
    ("伊豆市", "headline", "東富士見平中古戸建"),
    ("伊豆市", "location", "伊豆市大野東富士見平"),
    ("伊豆市", "location", "伊豆市大野新くぬぎの里"),
    ("伊豆市", "location", "伊豆市新富士見平"),
    ("伊豆市", "location", "東富士見平"),
    ("函南町", "location", "函南町平井東ダイヤランド"),
    ("函南町", "location", "函南町平井新エメラルドタウン"),
    ("函南町", "location", "函南町熱川ダイヤランド"),
    ("函南町", "location", "函南町第二ダイヤランド"),
    ("伊豆の国市", "location", "伊豆の国市新富士見ニュータウン"),
    ("伊豆の国市", "location", "伊豆の国市奈古谷新小松ヶ原"),
    ("函南町", "location", "函南町平井バス停南箱根ダイヤランド"),
    ("函南町", "location", "函南町下南箱根ダイヤランド"),
])
def test_verifier_partial_names(villa, seed, machi, field, text):
    fields = {"location": machi, field: text}
    record = make(villa, seed, machi=machi, **fields)
    assert villa.level(seed, record) != "確定", record["villa"]


# L9-3・設計§2: 名前の後ろに場所の語・括弧が続く所在地は A にしない。
@pytest.mark.parametrize("tail", ["前", "入口", "下", "(外)", "(区域外)"])
def test_verifier_location_not_a_dwelling(villa, seed, tail):
    record = make(villa, seed, location="函南町" + N + tail)
    assert villa.level(seed, record) != "確定"


# L9-3 の大字は、辞書に無くても実在する大字ならよい（L10-1。試験は下の L10-1 の節）。
# L9-3・L7-5: 同じ市町の大字が辞書にあれば当てる（直前の大字は、その項目の物でなくてよい）。
def test_oaza_listed_in_dictionary(villa, tmp_path):
    rows = [(r[0], r[1], r[2], "函南町:平井；函南町:丹那", r[4]) if r[0] == "T001" else r
            for r in SYN_ROWS]
    dic = villa.load(write_dict(tmp_path / "d.csv", rows=rows))
    for location in ["函南町丹那" + NAME, "静岡県田方郡函南町丹那" + NAME + "529－587"]:
        assert villa.level(dic, make(villa, dic, location=location)) == "確定", location


def test_oaza_of_another_entry(villa, syn):
    record = make(villa, syn, location="函南町平井月影ニュータウン")  # 平井は別の項目の大字
    assert villa.level(syn, record) == "確定"


# ---------------------------------------------------------------- L9-4 行のまとまりの所在地

def _row(villa, dic, location):
    rows = []
    for description in (NAME + "内の温泉付き中古戸建", ""):
        record = make(villa, dic, location=location, description=description)
        record.update(area_sqm=500.0, price_man=1000)
        rows.append(record)
    assert villa.level(dic, rows[0]) == "確定"
    assert villa.level(dic, rows[1]) != "確定"
    return rows


# L9-4: 市町の後ろが種別・状態の語や数字・記号で始まる所在地は、大字が無いので広げない。
@pytest.mark.parametrize("location", [
    "函南町中古戸建", "函南町中古", "函南町売土地", "函南町売地", "函南町土地", "函南町戸建",
    "函南町新築戸建", "函南町更地", "函南町詳細未定", "函南町未定", "函南町以下未定",
    "函南町価格応相談", "函南町物件", "函南町1234", "函南町１２３４", "函南町（詳細未定）",
    "函南町【値下げ】", "函南町　中古戸建", "静岡県 田方郡 函南町", "静岡県　函南町　売土地",
    "田方郡 函南町",
])
def test_no_oaza_does_not_widen(villa, syn, location):
    rows = _row(villa, syn, location)
    assert villa.group_confirmed(syn, rows) is False
    assert villa.group_confirmed(syn, rows[::-1]) is False


# L9-4: 大字があれば広げる（県・郡の後の空白は許す。辞書に無い大字でもよい）。
@pytest.mark.parametrize("location", [
    "函南町平井", "函南町丹那", "函南町新田", "函南町大土肥", "函南町平井1234",
    "静岡県 田方郡 函南町平井", "静岡県　函南町　平井",
])
def test_oaza_widens(villa, syn, location):
    assert villa.group_confirmed(syn, _row(villa, syn, location)) is True


# ---------------------------------------------------------------- L9-5 使えない辞書

# L9-5: 見出し行だけ・確認済が1件も無い辞書は error（何も隠れなくなるのを防ぐ）。
@pytest.mark.parametrize("rows", [
    [],
    [r for r in SYN_ROWS if r[4] == "未確認"],
    [r for r in SYN_ROWS if r[4] == "別荘地でない"],
    [r for r in SYN_ROWS if r[4] != "確認済"],
], ids=["見出しだけ", "未確認だけ", "別荘地でないだけ", "確認済なし"])
def test_dictionary_without_confirmed_entry(villa, tmp_path, rows):
    dic = villa.load(write_dict(tmp_path / "d.csv", rows=rows))
    assert dic.error
    assert dic.areas == {}
    record = make(villa, dic, location="函南町平井" + NAME)
    assert (record["villa"], record["villa_dict"], record["villa_unnamed"]) == ([], "", False)
    assert villa.level(dic, record) == "判定なし"


# L9-5（境界）: 確認済が1件あれば使える。
def test_dictionary_with_one_confirmed_entry(villa, tmp_path):
    dic = villa.load(write_dict(tmp_path / "d.csv", rows=SYN_ROWS[:1]))
    assert dic.error == ""
    assert set(dic.areas) == {"T001"}


# ---------------------------------------------------------------- L9-6 「内」で終わる形

# L9-6: 「名前＋内」で終わる所在地欄は A。
@pytest.mark.parametrize("location", [
    "函南町平井" + NAME + "内", "函南町" + NAME + "内", "田方郡函南町平井" + NAME + "内",
])
def test_location_ending_with_nai(villa, syn, location):
    level, record = judged(villa, syn, "headline", "中古戸建", location=location)
    assert level == "確定", record["villa"]
    assert [(v["id"], v["basis"]) for v in record["villa"]] == [("T001", "A")]


# L9-6: 「内」の後ろに施設が続く所在地は A にしない。
def test_location_nai_followed_by_facility(villa, syn):
    record = make(villa, syn, location="函南町平井" + NAME + "内管理事務所")
    assert villa.level(syn, record) != "確定"


# L9-6: 見出し・説明の「内。」「内！」は、前が条件を満たし、文がそこで終われば B。
@pytest.mark.parametrize("text", [
    NAME + "内。", NAME + "内！", NAME + "内。温泉付き中古戸建", NAME + "別荘地内！温泉付き",
    "本物件は" + NAME + "内。", "函南町平井" + NAME + "内。", "駅近。" + NAME + "内！南向き",
])
def test_nai_with_full_stop(villa, syn, text):
    assert not_as(villa, syn, [text]) == []


# L9-6: 前が条件を満たさなければ「内。」「内！」でも確定にしない。
@pytest.mark.parametrize("before", [
    "当社は", "最寄りのスーパーは", "本物件ではなく", "姉妹物件は", "弟の家は", "徒歩圏の",
])
def test_nai_with_full_stop_and_other_subject(villa, syn, before):
    texts = [before + NAME + "内。", before + NAME + "内！"]
    assert confirmed_among(villa, syn, texts) == []


# ---------------------------------------------------------------- L10-1 実在する大字・「字」

# L10-1: その市町に実在する大字（fujiview の表）なら、辞書に無くても当てる（A）。
@pytest.mark.parametrize("location", [
    "函南町丹那" + NAME, "函南町畑" + NAME, "函南町畑毛" + NAME,
    "静岡県田方郡函南町丹那" + NAME + "529－587",
])
def test_real_oaza_location(villa, syn, location):
    level, record = judged(villa, syn, "headline", "中古戸建", location=location)
    assert level == "確定", record["villa"]
    assert [(v["id"], v["basis"]) for v in record["villa"]] == [("T001", "A")]


# L10-1: 実データの形（種辞書）。丹那・畑・畑毛は確定。
@pytest.mark.parametrize("location", [
    "函南町丹那南箱根ダイヤランド529－587",
    "静岡県田方郡函南町畑南箱根ダイヤランド",
    "田方郡函南町丹那南箱根ダイヤランド",
    "函南町畑毛伊豆エメラルドタウン",
])
def test_real_oaza_seed_shapes(villa, seed, location):
    level, record = judged(villa, seed, "headline", "中古戸建", location=location)
    assert level == "確定", record["villa"]


# L10-1・L9-1 前: 実在する大字の後ろは B でも使える。
def test_real_oaza_before_predicate(villa, syn):
    assert not_as(villa, syn, ["函南町丹那" + NAME + "内の中古戸建"]) == []


# L10-1: 名前の前が「字」1字の時も当てる。
@pytest.mark.parametrize("location", [
    "函南町平井字" + NAME, "函南町丹那字" + NAME, "函南町字" + NAME,
])
def test_aza_before_name(villa, syn, location):
    level, record = judged(villa, syn, "headline", "中古戸建", location=location)
    assert level == "確定", record["villa"]


# L10-1: 市町を除いた残りが実在の大字と一致しなければ当てない（別の市町の大字も同じ）。
@pytest.mark.parametrize("location", [
    "函南町大野" + NAME, "函南町丹那東" + NAME, "函南町丹那熱川" + NAME, "函南町畑新" + NAME,
])
def test_not_a_real_oaza(villa, syn, location):
    record = make(villa, syn, location=location)
    _assert_not_matched(record)
    assert villa.level(syn, record) != "確定"


# L10-1: 大字の表が無い時は、辞書の大字だけを使う（例外にしない）。
def test_without_oaza_table(villa, tmp_path, monkeypatch):
    fujiview = importlib.import_module("fujiview")
    monkeypatch.setattr(fujiview, "DEFAULT_TABLE_PATH", tmp_path / "none.json")
    monkeypatch.setattr(fujiview, "_index_cache", None)
    monkeypatch.delitem(sys.modules, "villa")  # 読み込み直し（終了後は元に戻る）
    fresh = importlib.import_module("villa")
    dic = fresh.load(write_dict(tmp_path / "d.csv"))
    listed = make(fresh, dic, location="函南町平井" + NAME)
    assert fresh.level(dic, listed) == "確定"
    _assert_not_matched(make(fresh, dic, location="函南町丹那" + NAME))


# ---------------------------------------------------------------- L10-2 期・区画・丁目の述語

# L10-2（L7-2・設計§2の打ち消し）: 期・丁目の後ろが近く・隣なら確定にしない。
@pytest.mark.parametrize("rest", ["第2期の近くの住宅", "2丁目の隣の土地", "3区画の近くの家"])
def test_phase_predicate_with_neighbour(villa, syn, rest):
    assert confirmed_among(villa, syn, [NAME + rest]) == []


# ---------------------------------------------------------------- L10-4 県・郡、見出しの「内」

# L10-4: 説明文は、名前の前に県・郡が付いてもよい。
@pytest.mark.parametrize("text", [
    "静岡県田方郡函南町平井" + NAME + "内の中古戸建",
    "静岡県函南町" + NAME + "内。",
    "田方郡函南町丹那" + NAME + "に建つ",
    "静岡県 田方郡 函南町" + NAME + "内の土地",
])
def test_prefecture_before_name_in_description(villa, syn, text):
    level, record = judged(villa, syn, "description", text)
    assert level == "確定", record["villa"]


# L10-4・L9-1: 県・郡の前に別の言葉があれば確定にしない。
def test_words_before_prefecture(villa, syn):
    texts = ["当社は静岡県田方郡函南町" + NAME + "内の中古戸建",
             "最寄りの店は静岡県函南町" + NAME + "内。"]
    assert confirmed_among(villa, syn, texts) == []


# L10-4: 見出しが「名前＋内」で終わる時は B。
@pytest.mark.parametrize("headline", [
    NAME + "内", NAME + "別荘地内", "函南町平井" + NAME + "内", "本物件は" + NAME + "内",
])
def test_headline_ending_with_nai(villa, syn, headline):
    level, record = judged(villa, syn, "headline", headline)
    assert level == "確定", record["villa"]
    assert [(v["id"], v["basis"]) for v in record["villa"]] == [("T001", "B")]


# L10-4・L9-1・L9-2: 前が条件を満たさない、または施設が続けば確定にしない。
@pytest.mark.parametrize("headline", [
    "当社は" + NAME + "内", "最寄りのスーパーは" + NAME + "内", NAME + "内管理事務所",
])
def test_headline_nai_not_confirmed(villa, syn, headline):
    level, record = judged(villa, syn, "headline", headline)
    assert level != "確定", record["villa"]


# ---------------------------------------------------------------- L10-5 否定の掛かる場所

# L10-5: 離れた所の「ありません」「なく」では落とさない。
@pytest.mark.parametrize("tail", [
    "で、雨漏りはありません", "です、駐車場の不足もなく快適", "、高低差はほとんどありません",
    "、眺めを遮る建物はありません",
])
def test_distant_negation_keeps_it(villa, syn, tail):
    texts = [NAME + p + n + tail for p in SOME_PRED for n in ("中古戸建", "平屋", "売地")]
    assert not_as(villa, syn, texts) == []


# L10-5: 述語と名詞の間、名詞の直後に掛かる否定は確定にしない。
@pytest.mark.parametrize("rest", [
    "内にない中古戸建", "内にはない土地", "内に建つのではない住宅",
    "内の中古戸建ではありません", "内の中古戸建ではない", "内の中古戸建でない",
    "内の土地ではなく隣の区画", "内の家ではありません", "内の区画ではない",
])
def test_negation_on_predicate_or_noun(villa, syn, rest):
    assert confirmed_among(villa, syn, [NAME + rest]) == []


# L10-5: 「区域外」「かは要確認」「と思われがち」は、同じ文のどこにあっても落とす。
@pytest.mark.parametrize("tail", [
    "で、眺望は良いものの敷地の一部は区域外", "、南向きで広い庭がありますが区画内かは要確認",
    "です、温泉も引けて別荘地内と思われがち",
])
def test_doubt_far_in_same_sentence(villa, syn, tail):
    texts = [NAME + p + n + tail for p in SOME_PRED for n in SOME_NOUN]
    assert confirmed_among(villa, syn, texts) == []


# ---------------------------------------------------------------- L11-1 「、」「で」と名詞

# L11-1: 種別のはっきりした名詞は「、」「で」で続けても確定。
@pytest.mark.parametrize("noun", SPECIFIC_NOUNS)
def test_comma_after_specific_noun(villa, syn, noun):
    texts = [NAME + p + noun + e for p in SOME_PRED for e in END_COMMA]
    assert not_as(villa, syn, texts) == []


# L11-1: 「物件」「土地」「住宅」「別荘」「家」「区画」「平坦地」の後ろの「、」「で」は確定にしない。
@pytest.mark.parametrize("noun", GENERIC_NOUNS + ["売土地", "古家付き土地"])
def test_comma_after_generic_noun(villa, syn, noun):
    texts = [NAME + p + noun + e for p in SOME_PRED for e in END_COMMA]
    assert confirmed_among(villa, syn, texts) == []


# L11-1・L11-2: 前の版の裁定で誤って確定し得た広告の形。
@pytest.mark.parametrize("rest", [
    "内の物件、多数取り揃え", "内の土地、高価買取中", "内の住宅でお悩みの方",
])
def test_advertisement_after_noun(villa, seed, rest):
    assert confirmed_among(villa, seed, [N + rest]) == []


# ---------------------------------------------------------------- L11-2 売買の呼びかけの語

# L11-2: 同じ文にこれらの語があれば、ほかの条件が合っていても確定にしない。
@pytest.mark.parametrize("word,phrase", [
    ("買取", "高価買取も受付中"), ("取り揃え", "各種取り揃え"), ("取扱", "取扱あり"),
    ("多数", "ほか多数"), ("お探し", "お探しの方へ"), ("お悩み", "お悩みの方へ"),
    ("募集", "会員募集中"), ("ご紹介", "ご紹介します"), ("弊社", "弊社管理"),
    ("当社", "当社売主"),
])
def test_solicitation_word_in_same_sentence(villa, syn, word, phrase):
    assert word in phrase
    texts = [NAME + "内の中古戸建です、" + phrase, NAME + "内の中古戸建、" + phrase,
             NAME + "内の" + word + "の中古戸建", NAME + "に建つ中古住宅です（" + phrase + "）"]
    assert confirmed_among(villa, syn, texts) == []


# L11-2: 別の文にある時は落とさない。
@pytest.mark.parametrize("other", ["当社が仲介します", "詳しくは弊社まで", "ほかの物件も多数ご紹介"])
def test_solicitation_word_in_other_sentence(villa, syn, other):
    assert not_as(villa, syn, [NAME + "内の中古戸建です。" + other]) == []


# ---------------------------------------------------------------- L11-3 位置をずらす語

# L11-3: 述語と名詞の間の修飾に位置をずらす語があれば確定にしない。
@pytest.mark.parametrize("word", [
    "向かい", "裏手", "裏", "手前", "正面", "並び", "先", "奥", "外れ", "入口", "横", "そば", "至近",
])
def test_position_word_in_modifier(villa, syn, word):
    preds = SOME_PRED + ["第2期の", "の一角の"]
    texts = [NAME + p + word + "の" + n for p in preds for n in ("中古戸建", "土地", "家")]
    assert confirmed_among(villa, syn, texts) == []


# L11-3: 位置の語が別の文にある時は落とさない。
def test_position_word_in_other_sentence(villa, syn):
    texts = [NAME + "内の中古戸建です。裏手は緑地", NAME + "内の平屋。向かいに公園"]
    assert not_as(villa, syn, texts) == []


# ---------------------------------------------------------------- L11-4 残りの形

# L11-4: 離れた「ではない」と、「かは」の無い「要確認」では落とさない。
@pytest.mark.parametrize("text", [
    NAME + "内の中古戸建です、詳細は要確認",
    NAME + "内の土地です（境界は要確認）",
    NAME + "内の中古戸建です、駐車は1台とは限った話ではない",
    NAME + "内の平屋で、ペットは不可ではない",
])
def test_distant_dewanai_and_youkakunin_keep_it(villa, syn, text):
    assert not_as(villa, syn, [text]) == []


# L11-4: 説明文が「。」の無い「内」で終わる時は確定にしない。
@pytest.mark.parametrize("text", [
    NAME + "内", NAME + "別荘地内", "本物件は" + NAME + "内", "函南町平井" + NAME + "内",
])
def test_description_ending_with_bare_nai(villa, syn, text):
    level, record = judged(villa, syn, "description", text)
    assert level != "確定", record["villa"]


# L11-4: 「内☆」だけで終わる時は確定にしない。
@pytest.mark.parametrize("text", [NAME + "内☆", NAME + "別荘地内☆"])
def test_ending_with_nai_and_star(villa, syn, text):
    assert confirmed_among(villa, syn, [text]) == []


# L11-4・L10-4: 見出しの県・郡は説明文と同じに扱う。
@pytest.mark.parametrize("headline", [
    "静岡県田方郡函南町平井" + NAME + "内の中古戸建",
    "静岡県函南町" + NAME + "内。",
    "田方郡函南町丹那" + NAME + "に建つ",
    "静岡県田方郡函南町" + NAME + "内",
])
def test_prefecture_before_name_in_headline(villa, syn, headline):
    level, record = judged(villa, syn, "headline", headline)
    assert level == "確定", record["villa"]


# L11-4: 所在地で名前の前が「の」・番地の数字なら確定にしない。
@pytest.mark.parametrize("location", [
    "函南町平井の" + NAME, "函南町の" + NAME, "函南町平井1234" + NAME,
    "函南町丹那1234-5" + NAME + "内", "函南町平井１２３４－５" + NAME,
])
def test_location_with_no_or_number_before_name(villa, syn, location):
    record = make(villa, syn, location=location)
    assert villa.level(syn, record) != "確定", record["villa"]


# ---------------------------------------------------------------- L8-6 所在地の名前の後ろの括弧

# L8-6: 「駅」があり交通の語・数字だけの括弧（[ ] でも）と、番号だけの括弧は A。
@pytest.mark.parametrize("tail", [
    "（函南駅 徒歩10分）", "（函南駅からバス5分）", "[函南駅]", "［熱海駅 バス15分］",
    "(55-361）", "（123）",
])
def test_station_or_number_bracket_is_a(villa, syn, tail):
    level, record = judged(villa, syn, "headline", "中古戸建",
                           location="函南町平井" + NAME + tail)
    assert level == "確定", record["villa"]
    assert [(v["id"], v["basis"]) for v in record["villa"]] == [("T001", "A")]


# L8-6: 「」の駅の注記、交通以外の語がある括弧、括弧の後ろに言葉がある形は A にしない。
@pytest.mark.parametrize("tail", [
    "「函南駅」", "（函南駅前の管理事務所）", "[管理事務所]", "（55-361）そば",
])
def test_other_bracket_is_not_a(villa, syn, tail):
    record = make(villa, syn, location="函南町平井" + NAME + tail)
    assert villa.level(syn, record) == "不明", record["villa"]


# ---------------------------------------------------------------- L8-7 names

# L8-7: 確定なら確定の名前だけ（不明の名前は混ぜない）。
@pytest.mark.parametrize("machi,description,official", [
    ("函南町", "月影ニュータウン内の住宅。" + NAME + "まで車5分", "月影ニュータウン"),
    ("函南町", NAME + "内の住宅。月影ニュータウンまで車5分", NAME),
    ("伊豆の国市", NAME + "内の住宅。月影ニュータウン内の住宅", "月影ニュータウン"),  # 市町違いは不明の側
])
def test_names_only_confirmed(villa, syn, machi, description, official):
    record = make(villa, syn, machi=machi, location=machi, description=description)
    assert villa.level(syn, record) == "確定", record["villa"]
    assert villa.names(syn, record) == [official]


# ---------------------------------------------------------------- L8-8 前半

# L8-8: 「名前＋分譲地＋種別」は C にしない。
@pytest.mark.parametrize("word", ["中古戸建", "売戸建", "売地", "土地"])
def test_bunjochi_type_is_not_c(villa, syn, word):
    # HO06 V3: 大字が一致しない所在地では、今も不明
    record = make(villa, syn, location="函南町丹那", headline=NAME + "分譲地" + word)
    assert villa.level(syn, record) == "不明", record["villa"]


# ---------------------------------------------------------------- L12-1 述語の直後・修飾の「、」

COMMA_PRED = ["内に位置する", "内にある", "内に建つ", "別荘地内にある", "に建つ", "に佇む"]
COMMA_MOD = ["開放感あふれる眺望が魅力の", "自然豊かな環境に包まれた", "南向き、日当たり良好な"]


def comma_forms(noun, end="", before="", name=NAME):
    """述語の直後の「、」と、修飾の中の「、」の両方の形。"""
    after = [before + name + p + "、" + m + noun + end for p in COMMA_PRED for m in COMMA_MOD]
    inside = [before + name + p + "南向き、日当たり良好な" + noun + end for p in SOME_PRED]
    return after + inside


# L12-1: 種別のはっきりした名詞で文が終われば、「、」があっても確定。
@pytest.mark.parametrize("noun", SPECIFIC_NOUNS)
def test_comma_with_specific_noun(villa, syn, noun):
    assert not_as(villa, syn, comma_forms(noun)) == []


# L12-1: 名詞の後ろは、です・記号で終わってよい。
@pytest.mark.parametrize("end", ["。", "です", "です。", "！", "。温泉付き"])
def test_comma_form_sentence_endings(villa, syn, end):
    assert not_as(villa, syn, comma_forms("戸建", end)) == []


# L12-1: 契約に引いた実例の書き方（種辞書）。
@pytest.mark.parametrize("machi,text", [
    ("函南町", N + "内に位置する、開放感あふれる眺望が魅力の戸建"),
    ("熱海市", "南熱海ガ丘別荘地内にある、自然豊かな環境に包まれた戸建"),
])
def test_comma_contract_examples(villa, seed, machi, text):
    level, record = judged(villa, seed, "description", text, machi=machi, location=machi)
    assert level == "確定", record["villa"]


# L12-1: 種別のはっきりしない名詞は、「、」のある形では確定にしない。
@pytest.mark.parametrize("noun", GENERIC_NOUNS + ["売土地", "古家付き土地"])
def test_comma_with_generic_noun(villa, syn, noun):
    assert confirmed_among(villa, syn, comma_forms(noun) + comma_forms(noun, "です")) == []


# L12-1: 同じ形でも、名詞が物件でなければ確定にしない。
@pytest.mark.parametrize("noun", [
    "カフェ", "管理事務所", "温泉", "露天風呂", "不動産会社", "集会所", "ホテル", "公園", "商店",
    "戸建専門の会社", "平屋風のレストラン", "ログハウス風の管理棟",
])
def test_comma_with_other_noun(villa, syn, noun):
    assert confirmed_among(villa, syn, comma_forms(noun)) == []


# L12-1: 文が名詞（＋です・記号）で終わらなければ確定にしない。
@pytest.mark.parametrize("tail", [
    "を販売する会社", "も掲載中", "で温泉付き", "、函南駅まで車10分", "の隣", "など", "を望む高台",
    "に泊まれる宿", "480万円",
])
def test_comma_form_must_end_at_noun(villa, syn, tail):
    assert confirmed_among(villa, syn, comma_forms("戸建", tail)) == []


# L12-1・L9〜L11: 「、」を許しても、ほかの条件はそのまま掛かる。
@pytest.mark.parametrize("rest", [
    "内にある、向かいの戸建", "内に位置する、裏手の平屋", "内にある、当社管理の戸建",
    "内にある、多数の戸建", "内にある、駅まで車5分の戸建", "内にある、熱海から近い戸建",
    "内にある、相場より割安な戸建", "内にある、静かな戸建ではありません",
    "内にある、静かな戸建です（区域外）", "内にある、古さは否めない戸建と思われがち",
    "内にある、緑豊かで閑静な環境と抜群の眺望と温泉の権利をあわせ持つ戸建",
])
def test_comma_form_keeps_other_conditions(villa, syn, rest):
    assert confirmed_among(villa, syn, [NAME + rest]) == []


# 設計§2の原則（対象物件そのものが中にある根拠がある時だけ）: 比べる・たとえる話は確定にしない。
@pytest.mark.parametrize("rest", [
    "内の別荘と比べて、お得な戸建", "内に匹敵する、眺望の戸建", "内にあるような、静かな戸建",
])
def test_comma_form_comparison(villa, syn, rest):
    assert confirmed_among(villa, syn, [NAME + rest]) == []


# L12-1・L9-1: 主語が違う文は、同じ形でも確定にしない。
@pytest.mark.parametrize("before", [
    "当社は", "最寄りのスーパーは", "姉妹物件は", "本物件ではなく", "弟の家は", "向かいは",
    "徒歩圏の", "参考にした成約事例は",
])
def test_comma_form_other_subject(villa, syn, before):
    assert confirmed_among(villa, syn, comma_forms("戸建", before=before)) == []


# ---------------------------------------------------------------- L12-2 述語＋本物件は／当物件は

# L12-2: 「名前（＋別荘地）＋述語＋本物件は／当物件は」は B。
@pytest.mark.parametrize("subject", ["本物件は", "当物件は"])
@pytest.mark.parametrize("pred", ["に佇む", "に建つ", "にある", "に位置する",
                                  "別荘地に佇む", "別荘地内に建つ"])
def test_this_property_after_predicate(villa, syn, pred, subject):
    text = NAME + pred + subject + "、土地面積238㎡建物面積88.09㎡の戸建"
    for field in FIELDS:
        level, record = judged(villa, syn, field, text)
        assert level == "確定", (field, record["villa"])
        assert [(v["id"], v["basis"]) for v in record["villa"]] == [("T001", "B")]


# L12-2: 述語でない語、ほかの主語は確定にしない。
@pytest.mark.parametrize("rest", [
    "の近くに建つ本物件は", "を望む高台に建つ本物件は", "に隣接する本物件は", "まで車5分の本物件は",
    "に建つ別荘は", "にあるカフェは", "に建つ当社は", "に建つ姉妹物件は", "にある管理事務所は",
    "に建つ隣の物件は", "にある本物件の売主は", "にあると思われる本物件は",
])
def test_other_subject_after_predicate(villa, syn, rest):
    text = NAME + rest + "、南向きの中古戸建です"
    assert confirmed_among(villa, syn, [text]) == []


# L12-2・L9〜L11: 本物件の形でも、ほかの条件はそのまま掛かる。
@pytest.mark.parametrize("tail", [
    "区域外の土地に建つ戸建", "当社売主の戸建", "多数の実績がある戸建", "区画内かは要確認の戸建",
])
def test_this_property_keeps_other_conditions(villa, syn, tail):
    assert confirmed_among(villa, syn, [NAME + "に建つ本物件は、" + tail]) == []


# L12-2・L9-1 前: 前の条件は同じ。
@pytest.mark.parametrize("before", ["当社は", "姉妹物件は", "弟の家は"])
def test_this_property_other_before(villa, syn, before):
    text = before + NAME + "に建つ本物件は、南向きの中古戸建です"
    assert confirmed_among(villa, syn, [text]) == []


# ---------------------------------------------------------------- L12-3 名前の前の飾りの句

# L12-3: 禁止の語を含まない「〜、」の句は、名前の前にあってよい。
@pytest.mark.parametrize("phrase", [
    "緑豊かで閑静な高台、", "眺望良好な南向き、", "陽当たり抜群の角地、",
])
def test_decorative_phrase_before_name(villa, syn, phrase):
    texts = [phrase + NAME + "内の中古戸建です。", phrase + NAME + "内の土地",
             phrase + NAME + "に建つ本物件は、南向きの中古戸建です"]
    assert not_as(villa, syn, texts) == []


# L12-3: 「平家建の」「戸建の」が直前に付く「別荘」は、種別のはっきりした物とみなす。
@pytest.mark.parametrize("form", ["平家建の", "戸建の"])
def test_decorated_villa_noun(villa, syn, form):
    text = "緑豊かで閑静な高台、" + NAME + "別荘地内の温泉付き、" + form + "別荘です。"
    assert not_as(villa, syn, [text]) == []


# L12-3: 契約に引いた実例の書き方（種辞書）。
def test_decorative_contract_example(villa, seed):
    text = "緑豊かで閑静な高台、三井伊豆山別荘地内の温泉付き、平家建の別荘です。"
    level, record = judged(villa, seed, "description", text, machi="熱海市", location="熱海市伊豆山")
    assert level == "確定", record["villa"]


# L12-3: 建物の形が直前に付かない「別荘」と、ほかのはっきりしない名詞は確定にしない。
@pytest.mark.parametrize("noun", [
    "別荘", "人気の別荘", "平家建の眺めの良い別荘", "平家建の住宅", "戸建の物件", "平家建の家",
])
def test_undecorated_villa_noun(villa, syn, noun):
    text = "緑豊かで閑静な高台、" + NAME + "別荘地内の温泉付き、" + noun + "です。"
    assert confirmed_among(villa, syn, [text]) == []


# L12-3: 句に「は」「が」「も」「から」「まで」「へ」「分」「徒歩」「車」「近」「隣」「弊社」「当社」があれば不可。
@pytest.mark.parametrize("word,phrase", [
    ("は", "人気は抜群、"), ("が", "私たちが管理、"), ("も", "別荘も扱う、"),
    ("から", "駅から遠い、"), ("まで", "駅まで遠い、"), ("へ", "熱海へ続く道、"),
    ("分", "駅5分、"), ("徒歩", "徒歩圏、"), ("車", "車で楽々、"), ("近", "スーパー近く、"),
    ("隣", "お隣、"), ("弊社", "弊社管理、"), ("当社", "当社売主、"),
])
def test_phrase_with_banned_word(villa, syn, word, phrase):
    assert word in phrase
    texts = [phrase + NAME + "内の中古戸建です。", phrase + NAME + "に建つ",
             phrase + NAME + "内の中古戸建、南向き"]
    assert confirmed_among(villa, syn, texts) == []


# L12-3・L9-1・L7-2: ほかの物件や向かいの話は「飾りの句」ではない。
@pytest.mark.parametrize("phrase", ["姉妹物件、", "他の物件、", "向かい、", "道を挟んで向かい、"])
def test_phrase_about_another_property(villa, syn, phrase):
    assert confirmed_among(villa, syn, [phrase + NAME + "内の中古戸建です。"]) == []


# L12-3: 「、」で終わっていない言葉が前にある時は、今のとおり当てない。
@pytest.mark.parametrize("phrase", ["緑豊かな高台", "静かな高台の先の", "閑静な高台の"])
def test_phrase_without_comma(villa, syn, phrase):
    assert confirmed_among(villa, syn, [phrase + NAME + "内の中古戸建です。"]) == []


# L12-3: 飾りの句があっても、後ろの条件はそのまま掛かる。
@pytest.mark.parametrize("rest", [
    "内のカフェです。", "内の土地を高価買取中", "を望む高台の戸建です。", "に隣接する土地です。",
    "内の管理事務所です。", "内の中古戸建ではありません。",
])
def test_phrase_keeps_other_conditions(villa, syn, rest):
    assert confirmed_among(villa, syn, ["緑豊かで閑静な高台、" + NAME + rest]) == []


# ---------------------------------------------------------------- L12-4 人・所有者を表す語

# L12-4: 修飾に人・所有者を表す語があれば確定にしない。
@pytest.mark.parametrize("phrase", [
    "友人の", "管理人の", "知人の", "親戚の", "所有者の", "オーナーの", "売主の",
])
def test_person_in_modifier(villa, syn, phrase):
    texts = [NAME + p + phrase + n + e for p in SOME_PRED for n in ("家", "別荘", "中古戸建", "平屋")
             for e in ("", "です")]
    texts += [NAME + "内にある、" + phrase + "戸建"]
    assert confirmed_among(villa, syn, texts) == []


# ---------------------------------------------------------------- L12-5 不明のまま

# L12-5: 括弧の札だけ、「別荘地！」で始まるだけ、「別荘地で過ごす」は不明。
@pytest.mark.parametrize("text", [
    "【" + NAME + "】家庭菜園の楽しめる中古戸建",
    "[" + NAME + "] 吹抜けと木の窓が魅力の住まい",
    NAME + "別荘地！移築した古民家！",
    NAME + "別荘地！中古戸建",
    NAME + "別荘地で過ごす静かな時間",
    NAME + "別荘地で過ごす、南向きの戸建",
])
def test_left_unknown(villa, syn, text):
    # HO06 V3: 大字が一致しない所在地では、今も不明
    assert not_as(villa, syn, [text], "不明", location="函南町丹那") == []


# L12-5: 飾りの言葉が前に付いた「別荘地で過ごす」も確定にしない。
def test_spend_time_with_decoration(villa, syn):
    assert confirmed_among(villa, syn, ["自然豊かな" + NAME + "別荘地で過ごす静かな時間"]) == []
