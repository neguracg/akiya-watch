# -*- coding: utf-8 -*-
"""富士山可視度 F2: 所在地の文字から範囲を選ぶ規則（fujiplace.choose）の独立試験。FUJI-20261226-HO02

根拠は docs/tasks/20261226_fuji_contract.md の P（番号は daaa8fe9 で書き直した §P の項番）、設計§4・§7 の X4・X6、
要件 SPEC §14 AKIYA-FUJI-02。所在地の型は docs/research/20261226_fuji/README.md の検証F。
行は max の値を全部変えてあり、選ばれた行は (細かさ, 名前, max) で見分ける。
"""
import copy

import pytest

import fujiplace
from fuji_harness import BUNDLE, CHOU, CITY, OOAZA, chou, city_row, index_of, oaza

ROWS = [
    oaza("函南町", "平井", mx=95), oaza("函南町", "丹那", mx=60), oaza("函南町", "畑", mx=10),
    oaza("函南町", "畑毛", mx=20), city_row("函南町", mx=99),
    chou("富士市", "今泉1丁目", mx=11), chou("富士市", "今泉12丁目", mx=12), oaza("富士市", "今泉", mx=13),
    oaza("富士市", "中之郷かぎあな", mx=40), oaza("富士市", "中之郷宮町", mx=30),
    oaza("富士市", "富士見台", mx=71), oaza("富士市", "富士見", mx=70), city_row("富士市", mx=98),
    oaza("熱海市", "熱海", mx=50), city_row("熱海市", mx=97),
    oaza("御殿場市", "御殿場", mx=49), oaza("御殿場市", "神山", mx=51), oaza("御殿場市", "神山平", mx=52),
    oaza("御殿場市", "竈", mx=53), city_row("御殿場市", mx=96),
    oaza("焼津市", "小川", mx=54), city_row("焼津市", mx=94),
    oaza("裾野市", "千福が丘", mx=55), city_row("裾野市", mx=93),
    oaza("富士河口湖町", "富士ヶ嶺", mx=56), city_row("富士河口湖町", mx=92),
    oaza("下田市", "1丁目", mx=57), oaza("下田市", "2丁目", mx=58), city_row("下田市", mx=91),
    oaza("静岡市葵区", "松富", mx=59), oaza("静岡市葵区", "松富上組", mx=61),
    oaza("静岡市葵区", "北", mx=62), oaza("静岡市葵区", "北沼上", mx=63), city_row("静岡市葵区", mx=90),
    oaza("伊東市", "富戸", mx=64), city_row("伊東市", mx=89),
    oaza("三島市", "大場", mx=65), city_row("三島市", mx=88),
    city_row("大井町", mx=87), city_row("沼津市", mx=86),
    oaza("長泉町", "下土狩", mx=66),   # 市町の行が無い市町
]
INDEX = index_of(ROWS)


def _place(location, machi, index=INDEX):
    return fujiplace.choose(index, location, machi)


def _picked(location, machi, index=INDEX):
    place = _place(location, machi, index)
    assert place.why == "", f"{location}: 決まらないになった ({place.why})"
    return place.level, place.name, place.row["max"]


def _assert_city(location, machi, mx):
    """市町の行に落ちる（狭い方に決めない）。市町の時の name は契約に無いので見ない。"""
    place = _place(location, machi)
    assert (place.level, place.why) == (CITY, ""), f"{location}: {place.level} {place.name} {place.why}"
    assert place.row["max"] == mx


def _assert_undecided(location, machi, why, index=INDEX):
    place = _place(location, machi, index)
    assert (place.why, place.level, place.row) == (why, "", None), f"{location} / {machi}: {place}"


