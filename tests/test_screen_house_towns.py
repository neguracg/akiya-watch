# -*- coding: utf-8 -*-
"""契約P5（キャンプ用の収集先にある9市町の家付きを家付き土地にも出す。M4、受入 MA1〜MA5）の独立試験。

AW-20261225-HO02。設定 filters.house_towns は試験の urls.yaml にだけ足す。
別荘地の切替（P4）と家付き土地の組合せは、このファイルでは扱わない。
"""
import logging
import re

import pytest

from carryover_harness import _real_filters, md_forms
from screen_harness import (CAMP, FAV, HIDDEN, IE, NODE, RENT, SARACHI, ScreenWorld, browse, failed,
                            house, land, ok, prop, rent, site, stored)

pytestmark = pytest.mark.skipif(NODE is None, reason="node が無いので画面側の試験は省略")

NINE = ["函南町", "伊豆の国市", "三島市", "沼津市", "清水町", "長泉町", "裾野市", "熱海市", "伊豆市"]
KINDS = ("中古戸建", "古家付き土地", "空き家")
# 市町（"" は市町が読めない所在地）
PLACES = {"mishima": ("静岡県三島市テスト町", "三島市"), "ito": ("静岡県伊東市テスト町", "伊東市"),
          "shimizuku": ("静岡県静岡市清水区テスト町", "静岡市清水区"), "none": ("テスト高原", "")}


@pytest.fixture
def make_world(tmp_path, monkeypatch):
    def _make(sites, towns=NINE):
        w = ScreenWorld(tmp_path, monkeypatch, sites)
        if towns is not None:
            w.set_filters(house_towns=towns)
        return w
    return _make


def _camp_and_home(make_world, towns=NINE, camp_items=(), home_items=()):
    w = make_world([site("c_a", "甲社", tab="camp"), site("h_b", "乙社")], towns)
    result = w.run(c_a=ok(*camp_items), h_b=ok(*home_items))
    return w, result


def _table_world(make_world, towns):
    """キャンプ用の収集先: 種別3つ×市町4つ と土地。住宅の収集先: 9市町外の中古戸建と土地。"""
    camp_items, number = [], 0
    for place, (loc, _) in PLACES.items():
        for kind in KINDS:
            number += 1
            camp_items.append(house(f"{place}-{KINDS.index(kind)}", f"{loc}{number}-1",
                                    price=900 + number, kind=kind))
    camp_items.append(land("mishima-land", "静岡県三島市テスト町99-1", price=950))
    w = make_world([site("c_a", "甲社", tab="camp"), site("h_b", "乙社"),
                    site("r_a", "丙社", tab="rent", path="chintai")], towns)
    result = w.run(c_a=ok(*camp_items),
                   h_b=ok(house("home-ito", "静岡県伊東市テスト町100-1", price=800),
                          land("home-land", "静岡県三島市テスト町101-1", price=700)),
                   r_a=ok(rent("r1")))
    for place, (_, machi) in PLACES.items():
        for i, kind in enumerate(KINDS):
            p = prop(result, "c_a", f"{place}-{i}")
            assert (p["machi"], p["shubetsu"]) == (machi, kind)          # 前提
    camp_urls = sorted(w.url("c_a", it["slug"]) for it in camp_items)
    return w, result, camp_urls


def _four_tabs(result, **kwargs):
    snaps = browse(result, *[("tab", t) for t in (SARACHI, IE, CAMP, RENT)], **kwargs)
    return dict(zip((SARACHI, IE, CAMP, RENT), snaps[1:]))


def _visible(snap):
    return {"main": sorted(snap.urls()), "new": sorted(snap.urls("new")), "cnt": snap["cnt"]}


@pytest.mark.parametrize("towns,place", [(NINE, "mishima"), (["伊東市"], "ito")])
def test_camp_houses_of_listed_towns_appear_in_house_tab(make_world, towns, place):
    """MA1: 設定の市町の中古戸建・古家付き土地・空き家だけが家付き土地にも出る。件数・新着も同じ。"""
    w, result, camp_urls = _table_world(make_world, towns)
    got = _four_tabs(result)
    expected = sorted([w.url("c_a", f"{place}-{i}") for i in range(3)] + [w.url("h_b", "home-ito")])
    assert sorted(got[IE].urls()) == expected
    assert sorted(got[IE].urls("new")) == expected
    assert got[IE]["cntTop"].startswith("該当 4件・新着 4件")
    assert sorted(got[CAMP].urls()) == camp_urls
    assert got[SARACHI].urls() == [w.url("h_b", "home-land")]


