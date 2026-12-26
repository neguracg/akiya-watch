# -*- coding: utf-8 -*-
"""契約R（題名の先頭の名前＋所在地の大字＝basis T）の独立試験。AW-20261226-HO06

# @owns 題名の先頭の名前と所在地の大字による確定（契約R1〜R5）の独立試験

正本: docs/tasks/20261226_ho06_contract.md の R と V・X・Y（裁定。Rより優先）。既存の規則は docs/tasks/20261225_r13_contract.md の L。
辞書は一時ファイル（名称は架空）と、公開済みの docs/research/20261225_villa_areas_seed.csv。
条件1〜6は、確定になる1つの例を1か所だけ変えた対で見る。通信しない。
"""
import re
from pathlib import Path

import pytest

import fujiview
import synth_pages as sp
import villa
import villaview
import watch
from bs4 import BeautifulSoup
from carryover_harness import _real_filters, item, ok, site
from sync_harness import NODE, Browser, FakeServer, VillaWorld
from test_villa import OLD_VERSION, SYN_ROWS, write_dict

SEED = Path(__file__).resolve().parent.parent / "docs" / "research" / "20261225_villa_areas_seed.csv"
N = "星見台高原"                  # T001。函南町:平井。別名 星野・星の丘（どちらも正式名の一部でない）
LOC = "函南町平井1234"
TITLE = N + "　富士山眺望の家"
REASON = "題名の先頭に名前（所在地の大字も一致）"
ROWS = SYN_ROWS + [
    ("T101", "霧の里", "", "函南町:畑", "確認済"),
    ("T102", "三日月の丘", "", "函南町:平井南", "確認済"),
    ("T103", "朝霧台", "", "函南町:平井；三島市", "確認済"),
    ("T104", "緑の台", "", "伊豆市:八幡；伊豆市:柳瀬", "確認済"),
    ("T105", "大岡の丘", "", "沼津市:大岡", "確認済"),
    ("T106", "潮風の森", "", "熱海市:網代", "確認済"),
]


@pytest.fixture(scope="module")
def dic(tmp_path_factory):
    return villa.load(write_dict(tmp_path_factory.mktemp("r") / "d.csv", rows=ROWS))


@pytest.fixture(scope="module")
def seed():
    return villa.load(SEED)


def make(dic, headline=TITLE, *, machi="函南町", location=LOC, description="", comment=""):
    judged = villa.judge(dic, machi=machi, location=location, headline=headline, description=description,
                         comment=comment)
    return {"machi": machi, "location": location, "text": headline, **judged}


def assert_t(dic, record, area_id="T001"):
    assert record["villa"] == [{"id": area_id, "basis": "T", "where": "見出し"}]
    assert (villa.level(dic, record), record["villa_unnamed"]) == ("確定", False)


def assert_unknown(dic, record):
    """名前は出ているが、確定にも T にもしない（今の判定のまま＝不明）。"""
    assert [v for v in record["villa"] if v["basis"] == "T"] == []
    assert villa.level(dic, record) == "不明", record["villa"]


# ---------------------------------------------------------------- R1 全部を満たす

TITLES = [
    TITLE, N, "星の丘　眺望良好の中古別荘",                      # 別名（正式名の一部でない）も使える
    "【" + N + "】温泉権利付の家", "[" + N + "]南向き", "「" + N + "」南向き", "『" + N + "』南向き",
    "（" + N + "）南向き", "〔" + N + "〕南向き", "《" + N + "》南向き",
    N + "別荘地第2期　南向き", N + "分譲地3区画　南向き", N + "2丁目　南向き",
    N + "　富士山を望む中古別荘", N + "　海まで徒歩5分",                             # R4
    N + "　ログハウス眺望良好",                                                       # V1: カタカナは落とさない
]


@pytest.mark.parametrize("headline", TITLES)
def test_title_and_oaza_confirm(dic, headline):
    assert_t(dic, make(dic, headline))


@pytest.mark.parametrize("location", [
    "函南町大字平井", "函南町字平井", "田方郡函南町平井1-2", "静岡県 田方郡 函南町 平井",
])
def test_location_forms(dic, location):
    assert_t(dic, make(dic, location=location))


