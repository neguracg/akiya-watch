# -*- coding: utf-8 -*-
"""契約P2（タブ別の条件。D0 Q6、受入 QA8）の独立試験。AW-20261225-HO02

タブ別の下限の保存名は契約に無いので、保存は「旧い項目名」と「読み直した画面」だけで確かめる。
"""
import json

import pytest

from screen_harness import (CAMP, IE, LOC, LOC2, LOC3, NODE, PRICE, RENT, SARACHI, ScreenWorld, browse,
                            house, land, ok, rent, site, stored)

pytestmark = pytest.mark.skipif(NODE is None, reason="node が無いので画面側の試験は省略")

LEGACY = {"min", "maxSarachi", "maxIe", "maxCamp", "maxRent"}
TABS = (SARACHI, IE, CAMP, RENT)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """タブごとに安い物と高い物を1件ずつ。甲社＝土地・古家、乙社＝中古戸建。"""
    w = ScreenWorld(tmp_path, monkeypatch, [site("h_a", "甲社"), site("h_b", "乙社"),
                                            site("c_a", "丙社", tab="camp"),
                                            site("r_a", "丁社", tab="rent", path="chintai")])
    w.result = w.run(
        h_a=ok(land("L200", LOC, price=200), land("L1200", LOC2, price=1200),
               house("H2000", LOC, price=2000, kind="古家付き土地")),
        h_b=ok(house("H300", LOC2, price=300)),
        c_a=ok(land("C400", LOC3, price=400, area=1500), land("C900", LOC3, price=900, area=1600)),
        r_a=ok(rent("R10", LOC, price=10), rent("R18", LOC2, price=18)))
    return w


def _names(snap):
    return sorted(u.rsplit("/", 1)[1] for u in snap.urls())


ALL = {SARACHI: ["L1200", "L200"], IE: ["H2000", "H300"], CAMP: ["C400", "C900"], RENT: ["R10", "R18"]}


def _floor(value):
    return ("type", "priceMinInput", value)


def _walk(result, **kwargs):
    """4タブを順に開き、{タブ: Snap}。"""
    snaps = browse(result, *[("tab", t) for t in TABS], tab=SARACHI, **kwargs)
    return dict(zip(TABS, snaps[1:]))


def test_price_floor_belongs_to_one_tab(world):
    """P2・受入QA8: 価格の下限はそのタブだけに効き、欄の表示もタブごと。"""
    steps = [_floor("500"), ("tab", SARACHI), ("tab", CAMP), ("tab", RENT), ("tab", IE)]
    _, ie, sarachi, camp, rented, back = browse(world.result, *steps, tab=IE)
    assert _names(ie) == ["H2000"]
    assert [_names(sarachi), _names(camp), _names(rented)] == [ALL[SARACHI], ALL[CAMP], ALL[RENT]]
    assert [sarachi["priceMin"], camp["priceMin"], rented["priceMin"]] == ["", "", ""]
    assert _names(back) == ["H2000"] and back["priceMin"] == "500"


@pytest.mark.parametrize("column,value,left", [("種別", "中古戸建", ["H300"]), ("掲載サイト", "乙社", ["H300"])])
def test_column_filter_belongs_to_one_tab(world, column, value, left):
    """P2・受入QA8: 列の絞り込みはそのタブだけに効き、他のタブの行と件数を変えない。"""
    steps = [("column", column, [value]), ("tab", SARACHI), ("tab", CAMP), ("tab", RENT), ("tab", IE)]
    _, ie, sarachi, camp, rented, back = browse(world.result, *steps, tab=IE)
    assert _names(ie) == left
    assert [_names(sarachi), _names(camp), _names(rented)] == [ALL[SARACHI], ALL[CAMP], ALL[RENT]]
    assert sarachi["cntTop"].startswith("該当 2件")
    assert _names(back) == left


def test_sort_stays_shared(world):
    """P2: 並べ替えは今のまま全タブ共通。"""
    _, sarachi, ie = browse(world.result, ("sort", "価格", "降順"), ("tab", IE))
    assert [u.rsplit("/", 1)[1] for u in sarachi.urls()] == ["L1200", "L200"]
    assert [u.rsplit("/", 1)[1] for u in ie.urls()] == ["H2000", "H300"]


