# -*- coding: utf-8 -*-
"""富士山可視度 F5: 番地・丁目の略の読み取りと推定（fujilot）の独立試験。FUJI-20261227-HO03

根拠は docs/tasks/20261227_fuji_f5_contract.md の L1〜L5（番号は L の項番）と冒頭の「一番の決まり」、
設計 docs/tasks/20261226_fuji_f5_design.md の §4・§5（Y1・Y2・Y6・Y7）、外部RV01 D1、要件 SPEC §14 AKIYA-FUJI-02。
場所（fujiplace.Place）は試験が作る。fujiplace.choose の答えはここでは確かめない。
"""
import gzip
import importlib
from pathlib import Path

import pytest

import fujilot
import fujiplace
from fuji_harness import BUNDLE, CHOU, CITY, OOAZA, chou, city_row, index_of, oaza, row
from fuji_lot_harness import city_file, line, lot_notices, write_lots

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _forget_loaded():
    """読込と知らせの覚えを、試験ごとに捨てる。"""
    importlib.reload(fujilot)
    yield
    importlib.reload(fujilot)


def place(level, city, name):
    return fujiplace.Place(level, name, row(level, city, "" if level == CITY else name), "")


HIRAI = place(OOAZA, "函南町", "平井")
IMAIZUMI = place(OOAZA, "富士市", "今泉")
CHOME1 = place(CHOU, "富士市", "今泉1丁目")
BUNDLED = place(BUNDLE, "富士市", "中之郷〜（2地区）")
NOWHERE = fujiplace.Place("", "", None, "市町が決まらない")


def lots_of(folder, **kw):
    lots = fujilot.load_lots(write_lots(folder, **kw))
    assert lots.error == "", lots.error
    return lots


def _lot(got):
    return None if got is None else (got.oaza, got.chome, got.number, got.said)


def _est(got):
    return None if got is None else (got.lo, got.hi, got.by)


# ================================================================ L1 番地の読み取り
@pytest.mark.parametrize("location,number,said", [
    ("函南町平井123", "123", False),                        # A
    ("静岡県田方郡函南町平井1689-55", "1689-55", False),      # A-B（郡つき）
    ("函南町平井123-4-5", "123-4-5", False),                # A-B-C
    ("函南町平井123番地", "123", True),                     # A番地
    ("函南町平井123番", "123", False),                      # A番
    ("函南町平井123番4", "123-4", False),                   # A番B
    ("函南町平井123番地4", "123-4", True),                  # A番地B
    ("函南町平井123番地の4", "123-4", True),                # A番地のB
    ("函南町平井123番4-5", "123-4-5", False),               # A番B-C
    ("函南町平井１２３－４", "123-4", False),                  # 全角
    ("函南町平井１２３番地の４", "123-4", True),
    ("函南町平井0123-004", "123-4", False),                 # 頭の0は取る
    ("函南町平井字上ノ原123-4", "123-4", False),              # 「字」と書いた小字
    ("函南町平井地番123", "123", True),                     # L1-6 所在地に「地番」
    ("函南町平井123（地番）", "123", True),                   # L1-5・6
    ("函南町平井123-4 富士見荘", "123-4", False),             # 枝番が在れば、空白の後ろの建物の名前は無視（L-ホ）
    ("函南町函南町平井123", "123", False),                   # L1-2 市町名の繰り返し
    ("函南町大字平井123", "123", False),                     # L1-2 「大字」
])
def test_read_lot_forms(location, number, said):
    assert _lot(fujilot.read_lot(location, HIRAI)) == ("平井", 0, number, said)


@pytest.mark.parametrize("location", [
    "函南町平井",                      # 番地が無い
    "函南町平井約300坪",
    "函南町平井の土地123",
    "函南町平井小松ケ原123",             # 「字」と書いていない小字
    "函南町丹那、平井123",               # 名前が先頭でない
    "函南町ゆとりの里平井123",
    "函南町平井123他",                  # L1-5
    "函南町平井123外",
    "函南町平井123ほか",
    "函南町平井123一部",
    "函南町平井123の一部",
    "函南町平井123の内",
    "函南町平井123付近",
    "函南町平井123号",
    "函南町平井123番地4号",
    "函南町平井123(他に畑あり)",
    "函南町平井123、456",               # 後ろに数字＝複数の番地
    "函南町平井123・456",
    "函南町平井123,456",
    "函南町平井123 456",
    "函南町平井123〜125",
    "函南町平井123及び124",
    "函南町平井123他2筆",
    "函南町平井123-4-5-6",              # 3段を超える
    "函南町平井1丁目123",                # 大字の後ろの丁目は番地の形でない
])
def test_read_lot_refuses_unclear_places(location):
    """一番の決まり: 読み方に迷いがあれば読まない。"""
    assert fujilot.read_lot(location, HIRAI) is None


# L1-5（裁定 L-ロ）: 番地の直後（空白なし）が数の単位・字の枝番なら読まない
@pytest.mark.parametrize("location", [
    "函南町平井100坪", "函南町平井3区画", "函南町平井2筆", "函南町平井5棟", "函南町平井300m", "函南町平井2km",
    "函南町平井120㎡", "函南町平井1丁目", "函南町平井123番地乙", "函南町平井123-ロ", "函南町平井123甲",
])
def test_read_lot_refuses_a_unit_or_letter_branch_right_after(tmp_path, location):
    assert fujilot.read_lot(location, HIRAI, lots_of(tmp_path)) is None      # 丁目の無い大字（L1-7 は掛からない）


@pytest.mark.parametrize("location,said", [
    ("函南町平井123番 富士見荘", False), ("函南町平井123（地番）", True), ("函南町平井123番 角地", False),
])
def test_read_lot_other_text_after_is_still_ignored(tmp_path, location, said):
    assert _lot(fujilot.read_lot(location, HIRAI, lots_of(tmp_path))) == ("平井", 0, "123", said)


# ---------------------------------------------------------------- L1-5（裁定 L-ニ）: 直後に続いてよい物の方を決める
def refused_without_chome(tmp_path, location):
    """丁目の無い表を渡す（L1-7 で None になって、L1-5 を確かめ損ねないように）。"""
    return fujilot.read_lot(location, HIRAI, lots_of(tmp_path)) is None


# L1-5: 契約が名指しする8例
@pytest.mark.parametrize("location", [
    "函南町平井100坪", "函南町平井1丁目", "函南町平井123番地乙", "函南町平井123-ロ",
    "函南町平井500万円", "函南町平井3LDK", "函南町平井123番地先", "函南町平井123番地コーポ",
])
def test_read_lot_refuses_the_ruling_examples(tmp_path, location):
    assert refused_without_chome(tmp_path, location)


# L1-5: 直後は、終わり・空白・かっこ・区切りだけ。空白なしでほかの文字が続く時は読まない
@pytest.mark.parametrize("location", [
    "函南町平井123富士見荘", "函南町平井123番地富士見荘", "函南町平井123番富士見荘", "函南町平井123番地ハイツ",
    "函南町平井123の土地", "函南町平井123円", "函南町平井123億", "函南町平井123先",
    "函南町平井3DK", "函南町平井5分", "函南町平井10台", "函南町平井30年", "函南町平井2階建",
    "函南町平井123帖", "函南町平井123ha", "函南町平井123反",
    "函南町平井123〜", "函南町平井123-", "函南町平井123:角地", "函南町平井123『角地』",
])
def test_read_lot_refuses_any_other_character_right_after(tmp_path, location):
    assert refused_without_chome(tmp_path, location)