# ---------------------------------------------------------------- P4① 町丁・大字の先頭一致（X6 細かさ・丁目・郡つき）
@pytest.mark.parametrize("location,machi,expected", [
    ("静岡県富士市今泉1丁目2-3", "富士市", (CHOU, "今泉1丁目", 11)),
    ("静岡県富士市今泉一丁目", "富士市", (CHOU, "今泉1丁目", 11)),        # P2 漢数字の丁目
    ("富士市今泉１丁目5", "富士市", (CHOU, "今泉1丁目", 11)),             # P2 NFKC
    ("富士市今泉十二丁目5", "富士市", (CHOU, "今泉12丁目", 12)),          # 1丁目と12丁目を取り違えない
    ("静岡県富士市今泉１", "富士市", (OOAZA, "今泉", 13)),                # P の末尾: SUUMOの「今泉１」は大字
    ("富士市今泉1-2-3", "富士市", (OOAZA, "今泉", 13)),                   # 番地があっても点・丁目にしない
    ("富士市今泉3", "富士市", (OOAZA, "今泉", 13)),
    ("静岡県田方郡函南町平井1689-55", "函南町", (OOAZA, "平井", 95)),      # 郡つき
    ("函南町大字平井", "函南町", (OOAZA, "平井", 95)),                    # P2 頭の「大字」
    ("函南町 平井", "函南町", (OOAZA, "平井", 95)),                       # P2 空白
    ("静岡県　田方郡　函南町　丹那１２３", "函南町", (OOAZA, "丹那", 60)),
    ("丹那", "函南町", (OOAZA, "丹那", 60)),                             # P2 machi が所在地に無ければ全体
    ("静岡県田方郡丹那", "函南町", (OOAZA, "丹那", 60)),                  # P2 頭の県名・郡名は除く
])
def test_prefix_match(location, machi, expected):
    assert _picked(location, machi) == expected


def test_same_length_chou_and_oaza_prefers_oaza():
    """P3: 同じ長さなら大字（広い方）。"""
    index = index_of([chou("函南町", "本町", mx=10), oaza("函南町", "本町", mx=80), city_row("函南町")])
    assert _picked("函南町本町1", "函南町", index) == (OOAZA, "本町", 80)


# ---------------------------------------------------------------- P2 表記ゆれ（name は表の名前のまま）
@pytest.mark.parametrize("location,machi,expected", [
    ("御殿場市竃123", "御殿場市", (OOAZA, "竈", 53)),
    ("御殿場市竈123", "御殿場市", (OOAZA, "竈", 53)),
    ("裾野市千福ヶ丘1", "裾野市", (OOAZA, "千福が丘", 55)),
    ("裾野市千福ケ丘1", "裾野市", (OOAZA, "千福が丘", 55)),
    ("裾野市千福ガ丘1", "裾野市", (OOAZA, "千福が丘", 55)),
    ("南都留郡富士河口湖町富士ケ嶺", "富士河口湖町", (OOAZA, "富士ヶ嶺", 56)),
    ("富士河口湖町富士が嶺", "富士河口湖町", (OOAZA, "富士ヶ嶺", 56)),
])
def test_spelling_variants(location, machi, expected):
    assert _picked(location, machi) == expected


# ---------------------------------------------------------------- P3・P7 1文字の大字／下田市の「○丁目」
@pytest.mark.parametrize("location,machi,expected", [
    ("函南町畑字向山", "函南町", (OOAZA, "畑", 10)),        # 1文字の大字は「畑毛」と束ねない
    ("函南町畑123-4", "函南町", (OOAZA, "畑", 10)),
    ("函南町畑毛12", "函南町", (OOAZA, "畑毛", 20)),
    ("静岡市葵区北123", "静岡市葵区", (OOAZA, "北", 62)),
    ("静岡市葵区北沼上1", "静岡市葵区", (OOAZA, "北沼上", 63)),
    ("下田市一丁目", "下田市", (OOAZA, "1丁目", 57)),
    ("静岡県下田市2丁目3-4", "下田市", (OOAZA, "2丁目", 58)),
])
def test_one_char_oaza_and_shimoda_chome(location, machi, expected):
    assert _picked(location, machi) == expected


@pytest.mark.parametrize("location", [
    "下田市1",              # 数字だけは丁目と読まない
    "下田市1-2",
    "下田市架空町1丁目",     # 表に無い町の中の「1丁目」を下田市の「1丁目」にしない（P4 直前が漢字）
])
def test_shimoda_does_not_invent_chome(location):
    _assert_city(location, "下田市", 91)


# ---------------------------------------------------------------- P3・P4② 途中の一致
@pytest.mark.parametrize("location,expected", [
    ("函南町「丹那」", (OOAZA, "丹那", 60)),
    ("函南町(丹那)", (OOAZA, "丹那", 60)),
    ("函南町「丹那字北」", (OOAZA, "丹那", 60)),       # 直後が「字」は採る
])
def test_middle_match_after_symbol(location, expected):
    assert _picked(location, "函南町") == expected