# R1-4: 説明（カード全文）に名前があるだけ・別の id の打ち消しでは、落とさない
@pytest.mark.parametrize("description", [
    TITLE + " 980万円 函南町平井 土地面積 330㎡", "月影ニュータウンまで車5分",
    "月影ニュータウン内ではありません", "駅前ではありません",                    # V2: その名前の後ろだけ
])
def test_plain_description_keeps_t(dic, description):
    # X4: 対象の id だけを見る（説明に出る別の id の記録は L2 のとおり残ってよい）
    record = make(dic, description=description)
    assert [v for v in record["villa"] if v["id"] == "T001"] == [{"id": "T001", "basis": "T", "where": "見出し"}]
    assert villa.level(dic, record) == "確定"


# ---------------------------------------------------------------- R1-1 確認済・題名の先頭

# 条件1: status だけが違う対
def test_only_confirmed_status(dic):
    kw = {"machi": "熱海市", "location": "熱海市網代"}
    assert_t(dic, make(dic, "潮風の森　眺望の家", **kw), "T106")
    unconfirmed = make(dic, "海原の森　眺望の家", **kw)
    assert (unconfirmed["villa"], villa.level(dic, unconfirmed)) == ([], "")


# 条件1: 題名の先頭でない・開き括弧が2つ
@pytest.mark.parametrize("headline", [
    "売地　" + N + "　眺望", "☆" + N + "　眺望", "【【" + N + "】】南向き", "東" + N + "　眺望",
])
def test_name_not_at_head(dic, headline):
    record = make(dic, headline)
    assert [v for v in record["villa"] if v["basis"] == "T"] == []
    assert villa.level(dic, record) != "確定"


# ---------------------------------------------------------------- R1-2 短縮名・地区名（公開の辞書）

@pytest.mark.parametrize("area_id,name,machi,oaza", [
    ("V001", "南箱根ダイヤランド", "函南町", "平井"),
    ("V004", "伊豆富士見高原小松ヶ原", "伊豆の国市", "奈古谷"),
    ("V014", "あじろ南熱海が丘", "熱海市", "下多賀"),
    ("V017", "芙蓉の森林", "裾野市", "須山"),
    ("V019", "東急天城高原", "伊豆市", "冷川"),
    # V6: 同じ長さの書き違いと、正式名の一部でない「小松ヶ原別荘地」は使える
    ("V004", "伊豆富士見高原小松ケ原", "伊豆の国市", "奈古谷"),
    ("V004", "小松ヶ原別荘地", "伊豆の国市", "奈古谷"),
    ("V014", "あじろ南熱海ガ丘", "熱海市", "下多賀"),
])
def test_full_names_and_other_aliases(seed, area_id, name, machi, oaza):
    assert_t(seed, make(seed, name + "　眺望の家", machi=machi, location=machi + oaza), area_id)


@pytest.mark.parametrize("title,machi,oaza", [
    ("ダイヤランド", "函南町", "平井"),
    ("ダイヤランド別荘地", "函南町", "平井"),
    ("小松ケ原", "伊豆の国市", "奈古谷"),                      # ヶ・ケ の差は同じ
    ("南熱海が丘", "熱海市", "下多賀"),
    ("南熱海ガ丘", "熱海市", "下多賀"),                        # が・ガ の差は同じ
    ("天城湯ケ島ハイランド", "伊豆市", "大平柿木"),
    ("富士見平", "伊豆市", "大野"),
    ("新十里木地区", "裾野市", "須山"),                        # 地区名
    ("あしたか地区", "裾野市", "須山"),
])
def test_short_and_district_names(seed, title, machi, oaza):
    assert_unknown(seed, make(seed, title + "　眺望の家", machi=machi, location=machi + oaza))


# 条件3: 大字の無い辞書の行は対象外
def test_row_without_oaza(seed):
    assert_unknown(seed, make(seed, "伊豆エメラルドタウン　眺望の家"))


# ---------------------------------------------------------------- R1-3 市町と大字

@pytest.mark.parametrize("machi,location", [
    ("三島市", "三島市平井1234"), ("", LOC), ("三島市", LOC),
    ("函南町", "函南町丹那"), ("函南町", "函南町"), ("函南町", "平井1234"),
    ("函南町", "函南町平井付近"), ("函南町", "函南町平井周辺"), ("函南町", "函南町平井近く"),
    ("函南町", "函南町平井他"), ("函南町", "函南町平井外"),
    ("函南町", "函南町平井南1-2"),                              # 辞書のより長い大字
])
def test_town_and_oaza_must_match(dic, machi, location):
    assert_unknown(dic, make(dic, machi=machi, location=location))


