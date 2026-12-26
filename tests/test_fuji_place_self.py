# -*- coding: utf-8 -*-
"""富士山可視度 F2: 実装担当の自己試験（独立試験に無い分）。FUJI-20261226-HO02

根拠は docs/tasks/20261226_fuji_contract.md の裁定 P-ト の②③・P-チ・P-リ。
"""
import pytest

import fujiplace
from fuji_harness import CHOU, CITY, OOAZA, chou, city_row, index_of, oaza

INDEX = index_of([
    oaza("富士市", "今泉", mx=13), oaza("富士市", "中之郷かぎあな", mx=40), oaza("富士市", "中之郷宮町", mx=30),
    oaza("富士市", "増川新町", mx=21), oaza("富士市", "平垣町", mx=22), oaza("富士市", "平垣本町", mx=23),
    city_row("富士市", mx=98),
    oaza("函南町", "平井", mx=95), city_row("函南町", mx=99),
    city_row("三島市", mx=88),
])
SEPARATORS = ["・", "、", "，", ",", "/", "／", "と", "〜", "～", " ", "　", "(", "（", "「", "『", "【", "[", "〔",
              "ほか", "他", "及び", "および", "又は", "または"]


def _picked(location, machi):
    place = fujiplace.choose(INDEX, location, machi)
    assert place.why == "", f"{location}: 決まらないになった ({place.why})"
    return place.level, place.name, place.row["max"]


# 裁定 P-チ: 表に無い大字は、その名前で始まる別の町を束ねて代わりにせず、市町にする
@pytest.mark.parametrize("location", [
    "富士市増川123", "富士市増川", "富士市大字増川字上", "富士市平垣1-2", "富士市中之郷", "富士市中之郷123、ほか",
])
def test_name_missing_from_table_is_not_replaced_by_longer_names(location):
    assert _picked(location, "富士市") == (CITY, "富士市", 98)


def test_listed_longer_name_is_still_read():
    assert _picked("富士市増川新町1", "富士市") == (OOAZA, "増川新町", 21)


# 駅の名前は、その字で始まる大字（大岡駅前町）と読まない。保存記録の「神田町 (大岡駅)」
@pytest.mark.parametrize("location,expected", [
    ("沼津市神田町 (大岡駅)", (OOAZA, "神田町", 53)),
    ("沼津市大岡駅", (CITY, "沼津市", 86)),
    ("沼津市大岡駅前町1", (OOAZA, "大岡駅前町", 52)),
])
def test_station_name_is_not_the_start_of_a_longer_oaza(location, expected):
    index = index_of([oaza("沼津市", "神田町", mx=53), oaza("沼津市", "大岡", mx=51),
                      oaza("沼津市", "大岡駅前町", mx=52), city_row("沼津市", mx=86)])
    place = fujiplace.choose(index, location, "沼津市")
    assert (place.level, place.name, place.row["max"]) == expected


# P-ト②: 市町の区切りも同じ一覧
@pytest.mark.parametrize("sep", SEPARATORS)
def test_other_city_uses_the_same_separators(sep):
    place = fujiplace.choose(INDEX, f"函南町平井{sep}三島市", "函南町")
    assert (place.why, place.level, place.row) == ("市町が決まらない", "", None)


# P-ト③: 市町名の直後の空白は飛ばす
@pytest.mark.parametrize("location,expected", [
    ("富士市 今泉", (OOAZA, "今泉", 13)),
    ("富士市　　今泉123", (OOAZA, "今泉", 13)),
    ("富士市　大字今泉", (OOAZA, "今泉", 13)),
    ("静岡県 富士市 大字 中之郷宮町", (OOAZA, "中之郷宮町", 30)),
])
def test_space_right_after_city_name_is_skipped(location, expected):
    assert _picked(location, "富士市") == expected


# P-リ: 同じ大字の町丁が2つ並ぶ所在地は大字へ広げる。町丁の大字は、名前の頭に一致する一番長い大字
TOWNS = index_of([
    oaza("富士市", "中之郷", mx=35), chou("富士市", "中之郷かぎあな", mx=40), chou("富士市", "中之郷宮町", mx=30),
    oaza("富士市", "今泉", mx=13), chou("富士市", "今泉1丁目", mx=11), city_row("富士市", mx=98),
    oaza("函南町", "間宮", mx=50), oaza("函南町", "間宮上", mx=60), chou("函南町", "間宮上南", mx=61),
    chou("函南町", "間宮上北", mx=62), city_row("函南町", mx=99),
])