@pytest.mark.parametrize("location,machi,city_max", [
    ("焼津市南小川1-2", "焼津市", 94),                  # 直前が漢字（検証Fの取り違え）
    ("函南町新丹那", "函南町", 99),
    ("函南町「丹那山」", "函南町", 99),                  # 直後が「字」以外の漢字
    ("御殿場市リゾート神山平ヒルズ", "御殿場市", 96),      # 直前がカナ
    ("御殿場市XX神山荘", "御殿場市", 96),                # 直後が漢字
])
def test_middle_match_is_rejected(location, machi, city_max):
    _assert_city(location, machi, city_max)


# ---------------------------------------------------------------- P3・P4① 駅・別荘地・分譲地の名前（短い名前へ戻らない）
@pytest.mark.parametrize("location,machi,city_max", [
    ("御殿場市御殿場駅徒歩10分", "御殿場市", 96),
    ("静岡県御殿場市JR御殿場線 御殿場駅", "御殿場市", 96),
    ("熱海市熱海駅", "熱海市", 97),
    ("熱海市南熱海グリーンヒル", "熱海市", 97),
    ("熱海市熱海グリーンヒル", "熱海市", 97),
    ("富士市富士見ニュータウン", "富士市", 98),          # 富士見・富士見台のどちらにも決めない
    ("函南町平井ニュータウン", "函南町", 99),
    ("函南町平井別荘地", "函南町", 99),
    ("函南町平井分譲地", "函南町", 99),
    ("函南町平井ランド", "函南町", 99),
    ("函南町平井高原別荘地", "函南町", 99),
    ("函南町丹那駅", "函南町", 99),
])
def test_station_and_resort_names_are_not_oaza(location, machi, city_max):
    _assert_city(location, machi, city_max)


def test_other_name_between_keeps_oaza():
    """P3: 間に別の名前が入る物は大字を採る。"""
    assert _picked("函南町丹那南箱根ダイヤランド", "函南町") == (OOAZA, "丹那", 60)


# ---------------------------------------------------------------- P5 大字が2つ並ぶ
@pytest.mark.parametrize("sep", ["・", "、", "，", ",", "/", "／", "と"])
def test_two_oaza_fall_to_city(sep):
    _assert_city(f"函南町平井{sep}丹那", "函南町", 99)


def test_non_oaza_after_separator_keeps_oaza():
    assert _picked("伊東市富戸・大室山", "伊東市") == (OOAZA, "富戸", 64)


# ---------------------------------------------------------------- P7 束ね（行と細分が両方ある大字）
@pytest.mark.parametrize("location,machi,name,mx", [
    ("静岡市葵区松富123", "静岡市葵区", "松富〜（2地区）", 61),
    ("静岡市葵区松富", "静岡市葵区", "松富〜（2地区）", 61),
    ("御殿場市神山123", "御殿場市", "神山〜（2地区）", 52),
    ("御殿場市「神山」", "御殿場市", "神山〜（2地区）", 52),   # 途中の一致でも束ねる
])
def test_oaza_with_longer_siblings_is_bundled(location, machi, name, mx):
    assert _picked(location, machi) == (BUNDLE, name, mx)


@pytest.mark.parametrize("location,machi,expected", [
    ("御殿場市神山平2丁目2-2", "御殿場市", (OOAZA, "神山平", 52)),     # 長い方そのものは束ねない
    ("富士市中之郷かぎあな12", "富士市", (OOAZA, "中之郷かぎあな", 40)),
])
def test_longest_name_is_not_bundled(location, machi, expected):
    assert _picked(location, machi) == expected


def test_prefix_without_longer_name_has_no_kanji_guard():
    """P3: 表に「神山平」が無い市町なら「神山平…」は大字 神山（残りの先頭の名前は何が続いてもよい）。"""
    index = index_of([oaza("御殿場市", "神山", mx=51), city_row("御殿場市", mx=96)])
    assert _picked("御殿場市神山平2丁目2-2", "御殿場市", index) == (OOAZA, "神山", 51)


def test_chou_match_is_not_bundled():
    """P7: 町丁を選んだ時は束ねない。"""
    index = index_of([chou("静岡市葵区", "松富1丁目", mx=5), oaza("静岡市葵区", "松富", mx=59),
                      oaza("静岡市葵区", "松富上組", mx=61), city_row("静岡市葵区")])
    assert _picked("静岡市葵区松富1丁目", "静岡市葵区", index) == (CHOU, "松富1丁目", 5)


