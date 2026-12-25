"""独立試験 AW-20261225-HO02 / M-a `tools/net_gain.py`。データはすべて合成。通信しない。

原文: docs/tasks/20261225_r13_contract.md M-a（以下「契約」）、
docs/tasks/20261225_coverage_expansion_design.md §4・§8 G3（以下「設計」）、SPEC §13 AKIYA-R13-02。
契約が決めていない形（行が dict か属性か、candidate が id か dict か、sample の要素など）は
どちらでも通るように読む。
"""
import ast
import copy
import importlib
import itertools
import re
import sys
from pathlib import Path

import pytest

import fujiview

ROOT = Path(__file__).resolve().parent.parent

NOCMP, SAME, PRICE, LIKELY = "比較不可", "同じ", "値段違い", "同じらしい"
NEW, NEW_PART = "純増候補", "純増候補（既存側不完全）"
CATEGORIES = [NOCMP, SAME, PRICE, LIKELY, NEW, NEW_PART]
REVIEW_KEYS = ("見た件数", "確認済みの純増", "既存と同じだった", "判断できない")

# 契約は today の型を決めていない。as_of と同じ 'YYYY-MM-DD' の文字列で渡す。
TODAY = "2026-12-25"
FULL = {"函南町": {"done": 2, "total": 2}}


def ng():
    return importlib.import_module("tools.net_gain")


def item(id, *, source="A", town="函南町", oaza="平井", land=200.0, bld=80.0,
         price=1000, built="2000-04", as_of="2026-12-24"):
    return {"id": id, "source": source, "town": town, "oaza": oaza, "land_sqm": land,
            "building_sqm": bld, "price_man": price, "built": built, "as_of": as_of}


def run(cands, existing, coverage=FULL):
    return ng().compare(cands, existing, coverage, today=TODAY)


def field(row, key):
    return row[key] if isinstance(row, dict) else getattr(row, key)


def rid(x):
    if isinstance(x, str):
        return x
    if isinstance(x, dict):
        return x["id"] if "id" in x else rid(x["candidate"])
    return rid(x.candidate) if hasattr(x, "candidate") else x.id


def by_id(report):
    rows = {rid(field(r, "candidate")): r for r in report.rows}
    assert len(rows) == len(report.rows), "代表が重複している"
    return rows


def cat(report, id):
    return field(by_id(report)[id], "category")


def match(report, id):
    return field(by_id(report)[id], "match") or ""


def bundled_others(row):
    return sorted({rid(x) for x in field(row, "bundled") or []} - {rid(field(row, "candidate"))})


def summary(report):
    rows = {k: (field(r, "category"), field(r, "match") or "", field(r, "match_count"),
                bundled_others(r), field(r, "day_gap")) for k, r in by_id(report).items()}
    return rows, dict(report.counts), sorted(report.warnings)


def count(report, key):
    return report.counts.get(key, 0)


# ---- classify: 設計§4の表（順2・3・4） --------------------------------------

# 守る: 契約 M-a classify／設計§4 区分2〜4。欠けた項目は一致にも不一致にも数えない。
@pytest.mark.parametrize("mine, theirs, expected", [
    pytest.param({}, {}, 2, id="all-match"),
    pytest.param({}, {"price": 900}, 3, id="price-differs"),
    pytest.param({"built": None}, {"price": 900}, 3, id="price-differs-built-unknown"),
    pytest.param({"built": None}, {}, 2, id="price-and-building"),
    pytest.param({"bld": None}, {}, 2, id="price-and-built"),
    pytest.param({}, {"bld": 95.0}, 2, id="building-differs-built-matches"),
    pytest.param({}, {"built": "1980-01"}, 2, id="built-differs-building-matches"),
    pytest.param({"bld": None, "built": None}, {}, 4, id="rest-unknown"),
    pytest.param({"bld": None, "built": None}, {"bld": None, "built": None}, 4,
                 id="unknown-on-both-sides-is-not-a-match"),
    pytest.param({}, {"bld": 95.0, "built": "1980-01"}, 4, id="both-details-differ"),
    pytest.param({"bld": None}, {"price": 900}, 4, id="price-differs-building-unknown"),
    pytest.param({}, {"price": 900, "bld": 95.0}, 4, id="price-and-building-differ"),
    pytest.param({"price": None}, {}, 4, id="price-unknown-one-side"),
    pytest.param({"price": None}, {"price": None}, 4, id="price-unknown-both-sides"),
    pytest.param({}, {"price": 1001}, 3, id="price-is-exact"),
    pytest.param({}, {"price": 1000.0}, 2, id="same-price-other-numeric-type"),
])
def test_classify_decision_table(mine, theirs, expected):
    a, b = item("c1", **mine), item("e1", source="B", **theirs)
    assert ng().classify(a, b) == expected