# 条件3: 実在のより長い大字（fujiview の表）に当たる時は、長い方で見る
@pytest.mark.parametrize("name,area_id,machi,short,longer", [
    ("霧の里", "T101", "函南町", "畑", "畑毛"),
    ("大岡の丘", "T105", "沼津市", "大岡", "大岡下石田"),
])
def test_longer_real_oaza(dic, name, area_id, machi, short, longer):
    assert {short, longer} <= set(fujiview.load_table()[machi])
    title = name + "　眺望の家"
    assert_t(dic, make(dic, title, machi=machi, location=machi + short + "123"), area_id)
    assert_unknown(dic, make(dic, title, machi=machi, location=machi + longer + "123"))


# 条件3: 市町と大字は辞書の同じ組で見る。組が複数ある行は、どれでもよい
def test_town_oaza_pairs(dic):
    assert_t(dic, make(dic, "朝霧台　眺望の家"), "T103")
    assert_unknown(dic, make(dic, "朝霧台　眺望の家", machi="三島市", location="三島市平井"))
    for oaza in ("八幡", "柳瀬"):
        assert_t(dic, make(dic, "緑の台　眺望の家", machi="伊豆市", location="伊豆市" + oaza), "T104")


# ---------------------------------------------------------------- R1-4 打ち消し

@pytest.mark.parametrize("kw", [
    {"location": "函南町平井（" + N + "近く）"},
    {"description": N + "まで車5分"},
    {"description": N + "の近くの一般住宅"},
    {"description": N + "ではありません"},
    {"description": TITLE + " 980万円 " + N + "管理事務所まで3分"},
    {"headline": TITLE + "　" + N + "まで車3分"},
], ids=["所在地", "まで", "近く", "ではない", "全文の管理事務所", "題名の2つ目"])
def test_denial_in_any_field(dic, kw):
    assert_unknown(dic, make(dic, **kw))


# ---------------------------------------------------------------- R1-5 名前の直後

AFTER = [
    "近く", "外", "まで車5分", "を望む高台", "入口",
    "　徒歩5分", "　車5分", "　バス10分", "　1.5km",
    "に近い家", "風の家", "並みの眺望", "のような暮らし",
    "内月極駐車場", "管理センター", "内のゴルフ場",
]


@pytest.mark.parametrize("tail", AFTER)
def test_text_right_after_the_name(dic, tail):
    assert_unknown(dic, make(dic, N + tail))


# 条件5: 閉じ括弧を越えた直後も同じ
@pytest.mark.parametrize("tail", ["徒歩5分", "風の家"])
def test_text_right_after_the_bracket(dic, tail):
    assert_unknown(dic, make(dic, "【" + N + "】" + tail))


# ---------------------------------------------------------------- V1 名前の直後がひらがな・内・外

@pytest.mark.parametrize("tail", [
    "の眺めが自慢の家", "　の眺め", "で過ごす時間", "別荘地で過ごす", "分譲地にて", "第2期は好評",
    "内の友人の家", "別荘地内の友人の家", "　内装リフォーム済", "　外観リフォーム済",
])
def test_hiragana_nai_soto_after_the_name(dic, tail):
    assert_unknown(dic, make(dic, N + tail))


def test_hiragana_after_the_bracket(dic):
    assert_unknown(dic, make(dic, "【" + N + "】の家"))


# ---------------------------------------------------------------- V2 どの欄でも「〜ではない」なら T にしない

NAME_ONLY = [{"id": "T001", "basis": "名前だけ", "where": "見出し"}]


@pytest.mark.parametrize("field,text", [
    ("description", N + "内ではありません"),
    ("description", N + "内ではない"),
    ("description", N + "内ではなく町中の家"),
    ("description", N + "内でない"),
    ("description", N + "内じゃない"),
    ("description", N + "の中ではありません"),
    ("description", N + "区域ではありません"),
    ("description", N + "別荘地内ではありません"),
    ("comment", N + "内ではありません"),
    ("headline", TITLE + "　" + N + "内ではありません"),
], ids=["内ではありません", "ではない", "ではなく", "でない", "じゃない", "の中", "区域", "別荘地内", "説明欄", "題名"])
def test_not_inside_in_any_field(dic, field, text):
    record = make(dic, **{field: text})
    assert record["villa"] == NAME_ONLY                       # 根拠の種類は今のまま
    assert villa.level(dic, record) == "不明"


