# -*- coding: utf-8 -*-
"""富士山可視度 F2: 所在地の照合のうち、大字が2つ並ぶ型・途中の一致の直前の字・丁目が複数・束ねの名前。FUJI-20261226-HO02

根拠は docs/tasks/20261226_fuji_contract.md の §P の2〜7（209d636e の版。P-ヘ・P-チ・T-ワ）と
裁定 P-ホ、要件 SPEC §14 AKIYA-FUJI-02。考え方は「所在地の中に別の大字が読めたら、どちらとも決めず広げる」。
末尾の P-ト②③・P-リ の節は b51619cb の版（FUJI-20261227-HO03 で追加）。
行は max の値で見分ける。
"""
import pytest

import fujiplace
from fuji_harness import BUNDLE, CHOU, CITY, OOAZA, chou, city_row, index_of, oaza

INDEX = index_of([
    oaza("函南町", "平井", mx=95), oaza("函南町", "丹那", mx=60), oaza("函南町", "畑", mx=10),
    oaza("函南町", "畑毛", mx=20), city_row("函南町", mx=99),
    chou("富士市", "今泉1丁目", mx=11), chou("富士市", "今泉12丁目", mx=12), oaza("富士市", "今泉", mx=13),
    oaza("富士市", "富士見", mx=70),
    oaza("富士市", "中之郷", mx=35), oaza("富士市", "中之郷かぎあな", mx=40), oaza("富士市", "中之郷宮町", mx=30),
    city_row("富士市", mx=98),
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


# ---------------------------------------------------------------- P5・P6 落とす（別の大字が読める）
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
    "函南町平井、畑123",                   # 1文字の大字: 直後が数字
    "函南町平井、「畑」",                  # 1文字の大字: 直後が括弧の閉じ
    "函南町「丹那」、平井",                # 選んだ物の前でも後ろでも
    "函南町「平井」、丹那",
    "函南町「平井」丹那",                  # 括弧の閉じも区切り
    "函南町ゆとりの里 丹那、平井",
    "函南町平井ほか丹那",                  # P2 の区切りの語
    "函南町平井他丹那",
    "函南町平井及び丹那",
    "函南町平井および丹那",
    "函南町平井又は丹那",
    "函南町平井または丹那",
    "函南町平井【丹那】",                  # 括弧の開き
    "函南町平井『丹那』",
    "函南町平井[丹那]",
    "函南町平井〔丹那〕",
    "函南町平井、丹那 山林",               # 空白を挟んだ漢字は別の語
    "函南町平井、丹那他",                  # 「他」は区切り（広い方）
    "函南町平井字丹那",                    # 「字」の直後は数える
    "函南町平井駅、丹那",                  # P4① 駅の名前は短い名前へ戻らず市町
    "函南町平井 駅",                       # 直後は空白を飛ばして見る
    "函南町平井 別荘地",
])
def test_second_oaza_after_separator_falls_to_city(location):
    _assert_city(location, "函南町", 99)


@pytest.mark.parametrize("location,machi,mx", [
    ("富士市今泉1丁目・富士見", "富士市", 98),            # 町丁を選んだ後
    ("静岡市葵区「松富上組」、北沼上", "静岡市葵区", 90),   # 途中の一致で選んだ後でも
    ("富士市中之郷かぎあな、中之郷宮町", "富士市", 98),    # 束ねていない時の似た名前は別の大字
    ("静岡市葵区松富1、北沼上", "静岡市葵区", 90),        # 束ねを選んだ後
    ("伊豆の国市奈古谷 (韮山)", "伊豆の国市", 80),        # 「韮山駅」の例の対照
    ("富士市中之郷123 今泉", "富士市", 98),              # P6 の例（どちらも表にある時）
    ("富士市中之郷123、今泉1丁目", "富士市", 98),
    ("静岡市葵区「北沼上」、松富", "静岡市葵区", 90),
    ("御殿場市神山平123、神山456", "御殿場市", 96),       # 神山平を選んだ時の神山は別の大字
    ("下田市5丁目・1丁目", "下田市", 91),
])
def test_second_oaza_after_any_level_falls_to_city(location, machi, mx):
    _assert_city(location, machi, mx)