# 守る: 設計§4 区分1「大字まで分からない・土地面積が不明」と市町＋大字の一致。None/空どうしは一致でない。
@pytest.mark.parametrize("mine, theirs", [
    pytest.param({}, {"town": "三島市"}, id="other-town"),
    pytest.param({}, {"oaza": "丹那"}, id="other-oaza"),
    pytest.param({"oaza": None}, {}, id="oaza-none-one-side"),
    pytest.param({"oaza": None}, {"oaza": None}, id="oaza-none-both"),
    pytest.param({"oaza": ""}, {"oaza": ""}, id="oaza-empty-both"),
    pytest.param({"town": None}, {"town": None}, id="town-none-both"),
    pytest.param({"town": ""}, {"town": ""}, id="town-empty-both"),
    pytest.param({"land": None}, {}, id="land-none-one-side"),
    pytest.param({"land": None}, {"land": None}, id="land-none-both"),
])
def test_classify_returns_none_without_place_or_land(mine, theirs):
    assert ng().classify(item("c1", **mine), item("e1", **theirs)) is None


# 守る: 契約「土地面積の一致は差1.0㎡以下」／設計§8 G3 ±1㎡。
@pytest.mark.parametrize("other_land, expected", [
    (198.5, None), (199.0, 2), (199.5, 2), (200.0, 2), (201.0, 2), (201.5, None)])
def test_classify_land_area_boundary(other_land, expected):
    assert ng().classify(item("c1"), item("e1", land=other_land)) == expected


# 守る: 契約「建物面積の一致も差1.0㎡以下」。築年を不明にして建物面積だけで決まる形にする。
@pytest.mark.parametrize("other_bld, expected", [
    (78.5, 4), (79.0, 2), (80.0, 2), (81.0, 2), (81.5, 4)])
def test_classify_building_area_boundary(other_bld, expected):
    a, b = item("c1", built=None), item("e1", built=None, bld=other_bld)
    assert ng().classify(a, b) == expected


# 守る: 契約「築年月は両方が月まである時は月まで、片方が年だけなら年で比べる」。
@pytest.mark.parametrize("mine, theirs, expected", [
    ("2000-04", "2000-04", 2), ("2000-04", "2000-05", 4), ("2000", "2000-05", 2),
    ("2000-05", "2000", 2), ("2000", "2000", 2), ("2000", "2001-01", 4), ("1999-12", "2000", 4)])
def test_classify_built_month_or_year(mine, theirs, expected):
    a, b = item("c1", bld=None, built=mine), item("e1", bld=None, built=theirs)
    assert ng().classify(a, b) == expected


# 守る: 設計§4「建物面積は別の項目。土地と比べない」／§8 G3 建物面積だけ一致。
@pytest.mark.parametrize("theirs", [
    pytest.param({"land": 300.0}, id="only-building-matches"),
    pytest.param({"land": 80.0, "bld": 200.0}, id="land-and-building-swapped"),
])
def test_building_area_never_stands_in_for_land(theirs):
    cand, other = item("c1"), item("e1", source="B", **theirs)
    assert ng().classify(cand, other) is None
    rep = run([cand], [other])
    assert cat(rep, "c1") == NEW
    assert match(rep, "c1") == ""


# ---- compare: 区分と相手 -----------------------------------------------------

# 守る: 契約 Report.rows / counts。区分ごとの代表の数と候補の総数。確認前に「確認済み」は付かない。
def test_compare_each_category_with_match_and_counts():
    cands = [item("same", land=100.0), item("price", land=200.0), item("likely", land=300.0),
             item("new", land=400.0), item("nocmp", land=None)]
    existing = [item("e-same", source="B", land=100.0),
                item("e-price", source="B", land=200.0, price=900),
                item("e-likely", source="B", land=300.0, bld=None, built=None)]
    rep = run(cands, existing)
    got = {k: (field(r, "category"), field(r, "match") or "", field(r, "match_count"))
           for k, r in by_id(rep).items()}
    assert got == {"same": (SAME, "e-same", 1), "price": (PRICE, "e-price", 1),
                   "likely": (LIKELY, "e-likely", 1), "new": (NEW, "", 0),
                   "nocmp": (NOCMP, "", 0)}
    assert [count(rep, c) for c in CATEGORIES] == [1, 1, 1, 1, 1, 0]
    assert count(rep, "候補の総数") == 5
    assert not rep.warnings