# L1-5（裁定 L-ハ の例。L-ニ に含まれる）: 字の枝番は「の」やハイフンの仲間を挟んでも読まない
@pytest.mark.parametrize("location", [
    "函南町平井123番地の丙", "函南町平井123‐イ", "函南町平井123の丙", "函南町平井123−甲",
    "函南町平井123番地のハイツ富士",
])
def test_read_lot_refuses_a_letter_branch_behind_a_joiner(tmp_path, location):
    assert refused_without_chome(tmp_path, location)


# L1-5②: 番地・番・枝番・「地番」の明記が在る形でも、空白の後ろが数の単位（m・km は大文字も）・「先」なら読まない。
# 対照は test_read_lot_allowed_after（同じ形の後ろに建物の名前などが続く物は読む）
@pytest.mark.parametrize("location", [
    "函南町平井123番地 丁目", "函南町平井123番地 坪", "函南町平井123番地 区画", "函南町平井123番地 筆",
    "函南町平井123番地 棟", "函南町平井123番地 m", "函南町平井123番地 km", "函南町平井123番地 M",
    "函南町平井123番地 KM", "函南町平井123番地 平米", "函南町平井123番地 平方メートル", "函南町平井123番地 メートル",
    "函南町平井123番地 万円", "函南町平井123番地 億円", "函南町平井123番地 円", "函南町平井123番地 先",
    "函南町平井123番地 Ｍ", "函南町平井123番地 ㎞", "函南町平井123番地 ㍍",
    "函南町平井123番 坪", "函南町平井123-4 坪", "函南町平井123番4 万円", "函南町平井地番123 坪",
])
def test_read_lot_refuses_a_unit_after_a_space(tmp_path, location):
    assert refused_without_chome(tmp_path, location)


# L1-5①（裁定 L-ホ）: 数だけの形（番地・番・枝番・「地番」の明記が無い）は、空白の後ろにかっこ・区切りのほかの
# 文字が続けば読まない
@pytest.mark.parametrize("location", [
    "函南町平井3 LDK", "函南町平井5 分", "函南町平井1 台", "函南町平井2 階建", "函南町平井10 年",
    "函南町平井3 反", "函南町平井123 ha", "函南町平井123 富士見荘", "函南町平井123 角地",
    "函南町平井123　売地", "函南町平井123 の土地", "函南町平井字上ノ原123 富士見荘",
])
def test_read_lot_refuses_text_after_a_space_behind_a_bare_number(tmp_path, location):
    assert refused_without_chome(tmp_path, location)


# L1-5: 空白は、全角・タブ・改行も、続く分を全部飛ばした先の文字を見る
@pytest.mark.parametrize("location", [
    "函南町平井123  富士見荘", "函南町平井123\t富士見荘", "函南町平井123\n富士見荘", "函南町平井123　　富士見荘",
    "函南町平井123番地  坪", "函南町平井123番地\t坪", "函南町平井123番地\n坪", "函南町平井123番地　　万円",
    "函南町平井123-4 \r\n m",
])
def test_read_lot_looks_past_every_space(tmp_path, location):
    assert refused_without_chome(tmp_path, location)


# L1-5（裁定 L-ニ で足した語）: 周辺・近く・近隣・隣・及び・および は、番地の後ろのどこに在っても読まない
# （直後の文字や L-ホ では落ちない形で確かめる）
@pytest.mark.parametrize("location", [
    "函南町平井123番地 周辺", "函南町平井123（周辺）", "函南町平井123番地 近く", "函南町平井123、近く",
    "函南町平井123番地 駅の近く", "函南町平井123-4 近隣", "函南町平井123（近隣）", "函南町平井123番 隣",
    "函南町平井123・隣地あり", "函南町平井123番地 及び山林", "函南町平井123-4 および山林", "函南町平井123番地周辺",
])
def test_read_lot_refuses_the_added_words_anywhere_after(tmp_path, location):
    assert refused_without_chome(tmp_path, location)


# L1-5: 直後が空白・かっこ・区切りで読める形。後ろの文字（建物の名前・「（地番）」）は無視する
@pytest.mark.parametrize("location,number,said", [
    ("函南町平井123 ", "123", False),
    ("函南町平井123 \n", "123", False),
    # 番地・番・枝番・「地番」の明記が在る形は、空白の後ろの文字を無視する
    ("函南町平井123番地 富士見荘", "123", True),
    ("函南町平井123番地 コーポ富士", "123", True),
    ("函南町平井123番地  富士見荘", "123", True),
    ("函南町平井123番地\n富士見荘", "123", True),
    ("函南町平井123番 富士見荘", "123", False),
    ("函南町平井123-4　富士見荘", "123-4", False),
    ("函南町平井123-4\t角地", "123-4", False),
    ("函南町平井123-4-5 富士見荘", "123-4-5", False),
    ("函南町平井123番4 角地", "123-4", False),
    ("函南町平井123番地4 角地", "123-4", True),
    ("函南町平井123番地の4 角地", "123-4", True),
    ("函南町平井123番4-5 角地", "123-4-5", False),
    ("函南町平井1689-55 売地", "1689-55", False),
    ("函南町平井地番123 富士見荘", "123", True),
    # 数だけの形でも、空白の後ろがかっこ・区切りなら読む
    ("函南町平井123 （富士見荘）", "123", False),
    ("函南町平井123  （富士見荘）", "123", False),
    ("函南町平井123 (地番)", "123", True),
    ("函南町平井123\n【売地】", "123", False),
    ("函南町平井123 ［角地］", "123", False),
    ("函南町平井123 「角地」", "123", False),
    ("函南町平井123 、角地", "123", False),
    ("函南町平井123　　、角地", "123", False),
    ("函南町平井123 。", "123", False),
    ("函南町平井123 ・角地", "123", False),
    ("函南町平井123 ,角地", "123", False),
    ("函南町平井123 /角地", "123", False),
    # 空白なしのかっこ・区切り
    ("函南町平井123（富士見荘）", "123", False),
    ("函南町平井123［角地］", "123", False),
    ("函南町平井123[地番]", "123", True),
    ("函南町平井123「富士見荘」", "123", False),
    ("函南町平井123【売地】", "123", False),
    ("函南町平井123)角地", "123", False),
    ("函南町平井123]角地", "123", False),
    ("函南町平井123」角地", "123", False),
    ("函南町平井123】角地", "123", False),
    ("函南町平井123、角地", "123", False),
    ("函南町平井123。角地", "123", False),
    ("函南町平井123番地。", "123", True),
    ("函南町平井123番地の4、角地", "123-4", True),
    ("函南町平井123,角地", "123", False),
    ("函南町平井123，角地", "123", False),
    ("函南町平井123・角地", "123", False),
    ("函南町平井123/角地", "123", False),
    ("函南町平井123／角地", "123", False),
    ("函南町平井123､角地", "123", False),
    ("函南町平井123･角地", "123", False),
    # 空白の後ろの単位の決まりは、かっこ・区切りの後ろには効かせない
    ("函南町平井123(坪単価は別紙)", "123", False),
    ("函南町平井123 （坪）", "123", False),
    ("函南町平井123番地（円満）", "123", True),
    ("函南町平井123、万野原", "123", False),
    ("函南町平井123番地、先着順", "123", True),
    ("函南町平井123番地 、坪", "123", True),
    ("函南町平井123・平米単価応相談", "123", False),
    ("函南町平井123【区画図あり】", "123", False),
    ("函南町平井123番地「棟上げ済」", "123", True),
    ("函南町平井123番地／M棟", "123", True),
])
def test_read_lot_allowed_after(tmp_path, location, number, said):
    assert _lot(fujilot.read_lot(location, HIRAI, lots_of(tmp_path))) == ("平井", 0, number, said)