@pytest.mark.parametrize("towns", [None, [], "、".join(NINE), {"三島市": True}, True],
                         ids=["設定なし", "空の配列", "文字列", "辞書", "真偽値"])
def test_without_a_town_list_nothing_changes(make_world, towns):
    """MA2: 設定が無い・空・配列でない時は、4タブとも今と同じ（文字列の部分一致でも出さない）。"""
    w, result, camp_urls = _table_world(make_world, towns)
    got = _four_tabs(result)
    assert got[IE].urls() == [w.url("h_b", "home-ito")] and got[IE]["cntTop"].startswith("該当 1件・新着 1件")
    assert sorted(got[CAMP].urls()) == camp_urls
    assert got[SARACHI].urls() == [w.url("h_b", "home-land")]
    assert got[RENT].urls() == [w.url("r_a", "r1")]
    assert {got[t].total for t in got} == {16}
    _, listed = browse(result, ("options", "掲載サイト"), tab=IE)
    assert listed["options"] == ["乙社"]


def test_other_tabs_are_the_same_with_the_setting(make_world):
    """MA3: 設定を入れても、更地・キャンプ場土地・賃貸の一覧と件数は設定なしと同じ。"""
    w, before, _ = _table_world(make_world, None)
    w.set_filters(house_towns=NINE)
    after = w.run()
    a, b = _four_tabs(before), _four_tabs(after)
    for tab in (SARACHI, CAMP, RENT):
        assert _visible(a[tab]) == _visible(b[tab]), tab
        assert [a[tab]["ng"], a[tab]["gone"]] == [b[tab]["ng"], b[tab]["gone"]], tab


def test_house_tab_conditions_apply_to_camp_houses(make_world):
    """MA5: 価格・面積・家付き土地の除外エリアがそのまま効く（キャンプ場土地の除外エリアは使わない）。"""
    camp_items = [house("fit", "静岡県三島市テスト町1-1", price=3000, area=330),
                  house("dear", "静岡県三島市テスト町2-1", price=3001),
                  house("small", "静岡県三島市テスト町3-1", area=329),
                  house("unknown", "静岡県三島市テスト町4-1", area=None),
                  house("ng-ie", "静岡県三島市除外甲1-1"),
                  house("ng-camp", "静岡県三島市除外乙1-1")]
    w, result = _camp_and_home(make_world, camp_items=camp_items)
    exareas = {"sarachi": [], "ie": [{"name": "除外甲", "on": True}],
               "camp": [{"name": "除外乙", "on": True}], "rent": []}
    ie, = browse(result, tab=IE, storage=stored(akiyawatch_exareas=exareas))
    assert sorted(ie.urls()) == sorted([w.url("c_a", "fit"), w.url("c_a", "ng-camp")])


def test_star_and_hide_work_on_camp_house_in_house_tab(make_world):
    """MA5: キャンプ場土地で付けた★が家付き土地にも出て、家付き土地で非表示・戻すができる。"""
    w, result = _camp_and_home(make_world, camp_items=[house("k1")],
                               home_items=[house("h1", "静岡県三島市テスト町5-1")])
    url, other = w.url("c_a", "k1"), w.url("h_b", "h1")
    key = prop(result, "c_a", "k1")["key"]
    starred = browse(result, ("press", "main", url, "★"), tab=CAMP)[-1]
    start, hid, back = browse(result, ("press", "main", url, "非表示"), ("press", "hidden", url, "戻す"),
                              tab=IE, storage=starred["storage"])
    assert start.marks(FAV) == [key] and start.row(url)["star"] == "★" and start.urls("fav") == [url]
    assert hid.marks(HIDDEN) == [key] and hid.urls() == [other] and hid.urls("hidden") == [url]
    assert back.marks(HIDDEN) == [] and sorted(back.urls()) == sorted([url, other])