# ---------------------------------------------------------------- P3・P5・P6 落とさない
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
    ("函南町平井、丹那 駅", "函南町", (OOAZA, "平井", 95)),          # 直後は空白を飛ばして見る
    ("函南町平井、丹那 ニュータウン", "函南町", (OOAZA, "平井", 95)),
    ("伊豆の国市奈古谷小松ケ原", "伊豆の国市", (OOAZA, "奈古谷", 31)),   # P3 の例
    ("富士市今泉、今泉1丁目", "富士市", (OOAZA, "今泉", 13)),
    ("富士市今泉1丁目・今泉1丁目", "富士市", (CHOU, "今泉1丁目", 11)),   # 同じ名前
    ("富士市 今泉1丁目", "富士市", (CHOU, "今泉1丁目", 11)),          # 頭の空白は先頭一致を妨げない
    ("富士市　今泉１丁目", "富士市", (CHOU, "今泉1丁目", 11)),
    ("函南町 大字平井", "函南町", (OOAZA, "平井", 95)),
])
def test_not_a_second_oaza(location, machi, expected):
    assert _picked(location, machi) == expected


@pytest.mark.parametrize("location,machi,expected", [
    ("静岡市葵区松富123、松富上組", "静岡市葵区", (BUNDLE, "松富〜（2地区）", 61)),
    ("御殿場市神山123、神山平", "御殿場市", (BUNDLE, "神山〜（2地区）", 52)),
])
def test_bundled_names_are_not_a_second_oaza(location, machi, expected):
    assert _picked(location, machi) == expected


# ---------------------------------------------------------------- P3 途中の一致の直前の字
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
    "函南町と丹那",           # 区切りの「と」はひらがなに数えない
    "函南町ほか丹那",
    "函南町他丹那",
    "函南町及び丹那",
    "函南町または丹那",
    "函南町『丹那』",
    "函南町[丹那]",
    "函南町〔丹那〕",
])
def test_preceding_separator_or_symbol_accepts_middle_match(location):
    assert _picked(location, "函南町") == (OOAZA, "丹那", 60)


# ---------------------------------------------------------------- P4②・P5 町丁の丁目が複数・途中の町丁は大字
@pytest.mark.parametrize("location", [
    "富士市今泉1丁目・2丁目",        # P5 の例（2丁目は表に無くてもよい）
    "富士市今泉1丁目・今泉",         # P5 の例
    "富士市今泉1丁目、今泉12丁目",
    "富士市今泉一丁目・二丁目",
    "富士市今泉1丁目〜3丁目",
    "富士市今泉1・2丁目",
    "富士市「今泉1丁目」",           # 途中の町丁はその大字
])
def test_several_chome_widen_to_oaza(location):
    assert _picked(location, "富士市") == (OOAZA, "今泉", 13)


def test_several_chome_of_divided_oaza_are_bundled():
    """P5・P7: 大字になった後は、細分のある大字は束ねる。"""
    index = index_of([chou("静岡市葵区", "松富1丁目", mx=5), oaza("静岡市葵区", "松富", mx=59),
                      oaza("静岡市葵区", "松富上組", mx=61), city_row("静岡市葵区")])
    place = fujiplace.choose(index, "静岡市葵区松富1丁目・2丁目", "静岡市葵区")
    assert (place.level, place.name, place.row["max"]) == (BUNDLE, "松富〜（2地区）", 61)


# ---------------------------------------------------------------- P-ホ 束ねの名前の N は束ねた大字の行の数
def test_bundle_name_counts_oaza_rows_not_parts():
    index = index_of([oaza("函南町", "中島", parts=2), oaza("函南町", "中島下", parts=1),
                      oaza("函南町", "中島東", parts=3), chou("函南町", "中島1丁目"), city_row("函南町")])
    place = fujiplace.choose(index, "函南町中島5", "函南町")
    assert (place.level, place.name, place.row["parts"]) == (BUNDLE, "中島〜（3地区）", 6)


def test_bundle_name_with_base_row_counts_oaza_rows():
    index = index_of([oaza("静岡市葵区", "松富", parts=4), oaza("静岡市葵区", "松富上組", parts=1),
                      city_row("静岡市葵区")])
    place = fujiplace.choose(index, "静岡市葵区松富1", "静岡市葵区")
    assert (place.level, place.name, place.row["parts"]) == (BUNDLE, "松富〜（2地区）", 5)


def test_chou_chosen_is_reported_as_chou_without_other_names():
    """対照: 後ろに番地だけなら町丁のまま。"""
    assert _picked("富士市今泉1丁目2", "富士市") == (CHOU, "今泉1丁目", 11)


# ---------------------------------------------------------------- P-チ 増川の型・T-ワ 中之郷の型
# 増川の型: 「増川」の行は無く、名前の頭が同じ別の町だけがある。
# 中之郷の型: 町丁コードから大字の行が作られ、細分は町丁の行になる。
TYPES = index_of([
    oaza("富士市", "増川新町", mx=21), oaza("富士市", "平垣町", mx=22), oaza("富士市", "平垣本町", mx=23),
    oaza("富士市", "中之郷", med=17, mx=35), chou("富士市", "中之郷かぎあな", mx=40),
    chou("富士市", "中之郷宮町", mx=30), oaza("富士市", "今泉", mx=13), city_row("富士市", mx=98),
])