# L1-4・5: かっこの中の番地にも、直後の決まりが掛かる
def test_read_lot_number_in_parentheses_followed_by_other_text():
    assert fujilot.read_lot("富士市今泉1丁目37番（808-2先）", CHOME1) is None


# L1-5（裁定 L-ニ の理由）: 所在地の無い掲載のカードの本文（価格・間取り・面積・道のり）で番地を読まない。
# 同じ数の番地の行が表に在っても推定を出さない
CARD_TEXTS = [
    "函南町平井500万円", "函南町平井 500万円", "函南町平井５００万円", "函南町平井 1,980万円",
    "函南町平井3LDK", "函南町平井３ＬＤＫ", "函南町平井3LDK 土地200㎡",
    "函南町平井100坪", "函南町平井 100坪", "函南町平井200㎡", "函南町平井 200 m2", "函南町平井 100 万円",
    "函南町平井5分", "函南町平井 徒歩5分", "函南町平井80m先", "函南町平井 2km", "函南町平井 300 m",
    "函南町平井 3 LDK", "函南町平井　３　ＳＬＤＫ", "函南町平井 3\nLDK", "函南町平井 5 分", "函南町平井 1 台",
    "函南町平井 2 階建", "函南町平井 10 年", "函南町平井 3 反", "函南町平井 123 富士見荘", "函南町平井 300 M",
]
CARD_NUMBERS = ["1", "2", "3", "5", "10", "80", "100", "123", "200", "300", "500", "1980"]


@pytest.mark.parametrize("location", CARD_TEXTS)
def test_card_text_never_becomes_a_lot(tmp_path, location):
    lots = lots_of(tmp_path, cities={"函南町": [line("平井", n, r100=(30, 40)) for n in CARD_NUMBERS]})
    index = index_of([oaza("函南町", "平井"), city_row("函南町")])
    assert fujilot.read_lot(location, HIRAI, lots) is None
    assert fujilot.estimate(location, "函南町", HIRAI, 1500, index, lots) is None
    # 対照: 同じ表・同じ大字で、番地と書いた所在地は引ける
    assert _est(fujilot.estimate("函南町平井500番地", "函南町", HIRAI, 1500, index, lots)) == (30, 40, "100m")


@pytest.mark.parametrize("location,number", [
    ("富士市今泉1丁目37番（808-2）", "808-2"),       # L1-4
    ("富士市今泉1丁目37番2号（808-2）", "808-2"),
])
def test_read_lot_number_in_parentheses(location, number):
    assert _lot(fujilot.read_lot(location, CHOME1)) == ("今泉", 1, number, True)


@pytest.mark.parametrize("location", [
    "富士市今泉1丁目37番（808-2、809）",            # かっこの中に番地が2つ
    "富士市今泉1丁目37番（808-2・809-1）",
    "富士市今泉1丁目37番2号（808-2他）",
    "富士市今泉1丁目37番2号",                     # 4の形でない「号」
])
def test_read_lot_parentheses_with_more_than_one_number(location):
    assert fujilot.read_lot(location, CHOME1) is None


def test_read_lot_chou_and_bundle_names():
    """L1-1: 町丁は丁目の数を分ける。束ねの大字は「〜」の前。"""
    assert _lot(fujilot.read_lot("富士市今泉1丁目123-4", CHOME1)) == ("今泉", 1, "123-4", False)
    assert _lot(fujilot.read_lot("富士市今泉1丁目2-232", CHOME1)) == ("今泉", 1, "2-232", False)   # 丁目は書いてある
    assert _lot(fujilot.read_lot("富士市中之郷123-4", BUNDLED)) == ("中之郷", 0, "123-4", False)


@pytest.mark.parametrize("location,where", [
    ("函南町123", place(CITY, "函南町", "函南町")),
    ("函南町平井123", NOWHERE),
    ("富士市中之郷宮町123", place(CHOU, "富士市", "中之郷宮町")),      # 「N丁目」で終わらない町丁
])
def test_read_lot_only_for_oaza_and_chome(location, where):
    assert fujilot.read_lot(location, where) is None


# ---------------------------------------------------------------- L1-7 読み方が2通り
@pytest.mark.parametrize("location", ["富士市今泉2-232", "富士市今泉２-232", "富士市今泉1-5"])
def test_read_lot_hyphen_that_may_be_chome(tmp_path, location):
    lots = lots_of(tmp_path, chomes={"富士市": {"今泉": [1, 2]}})
    assert fujilot.read_lot(location, IMAIZUMI, lots) is None


@pytest.mark.parametrize("location", ["富士市今泉2-232", "富士市今泉12-3"])
def test_read_lot_hyphen_without_table_is_refused(location):
    """lots が無い時は丁目の有無を確かめられないので読まない。"""
    assert fujilot.read_lot(location, IMAIZUMI) is None
    assert fujilot.read_lot(location, IMAIZUMI, None) is None


@pytest.mark.parametrize("location,number,said", [
    ("富士市今泉3-232", "3-232", False),       # 3丁目は無い
    ("富士市今泉2番232", "2-232", False),      # A番B は番地
    ("富士市今泉2番地232", "2-232", True),
    ("富士市今泉123-4", "123-4", False),       # 3桁は丁目の略でない
])
def test_read_lot_hyphen_that_is_a_lot(tmp_path, location, number, said):
    lots = lots_of(tmp_path, chomes={"富士市": {"今泉": [1, 2]}})
    assert _lot(fujilot.read_lot(location, IMAIZUMI, lots)) == ("今泉", 0, number, said)


def test_read_lot_chomes_belong_to_city_and_oaza(tmp_path):
    """別の市町・別の大字の丁目は数えない。"""
    lots = lots_of(tmp_path, chomes={"沼津市": {"今泉": [2]}, "富士市": {"原": [2]}})
    assert _lot(fujilot.read_lot("富士市今泉2-232", IMAIZUMI, lots)) == ("今泉", 0, "2-232", False)


# L1-7（裁定 L-イ）: 半角の1〜2桁だけ・3段・束ねの大字も、その数の丁目が在れば読み方が2通り
SHORT = [("富士市今泉2", IMAIZUMI, "今泉", "2"), ("富士市今泉2-232-1", IMAIZUMI, "今泉", "2-232-1"),
         ("富士市中之郷2-232", BUNDLED, "中之郷", "2-232")]