@pytest.mark.parametrize("camp_first", [True, False], ids=["キャンプ側が先", "住宅側が先"])
def test_same_property_on_both_sides_is_one_row(make_world, camp_first):
    """MA4: 住宅側にもある同じ物件は1行で、二重に出ない。表示するのは報告の順の先頭。"""
    sites = [site("c_a", "甲社", tab="camp"), site("h_b", "乙社")]
    w = make_world(sites if camp_first else sites[::-1])
    result = w.run(c_a=ok(house("k1")), h_b=ok(house("h1")))
    assert result.order == (["c_a", "h_b"] if camp_first else ["h_b", "c_a"])
    ie, = browse(result, tab=IE)
    assert ie.urls() == [w.url("c_a", "k1") if camp_first else w.url("h_b", "h1")]
    assert ie.total == 1


def test_camp_source_is_a_site_choice_in_house_tab(make_world):
    """MA1・P5: 家付き土地の掲載サイトの候補にキャンプ用の収集先が出て、それで絞れる。"""
    w, result = _camp_and_home(make_world, camp_items=[house("k1")],
                               home_items=[house("h1", "静岡県三島市テスト町5-1")])
    _, listed, filtered = browse(result, ("options", "掲載サイト"), ("column", "掲載サイト", ["甲社"]), tab=IE)
    assert sorted(listed["options"]) == sorted(["甲社", "乙社"])
    assert filtered.urls() == [w.url("c_a", "k1")]


def test_logs_and_summary_stay_on_the_source_tab(make_world):
    """P5: NGログ・消滅・サイト別サマリは、家付き土地へ移さず収集先のタブのまま。"""
    area = _real_filters()["exclude_areas"][0]
    w = make_world([site("c_a", "甲社", tab="camp"), site("h_b", "乙社")])
    w.run(c_a=ok(house("gone"), house("ng", f"静岡県三島市{area}1")), h_b=ok(house("h1")))
    result = w.run(c_a=ok(house("ng", f"静岡県三島市{area}1")))
    ie, camp = browse(result, ("tab", CAMP), tab=IE)
    assert camp["ng"] == [w.url("c_a", "ng")] and camp["gone"] == [w.url("c_a", "gone")]
    assert ie["ng"] == [] and ie["gone"] == []
    assert "c_a" in camp["summary"] and "c_a" not in ie["summary"]


def test_carried_camp_house_is_dated_in_house_tab(make_world):
    """P5・R13-01: 今日取れない収集先の家付きは取得日つきで出る。前回分の件数の行は収集先のタブのまま。"""
    w, _ = _camp_and_home(make_world, camp_items=[house("k1")],
                          home_items=[house("h1", "静岡県三島市テスト町5-1")])
    w.age("c_a", 2)
    result = w.run(c_a=failed())
    ie, camp = browse(result, ("tab", CAMP), tab=IE)
    site_cell = ie.row(w.url("c_a", "k1"))["cells"]["掲載サイト"]
    assert any(f"{d}時点" in site_cell for d in md_forms(w.days_ago(2))), site_cell
    assert ie["carry"] == "" and "今日取れなかったサイトが1件" in camp["carry"]


def test_house_with_unknown_town_is_counted_in_the_log(make_world, caplog, tmp_path):
    """P5: 市町が空の家付きは出さず、その件数を巡回のログに出す（設定がある時だけ）。文言は問わない。"""
    camp_items = [house(f"x{n}", f"テスト高原{n}-1", price=500 + n) for n in range(13)]
    w, _ = _camp_and_home(make_world, towns=None, camp_items=camp_items + [house("k1")])
    caplog.set_level(logging.INFO)

    def run_and_log():
        caplog.clear()
        result = w.run()
        return result, [m for m in (r.getMessage() for r in caplog.records) if str(tmp_path) not in m]

    _, without = run_and_log()
    w.set_filters(house_towns=NINE)
    result, with_setting = run_and_log()
    assert [p["machi"] for p in result.row("c_a")["props"]].count("") == 13          # 前提
    added = [m for m in with_setting if m not in without]
    assert any(re.search(r"(?<![\d.])13(?![\d.])", m) for m in added), added
    ie, = browse(result, tab=IE)
    assert ie.urls() == [w.url("c_a", "k1")]