# ---------------------------------------------------------------- X1・X2 空白・記号を飛ばした最初の語

@pytest.mark.parametrize("tail", [
    # X1: 距離や交通（打ち消しは、題名全体で落とす条件6の語にない物を使う）
    "、徒歩5分", "（車5分）", "☆バス10分", "・1.5km", "、300m", "【5分】",
    "　近くの家", "、周辺の家", "☆入口すぐ", "（手前の角地）", "・向かいの家",
    # X2: 方角＋隣・方角＋側の
    "東隣の家", "　西隣の土地", "、北隣の区画", "　南側の一般住宅", "（東側の家）",
])
def test_next_word_is_distance_or_neighbor(dic, tail):
    assert_unknown(dic, make(dic, N + tail))


@pytest.mark.parametrize("tail", [
    "　南側道路の土地", "　富士山を望む", "　約50坪の売地",            # 裁定が挙げた対
    "、富士山眺望", "（温泉権利付）", "　200㎡の土地", "　南側バルコニーの家",
])
def test_next_word_does_not_drop_t(dic, tail):
    assert_t(dic, make(dic, N + tail))


# ---------------------------------------------------------------- Y1 名前から離れた「別荘地の外」

@pytest.mark.parametrize("field,text", [
    ("description", "当物件は別荘地外です"),
    ("description", "南向きの平坦地。なお分譲地外となります"),
    ("description", "別荘地ではありません"),
    ("description", "別荘地ではなく町内の住宅地"),
    ("description", "分譲地でない土地"),
    ("description", "別荘地じゃない静かな場所"),
    ("comment", "こちらは別荘地外です"),
    ("location", "函南町平井1234（別荘地外）"),
    ("headline", TITLE + "　分譲地ではありません"),
], ids=["別荘地外", "離れた分譲地外", "ではありません", "ではなく", "でない", "じゃない", "説明欄", "所在地", "題名"])
def test_outside_villa_land_in_any_field(dic, field, text):
    assert_unknown(dic, make(dic, **{field: text}))


# Y1: 「区域外」は本文では見ない
@pytest.mark.parametrize("description", ["都市計画区域外", "土砂災害警戒区域外です", "市街化区域外の土地"])
def test_other_kuikigai_keeps_t(dic, description):
    assert_t(dic, make(dic, description=description))


# ---------------------------------------------------------------- Y2 名前と否定の間の語・足した否定

@pytest.mark.parametrize("field,text", [
    ("description", N + "の敷地外です"),
    ("description", N + "敷地外"),
    ("description", N + "の区域内ではありません"),
    ("description", N + "には含まれません"),
    ("description", N + "は含まれない土地"),
    ("description", N + "別荘地には含まれません"),
    ("description", N + "のエリアではありません"),
    ("description", N + "の管理区域外です"),
    ("description", N + "の分譲地の中ではない"),
    ("comment", N + "の敷地外です"),
    ("location", "函南町平井1234（" + N + "の敷地外）"),
], ids=["の敷地外", "敷地外", "区域内ではない", "には含まれない", "は含まれない", "別荘地に含まれない",
        "エリア", "管理区域外", "分譲地の中", "説明欄", "所在地"])
def test_widened_denial_after_the_name(dic, field, text):
    record = make(dic, **{field: text})
    assert_unknown(dic, record)


# Y2: 「外観」「外壁」「外構」の「外」は否定でない
@pytest.mark.parametrize("description", [N + "の外観", N + "外壁塗装済", N + "の敷地の外構工事済"],
                         ids=["外観", "外壁塗装済", "外構"])
def test_exterior_words_keep_t(dic, description):
    assert_t(dic, make(dic, description=description))


# ---------------------------------------------------------------- Y3 題名の名前の直後の「前の」「下の」「対面」

@pytest.mark.parametrize("tail", [
    "前の家", "　下の土地", "、対面の角地", "（前の区画）", "☆下の平屋", "　対面",
])
def test_front_below_opposite(dic, tail):
    assert_unknown(dic, make(dic, N + tail))


@pytest.mark.parametrize("tail", ["　前面道路が広い家", "　下水道完備", "、前面道路6m"],
                         ids=["前面道路", "下水道", "前面道路6m"])
def test_road_and_drain_keep_t(dic, tail):
    assert_t(dic, make(dic, N + tail))


# ---------------------------------------------------------------- Y4 A・B・C は Y で消えない