# ---------------------------------------------------------------- P4 表に行の無い名前は、頭が同じ大字を束ねない（P-チ）
@pytest.mark.parametrize("location", [
    "静岡県富士市中之郷1234-5", "富士市中之郷", "富士市中之郷字宮下", "富士市中之郷（宮下）",
    "富士市中之郷、ほか", "富士市中之郷-3",
])
def test_head_only_name_is_not_bundled(location):
    """「中之郷」の行が無い表では、「中之郷…」で始まる大字があっても市町（別の町へ狭めない）。"""
    _assert_city(location, "富士市", 98)


@pytest.mark.parametrize("location,machi,city_max", [
    ("富士市中1", "富士市", 98),            # 1文字だけの名前で似た大字を拾わない
    ("富士市富士ヶ嶺", "富士市", 98),        # 先頭を縮めて「富士見○○」を拾わない
    ("富士市天間1", "富士市", 98),           # 表に無い大字は似た名前で代用しない
    ("函南町字向山", "函南町", 99),
    ("静岡県田方郡函南町", "函南町", 99),     # P4③ 市町だけ
    ("函南町", "函南町", 99),
])
def test_unmatched_falls_to_city(location, machi, city_max):
    _assert_city(location, machi, city_max)


# ---------------------------------------------------------------- P7 束ねた行の中身（X4 合計と最大）
def _bundle(*members):
    index = index_of([*members, city_row("函南町")])
    place = _place("函南町中島5", "函南町", index)
    assert (place.level, place.why) == (BUNDLE, ""), place
    return place.row


def _values(r):
    return {k: r[k] for k in ("n", "na", "min", "med", "max", "n60", "nt", "g", "parts")}


def test_bundle_row_sums_and_extremes():
    got = _bundle(
        oaza("函南町", "中島", n=100, na=0, mn=10, med=20, mx=80, n60=5, nt=90, g=50, parts=2),
        oaza("函南町", "中島下", n=0, na=1, g=12.5),
        oaza("函南町", "中島東", n=30, na=4, mn=0, med=5, mx=40, n60=0, nt=10, g=50))
    assert _values(got) == {"n": 130, "na": 5, "min": 0, "med": None, "max": 80, "n60": 5,
                            "nt": 100, "g": 50, "parts": 4}


def test_bundle_row_without_any_evaluated_point_stays_empty():
    """評価した点が1つも無い束ねは、min・max を0にしない。"""
    got = _bundle(oaza("函南町", "中島", n=0, na=1, g=12.5), oaza("函南町", "中島下", n=0, na=1, g=12.5))
    assert _values(got) == {"n": 0, "na": 2, "min": None, "med": None, "max": None, "n60": 0,
                            "nt": 0, "g": 12.5, "parts": 2}


# ---------------------------------------------------------------- P1 市町
@pytest.mark.parametrize("location", ["", "函南町平井1", "平井"])
def test_empty_machi(location):
    _assert_undecided(location, "", "場所が読めない")


def test_machi_not_in_index():
    _assert_undecided("神奈川県足柄下郡箱根町仙石原1", "箱根町", "対象の市町でない")


def test_city_without_city_row_is_not_target_when_unmatched():
    """P4③: 大字が合わず市町の行も無い。"""
    _assert_undecided("静岡県駿東郡長泉町架空1", "長泉町", "対象の市町でない")


@pytest.mark.parametrize("location,machi", [
    ("静岡県三島市・函南町", "三島市"),
    ("函南町・三島市大場", "函南町"),
    ("函南町平井、三島市", "函南町"),
    ("三島市/函南町", "三島市"),
    ("三島市／函南町", "三島市"),
    ("三島市と函南町の境", "三島市"),
    ("三島市 函南町", "三島市"),
    ("三島市（函南町側）", "三島市"),
    ("三島市〜函南町", "三島市"),
    ("静岡県三島市大場", "函南町"),          # 別の市町が県名の直後
    ("静岡県田方郡函南町大場", "三島市"),     # 別の市町が郡名の直後
])
def test_two_cities_are_not_decided(location, machi):
    _assert_undecided(location, machi, "市町が決まらない")


@pytest.mark.parametrize("location", ["沼津市大井町", "静岡県沼津市大井町1-2"])
def test_town_name_right_after_own_city_is_not_another_city(location):
    _assert_city(location, "沼津市", 86)


# ---------------------------------------------------------------- 索引を書き換えない
def test_choose_does_not_modify_index():
    before = copy.deepcopy(INDEX)
    for location, machi in [("静岡市葵区松富1", "静岡市葵区"), ("富士市中之郷1", "富士市"),
                            ("函南町平井", "函南町"), ("函南町", "函南町")]:
        _place(location, machi)
    assert INDEX == before