WITH_2 = {"富士市": {"今泉": [1, 2], "中之郷": [1, 2]}}
WITHOUT_2 = {"富士市": {"今泉": [1], "中之郷": [1]}}


@pytest.mark.parametrize("location,where,oaza_name,number", SHORT)
def test_read_lot_short_number_that_may_be_chome(tmp_path, location, where, oaza_name, number):
    assert fujilot.read_lot(location, where, lots_of(tmp_path, chomes=WITH_2)) is None


@pytest.mark.parametrize("location,where,oaza_name,number", SHORT)
def test_read_lot_short_number_without_table_is_refused(location, where, oaza_name, number):
    assert fujilot.read_lot(location, where, None) is None


@pytest.mark.parametrize("location,where,oaza_name,number",
                         [*SHORT, ("函南町平井12", HIRAI, "平井", "12")])      # 丁目の無い大字
def test_read_lot_short_number_without_that_chome_is_a_lot(tmp_path, location, where, oaza_name, number):
    lots = lots_of(tmp_path, chomes=WITHOUT_2)
    assert _lot(fujilot.read_lot(location, where, lots)) == (oaza_name, 0, number, False)


@pytest.mark.parametrize("location,said", [("富士市今泉2番地", True), ("富士市今泉2番", False)])
def test_read_lot_said_or_ban_form_stays_a_lot(tmp_path, location, said):
    lots = lots_of(tmp_path, chomes=WITH_2)
    assert _lot(fujilot.read_lot(location, IMAIZUMI, lots)) == ("今泉", 0, "2", said)


def test_read_lot_three_digits_needs_no_table():
    assert _lot(fujilot.read_lot("富士市今泉123-4", IMAIZUMI)) == ("今泉", 0, "123-4", False)


# ================================================================ L2 丁目の略
@pytest.mark.parametrize("location,number", [
    ("富士市今泉１", 1),
    ("静岡県富士市今泉１２", 12),
    ("富士市今泉１ ", 1),          # 終わりの空白は除く
    ("富士市今泉１　", 1),
    ("富士市大字今泉１", 1),
    ("富士市富士市今泉１", 1),
])
def test_read_chome(location, number):
    assert fujilot.read_chome(location, IMAIZUMI) == number


def test_read_chome_bundle():
    assert fujilot.read_chome("富士市中之郷１", BUNDLED) == 1


@pytest.mark.parametrize("location", [
    "富士市今泉1",              # 半角
    "富士市今泉12",
    "富士市今泉１２３",           # 3字
    "富士市今泉０",
    "富士市今泉１-2",            # 後ろに何か続く
    "富士市今泉１番地",
    "富士市今泉１丁目",
    "富士市今泉１（地番）",
    "富士市今泉字上１",           # 小字
    "富士市南今泉１",            # 名前が先頭でない
    "富士市今泉",
])
def test_read_chome_refuses(location):
    assert fujilot.read_chome(location, IMAIZUMI) is None


@pytest.mark.parametrize("where", [CHOME1, place(CITY, "富士市", "富士市"), NOWHERE])
def test_read_chome_only_for_oaza(where):
    assert fujilot.read_chome("富士市今泉１", where) is None


# ================================================================ L3 表の読込
def _cities():
    return {"函南町": [line("平井", "123", r100=(1, 2)), line("竈", "5", r100=(3, 4)),
                    line("富士ヶ嶺", "6", r100=(3, 4))],
            "富士市": [line("今泉", "808-2", chome=1, r100=(5, 6))]}


def test_lots_location_and_version():
    assert Path(fujilot.LOTS_DIR) == ROOT / "data" / "fujimap" / "lots"
    assert fujilot.LOTS_VERSION == 1


def test_load_lots_find_chomes_and_guess(tmp_path):
    lots = lots_of(tmp_path, cities=_cities(), chomes={"富士市": {"今泉": [1, 2, 3]}},
                   guess={"富士市": {"今泉": [1, 3]}})
    assert lots.find("函南町", "平井", 0, "123") is not None
    assert lots.find("富士市", "今泉", 1, "808-2") is not None
    for city, name, chome, number in (("函南町", "平井", 0, "124"), ("函南町", "平井", 1, "123"),
                                      ("函南町", "丹那", 0, "123"), ("富士市", "今泉", 0, "808-2"),
                                      ("三島市", "平井", 0, "123"), ("富士市", "平井", 0, "123")):
        assert lots.find(city, name, chome, number) is None, (city, name, chome, number)
    assert set(lots.chomes("富士市", "今泉")) == {1, 2, 3} and set(lots.guess("富士市", "今泉")) == {1, 3}
    for city, name in (("富士市", "原"), ("函南町", "今泉")):
        assert set(lots.chomes(city, name)) == set() and set(lots.guess(city, name)) == set()


@pytest.mark.parametrize("name", ["竃", "富士ケ嶺", "富士ガ嶺", "富士が嶺", "富士 ヶ嶺"])
def test_lots_names_allow_the_same_variants_as_fujiplace(tmp_path, name):
    lots = lots_of(tmp_path, cities=_cities())
    number = "5" if name == "竃" else "6"
    assert lots.find("函南町", name, 0, number) is not None


def test_city_file_is_read_on_first_use(tmp_path):
    """市町のファイルは、使う時に初めて読む。"""
    lots = lots_of(tmp_path, cities=_cities())
    changed = [line("平井", number, r100=(1, 2)) for number in ("997", "998", "999")]   # 行の数は index のまま
    city_file(tmp_path, "函南町").write_bytes(gzip.compress("".join(x + "\n" for x in changed).encode("utf-8")))
    assert lots.find("函南町", "平井", 0, "999") is not None


def test_default_folder_is_read_once(tmp_path, monkeypatch):
    folder = write_lots(tmp_path / "lots", cities=_cities(), guess={"富士市": {"今泉": [1]}})
    monkeypatch.setattr(fujilot, "LOTS_DIR", folder)
    first = fujilot.load_lots()
    (folder / "index.json").write_text("こわれた", encoding="utf-8")
    again = fujilot.load_lots()
    assert (first.error, again.error) == ("", "")
    assert set(again.guess("富士市", "今泉")) == {1}


BROKEN_INDEX = {
    "JSONでない": b"{\"version\": 1,",
    "文字コードが壊れている": b"\xff\xfe\x00{",
    "版違い": b"{\"version\": 2, \"cities\": {}, \"chomes\": {}, \"guess\": {}}",
    "版が文字": b"{\"version\": \"1\", \"cities\": {}, \"chomes\": {}, \"guess\": {}}",
    "版が無い": b"{\"cities\": {}, \"chomes\": {}, \"guess\": {}}",
    "全体が並び": b"[1, 2]",
}