# 守る: 設計§8 G3 ±1㎡（compare を通しても同じ境界）。
@pytest.mark.parametrize("land, expected", [
    (198.5, NEW), (199.0, SAME), (201.0, SAME), (201.5, NEW)])
def test_compare_land_boundary(land, expected):
    rep = run([item("c1", land=land)], [item("e1", source="B")])
    assert cat(rep, "c1") == expected


# 守る: 設計§4 区分1／§8 G3 面積不明・大字なし。比較不可は相手を持たない。
@pytest.mark.parametrize("missing", [
    {"oaza": None}, {"oaza": ""}, {"land": None}, {"town": None}],
    ids=["oaza-none", "oaza-empty", "land-none", "town-none"])
def test_compare_not_comparable(missing):
    rep = run([item("c1", **missing)], [item("e1", source="B", **missing)])
    assert cat(rep, "c1") == NOCMP
    assert match(rep, "c1") == ""
    assert field(by_id(rep)["c1"], "match_count") == 0


# 守る: 契約「比較不可は束ねない」。
@pytest.mark.parametrize("missing", [{"oaza": None}, {"land": None}], ids=["oaza", "land"])
def test_not_comparable_candidates_are_not_bundled(missing):
    rep = run([item("c1", **missing), item("c2", source="B", **missing)], [])
    assert sorted(by_id(rep)) == ["c1", "c2"]
    assert count(rep, NOCMP) == 2
    assert all(bundled_others(r) == [] for r in rep.rows)


# 守る: 契約「done<total・total==0・市町が無い は既存側が不完全」／設計§4「一致なしを純増と書かない」。
@pytest.mark.parametrize("coverage, expected", [
    pytest.param({"函南町": {"done": 2, "total": 2}}, NEW, id="complete"),
    pytest.param({"函南町": {"done": 1, "total": 2}}, NEW_PART, id="done-less-than-total"),
    pytest.param({"函南町": {"done": 0, "total": 0}}, NEW_PART, id="total-zero"),
    pytest.param({"三島市": {"done": 1, "total": 1}}, NEW_PART, id="town-not-listed"),
])
def test_incomplete_existing_side(coverage, expected):
    rep = run([item("c1")], [], coverage)
    assert cat(rep, "c1") == expected
    assert count(rep, expected) == 1
    assert count(rep, NEW) + count(rep, NEW_PART) == 1
    if expected == NEW_PART:
        assert any("函南町" in w for w in rep.warnings)
    else:
        assert not rep.warnings


# 守る: 設計§4「市町ごとに」／§8 G3 既存側が不完全な市町。見つかった相手の区分は変わらない。
def test_incompleteness_is_per_town_and_keeps_matches():
    coverage = {"函南町": {"done": 1, "total": 2}, "三島市": {"done": 1, "total": 1}}
    cands = [item("k-match", land=100.0), item("k-new", land=300.0),
             item("m-new", town="三島市", oaza="谷田", land=300.0)]
    rep = run(cands, [item("e1", source="B", land=100.0)], coverage)
    assert cat(rep, "k-match") == SAME
    assert cat(rep, "k-new") == NEW_PART
    assert cat(rep, "m-new") == NEW
    assert (count(rep, NEW), count(rep, NEW_PART)) == (1, 1)


# 守る: 契約「相手が複数ある時は、区分の小さい順、一致した項目の多い順」。
# 2件の相手は土地が2㎡離れ、互いには束ならない。順位が上の方を (source,id) では後ろに置く。
@pytest.mark.parametrize("first, second", [
    pytest.param({"price": 900, "bld": None, "built": None}, {}, id="category-2-over-4"),
    pytest.param({"price": 900, "bld": None, "built": None}, {"price": 900},
                 id="category-3-over-4"),
    pytest.param({"price": 900}, {}, id="category-2-over-3"),
    pytest.param({"price": 900, "bld": None, "built": None}, {"bld": None, "built": None},
                 id="more-matched-items"),
])
def test_multiple_counterparts_priority(first, second):
    e_first = item("e-first", source="B", land=199.0, **first)
    e_second = item("e-second", source="C", land=201.0, **second)
    for existing in ([e_first, e_second], [e_second, e_first]):
        rep = run([item("c1", land=200.0)], existing)
        assert match(rep, "c1") == "e-second"
        assert field(by_id(rep)["c1"], "match_count") == 2