@pytest.mark.parametrize("kw,basis,where", [
    ({"location": "函南町平井" + N, "description": "別荘地外"}, "A", "所在地"),
    ({"location": "函南町平井" + N, "headline": N + "前の家"}, "A", "所在地"),
    ({"headline": N + " 中古戸建", "description": "別荘地ではありません"}, "C", "見出し"),
    ({"headline": N + "内の中古戸建", "description": N + "の敷地外に駐車場"}, "B", "見出し"),
    ({"comment": N + "内の中古戸建です", "description": "分譲地外"}, "B", "説明"),
], ids=["A", "Aと前の", "C", "B見出し", "B説明欄"])
def test_abc_are_not_removed(dic, kw, basis, where):
    record = make(dic, **kw)
    assert record["villa"] == [{"id": "T001", "basis": basis, "where": where}]
    assert villa.level(dic, record) == "確定"


# ---------------------------------------------------------------- Y5 大字が一致しても不明の文

# 所在地を替えた既存試験の文のうち、T の形に当たらない物を、大字が一致する側に残す
@pytest.mark.parametrize("headline", [
    "値下げ" + N + "中古戸建", N + "の眺めが自慢の中古戸建",
    N + "別荘地で過ごす静かな時間", N + "別荘地で過ごす、南向きの戸建",
])
def test_still_unknown_with_matching_oaza(dic, headline):
    assert_unknown(dic, make(dic, headline))


def test_still_unknown_in_description_with_matching_oaza(dic):
    for text in ("【" + N + "】家庭菜園の楽しめる中古戸建", "[" + N + "] 吹抜けと木の窓が魅力の住まい",
                 N + "別荘地！移築した古民家！", N + "別荘地！中古戸建",
                 N + "別荘地で過ごす静かな時間", N + "別荘地で過ごす、南向きの戸建"):
        assert_unknown(dic, make(dic, "中古戸建", description=text))


# ---------------------------------------------------------------- Y6 「別荘地」「分譲地」という語にも同じ否定

@pytest.mark.parametrize("field,text", [
    ("description", "別荘地内ではありません"),
    ("description", "別荘地の外です"),
    ("description", "当別荘地には含まれません"),
    ("description", N + "の敷地の外です"),
    ("description", "分譲地の中ではありません"),
    ("comment", "別荘地内ではありません"),
    ("comment", "当別荘地には含まれません"),
    ("headline", TITLE + "　別荘地の外です"),
    ("headline", TITLE + "　別荘地内ではありません"),
], ids=["内ではない", "の外", "含まれない", "名前の敷地の外", "分譲地の中", "説明欄の内ではない", "説明欄の含まれない",
        "題名の外", "題名の内ではない"])
def test_denial_of_the_villa_land_word(dic, field, text):
    assert_unknown(dic, make(dic, **{field: text}))


@pytest.mark.parametrize("description", ["閑静な別荘地内です", "別荘地の外観", "分譲地内の外壁塗装済"],
                         ids=["内です", "外観", "外壁塗装済"])
def test_villa_land_word_without_denial_keeps_t(dic, description):
    assert_t(dic, make(dic, description=description))


# ---------------------------------------------------------------- V7 説明欄の B と T・キャンプ場の CSV

def test_comment_b_beats_t(dic):
    record = make(dic, comment=N + "内の中古戸建です")
    assert record["villa"] == [{"id": "T001", "basis": "B", "where": "説明"}]
    assert villa.level(dic, record) == "確定"


def test_camp_csv_has_the_name(dic):
    assert villaview.csv_value(dic, {**_saved(dic), "tab": "camp"}) == N


# ---------------------------------------------------------------- R1-6 題名のどこかの語・別の名前

TITLE_WORDS = [
    "区域外", "買取強化", "多数", "ご紹介", "弊社限定",                        # L11-2 と同じ一覧から
    "近く", "近隣", "近接", "隣接", "付近", "至近", "以外", "エリア外", "別荘地外", "分譲地外", "姉妹", "成約",
    "売約", "他の物件", "別の物件",
]


@pytest.mark.parametrize("word", TITLE_WORDS)
def test_word_anywhere_in_title(dic, word):
    assert_unknown(dic, make(dic, TITLE + "　" + word))


# R4: 「〇〇 桜公園近くの区画」は条件6で不明（検出漏れ）
def test_nearby_park_is_a_known_miss(dic):
    assert_unknown(dic, make(dic, N + "　桜公園近くの区画"))