@pytest.mark.parametrize("kind", ["フォルダが無い", "index.jsonが無い", *BROKEN_INDEX])
def test_unusable_folder_is_reported_without_raising(tmp_path, monkeypatch, capsys, kind):
    """L3 隔離: 例外を出さず error に理由（絶対パスは入れない）。知らせは1回。"""
    folder = tmp_path / "secret-lots"
    if kind != "フォルダが無い":
        write_lots(folder, cities=_cities(), guess={"富士市": {"今泉": [1]}})
        if kind == "index.jsonが無い":
            (folder / "index.json").unlink()
        else:
            (folder / "index.json").write_bytes(BROKEN_INDEX[kind])
    monkeypatch.setattr(fujilot, "LOTS_DIR", folder)
    capsys.readouterr()
    lots = fujilot.load_lots()
    fujilot.load_lots()
    for _ in range(2):
        assert lots.find("函南町", "平井", 0, "123") is None
        assert set(lots.guess("富士市", "今泉")) == set() and set(lots.chomes("富士市", "今泉")) == set()
    assert isinstance(lots.error, str) and lots.error
    assert "secret-lots" not in lots.error and tmp_path.name not in lots.error
    assert len(lot_notices(capsys.readouterr().out)) == 1


@pytest.mark.parametrize("kind", ["無い", "gzipでない", "途中で切れている", "UTF-8でない"])
def test_one_broken_city_file_only_stops_that_city(tmp_path, capsys, kind):
    lots = lots_of(tmp_path, cities=_cities(), chomes={"函南町": {"平井": [1]}}, guess={"函南町": {"平井": [1]}})
    path = city_file(tmp_path, "函南町")
    if kind == "無い":
        path.unlink()
    else:
        path.write_bytes({"gzipでない": b"plain text", "途中で切れている": path.read_bytes()[:-12],
                          "UTF-8でない": gzip.compress(b"\xff\xfe\x00\t0\t1\n")}[kind])
    capsys.readouterr()
    for _ in range(3):
        assert lots.find("函南町", "平井", 0, "123") is None
    assert lots.find("富士市", "今泉", 1, "808-2") is not None
    assert set(lots.guess("函南町", "平井")) == {1} and set(lots.chomes("函南町", "平井")) == {1}
    assert len(lot_notices(capsys.readouterr().out)) == 1


# ---------------------------------------------------------------- L3 壊れた行は、その1件だけ
BAD_LINES = {
    "項目が足りない": "平井\t0\t500\t0\t1\t2",
    "数でない": "平井\t0\t500\t0\t\t\t高\t9\t\t",
    "loがhiより大きい": line("平井", "500", r100=(50, 40)),
    "100を超える": line("平井", "500", r100=(0, 101)),
    "0より小さい": line("平井", "500", r100=(-1, 50)),
    "丁目が数でない": "平井\t一\t500\t0\t\t\t1\t2\t\t",
}


@pytest.mark.parametrize("kind", list(BAD_LINES))
def test_bad_line_only_drops_that_lot(tmp_path, capsys, kind):
    lots = lots_of(tmp_path, cities={"函南町": [line("平井", "123", r100=(1, 2)), BAD_LINES[kind],
                                              line("平井", "124", r100=(3, 4))]})
    index = index_of([oaza("函南町", "平井"), city_row("函南町")])
    capsys.readouterr()
    assert fujilot.estimate("函南町平井500", "函南町", HIRAI, 1500, index, lots) is None
    assert _est(fujilot.estimate("函南町平井123", "函南町", HIRAI, 1500, index, lots)) == (1, 2, "100m")
    assert _est(fujilot.estimate("函南町平井124", "函南町", HIRAI, 1500, index, lots)) == (3, 4, "100m")
    assert len(lot_notices(capsys.readouterr().out)) <= 1


# ================================================================ L4 半径
@pytest.mark.parametrize("area,expected", [
    (1, 50), (498, 50), (498.2, 50),            # (50/2.24)^2 = 498.246...
    (498.3, 100), (499, 100), (1992, 100), (1992.9, 100),   # (100/2.24)^2 = 1992.98...
    (1993, 200), (1994, 200), (7971, 200), (7971.9, 200),   # (200/2.24)^2 = 7971.93...
    (7972, None), (100000, None),
])
def test_radius_bounds(area, expected):
    assert fujilot.radius(area) == expected


@pytest.mark.parametrize("area", [None, 0, -1, True, False, "500", "", float("nan"), float("inf"), float("-inf")])
def test_radius_of_unusable_area(area):
    assert fujilot.radius(area) is None


# ================================================================ L5 推定
INDEX = index_of([
    oaza("函南町", "平井", mn=12, med=40, mx=95), city_row("函南町"),
    oaza("富士市", "今泉", mn=0, med=20, mx=95), city_row("富士市"),
    chou("富士市", "今泉1丁目", mn=0, med=5, mx=20),
    chou("富士市", "今泉2丁目", mn=0, med=0, mx=0, n60=0, nt=0),      # zero
    chou("富士市", "今泉3丁目", na=3, mn=0, med=5, mx=20),             # 一部未評価
    chou("富士市", "今泉4丁目", n=0, na=1, g=12.5),                    # 評価した点が無い
    chou("富士市", "今泉5丁目", mn=1, med=2, mx=3),                    # 略とみてよい数に無い
    chou("富士市", "今泉12丁目", mn=30, med=40, mx=50),
    dict(chou("富士市", "今泉7丁目"), max="高い"),                      # 壊れた行
    oaza("富士市", "中之郷", mx=40), oaza("富士市", "中之郷下", mx=30),
    chou("富士市", "中之郷1丁目", mn=7, med=8, mx=9),
])

LOT_CITIES = {
    "函南町": [
        line("平井", "1689-55", r50=(10, 20), r100=(30, 40), r200=(50, 60)),
        line("平井", "2", r50=(10, 20), r200=(50, 60)),               # 100m の値が無い
        line("平井", "3", block=1, r100=(30, 40)),                    # 住居表示の町で同じ数の街区が在る
    ],
    "富士市": [
        line("今泉", "808-2", chome=1, r100=(11, 12)),
        line("今泉", "808-2", r100=(21, 22)),
        line("今泉", "5", r100=(31, 32)),
        line("今泉", "2-232", r100=(41, 42)),
        line("中之郷", "123-4", r100=(51, 52)),
    ],
    "三島市": [line("平井", "1689-55", r100=(71, 72))],
}
GUESS = {"富士市": {"今泉": [1, 2, 3, 4, 6, 7, 12], "中之郷": [1]}}


@pytest.fixture
def table(tmp_path):
    return lots_of(tmp_path, cities=LOT_CITIES, guess=GUESS, chomes={"富士市": {"今泉": [1, 2]}})


def estimate(lots, location, where, area=1500, machi=None):
    machi = where.row["city"] if machi is None and where.row else machi or ""
    return _est(fujilot.estimate(location, machi, where, area, INDEX, lots))


@pytest.mark.parametrize("area,expected", [
    (400, (10, 20, "50m")), (1500, (30, 40, "100m")), (5000, (50, 60, "200m")), (9000, None),
])
def test_estimate_lot_by_radius(table, area, expected):
    assert estimate(table, "函南町平井1689-55", HIRAI, area) == expected


@pytest.mark.parametrize("area", [None, True, 0, float("nan")])
def test_estimate_lot_needs_area(table, area):
    assert estimate(table, "函南町平井1689-55", HIRAI, area) is None