@pytest.mark.parametrize("location", [
    "富士市増川123", "静岡県富士市増川1234-5", "富士市増川", "富士市増川字宮下",
    "富士市平垣123",             # 頭が同じ町が2つあっても束ねない
    "富士市今泉、中之郷",        # 別の大字が読める
])
def test_types_that_fall_to_city(location):
    place = fujiplace.choose(TYPES, location, "富士市")
    assert (place.level, place.why) == (CITY, ""), f"{location}: {place.level} {place.name} {place.why}"
    assert place.row["max"] == 98


@pytest.mark.parametrize("location,expected", [
    ("富士市増川新町1", (OOAZA, "増川新町", 21)),             # 対照: 名前が全部合えば採る
    ("富士市中之郷123", (OOAZA, "中之郷", 35)),
    ("富士市中之郷", (OOAZA, "中之郷", 35)),
    ("富士市中之郷字宮下", (OOAZA, "中之郷", 35)),
    ("富士市中之郷宮町123", (CHOU, "中之郷宮町", 30)),
    ("富士市中之郷かぎあな5", (CHOU, "中之郷かぎあな", 40)),
    ("富士市中之郷、中之郷宮町", (OOAZA, "中之郷", 35)),       # 町丁の属する大字は別の大字でない
    ("富士市中之郷宮町、中之郷", (OOAZA, "中之郷", 35)),       # P5 大字の名前だけが後に出たら大字
    ("富士市「中之郷宮町」", (OOAZA, "中之郷", 35)),           # P4② 途中の町丁はその大字
])
def test_types_with_oaza_row(location, expected):
    place = fujiplace.choose(TYPES, location, "富士市")
    assert place.why == "", f"{location}: {place.why}"
    assert (place.level, place.name, place.row["max"]) == expected


def test_oaza_row_of_divided_name_keeps_median():
    """T-ワ: 細分だけだった大字は大字の行になり、中央の値も出る。"""
    assert fujiplace.choose(TYPES, "富士市中之郷123", "富士市").row["med"] == 17


# ---------------------------------------------------------------- P1・P-ト② 市町の区切りも、§P2の一覧と同じ
@pytest.mark.parametrize("location", [
    "函南町平井ほか伊東市",              # 区切りの語（別の市町を見落とすと、先頭の平井に狭く決まる）
    "函南町平井他伊東市",
    "函南町平井及び伊東市",
    "函南町平井および伊東市",
    "函南町平井又は伊東市",
    "函南町平井または伊東市",
    "函南町平井「角地」伊東市",          # 括弧の閉じの隣
    "函南町平井【伊東市寄り】",          # 括弧の開きの隣
    "伊東市および函南町平井",            # 別の市町の後ろが区切り（隣はどちら側も）
])
def test_other_city_next_to_any_separator_is_undecided(location):
    place = fujiplace.choose(INDEX, location, "函南町")
    assert (place.why, place.level, place.row) == ("市町が決まらない", "", None), f"{location}: {place}"


# ---------------------------------------------------------------- P-ト③ 市町名の直後の空白は飛ばす（次の名前は残りの先頭）
@pytest.mark.parametrize("location", [
    "伊豆の国市 奈古谷小松ケ原",               # 先頭の名前は何が続いてもよい（P3）
    "静岡県 伊豆の国市　奈古谷小松ケ原",       # 全角の空白
])
def test_name_after_space_behind_city_is_at_the_head(location):
    assert _picked(location, "伊豆の国市") == (OOAZA, "奈古谷", 31)


@pytest.mark.parametrize("location", [
    "函南町 平井駅、丹那",                     # 先頭が駅の名前なら市町。後ろの丹那へ狭めない（P4①）
    "函南町　平井ニュータウン 丹那",
])
def test_uncounted_head_after_space_does_not_narrow_to_a_later_oaza(location):
    _assert_city(location, "函南町", 99)


# ---------------------------------------------------------------- P5・P-リ 同じ大字の別の町丁が並ぶ所在地は大字
# 町丁の属する大字は、その名前の頭に一致する一番長い大字（「原」と「原田」なら原田）。
PAIRS = index_of([
    oaza("富士市", "中之郷", mx=35), chou("富士市", "中之郷かぎあな", mx=40), chou("富士市", "中之郷宮町", mx=30),
    oaza("富士市", "松野", mx=45), chou("富士市", "松野南町", mx=46),
    oaza("富士市", "原", mx=21), chou("富士市", "原町", mx=25),
    oaza("富士市", "原田", mx=22), chou("富士市", "原田北町", mx=23), chou("富士市", "原田南町", mx=24),
    city_row("富士市", mx=98),
])