@pytest.mark.parametrize("other", ["月影ニュータウン", "海原の森", "奥星見台高原"],
                         ids=["確認済", "未確認", "長い別の名前"])
def test_another_name_in_title(dic, other):
    record = make(dic, TITLE + "　" + other)
    assert [v for v in record["villa"] if v["basis"] == "T"] == []
    assert villa.level(dic, record) == "不明"


# ---------------------------------------------------------------- R1・R2 強さと、大字だけ

@pytest.mark.parametrize("kw,basis,where", [
    ({"headline": N + " 中古戸建"}, "C", "見出し"),
    ({"headline": N + "内の中古戸建"}, "B", "見出し"),
    ({"location": "函南町平井" + N}, "A", "所在地"),
    ({"description": N + "内の中古戸建"}, "B", "説明"),
    ({"location": "函南町平井（" + N + "）"}, "T", "見出し"),
], ids=["C", "見出しB", "A", "説明B", "所在地の名前だけよりT"])
def test_strength(dic, kw, basis, where):
    record = make(dic, **kw)
    assert record["villa"] == [{"id": "T001", "basis": basis, "where": where}]
    assert villa.level(dic, record) == "確定"


@pytest.mark.parametrize("headline", ["平井の中古戸建", "函南町平井　富士山眺望の家", "平井"])
def test_oaza_alone_is_nothing(dic, headline):
    record = make(dic, headline)
    assert (record["villa"], villa.level(dic, record)) == ([], "")


# ---------------------------------------------------------------- R1 表示（level・names・行・CSV・画面の根拠）

def _saved(dic, **extra):
    """今の版で T を保存した記録（判定とは独立に、読み側だけを見る）。"""
    return {"machi": "函南町", "location": "静岡県田方郡函南町平井1", "text": TITLE, "price_man": 500,
            "area_sqm": 300.0, "villa": [{"id": "T001", "basis": "T", "where": "見出し"}],
            "villa_dict": dic.version, "villa_unnamed": False, **extra}


def test_saved_t_is_confirmed(dic):
    record = _saved(dic)
    assert (villa.level(dic, record), villa.names(dic, record)) == ("確定", [N])
    assert villaview.csv_value(dic, record) == N


# 市町が合わない・未確認の id の T は確定にしない
def test_saved_t_still_needs_town_and_status(dic):
    assert villa.level(dic, _saved(dic, machi="熱海市")) == "不明"
    other = _saved(dic, machi="熱海市", villa=[{"id": "T003", "basis": "T", "where": "見出し"}])
    assert villa.level(dic, other) == ""


# R1: 行のまとめ
def test_t_spreads_to_the_row(dic):
    plain = {**_saved(dic), "text": "中古戸建", "villa": []}
    assert villa.group_confirmed(dic, [_saved(dic), plain]) is True


def _annotate(dic, record):
    data = {"tab": "sarachi", "loc": record["location"], "area": record["area_sqm"], "price": record["price_man"]}
    villaview.annotate({villaview.KEY: dic}, [record], [data])
    return data


# R1: 画面の目印と根拠の文
def test_screen_reason(dic):
    data = _annotate(dic, _saved(dic))
    assert (data.get("vm"), data.get("vn")) == ("c", [N])
    assert len(data["vw"]) == 1 and N in data["vw"][0] and REASON in data["vw"][0]
    assert data.get("vg") == {"n": [N], "w": data["vw"]}


# ---------------------------------------------------------------- R3 版が古い記録では T を使わない

@pytest.mark.parametrize("saved", [
    {"villa_dict": OLD_VERSION, "villa": [{"id": "T001", "basis": "T", "where": "見出し"}]},
    {"villa_dict": OLD_VERSION, "villa": []},
    {},
], ids=["古い版のT", "古い版の空", "項目なし"])
def test_stale_record_is_not_confirmed_by_title(dic, saved):
    record = {"machi": "函南町", "location": "静岡県田方郡函南町平井1", "text": TITLE,
              "price_man": 500, "area_sqm": 300.0, **saved}
    assert (villa.level(dic, record), villa.names(dic, record)) == ("未再判定", [])
    assert villaview.csv_value(dic, record) == ""
    data = _annotate(dic, record)
    assert data.get("vs") == 1 and "vm" not in data and "vg" not in data


