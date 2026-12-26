# -*- coding: utf-8 -*-
"""富士山可視度 F2: 所在地の照合の裁定分（大字が2つ並ぶ型・途中の一致の直前の字・束ねの名前）。FUJI-20261226-HO02

根拠は docs/tasks/20261226_fuji_contract.md の末尾「統括の裁定（2026-12-26 18:35）」の P-ハ・P-ニ・P-ホ
（P4・P6・P7 を広げる）と、要件 SPEC §14 AKIYA-FUJI-02。行は max の値で見分ける。
"""
import pytest

import fujiplace
from fuji_harness import BUNDLE, CHOU, CITY, OOAZA, chou, city_row, index_of, oaza

INDEX = index_of([
    oaza("函南町", "平井", mx=95), oaza("函南町", "丹那", mx=60), oaza("函南町", "畑", mx=10),
    oaza("函南町", "畑毛", mx=20), city_row("函南町", mx=99),
    chou("富士市", "今泉1丁目", mx=11), oaza("富士市", "今泉", mx=13), oaza("富士市", "富士見", mx=70),
    oaza("富士市", "中之郷かぎあな", mx=40), oaza("富士市", "中之郷宮町", mx=30), city_row("富士市", mx=98),
    oaza("静岡市葵区", "松富", mx=59), oaza("静岡市葵区", "松富上組", mx=61),
    oaza("静岡市葵区", "北沼上", mx=63), city_row("静岡市葵区", mx=90),
    oaza("御殿場市", "神山", mx=51), oaza("御殿場市", "神山平", mx=52), city_row("御殿場市", mx=96),
    oaza("伊豆の国市", "奈古谷", mx=31), oaza("伊豆の国市", "韮山", mx=32), city_row("伊豆の国市", mx=80),
    oaza("伊東市", "富戸", mx=64), oaza("伊東市", "大室", mx=33), city_row("伊東市", mx=89),
    oaza("下田市", "1丁目", mx=58), oaza("下田市", "5丁目", mx=57), city_row("下田市", mx=91),
])


def _picked(location, machi):
    place = fujiplace.choose(INDEX, location, machi)
    assert place.why == "", f"{location}: 決まらないになった ({place.why})"
    return place.level, place.name, place.row["max"]


def _assert_city(location, machi, mx):
    place = fujiplace.choose(INDEX, location, machi)
    assert (place.level, place.why) == (CITY, ""), f"{location}: {place.level} {place.name} {place.why}"
    assert place.row["max"] == mx


# ---------------------------------------------------------------- P-ハ 落とす（別の大字が区切りの直後に出る）
@pytest.mark.parametrize("location", [
    "函南町平井 丹那",                     # 半角の空白
    "函南町平井　丹那",                    # 全角の空白
    "函南町平井123、丹那456",              # 番地を挟む
    "函南町平井1689-55 丹那",
    "函南町平井〜丹那",
    "函南町平井～丹那",
    "函南町平井，丹那",
    "函南町平井, 丹那",
    "函南町平井 ／ 丹那",
    "函南町平井の土地と丹那",              # 間に文字を挟んで「と」
    "函南町平井(丹那)",                    # 括弧の開き
    "函南町平井（丹那）",
    "函南町平井の土地、丹那の畑",
    "函南町平井、丹那字北",                # 直後が「字」は数える
    "函南町平井、畑毛",
    "函南町平井・畑",                      # 1文字の大字: 区切りと文の終わりの間
    "函南町平井 畑 ほか",                  # 1文字の大字: 両側が区切り
])
def test_second_oaza_after_separator_falls_to_city(location):
    _assert_city(location, "函南町", 99)


@pytest.mark.parametrize("location,machi,mx", [
    ("富士市今泉1丁目・富士見", "富士市", 98),            # 町丁を選んだ後
    ("静岡市葵区「松富上組」、北沼上", "静岡市葵区", 90),   # 途中の一致で選んだ後でも
    ("富士市中之郷かぎあな、中之郷宮町", "富士市", 98),    # 束ねていない時の似た名前は別の大字
    ("静岡市葵区松富1、北沼上", "静岡市葵区", 90),        # 束ねを選んだ後
    ("伊豆の国市奈古谷 (韮山)", "伊豆の国市", 80),        # 「韮山駅」の例の対照
])
def test_second_oaza_after_any_level_falls_to_city(location, machi, mx):
    _assert_city(location, machi, mx)