@pytest.mark.parametrize("location,expected", [
    ("富士市中之郷かぎあな、中之郷宮町", (OOAZA, "中之郷", 35)),       # 「N丁目」を除いても同じにならない細分名
    ("富士市中之郷宮町・中之郷かぎあな", (OOAZA, "中之郷", 35)),
    ("富士市中之郷かぎあな12 中之郷宮町34", (OOAZA, "中之郷", 35)),
    ("富士市中之郷かぎあなほか中之郷宮町", (OOAZA, "中之郷", 35)),
    ("富士市原田北町、原田南町", (OOAZA, "原田", 22)),                # 短い「原」に決めない
    ("富士市中之郷かぎあな、中之郷かぎあな", (CHOU, "中之郷かぎあな", 40)),   # 対照: 同じ町丁なら町丁のまま
])
def test_sibling_chou_widens_to_its_longest_oaza(location, expected):
    place = fujiplace.choose(PAIRS, location, "富士市")
    assert place.why == "", f"{location}: {place.why}"
    assert (place.level, place.name, place.row["max"]) == expected


@pytest.mark.parametrize("location", [
    "富士市中之郷かぎあな、松野南町",      # 別の大字の町丁は、別の大字
    "富士市原田北町、原町",                # 「原町」は原の町丁。原田とは別の大字
])
def test_chou_of_another_oaza_falls_to_city(location):
    place = fujiplace.choose(PAIRS, location, "富士市")
    assert (place.level, place.why) == (CITY, ""), f"{location}: {place.level} {place.name} {place.why}"
    assert place.row["max"] == 98


# ---------------------------------------------------------------- P3・P-ル 先頭の名前の後ろ、数字か区切りまでの字に「駅」が在れば駅の名前（c321a084 の版）
STATION = index_of([
    oaza("三島市", "三島", mx=41), oaza("三島市", "大場", mx=43), city_row("三島市", mx=88),
    oaza("沼津市", "大岡", mx=42), chou("沼津市", "大岡駅前町", mx=44), city_row("沼津市", mx=86),
    city_row("大井町", mx=87),
])


@pytest.mark.parametrize("location", [
    "三島市 三島田町駅 土地販売",
    "三島市三島田町駅",
    "三島市 三島田町駅、大場",        # 短い名前へ戻らず、後ろの大字へも狭めない
    "三島市三島広小路駅徒歩5分",      # 駅の後ろに区切り無しで字が続いても同じ
])
def test_station_name_at_the_head_is_not_an_oaza(location):
    place = fujiplace.choose(STATION, location, "三島市")
    assert (place.level, place.why) == (CITY, ""), f"{location}: {place.level} {place.name} {place.why}"
    assert place.row["max"] == 88


@pytest.mark.parametrize("location,machi,expected", [
    ("三島市三島123", "三島市", (OOAZA, "三島", 41)),
    ("三島市三島123駅近", "三島市", (OOAZA, "三島", 41)),          # 番地の前に駅が無ければ大字
    ("沼津市大岡駅前町1", "沼津市", (CHOU, "大岡駅前町", 44)),     # 語が「駅」で終わらない町名は町丁のまま
])
def test_word_not_ending_in_station_is_kept(location, machi, expected):
    place = fujiplace.choose(STATION, location, machi)
    assert place.why == "", f"{location}: {place.why}"
    assert (place.level, place.name, place.row["max"]) == expected


# ---------------------------------------------------------------- P5・P-ヲ ほかの「N丁目」は区切りの有無を問わず大字へ
@pytest.mark.parametrize("location", [
    "富士市今泉1丁目-2丁目",
    "富士市今泉1丁目から2丁目",
    "富士市今泉1丁目2丁目",
])
def test_other_chome_without_separator_widens_to_oaza(location):
    assert _picked(location, "富士市") == (OOAZA, "今泉", 13)


@pytest.mark.parametrize("location", [
    "富士市今泉1丁目2番3号",
    "富士市今泉1丁目12",
    "富士市今泉1丁目-1丁目",          # 同じ数の繰り返し
    "富士市今泉1丁目から1丁目",
])
def test_same_or_no_other_chome_keeps_chou(location):
    assert _picked(location, "富士市") == (CHOU, "今泉1丁目", 11)


# ---------------------------------------------------------------- P1・P-ヌ 自分の市町と、別の市町と同じ名の町の間に空白がある
@pytest.mark.parametrize("location", ["沼津市 大井町", "静岡県沼津市　大井町1-2"])
def test_space_before_a_town_named_like_another_city_is_undecided(location):
    place = fujiplace.choose(STATION, location, "沼津市")
    assert (place.why, place.level, place.row) == ("市町が決まらない", "", None), f"{location}: {place}"
