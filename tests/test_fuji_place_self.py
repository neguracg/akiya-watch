# -*- coding: utf-8 -*-
"""富士山可視度 F2: 実装担当の自己試験（独立試験に無い分）。FUJI-20261226-HO02

根拠は docs/tasks/20261226_fuji_contract.md の裁定 P-ト の①〜③。
"""
import pytest

import fujiplace
from fuji_harness import BUNDLE, CITY, OOAZA, city_row, index_of, oaza

INDEX = index_of([
    oaza("富士市", "今泉", mx=13), oaza("富士市", "中之郷かぎあな", mx=40), oaza("富士市", "中之郷宮町", mx=30),
    city_row("富士市", mx=98),
    oaza("函南町", "平井", mx=95), city_row("函南町", mx=99),
    city_row("三島市", mx=88),
])
SEPARATORS = ["・", "、", "，", ",", "/", "／", "と", "〜", "～", " ", "　", "(", "（", "「", "『", "【", "[", "〔",
              "ほか", "他", "及び", "および", "又は", "または"]
BUNDLED = (BUNDLE, "中之郷〜（2地区）", 40)


def _picked(location, machi):
    place = fujiplace.choose(INDEX, location, machi)
    assert place.why == "", f"{location}: 決まらないになった ({place.why})"
    return place.level, place.name, place.row["max"]


# ① 細分しか無い大字も、別の大字と数える
@pytest.mark.parametrize("location", [
    "富士市今泉、中之郷",                 # 契約の例
    "富士市今泉 中之郷123",
    "富士市今泉ほか中之郷",
    "富士市今泉、大字中之郷",
    "富士市中之郷かぎあな、中之郷",        # 束ねていない時の、同じ頭の細分
])
def test_subdivision_only_name_after_separator_widens(location):
    assert _picked(location, "富士市") == (CITY, "富士市", 98)


@pytest.mark.parametrize("location", ["富士市今泉、中之郷駅", "富士市今泉、中之郷 駅", "富士市今泉、中之郷ニュータウン"])
def test_station_after_subdivision_word_is_not_another_oaza(location):
    assert _picked(location, "富士市") == (OOAZA, "今泉", 13)


# 駅の名前は、その字で始まる大字（大岡駅前町）の書き出しと読まない。保存記録の「神田町 (大岡駅)」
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


# ① 先頭の語は、全部の区切りで止まる
@pytest.mark.parametrize("sep", SEPARATORS)
def test_head_word_stops_at_every_separator(sep):
    assert _picked(f"富士市中之郷{sep}", "富士市") == BUNDLED


# ② 市町の区切りも同じ一覧
@pytest.mark.parametrize("sep", SEPARATORS)
def test_other_city_uses_the_same_separators(sep):
    place = fujiplace.choose(INDEX, f"函南町平井{sep}三島市", "函南町")
    assert (place.why, place.level, place.row) == ("市町が決まらない", "", None)


# ③ 市町名の直後の空白は飛ばす
@pytest.mark.parametrize("location,expected", [
    ("富士市 中之郷123", BUNDLED),
    ("富士市　　中之郷", BUNDLED),
    ("富士市 今泉", (OOAZA, "今泉", 13)),
    ("富士市　大字今泉", (OOAZA, "今泉", 13)),
    ("静岡県 富士市 大字 中之郷", BUNDLED),
])
def test_space_right_after_city_name_is_skipped(location, expected):
    assert _picked(location, "富士市") == expected
