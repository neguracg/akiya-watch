"""独立試験の追補 AW-20261225-HO02 / 契約 M-d 裁定1〜3（以下「裁定N」）。合成データ。通信しない。

原文: docs/tasks/20261225_r13_contract.md M-d。固定済みの3ファイルは変えず、部品を借りる。
"""
import copy
import re
import unicodedata

import pytest

from test_net_gain import NEW, NEW_PART, SAME, by_id, cat, count, field, item, match, ng, run


def both_ways(**written):
    """表記を変えた1件と、素の表記の1件を、両方向で比べた区分。"""
    a, b = item("c1", **written), item("e1", source="B")
    return ng().classify(a, b), ng().classify(b, a)


# ---- 裁定1: 比べる前の表記の統一 ---------------------------------------------

# 守る: 裁定1「市町は県・郡と空白を除く」。
@pytest.mark.parametrize("written, town", [
    ("静岡県田方郡函南町", "函南町"), ("田方郡函南町", "函南町"), ("駿東郡清水町", "清水町"),
    ("静岡県三島市", "三島市"), ("神奈川県足柄上郡山北町", "山北町"),
    ("山梨県南都留郡富士河口湖町", "富士河口湖町"), ("函南 町", "函南町"),
    ("　函南町 ", "函南町"), ("静岡県 田方郡 函南町", "函南町")])
def test_town_spelling_is_unified(written, town):
    a, b = item("c1", town=written), item("e1", source="B", town=town)
    assert (ng().classify(a, b), ng().classify(b, a)) == (2, 2)


# 守る: 裁定1は表記の統一だけ。違う市町は同じにしない。
@pytest.mark.parametrize("left, right", [
    ("静岡県田方郡函南町", "清水町"), ("静岡県静岡市清水区", "清水町"), ("賀茂郡東伊豆町", "伊豆市")])
def test_different_towns_stay_different(left, right):
    assert ng().classify(item("c1", town=left), item("e1", town=right)) is None


# 守る: 裁定1「大字は空白、先頭の「大字」、「字」より後ろを除く」。
@pytest.mark.parametrize("written", [
    "大字平井", "平井字上ノ原", "大字平井字上ノ原", "平 井", "　平井　", " 大字 平井 "])
def test_oaza_spelling_is_unified(written):
    assert both_ways(oaza=written) == (2, 2)


# 守る: 裁定1「ヶ・ケ・ッ・ツ・ガ・が（地名の間の1字）を1つに寄せる」。
@pytest.mark.parametrize("letter", list("ケッツガが"))
def test_linking_letters_are_one(letter):
    a, b = item("c1", oaza=f"梅{letter}島"), item("e1", source="B", oaza="梅ヶ島")
    assert (ng().classify(a, b), ng().classify(b, a)) == (2, 2)


# 守る: 裁定1の範囲の外は寄せない。先頭の「大字」は「字より後ろ」より先に扱う。
@pytest.mark.parametrize("left, right", [
    pytest.param("大字平井", "大字丹那", id="two-oaza-with-prefix"),
    pytest.param("字上原", "字下原", id="only-koaza"),
    pytest.param("梅ノ島", "梅ヶ島", id="letter-not-listed"),
    pytest.param("梅島", "梅ヶ島", id="letter-is-not-deleted"),
    pytest.param("ガ浜", "ケ浜", id="first-letter-is-not-between"),
])
def test_different_oaza_stay_different(left, right):
    assert ng().classify(item("c1", oaza=left), item("e1", oaza=right)) is None


# 守る: 裁定1は compare の束ねと照合にも効く。渡した記録は書き換えない（設計§4 読み取り専用）。
def test_compare_uses_unified_spelling_without_editing_inputs():
    cands = [item("c1", oaza="大字平井"), item("c2", source="B", oaza="平井字上ノ原")]
    existing = [item("e1", source="C", town="静岡県田方郡函南町"),
                item("e2", source="D", town="田方郡函南町", oaza="大字平井")]
    before = copy.deepcopy((cands, existing))
    rep = run(cands, existing)
    assert list(by_id(rep)) == ["c1"]
    assert (cat(rep, "c1"), match(rep, "c1")) == (SAME, "e1")
    assert field(by_id(rep)["c1"], "match_count") == 1
    assert (cands, existing) == before


# ---- 裁定2: 既存側の比べられなかった件数 -------------------------------------

def unreadable(rep):
    return {town: n for town, n in dict(rep.uncomparable).items() if n}


def warned(rep, town, n):
    number = re.compile(rf"(?<!\d){n}(?!\d)")
    return any(town in w and number.search(unicodedata.normalize("NFKC", w))
               for w in rep.warnings)