# 守る: 契約「最後は (source,id) の順」。
@pytest.mark.parametrize("winner, loser", [
    pytest.param(("B", "e9"), ("C", "e1"), id="source-before-id"),
    pytest.param(("B", "e1"), ("B", "e2"), id="id-within-source"),
])
def test_multiple_counterparts_tie_break(winner, loser):
    w = item(winner[1], source=winner[0], land=199.0)
    x = item(loser[1], source=loser[0], land=201.0)
    for existing in ([w, x], [x, w]):
        rep = run([item("c1", land=200.0)], existing)
        assert match(rep, "c1") == winner[1]
        assert field(by_id(rep)["c1"], "match_count") == 2


# ---- compare: 束ね -----------------------------------------------------------

# 守る: 契約「候補どうしは区分2〜4で束ね、代表は (source,id) の先頭」／§8 G3 候補どうしの重複。
@pytest.mark.parametrize("other", [
    {}, {"price": 900}, {"price": None, "bld": None, "built": None}],
    ids=["category-2", "category-3", "category-4"])
def test_duplicate_candidates_become_one(other):
    a = item("z9", source="A")
    b = item("a1", source="B", **other)
    for cands in ([a, b], [b, a]):
        rep = run(cands, [])
        assert list(by_id(rep)) == ["z9"]
        assert bundled_others(rep.rows[0]) == ["a1"]
        assert count(rep, NEW) == 1
        assert count(rep, "候補の総数") == 2
        assert count(rep, "束の数") == 1


# 守る: 契約「候補の総数・束の数」。全候補が2件の束に入る形（単独を数えるかは未定のため）。
def test_counts_of_two_bundles():
    cands = [item("a1", land=100.0), item("a2", source="B", land=100.0),
             item("b1", land=300.0), item("b2", source="B", land=300.0)]
    rep = run(cands, [])
    assert sorted(by_id(rep)) == ["a1", "b1"]
    assert (count(rep, "候補の総数"), count(rep, "束の数"), count(rep, NEW)) == (4, 2, 2)


# 守る: 契約「つながる物は1束」。100-101-102 は両端が直接は一致しない。
def test_chain_is_one_bundle_in_any_order():
    chain = [item("c1", land=100.0), item("c2", land=101.0), item("c3", land=102.0)]
    for cands in itertools.permutations(chain):
        rep = run(list(cands), [])
        assert list(by_id(rep)) == ["c1"]
        assert bundled_others(rep.rows[0]) == ["c2", "c3"]


# 守る: 契約「区分2〜4に当たる物を束ねて」。当たらない物（大字違い・市町違い・土地が1㎡超）は束ねない。
def test_distinct_candidates_stay_apart():
    cands = [item("c1"), item("c2", oaza="丹那"), item("c3", town="三島市"),
             item("c4", land=201.5)]
    rep = run(cands, [], {"函南町": {"done": 1, "total": 1}, "三島市": {"done": 1, "total": 1}})
    assert sorted(by_id(rep)) == ["c1", "c2", "c3", "c4"]
    assert count(rep, NEW) == 4


# 守る: 契約「既存どうしも束ねてから比べる」／§8 G3 既存どうしの重複。重複は相手1件。
def test_duplicate_existing_count_as_one_counterpart():
    a = item("z9", source="B")
    b = item("a1", source="C")
    for existing in ([a, b], [b, a]):
        rep = run([item("c1")], existing)
        assert cat(rep, "c1") == SAME
        assert match(rep, "c1") == "z9"
        assert field(by_id(rep)["c1"], "match_count") == 1