def test_estimate_does_not_borrow_another_radius(table):
    """L5-4。"""
    assert estimate(table, "函南町平井2", HIRAI, 1500) is None
    assert estimate(table, "函南町平井2", HIRAI, 400) == (10, 20, "50m")


@pytest.mark.parametrize("location,expected", [
    ("函南町平井3", None),                              # 住居表示の番号かもしれない
    ("函南町平井3番", None),
    ("函南町平井3番地", (30, 40, "100m")),
    ("函南町平井地番3", (30, 40, "100m")),
    ("函南町平井3（地番）", (30, 40, "100m")),
])
def test_estimate_block_number_needs_to_be_said(table, location, expected):
    assert estimate(table, location, HIRAI) == expected


def test_estimate_lot_uses_chome_and_bundle_name(table):
    assert estimate(table, "富士市今泉1丁目808-2", CHOME1) == (11, 12, "100m")
    assert estimate(table, "富士市今泉808-2", IMAIZUMI) == (21, 22, "100m")
    assert estimate(table, "富士市中之郷123-4", BUNDLED) == (51, 52, "100m")


@pytest.mark.parametrize("location,where", [
    ("函南町平井1689-55", place(CITY, "函南町", "函南町")),
    ("函南町平井1689-55", NOWHERE),
    ("函南町平井1689-55他", HIRAI),
    ("函南町平井9999", HIRAI),                         # 表に無い
    ("函南町丹那、平井1689-55", HIRAI),
])
def test_estimate_is_absent_when_unclear(table, location, where):
    assert estimate(table, location, where, machi="函南町") is None


def test_estimate_lot_of_hyphen_that_may_be_chome(table, tmp_path):
    assert estimate(table, "富士市今泉2-232", IMAIZUMI) is None
    other = lots_of(tmp_path / "nochome", cities=LOT_CITIES)
    assert estimate(other, "富士市今泉2-232", IMAIZUMI) == (41, 42, "100m")


# ---------------------------------------------------------------- L5-1・3 丁目の略（Y1）
@pytest.mark.parametrize("location,expected", [
    ("富士市今泉１", (0, 20, "1丁目")),          # ok の町丁
    ("富士市今泉２", (0, 0, "2丁目")),           # zero（全部評価済み）
    ("富士市今泉１２", (30, 50, "12丁目")),
    ("富士市今泉３", None),                    # 一部未評価
    ("富士市今泉４", None),                    # 評価した点が無い
    ("富士市今泉６", None),                    # 町丁の行が無い
    ("富士市今泉７", None),                    # 町丁の行が壊れている
])
def test_estimate_chome(table, location, expected):
    assert estimate(table, location, IMAIZUMI) == expected


@pytest.mark.parametrize("area", [None, 400, 9000])
def test_estimate_chome_needs_no_area(table, area):
    assert estimate(table, "富士市今泉１", IMAIZUMI, area) == (0, 20, "1丁目")


def test_estimate_chome_of_bundle(table):
    assert estimate(table, "富士市中之郷１", BUNDLED) == (7, 9, "1丁目")


def test_full_width_number_never_becomes_a_lot(table):
    """L5-3: 丁目の略と読める所在地は、略とみてよい一覧に無くても番地の推定を出さない。"""
    assert estimate(table, "富士市今泉５", IMAIZUMI) is None          # 番地「5」の行も、町丁5丁目の行もある
    assert estimate(table, "富士市今泉番地5", IMAIZUMI) is None        # 形でない
    assert estimate(table, "富士市今泉5番地", IMAIZUMI) == (31, 32, "100m")   # 対照: 番地の行は引ける


@pytest.mark.parametrize("location", ["富士市今泉１-2", "富士市今泉１丁目", "富士市今泉字上１"])
def test_no_chome_estimate_when_something_follows(table, location):
    got = estimate(table, location, IMAIZUMI)
    assert got is None or not got[2].endswith("丁目")


def test_estimate_without_usable_table(tmp_path):
    lots = fujilot.load_lots(tmp_path / "missing")
    assert lots.error
    for location, where in (("函南町平井1689-55", HIRAI), ("富士市今泉１", IMAIZUMI)):
        assert estimate(lots, location, where) is None


# ================================================================ L1-6（裁定 L-ヘ。FUJI-20261228-HO05）
# said が真になるのは、その番号に結び付いた書き方だけ（外部RV ERV01 D1、要件 SPEC §14 AKIYA-FUJI-02）。
# 下の表と所在地は全部、試験が作った値。否定の例は、L1-5 がほかの理由で None にする字（数字・「外」など）を使わない。
BLOCK_CITIES = {   # どの行も住居表示の街区の印つき（L5-2: said が真の時だけ推定が出る）
    "函南町": [
        line("平井", "123", block=1, r100=(30, 40)),
        line("平井", "123-4", block=1, r100=(33, 44)),
        line("平井", "123-4-5", block=1, r100=(35, 46)),
    ],
    "富士市": [
        line("今泉", "37", chome=1, block=1, r100=(13, 14)),
        line("今泉", "808-2", chome=1, block=1, r100=(15, 16)),
    ],
}
BLOCK_EST = {"123": (30, 40, "100m"), "123-4": (33, 44, "100m"), "123-4-5": (35, 46, "100m")}


# L1-6②③: 番号の直前の「地番」（間は空白・コロン）と、番号のすぐ後ろの「地番」だけのかっこは真。街区の行でも推定が出る
@pytest.mark.parametrize("location,number", [
    # ②
    ("函南町平井地番 123-4", "123-4"),
    ("函南町平井地番：123", "123"),
    ("函南町平井地番:123", "123"),
    ("函南町平井地番　123", "123"),
    ("函南町平井地番  123", "123"),
    ("函南町平井地番 ： 123", "123"),
    ("函南町平井 地番123", "123"),
    ("函南町平井字上ノ原地番123", "123"),
    ("函南町平井地番123-4-5", "123-4-5"),
    ("函南町平井地番123番4", "123-4"),
    ("函南町平井地番１２３－４", "123-4"),
    # ③（かっこの種類・空白・全角・枝番）
    ("函南町平井123-4 (地番)", "123-4"),
    ("函南町平井123番（地番）", "123"),
    ("函南町平井123番[地番]", "123"),
    ("函南町平井123番4（地番）", "123-4"),
    ("函南町平井123-4-5（地番）", "123-4-5"),
    ("函南町平井123 [地番]", "123"),
    ("函南町平井123「地番」", "123"),
    ("函南町平井123【地番】", "123"),
    ("函南町平井123｢地番｣", "123"),
    ("函南町平井123（ 地番 ）", "123"),
    ("函南町平井123（　地番　）", "123"),
    ("函南町平井123  （地番）", "123"),
    ("函南町平井123　（地番）", "123"),
    ("函南町平井１２３（地番）", "123"),
    ("函南町平井字上ノ原123（地番）", "123"),
    ("函南町平井123（地番） 富士見荘", "123"),
    ("函南町平井123（地番）、角地", "123"),
    # ①（番号の直後の「番地」は、後ろに離れた「地番」の語が在っても真のまま）
    ("函南町平井123番地（地番図あり）", "123"),
])
def test_said_when_tied_to_the_number(tmp_path, location, number):
    lots = lots_of(tmp_path, cities=BLOCK_CITIES)
    assert _lot(fujilot.read_lot(location, HIRAI, lots)) == ("平井", 0, number, True)
    assert estimate(lots, location, HIRAI) == BLOCK_EST[number]