# ---------------------------------------------------------------- P-ハ 落とさない
@pytest.mark.parametrize("location,machi,expected", [
    ("函南町平井 1689-55", "函南町", (OOAZA, "平井", 95)),
    ("函南町平 井123", "函南町", (OOAZA, "平井", 95)),              # 名前の一致では空白は無い物
    ("函南町平井、平井", "函南町", (OOAZA, "平井", 95)),             # 同じ名前
    ("下田市５丁目　下田市５丁目【土地】", "下田市", (OOAZA, "5丁目", 57)),
    ("伊豆の国市奈古谷 (韮山駅)", "伊豆の国市", (OOAZA, "奈古谷", 31)),   # 直後が「駅」
    ("伊東市富戸・大室山", "伊東市", (OOAZA, "富戸", 64)),           # 直後が漢字
    ("函南町平井、丹那盆地", "函南町", (OOAZA, "平井", 95)),
    ("函南町平井、丹那駅", "函南町", (OOAZA, "平井", 95)),
    ("函南町平井・丹那ニュータウン", "函南町", (OOAZA, "平井", 95)),   # P5 の語
    ("函南町平井 丹那ランド", "函南町", (OOAZA, "平井", 95)),
    ("函南町平井、畑あり", "函南町", (OOAZA, "平井", 95)),           # 1文字の大字は片側だけでは数えない
    ("函南町平井、畑付き", "函南町", (OOAZA, "平井", 95)),
])
def test_not_a_second_oaza(location, machi, expected):
    assert _picked(location, machi) == expected


@pytest.mark.parametrize("location,machi,expected", [
    ("静岡市葵区松富123、松富上組", "静岡市葵区", (BUNDLE, "松富〜（2地区）", 61)),
    ("御殿場市神山123、神山平", "御殿場市", (BUNDLE, "神山〜（2地区）", 52)),
])
def test_bundled_names_are_not_a_second_oaza(location, machi, expected):
    assert _picked(location, machi) == expected


# ---------------------------------------------------------------- P-ニ 途中の一致の直前の字
@pytest.mark.parametrize("location", [
    "函南町の丹那",           # ひらがな
    "函南町リバ丹那",         # カタカナ
    "函南町ブルー丹那",       # 長音
    "函南町佐々丹那",         # 々
    "函南町ABC丹那",          # 英字
    "函南町Ｂ丹那",           # 全角の英字
])
def test_preceding_letter_rejects_middle_match(location):
    _assert_city(location, "函南町", 99)


@pytest.mark.parametrize("location", [
    "函南町・丹那",           # 「・」は区切りで、カタカナに数えない
    "函南町、丹那",
    "函南町/丹那",
    "函南町ゆとりの里 丹那",   # 区切りを見る時は空白を残す
    "函南町ゆとりの里　丹那",
    "函南町1丹那",            # 数字
    "函南町字丹那",           # 「字」は漢字に数えない
    "函南町【丹那】",         # 記号
    "函南町★丹那",
])
def test_preceding_separator_or_symbol_accepts_middle_match(location):
    assert _picked(location, "函南町") == (OOAZA, "丹那", 60)


# ---------------------------------------------------------------- P-ホ 束ねの名前の N は束ねた大字の行の数
def test_bundle_name_counts_oaza_rows_not_parts():
    index = index_of([oaza("函南町", "中島上", parts=2), oaza("函南町", "中島下", parts=1),
                      oaza("函南町", "中島東", parts=3), chou("函南町", "中島上1丁目"), city_row("函南町")])
    place = fujiplace.choose(index, "函南町中島5", "函南町")
    assert (place.level, place.name, place.row["parts"]) == (BUNDLE, "中島〜（3地区）", 6)


def test_bundle_name_with_base_row_counts_oaza_rows():
    index = index_of([oaza("静岡市葵区", "松富", parts=4), oaza("静岡市葵区", "松富上組", parts=1),
                      city_row("静岡市葵区")])
    place = fujiplace.choose(index, "静岡市葵区松富1", "静岡市葵区")
    assert (place.level, place.name, place.row["parts"]) == (BUNDLE, "松富〜（2地区）", 5)


def test_chou_chosen_is_reported_as_chou():
    """対照: 後ろに何も無ければ町丁のまま（P-ハ で落ちるのは別の大字が出た時だけ）。"""
    assert _picked("富士市今泉1丁目2", "富士市") == (CHOU, "今泉1丁目", 11)