# 守る: 契約「入力の順で結果が変わらない」／設計§4「足す順で数が変わらない」／§8 G3。
def test_result_does_not_depend_on_input_order():
    coverage = {"函南町": {"done": 2, "total": 2}, "三島市": {"done": 0, "total": 1}}
    cands = [item("c1", land=200.0), item("c2", source="B", land=200.0),
             item("c3", land=500.0), item("c4", town="三島市", oaza="谷田", as_of=None),
             item("c5", oaza=None)]
    existing = [item("e1", source="C", land=199.0, as_of="2026-12-20"),
                item("e2", source="D", land=201.0), item("e3", source="E", land=199.0,
                                                          as_of="2026-12-20")]
    want = summary(run(cands, existing, coverage))
    assert sorted(want[0]) == ["c1", "c3", "c4", "c5"]
    for order in itertools.permutations(cands):
        assert summary(run(list(order), existing, coverage)) == want
        assert summary(run(list(order), existing[::-1], coverage)) == want


# ---- compare: 取得日と警告 ---------------------------------------------------

# 守る: 契約 day_gap（取得日の差。分からなければ None）。向き（符号）は未定なので絶対値。
@pytest.mark.parametrize("mine, theirs, gap", [
    ("2026-12-24", "2026-12-24", 0), ("2026-12-22", "2026-12-24", 2),
    (None, "2026-12-24", None), ("2026-12-24", None, None)])
def test_day_gap(mine, theirs, gap):
    rep = run([item("c1", as_of=mine)], [item("e1", source="B", as_of=theirs)])
    got = field(by_id(rep)["c1"], "day_gap")
    assert got is None if gap is None else abs(got) == gap


# 守る: 契約 warnings「取得日の差が3日を超える組」／設計§4「3日を超えたら取り直す」。
@pytest.mark.parametrize("mine, theirs, warned", [
    ("2026-12-24", "2026-12-21", False), ("2026-12-24", "2026-12-20", True),
    ("2026-12-21", "2026-12-24", False), ("2026-12-20", "2026-12-24", True),
    ("2026-12-02", "2026-11-29", False), ("2026-12-02", "2026-11-28", True)])
def test_day_gap_warning_boundary(mine, theirs, warned):
    rep = run([item("c1", as_of=mine)], [item("e1", source="B", as_of=theirs)])
    assert bool(rep.warnings) is warned


# 守る: 契約 warnings「候補側に取得日が無い物」。
def test_warns_when_candidate_has_no_date():
    rep = run([item("c1", as_of=None)], [])
    assert rep.warnings


# ---- confirmed / sample ------------------------------------------------------

def reviewed_report():
    cands = [item(f"n{i}", land=100.0 * i) for i in range(1, 6)]
    cands += [item("same", land=900.0), item("nocmp", oaza=None)]
    return run(cands, [item("e1", source="B", land=900.0)])


# 守る: 契約 confirmed／設計§4・§8 G3「確認済みの純増は人の確認がある物だけ。割合を掛けて足さない」。
@pytest.mark.parametrize("reviews, expected", [
    pytest.param({}, (0, 0, 0, 0), id="nothing-reviewed"),
    pytest.param({"n1": "新規"}, (1, 1, 0, 0), id="one"),
    pytest.param({"n1": "新規", "n2": "新規", "n3": "既存と同じ", "n4": "判断できない"},
                 (4, 2, 1, 1), id="four-of-five"),
    pytest.param({"n1": "判断できない", "n2": "既存と同じ"}, (2, 0, 1, 1), id="none-new"),
])
def test_confirmed_counts_only_reviewed(reviews, expected):
    got = ng().confirmed(reviewed_report(), reviews)
    assert tuple(got[k] for k in REVIEW_KEYS) == expected


# 守る: 契約「純増候補でないid・未知の判定は ValueError」。正しい1件と混ぜても落ちる。
@pytest.mark.parametrize("bad", [
    {"same": "新規"}, {"nocmp": "新規"}, {"e1": "新規"}, {"missing": "新規"},
    {"n2": "確認済み"}, {"n2": ""}],
    ids=["matched", "not-comparable", "existing-id", "unknown-id", "unknown-verdict",
         "empty-verdict"])
def test_confirmed_rejects(bad):
    mod, report = ng(), reviewed_report()
    with pytest.raises(ValueError):
        mod.confirmed(report, {"n1": "新規", **bad})


def many(source, n, start=0):
    return [item(f"{source}-{i:02d}", source=source, land=100.0 + 5 * (start + i))
            for i in range(n)]


def picked(*args, **kwargs):
    return [rid(x) for x in ng().sample(*args, **kwargs)]