# L1-6: それ以外の所の「地番」「番地」は数えない。番地は読むが said は偽で、街区の行は推定を出さない（L5-2）
@pytest.mark.parametrize("location,number", [
    # 契約が名指しする例
    ("函南町平井123（地番図あり）", "123"),
    ("函南町平井123番（地番不明）", "123"),
    ("函南町平井123、地番は要確認", "123"),
    # 番号のすぐ後ろのかっこでも、中が「地番」だけでない
    ("函南町平井123(地番図あり)", "123"),
    ("函南町平井123 （地番図あり）", "123"),
    ("函南町平井123（地番不明）", "123"),
    ("函南町平井123（地番・宅地）", "123"),
    ("函南町平井123（地番、宅地）", "123"),
    ("函南町平井123（地番　地目）", "123"),
    ("函南町平井123（地番は要確認）", "123"),
    ("函南町平井123（地番あり）", "123"),
    ("函南町平井123（地番図）", "123"),
    ("函南町平井123（旧地番）", "123"),
    ("函南町平井123（仮地番）", "123"),
    ("函南町平井123[地番図あり]", "123"),
    ("函南町平井123「地番図あり」", "123"),
    ("函南町平井123【地番図あり】", "123"),
    ("函南町平井123-4（地番図あり）", "123-4"),
    ("函南町平井123番4（地番不明）", "123-4"),
    ("函南町平井123-4-5（地番図あり）", "123-4-5"),
    # 番号との間に、区切り・別のかっこ・ほかの語が在る
    ("函南町平井123、地番", "123"),
    ("函南町平井123番 地番", "123"),
    ("函南町平井123-4 地番", "123-4"),
    ("函南町平井123-4-5 地番図あり", "123-4-5"),
    ("函南町平井123、（地番）", "123"),
    ("函南町平井123・（地番）", "123"),
    ("函南町平井123／（地番）", "123"),
    ("函南町平井123（富士見荘）（地番）", "123"),
    ("函南町平井123（富士見荘） 地番図あり", "123"),
    # 「番地」も、番号の直後（空白なし）でなければ数えない
    ("函南町平井123（番地不明）", "123"),
    ("函南町平井123、番地は要確認", "123"),
    ("函南町平井123番 番地不明", "123"),
    ("函南町平井123-4 番地", "123-4"),
])
def test_not_said_when_the_word_is_not_tied(tmp_path, location, number):
    lots = lots_of(tmp_path, cities=BLOCK_CITIES)
    assert _lot(fujilot.read_lot(location, HIRAI, lots)) == ("平井", 0, number, False)
    assert estimate(lots, location, HIRAI) is None
    assert estimate(lots, f"函南町平井地番{number}", HIRAI) == BLOCK_EST[number]       # 対照: 同じ行は引ける


# L1-6: 番号より前に離れた「地番」、閉じていない・種類の違うかっこは、読まないか said が偽（どちらでも推定は出ない）
@pytest.mark.parametrize("location", [
    "函南町平井字上ノ原地番図あり123", "函南町平井字上ノ原地番は123",
    "函南町平井123（地番", "函南町平井123（地番]", "函南町平井123(地番」", "函南町平井123）地番（",
])
def test_word_before_or_broken_brackets_never_counts(tmp_path, location):
    lots = lots_of(tmp_path, cities=BLOCK_CITIES)
    got = fujilot.read_lot(location, HIRAI, lots)
    assert got is None or got.said is False
    assert estimate(lots, location, HIRAI) is None
    assert estimate(lots, "函南町平井字上ノ原地番123", HIRAI) == BLOCK_EST["123"]     # 対照


# L5-2: 「N丁目A番」の形も、街区の行は said が真の時だけ推定が出る（L1-4 のかっこの中の番地は真）
@pytest.mark.parametrize("location,number,said,expected", [
    ("富士市今泉1丁目37番", "37", False, None),
    ("富士市今泉1丁目37番（地番図あり）", "37", False, None),
    ("富士市今泉1丁目37番（地番不明）", "37", False, None),
    ("富士市今泉1丁目37番、地番は要確認", "37", False, None),
    ("富士市今泉1丁目37（地番図あり）", "37", False, None),
    ("富士市今泉1丁目37番地", "37", True, (13, 14, "100m")),
    ("富士市今泉1丁目37番（地番）", "37", True, (13, 14, "100m")),
    ("富士市今泉1丁目地番37", "37", True, (13, 14, "100m")),
    ("富士市今泉1丁目37番（808-2）", "808-2", True, (15, 16, "100m")),
    ("富士市今泉1丁目37番2号（808-2）", "808-2", True, (15, 16, "100m")),
])
def test_block_row_under_a_chome(tmp_path, location, number, said, expected):
    lots = lots_of(tmp_path, cities=BLOCK_CITIES)
    assert _lot(fujilot.read_lot(location, CHOME1, lots)) == ("今泉", 1, number, said)
    assert estimate(lots, location, CHOME1) == expected


# L1-5①・L1-6: 離れた「地番」では、数だけの形の後ろの文字（単位・間取り・建物の名前）を無視しない
SPACE_CITIES = {"函南町": [line("平井", n, r100=(30, 40)) for n in ("2", "3", "5", "10", "123")]}


@pytest.mark.parametrize("location,number", [
    ("函南町平井 3 LDK（地番図あり）", "3"),                 # 外部RV D1 の例
    ("函南町平井3 LDK (地番図あり)", "3"),
    ("函南町平井　３　ＬＤＫ（地番図あり）", "3"),
    ("函南町平井 3\nLDK 地番図あり", "3"),
    ("函南町平井 5 分（地番不明）", "5"),
    ("函南町平井 10 年、地番は要確認", "10"),
    ("函南町平井 2 階建【地番図あり】", "2"),
    ("函南町平井123 富士見荘（地番）", "123"),               # 契約が名指しする例
    ("函南町平井123 地番", "123"),
    ("函南町平井123 地番図あり", "123"),
    ("函南町平井123 角地 地番は要確認", "123"),
    ("函南町平井字上ノ原123 富士見荘（地番図あり）", "123"),
])
def test_detached_word_does_not_open_text_after_a_bare_number(tmp_path, location, number):
    lots = lots_of(tmp_path, cities=SPACE_CITIES)
    assert fujilot.read_lot(location, HIRAI, lots) is None
    assert estimate(lots, location, HIRAI) is None
    assert estimate(lots, f"函南町平井地番{number}", HIRAI) == (30, 40, "100m")       # 対照: 同じ行は引ける


# L1-5①の対照: 番号に結び付いた「地番」（②③）が在れば、数だけでも後ろの文字を無視する
@pytest.mark.parametrize("location", ["函南町平井地番3 LDK（地番図あり）", "函南町平井3（地番） LDK"])
def test_tied_word_keeps_ignoring_text_after(tmp_path, location):
    lots = lots_of(tmp_path, cities=SPACE_CITIES)
    assert _lot(fujilot.read_lot(location, HIRAI, lots)) == ("平井", 0, "3", True)
    assert estimate(lots, location, HIRAI) == (30, 40, "100m")