@pytest.mark.parametrize("location", [
    "富士市中之郷かぎあな、中之郷宮町", "富士市中之郷宮町、中之郷かぎあな", "富士市中之郷かぎあな・中之郷宮町",
    "富士市中之郷かぎあな 中之郷宮町", "富士市中之郷かぎあな12中之郷宮町", "富士市（中之郷宮町）",
    "富士市中之郷かぎあな（中之郷宮町）",
])
def test_two_towns_of_one_oaza_widen_to_that_oaza(location):
    place = fujiplace.choose(TOWNS, location, "富士市")
    assert (place.why, place.level, place.name, place.row["max"]) == ("", OOAZA, "中之郷", 35)


@pytest.mark.parametrize("location,expected", [
    ("富士市中之郷かぎあな12", (CHOU, "中之郷かぎあな", 40)),       # 町丁が1つだけなら町丁のまま
    ("富士市中之郷かぎあな、今泉", (CITY, "富士市", 98)),           # 別の大字が読めたら市町
    ("富士市中之郷かぎあな、今泉1丁目", (CITY, "富士市", 98)),
])
def test_one_town_or_another_oaza_is_not_widened_to_the_oaza(location, expected):
    assert _picked_from(TOWNS, location, "富士市") == expected


def test_town_belongs_to_the_longest_oaza_at_its_head():
    """「間宮上南」は、短い「間宮」でなく「間宮上」の町丁。"""
    assert _picked_from(TOWNS, "函南町間宮上南、間宮上北", "函南町") == (OOAZA, "間宮上", 60)
    assert _picked_from(TOWNS, "函南町（間宮上北）", "函南町") == (OOAZA, "間宮上", 60)


def _picked_from(index, location, machi):
    place = fujiplace.choose(index, location, machi)
    assert place.why == "", f"{location}: 決まらないになった ({place.why})"
    return place.level, place.name, place.row["max"]


# P-ル: 残りの先頭の名前の後ろの、数字か区切りまでの字の中に「駅」が在れば、駅の名前なので市町
STATIONS = index_of([oaza("三島市", "三島", mx=5), oaza("三島市", "今泉", mx=13),
                     chou("三島市", "今泉1丁目", mx=11), city_row("三島市", mx=88)])


@pytest.mark.parametrize("location", [
    "三島市 三島田町駅 土地販売/土地売買", "三島市三島田町駅", "三島市三島広小路駅、徒歩5分", "三島市今泉南駅（北口）",
    "三島市三島広小路駅徒歩5分", "三島市三島田町駅前の土地",
])
def test_station_name_starting_with_an_oaza_is_the_city(location):
    assert _picked_from(STATIONS, location, "三島市") == (CITY, "三島市", 88)


@pytest.mark.parametrize("location", [
    "三島市三島 (三島田町駅)", "三島市三島123 三島駅", "三島市三島、三島田町駅", "三島市三島123駅近",
])
def test_station_written_after_a_separator_does_not_hide_the_oaza(location):
    assert _picked_from(STATIONS, location, "三島市") == (OOAZA, "三島", 5)


# P-ヲ: 町丁を選んだ時の、ほかの「N丁目」は区切りの有無を問わない
@pytest.mark.parametrize("location", [
    "三島市今泉1丁目-2丁目", "三島市今泉1丁目から2丁目", "三島市今泉1丁目2丁目", "三島市今泉1丁目及び今泉2丁目",
])
def test_another_chome_anywhere_widens_to_the_oaza(location):
    assert _picked_from(STATIONS, location, "三島市") == (OOAZA, "今泉", 13)


@pytest.mark.parametrize("location", ["三島市今泉1丁目1丁目", "三島市今泉1丁目2番3号", "三島市今泉1丁目-2"])
def test_same_chome_or_bare_number_keeps_the_town(location):
    assert _picked_from(STATIONS, location, "三島市") == (CHOU, "今泉1丁目", 11)