# 守る: 契約 sample「純増候補から業者ごとに。n未満なら全件」／設計§4「最大20件」。
@pytest.mark.parametrize("total, taken", [(0, 0), (1, 1), (19, 19), (20, 20), (21, 20), (45, 20)])
def test_sample_size_boundary(total, taken):
    cands = many("X", total) + many("Y", 3, start=100)
    rep = run(cands, [])
    got = picked(rep, "X")
    assert len(got) == len(set(got)) == taken
    assert set(got) <= {c["id"] for c in cands if c["source"] == "X"}


# 守る: 契約 sample「業者ごと」「純増候補から」。別の業者・相手がある物・比較不可は入らない。
def test_sample_only_new_of_that_source():
    cands = many("X", 6) + many("Y", 4, start=100) + [item("X-nocmp", source="X", oaza=None)]
    existing = [dict(cands[0], id="e1", source="B")]
    rep = run(cands, existing)
    assert sorted(picked(rep, "X")) == [f"X-{i:02d}" for i in range(1, 6)]
    assert sorted(picked(rep, "Y")) == [f"Y-{i:02d}" for i in range(4)]
    assert picked(rep, "Z") == []
    assert len(picked(rep, "X", n=2)) == 2


# 守る: 契約「同じseedなら同じ結果」と「入力の順で結果が変わらない」（標本の再現性）。
def test_sample_is_reproducible():
    cands = many("X", 40)
    rep = run(cands, [])
    first = picked(rep, "X", seed=7)
    assert picked(rep, "X", seed=7) == first
    assert set(picked(run(cands[::-1], []), "X", seed=7)) == set(first)
    assert picked(rep, "X") == picked(rep, "X", n=20, seed=0)


# 守る: 設計§4「無作為で最大20件」。seed を変えると選ばれ方が変わる（固定の先頭20件でない）。
def test_sample_is_random_by_seed():
    rep = run(many("X", 40), [])
    assert len({frozenset(picked(rep, "X", seed=s)) for s in range(8)}) > 1


# ---- from_snapshot -----------------------------------------------------------

@pytest.fixture
def oaza_table(monkeypatch):
    row = {"p10": 0, "p50": 1, "p90": 2, "max": 3, "n": 1, "method": "cells"}
    table = {"函南町": {name: dict(row, city="函南町", oaza=name) for name in ("平井", "丹那")}}
    monkeypatch.setattr(fujiview, "_index_cache", table)


def record(**over):
    rec = {"first_seen": "2026-12-01", "last_seen": "2026-12-24",
           "location": "静岡県田方郡函南町平井1234-5", "price_man": 1000, "area_sqm": 200.0,
           "url": "https://example.invalid/1", "text": "合成の見出し", "shubetsu": "中古戸建",
           "chikunen": "1990年3月", "machi": "函南町", "tab": "home"}
    rec.update(over)
    return rec


def snap(*records):
    return {"keys": {f"key{i}": r for i, r in enumerate(records)}, "hash": "0",
            "fetched_at": "2026-12-24"}


def convert(*records, source="S1", as_of="2026-12-24"):
    return ng().from_snapshot(snap(*records), source, as_of)


# 守る: 契約 from_snapshot「保存記録を1件の形にする。建物面積は保存に無いので None」。
def test_from_snapshot_shape(oaza_table):
    got = convert(record(), source="S1", as_of="2026-12-23")
    assert len(got) == 1
    x = got[0]
    assert (x["source"], x["as_of"]) == ("S1", "2026-12-23")
    assert (x["town"], x["oaza"]) == ("函南町", "平井")
    assert (x["land_sqm"], x["price_man"], x["building_sqm"]) == (200.0, 1000, None)
    assert x["built"] in (None, "1990", "1990-03")
    assert isinstance(x["id"], str) and x["id"]


# 守る: 契約の1件の形 id。束ね・相手・人の確認が id で指すので、1回の中で重ならず再現する。
def test_from_snapshot_ids_are_unique_and_stable(oaza_table):
    records = [record(url=f"https://example.invalid/{i}") for i in range(3)]
    first = [x["id"] for x in convert(*records)]
    assert len(set(first)) == 3
    assert [x["id"] for x in convert(*records)] == first
    assert convert() == []


# 守る: 契約「大字は fujiview の表で読めた時だけ」。読めない物を別の大字にしない。
@pytest.mark.parametrize("location, machi", [
    ("静岡県田方郡函南町", "函南町"),
    ("静岡県田方郡函南町架空台1-2", "函南町"),
    ("静岡県架空市平井1", "架空市")])