# L1-7・L2・L5: 丁目の在る大字で、読み方が2通りの形と丁目の略
TWO_WAYS = dict(
    cities={"富士市": [
        line("今泉", "1", r100=(63, 64)), line("今泉", "2", r100=(61, 62)), line("今泉", "2-232", r100=(41, 42)),
        line("今泉", "2-232-1", r100=(43, 44)), line("中之郷", "2-232", r100=(45, 46)),
    ]},
    chomes={"富士市": {"今泉": [1, 2], "中之郷": [1, 2]}},
    guess={"富士市": {"今泉": [1]}},
)


# L1-7: said が偽なら、離れた「地番」が在っても読み方が2通りのまま（読まない）
@pytest.mark.parametrize("location,where,tied,expected", [
    ("富士市今泉2（地番図あり）", IMAIZUMI, "富士市今泉地番2", (61, 62, "100m")),
    ("富士市今泉2 （地番不明）", IMAIZUMI, "富士市今泉2（地番）", (61, 62, "100m")),
    ("富士市今泉2、地番は要確認", IMAIZUMI, "富士市今泉地番：2", (61, 62, "100m")),
    ("富士市今泉2-232（地番図あり）", IMAIZUMI, "富士市今泉2-232（地番）", (41, 42, "100m")),
    ("富士市今泉２-232（地番・宅地）", IMAIZUMI, "富士市今泉地番２-232", (41, 42, "100m")),
    ("富士市今泉2-232 地番図あり", IMAIZUMI, "富士市今泉地番 2-232", (41, 42, "100m")),
    ("富士市今泉2-232、地番", IMAIZUMI, "富士市今泉2-232 (地番)", (41, 42, "100m")),
    ("富士市今泉2-232-1（地番不明）", IMAIZUMI, "富士市今泉2-232-1（地番）", (43, 44, "100m")),
    ("富士市中之郷2-232（地番図あり）", BUNDLED, "富士市中之郷2-232（地番）", (45, 46, "100m")),
])
def test_detached_word_does_not_settle_a_chome_or_lot(tmp_path, location, where, tied, expected):
    lots = lots_of(tmp_path, **TWO_WAYS)
    assert fujilot.read_lot(location, where, lots) is None
    assert estimate(lots, location, where) is None
    got = fujilot.read_lot(tied, where, lots)                                      # 対照: 結び付いた書き方は読む
    assert got is not None and got.said is True
    assert estimate(lots, tied, where) == expected


# L1-7: A番の形は番地と読む（離れた「地番」が在っても said は偽のまま。街区の印の無い行は推定が出る）
def test_ban_form_stays_a_lot_and_is_not_said(tmp_path):
    lots = lots_of(tmp_path, **TWO_WAYS)
    assert _lot(fujilot.read_lot("富士市今泉2番（地番不明）", IMAIZUMI, lots)) == ("今泉", 0, "2", False)
    assert estimate(lots, "富士市今泉2番（地番不明）", IMAIZUMI) == (61, 62, "100m")


# L2・L5-1・3: 丁目の略の後ろに離れた「地番」が在れば、丁目の略でも番地1でもない
@pytest.mark.parametrize("location", [
    "富士市今泉１（地番図あり）", "富士市今泉１ 地番図あり", "富士市今泉１、地番は要確認",
])
def test_chome_shorthand_with_a_detached_word_gives_nothing(tmp_path, location):
    lots = lots_of(tmp_path, **TWO_WAYS)
    assert fujilot.read_chome(location, IMAIZUMI) is None
    assert fujilot.read_lot(location, IMAIZUMI, lots) is None
    assert estimate(lots, location, IMAIZUMI) is None
    assert estimate(lots, "富士市今泉１", IMAIZUMI) == (0, 20, "1丁目")             # 対照: 丁目の略の正常
    assert estimate(lots, "富士市今泉１（地番）", IMAIZUMI) == (63, 64, "100m")       # 対照: 番地1の行は引ける


# ---------------------------------------------------------------- L-ヘ の細かい形（裁定 787e7b26。FUJI-20261228-HO05）
# ②③の空白はタブ・改行も。③の後ろに別のかっこが続いても、初めのかっこで真
@pytest.mark.parametrize("location,number", [
    ("函南町平井地番\t123", "123"),
    ("函南町平井地番\n123", "123"),
    ("函南町平井123\t（地番）", "123"),
    ("函南町平井123-4\r\n（地番）", "123-4"),
    ("函南町平井123（\t地番\n）", "123"),
    ("函南町平井123（地番）（宅地）", "123"),
])
def test_said_with_tab_newline_and_a_following_bracket(tmp_path, location, number):
    lots = lots_of(tmp_path, cities=BLOCK_CITIES)
    assert _lot(fujilot.read_lot(location, HIRAI, lots)) == ("平井", 0, number, True)
    assert estimate(lots, location, HIRAI) == BLOCK_EST[number]


# ④のかっこの中の「地番」つきの番地は真（N丁目A番の形）
def test_said_for_a_lot_with_the_word_inside_the_chome_brackets(tmp_path):
    lots = lots_of(tmp_path, cities=BLOCK_CITIES)
    location = "富士市今泉1丁目37番（地番808-2）"
    assert _lot(fujilot.read_lot(location, CHOME1, lots)) == ("今泉", 1, "808-2", True)
    assert estimate(lots, location, CHOME1) == (15, 16, "100m")


# ③のかっこは () [] 「」【】だけ。二重のかっこ・〔〕・『』は数えない（番地は読めるが said は偽）
@pytest.mark.parametrize("location", [
    "函南町平井123((地番))", "函南町平井123（（地番））", "函南町平井123番 〔地番〕", "函南町平井123番 『地番』",
])
def test_other_or_double_brackets_do_not_count(tmp_path, location):
    lots = lots_of(tmp_path, cities=BLOCK_CITIES)
    assert _lot(fujilot.read_lot(location, HIRAI, lots)) == ("平井", 0, "123", False)
    assert estimate(lots, location, HIRAI) is None
    assert estimate(lots, "函南町平井地番123", HIRAI) == BLOCK_EST["123"]             # 対照: 同じ行は引ける


# 読まない形: 〔〕『』は L1-5 のかっこでないので、番号の直後でも、数だけの番地の空白の後ろでも読まない。
# 「A-B番地」は L1-3 に無い形
@pytest.mark.parametrize("location,number", [
    ("函南町平井123〔地番〕", "123"),
    ("函南町平井123『地番』", "123"),
    ("函南町平井123 〔地番〕", "123"),
    ("函南町平井123 『地番』", "123"),
    ("函南町平井123-4番地", "123-4"),
])
def test_forms_that_are_not_read(tmp_path, location, number):
    lots = lots_of(tmp_path, cities=BLOCK_CITIES)
    assert fujilot.read_lot(location, HIRAI, lots) is None
    assert estimate(lots, location, HIRAI) is None
    assert estimate(lots, f"函南町平井地番{number}", HIRAI) == BLOCK_EST[number]       # 対照: 同じ行は引ける