def test_reset_clears_every_tab(world):
    """P2: 「条件をリセット」は、押したタブ以外の列の絞り込みと下限も戻す。"""
    steps = [("column", "種別", ["中古戸建"]), _floor("250"), ("tab", SARACHI), _floor("500"),
             ("reset",), ("tab", IE)]
    *_, sarachi, ie = browse(world.result, *steps, tab=IE)
    assert _names(sarachi) == ALL[SARACHI] and sarachi["priceMin"] == ""
    assert _names(ie) == ALL[IE] and ie["priceMin"] == ""


def test_floors_are_saved_per_tab_and_old_name_keeps_sarachi(world):
    """P2・受入QA8: 読み直すとタブごとの下限が戻る。旧いページが読む min は更地の下限。"""
    steps = [_floor("100"), ("tab", RENT), _floor("15"), ("tab", CAMP), _floor("600"), ("tab", IE), _floor("500")]
    last = browse(world.result, *steps, tab=SARACHI)[-1]
    assert LEGACY <= set(last.price()) and last.price()["min"] == 100
    again = _walk(world.result, storage=last["storage"])
    assert {t: again[t]["priceMin"] for t in TABS} == {SARACHI: "100", IE: "500", CAMP: "600", RENT: "15"}
    assert _names(again[IE]) == ["H2000"] and _names(again[CAMP]) == ["C900"] and _names(again[RENT]) == ["R18"]
    assert _names(again[SARACHI]) == ALL[SARACHI]


OLD_PRICE = {"min": 500, "maxSarachi": 1500, "maxIe": 3000, "maxCamp": None, "maxRent": None}


@pytest.mark.parametrize("where", ["端末", "サーバ"])
def test_old_save_floor_goes_to_sale_tabs_only(world, where):
    """P2・受入QA8: タブ別の項目が無い旧い保存の下限は、売買3タブへ引き継ぎ、賃貸は0。"""
    kwargs = ({"storage": stored(**{PRICE: OLD_PRICE})} if where == "端末"
              else {"server": {"v": 1, "price": OLD_PRICE}})
    got = _walk(world.result, **kwargs)
    assert [_names(got[t]) for t in (SARACHI, IE, CAMP)] == [["L1200"], ["H2000"], ["C900"]]
    assert [got[t]["priceMin"] for t in (SARACHI, IE, CAMP)] == ["500", "500", "500"]
    assert got[RENT]["priceMin"] == "" and _names(got[RENT]) == ALL[RENT]


def test_inherited_floor_can_be_cleared_per_tab(world):
    """P2: 引き継いだ下限を1タブで消しても他のタブに残り、読み直しても消したタブへ戻らない。"""
    _, cleared = browse(world.result, _floor(""), tab=IE, storage=stored(**{PRICE: OLD_PRICE}))
    again = _walk(world.result, storage=cleared["storage"])
    assert again[IE]["priceMin"] == "" and _names(again[IE]) == ALL[IE]
    assert again[SARACHI]["priceMin"] == "500" and _names(again[SARACHI]) == ["L1200"]


@pytest.mark.parametrize("raw", ['{"min":"abc"}', '{"min":{}}', '"abc"', '{min:'])
def test_broken_floor_is_initial_value(world, raw):
    """P2: 壊れた値は初期値（下限なし）。一覧は出て、壊れた値を書き戻さない。"""
    _, ie, sarachi = browse(world.result, ("tab", IE), ("tab", SARACHI), storage={PRICE: raw})
    assert _names(ie) == ALL[IE] and _names(sarachi) == ALL[SARACHI]
    assert sarachi["priceMin"] == ""
    assert sarachi.price()["min"] in (0, None)


def _broken_leaves(value):
    if isinstance(value, dict):
        return {k: _broken_leaves(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_broken_leaves(v) for v in value]
    return "abc"


def test_broken_per_tab_floor_is_initial_value(world):
    """P2: タブ別の項目が壊れていても一覧は出て、下限は初期値（更地の下限も0の保存で確かめる）。"""
    last = browse(world.result, _floor("800"), ("tab", RENT), _floor("15"), ("tab", SARACHI), _floor(""),
                  tab=IE)[-1]
    price = last.price()
    assert set(price) - LEGACY, f"タブ別の下限が保存されていない: {price}"
    broken = {k: v if k in LEGACY else _broken_leaves(v) for k, v in price.items()}
    got = _walk(world.result, storage={PRICE: json.dumps(broken)})
    assert {t: got[t]["priceMin"] for t in TABS} == {t: "" for t in TABS}
    assert {t: _names(got[t]) for t in TABS} == ALL