def test_from_snapshot_unreadable_oaza(oaza_table, location, machi):
    x = convert(record(location=location, machi=machi))[0]
    assert x["oaza"] in (None, "")
    rep = run([x], [dict(x, id="e1", source="B")])
    assert cat(rep, x["id"]) == NOCMP


# 守る: 契約「分からない項目は None」。0 や空文字にしない。
def test_from_snapshot_unknown_values_stay_none(oaza_table):
    x = convert(record(price_man=None, area_sqm=None, chikunen=None))[0]
    assert (x["price_man"], x["land_sqm"], x["built"]) == (None, None, None)


# 守る: 契約 built は 'YYYY-MM' か 'YYYY'。保存の築年表記（築年数など）をそのまま流さない。
@pytest.mark.parametrize("chikunen", ["築30年 / 2階建", "新築 / 2階建", "30年 / 2階建", "1985～1990年"])
def test_from_snapshot_built_is_never_raw_text(oaza_table, chikunen):
    built = convert(record(chikunen=chikunen))[0]["built"]
    if built is not None:
        assert re.fullmatch(r"(19|20)\d{2}(-(0[1-9]|1[0-2]))?", built)


# 守る: 契約「data/snapshots の形」。実データには machi・chikunen の無い古い記録がある。
def test_from_snapshot_accepts_old_records(oaza_table):
    old = record()
    for key in ("machi", "chikunen", "shubetsu", "tab"):
        del old[key]
    got = convert(old)
    assert len(got) == 1
    assert (got[0]["land_sqm"], got[0]["price_man"], got[0]["built"]) == (200.0, 1000, None)


# 守る: SPEC AKIYA-R13-02「物件単位の重複と純増で評価」。保存記録から人の確認までの一貫。
def test_snapshot_to_confirmed_flow(oaza_table):
    existing = convert(record(), source="old")
    fresh = record(location="静岡県田方郡函南町丹那9", url="https://example.invalid/2")
    cands = [dict(x, id=f"new:{x['id']}") for x in convert(record(), fresh, source="add")]
    rep = run(cands, existing)
    rows = list(rep.rows)
    assert len(rows) == 2
    matched = [r for r in rows if field(r, "match")]
    new = [r for r in rows if field(r, "category") == NEW]
    assert len(matched) == len(new) == 1
    assert field(matched[0], "category") in (SAME, LIKELY)
    got = ng().confirmed(rep, {rid(field(new[0], "candidate")): "新規"})
    assert tuple(got[k] for k in REVIEW_KEYS) == (1, 1, 0, 0)


# ---- 出力の語と置き場 --------------------------------------------------------

# 守る: 契約「出力の文字に網羅率を使わない」。
def test_output_never_says_coverage_rate():
    mod = ng()
    rep = run([item("c1"), item("c2", land=900.0, as_of=None)],
              [item("e1", source="B", as_of="2026-12-01")], {})
    out = repr((list(rep.counts), rep.warnings, [field(r, "category") for r in rep.rows],
                mod.confirmed(rep, {})))
    assert "網羅率" not in out


def imported_names(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            yield node.module
            yield from (f"{node.module}.{a.name}" for a in node.names)


# 守る: 契約 M「製品の巡回・表示から import されない。通信しない。標準ライブラリと fujiview だけ」。
# check_ledger の yaml は urls.yaml の読み方が未定のため許している。
@pytest.mark.parametrize("name, extra", [
    ("net_gain", {"fujiview"}), ("check_ledger", {"fujiview", "yaml"})])
def test_tool_is_isolated_and_offline(name, extra):
    path = ROOT / "tools" / f"{name}.py"
    assert path.is_file()
    used = set(imported_names(path))
    outside = {m.split(".")[0] for m in used} - set(sys.stdlib_module_names) - extra - {"tools"}
    assert not outside
    assert not used & {"socket", "urllib.request", "http.client", "ftplib", "smtplib"}
    for product in ROOT.glob("*.py"):
        refs = {part for m in imported_names(product) for part in m.split(".")}
        assert not refs & {"tools", name}, product.name


# 守る: 設計§4「読み取り専用の道具」。渡した記録と収集状況を書き換えない。
def test_compare_does_not_change_inputs():
    cands = [item("c1"), item("c2", source="B")]
    existing = [item("e1", source="C")]
    before = copy.deepcopy((cands, existing, FULL))
    run(cands, existing)
    assert (cands, existing, FULL) == before