def old(id, **over):
    return item(id, source="B", **over)


# 守る: 裁定2「市町・大字・土地面積のどれかが読めず比べられなかった件数」。1項目だけ欠けても数える。
@pytest.mark.parametrize("missing, key", [
    ({"oaza": None}, "函南町"), ({"oaza": ""}, "函南町"), ({"oaza": "　"}, "函南町"),
    ({"land": None}, "函南町"), ({"town": None}, "市町不明"), ({"town": ""}, "市町不明"),
    ({"town": "　"}, "市町不明")])
def test_each_unreadable_field_is_counted(missing, key):
    rep = run([], [old("ea", **missing)])
    assert unreadable(rep) == {key: 1}
    assert warned(rep, key, 1)


def mixed_existing():
    kannami = [old("ea", oaza=None), old("eb", land=None),
               old("ec", town="静岡県田方郡函南町", oaza="")]
    mishima = [old("ma", town="三島市", oaza=None), old("mb", town="三島市", land=None)]
    nowhere = [old("xa", town=None), old("xb", town=""), old("xc", town=None, land=None),
               old("xd", town="　")]
    return kannami + mishima + nowhere


# 守る: 裁定2「市町ごとに warnings へ出す」「Report.uncomparable（市町→件数）」。
# 市町の表記違いは同じ市町。候補が無い市町（三島市）も出す。入力の順に依らない。
def test_counted_per_town():
    want = {"函南町": 3, "三島市": 2, "市町不明": 4}
    for existing in (mixed_existing(), mixed_existing()[::-1]):
        rep = run([item("c1", land=500.0)], existing)
        assert unreadable(rep) == want
        assert all(warned(rep, town, n) for town, n in want.items())


# 守る: 裁定2「区分は変えない」。収集が完了なら純増候補のまま、不完全なら不完全のまま。
@pytest.mark.parametrize("done, expected", [(2, NEW), (1, NEW_PART)])
def test_categories_do_not_change(done, expected):
    coverage = {"函南町": {"done": done, "total": 2}}
    cands = [item("hit", land=200.0), item("miss", land=500.0)]
    plain = run(cands, [old("r")], coverage)
    rep = run(cands, [old("r"), *mixed_existing()], coverage)
    assert (cat(rep, "hit"), match(rep, "hit")) == (SAME, "r")
    assert cat(rep, "miss") == expected
    keys = ("比較不可", "同じ", "値段違い", "同じらしい", NEW, NEW_PART, "候補の総数")
    assert [count(rep, k) for k in keys] == [count(plain, k) for k in keys]
    assert count(rep, expected) == 1


# 守る: 裁定2は既存側だけ。候補の側が読めない事は数えない。読めれば何も出さない。
def test_candidate_side_is_not_counted():
    rep = run([item("c1", oaza=None), item("c2", land=None), item("c3", town=None)], [old("r")])
    assert unreadable(rep) == {}


def test_nothing_unreadable_adds_nothing():
    rep = run([item("c1")], [old("r")])
    assert unreadable(rep) == {}
    assert not rep.warnings


# ---- 裁定3: 既存側の (source, id) の重複 -------------------------------------

# 守る: 裁定3「既存側に同じ (source,id) が2件あれば ValueError」。内容や読めるかに依らない。
@pytest.mark.parametrize("cands, first, second", [
    pytest.param([{}], {}, {}, id="same-record-twice"),
    pytest.param([{}], {}, {"land": 500.0}, id="different-content"),
    pytest.param([{}], {"oaza": None}, {"oaza": None}, id="both-unreadable"),
    pytest.param([{}], {}, {"oaza": None}, id="one-unreadable"),
    pytest.param([], {}, {}, id="no-candidates"),
])
def test_duplicate_existing_key_is_rejected(cands, first, second):
    mod = ng()
    existing = [old("e1", **first), old("e2"), old("e1", **second)]
    with pytest.raises(ValueError):
        mod.compare([item("c1", **c) for c in cands], existing,
                    {"函南町": {"done": 2, "total": 2}}, today="2026-12-25")


# 守る: 裁定3は (source,id) の組。片方だけ同じ物、候補の側と同じ物は重複でない。
def test_only_the_pair_within_existing_is_a_duplicate():
    existing = [item("k", source="B"), item("k", source="C", land=400.0),
                item("j", source="B", land=600.0)]
    rep = run([item("k", source="B")], existing)
    assert (cat(rep, "k"), match(rep, "k")) == (SAME, "k")