# R3: 所在地で確定できる古い記録は今のまま
def test_stale_record_with_location_name_stays_confirmed(dic):
    record = {"machi": "函南町", "location": "函南町平井" + N, "text": TITLE, "villa_dict": OLD_VERSION}
    assert villa.level(dic, record) == "確定"


# ---------------------------------------------------------------- R5 変えない物

def _record(dic, **kw):
    filters = {**sp.FILTERS} if dic is None else {**sp.FILTERS, villaview.KEY: dic}
    return watch._make_record("https://h.example/1", TITLE, 500, 300.0, False, TITLE, filters,
                              location="静岡県田方郡函南町平井1", default_type="中古戸建", **kw)


def test_key_and_other_fields_do_not_change(dic):
    keep = lambda r: {k: v for k, v in r.items() if k not in ("villa", "villa_dict", "villa_unnamed")}
    with_dic = _record(dic)
    assert keep(with_dic) == keep(_record(None))
    assert with_dic["key"] == "https://h.example/1|" + TITLE and with_dic["first_seen"] is None


def test_rent_is_not_judged(dic):
    rec = _record(dic, shubetsu_override="賃貸戸建")
    assert not {"villa", "villa_dict", "villa_unnamed"} & set(rec)
    assert villaview.csv_value(dic, {**_saved(dic), "tab": "rent"}) == ""


# ---------------------------------------------------------------- 実物の読み手を通す

# R1: LIFULL売買のカードの掲載名と住所欄だけで確定になる
def test_lifull_card_is_confirmed_by_title(dic, monkeypatch):
    monkeypatch.setattr(watch, "_MACHI_NAMES", watch._build_machi_names(_real_filters()))
    table = ('<table><tr><th>交通所在地</th><th>価格</th><th>土地面積</th></tr>'
             '<tr><td>静岡県田方郡函南町平井</td><td>1000万円</td><td>200.00m²</td></tr></table>')
    html = sp.doc(f'<div class="mod-mergeBuilding--sale"><span class="bukkenName">{TITLE}</span>'
                  f'<table class="unitSummary"><tr><td>{table}</td></tr></table><a href="/kodate/b-1/">詳細</a></div>')
    (rec,) = watch._extract_lifull_cards(BeautifulSoup(html, "html.parser"),
                                         "https://www.homes.co.jp/kodate/shizuoka/kannami/list/", [],
                                         {**sp.FILTERS, villaview.KEY: dic})
    assert_t(dic, rec)


DICT_TEXT = ("id,name,aliases,towns,status,evidence,note\n"
             f"T001,{N},,函南町:平井,確認済,https://example.invalid/,\n")
PLACE = "静岡県田方郡函南町平井"


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        w = VillaWorld(tmp_path_factory.mktemp("title"), mp,
                       [site("s_a", "甲社"), site("s_c", "丙社", tab="camp"),
                        site("s_r", "丁社", tab="rent", path="chintai")], dictionary=DICT_TEXT)
        result = w.run({
            "s_a": ok(item("t", PLACE + "1-1", price=501, head=TITLE),
                      item("n", PLACE + "2-2", price=502, head="中古戸建 n")),
            "s_c": ok(item("c", PLACE + "3-3", price=600, area=1500, head=TITLE)),
            "s_r": ok(item("r", PLACE + "4-4", price=10, area=100, head=TITLE,
                           shubetsu_override="賃貸戸建", madori="4LDK")),
        })
        result.html
        return result


def _prices(browser):
    return {int(re.search(r"([\d,]+)万", r).group(1).replace(",", "")) for r in browser.view()["rows"]["mainTbl"]}


# R1・R5: 更地は切替ONで隠れ、OFFで目印つきで出る。キャンプ場土地・賃貸は今のまま
@pytest.mark.skipif(NODE is None, reason="node が無いので画面側の試験は省略")
def test_screen_toggle(report, tmp_path):
    browser = Browser(report, FakeServer(), tmp_path)
    try:
        browser.load("")
        assert _prices(browser) == {502}
        browser.toggle_villa()
        assert _prices(browser) == {501, 502}
        (row,) = [r for r in browser.view()["rows"]["mainTbl"] if "501万" in r]
        assert N in row and "別荘地" in row
        browser.toggle_villa()
        browser.tab("camp")
        assert _prices(browser) == {600} and browser.villa() is None
        browser.tab("rent")
        assert _prices(browser) == {10} and browser.villa() is None
    finally:
        browser.close()
