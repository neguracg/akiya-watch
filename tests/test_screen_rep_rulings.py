# -*- coding: utf-8 -*-
"""契約P6（統括の裁定）の1・2・4・5・6の追補。AW-20261225-HO02

固定済みの test_screen_rep_marks.py・test_screen_tab_filters.py・test_screen_house_towns.py は変えない。
裁定6の「NGログ・消滅・サマリのタブ判定」は test_screen_house_towns の
test_logs_and_summary_stay_on_the_source_tab が固定済みなので、ここには重ねない。
"""
import pytest

import screen_harness
from carryover_harness import md_forms
from screen_harness import (CAMP, FAV, HIDDEN, IE, LOC2, NODE, PRICE, RENT, SARACHI, ScreenWorld, browse,
                            failed, house, land, ok, plain_marks, prop, rent, site, stored, zero)
from test_screen_tab_filters import ALL, TABS, _floor, _names, _walk, world  # noqa: F401（worldはfixture）

pytestmark = pytest.mark.skipif(NODE is None, reason="node が無いので画面側の試験は省略")


@pytest.fixture
def make_world(tmp_path, monkeypatch):
    def _make(sites):
        return ScreenWorld(tmp_path, monkeypatch, sites)
    return _make


def _at(w, result, *ids):
    """[(sid, slug)] → [(url, key)]。"""
    return [(w.url(sid, slug), prop(result, sid, slug)["key"]) for sid, slug in ids]


# ---------------------------------------------------------------- 裁定1（3つで見る）・裁定4
def _three_with_new(make_world):
    """甲社（代表・表示）・乙社（3件目）は30日前、丙社（新着の欄で表示）は当日。全部家付きで同じ行。"""
    w = make_world([site("h_a", "甲社"), site("h_b", "乙社"), site("h_c", "丙社")])
    w.run(h_a=ok(house("a1")), h_b=ok(house("b1")), h_c=zero())
    w.age("h_a", 1, first_seen_ago=30)
    w.age("h_b", 1, first_seen_ago=30)
    result = w.run(h_c=ok(house("c1")))
    assert result.order == ["h_a", "h_b", "h_c"]
    return result, _at(w, result, ("h_a", "a1"), ("h_b", "b1"), ("h_c", "c1"))


@pytest.mark.parametrize("button,key", [("★", FAV), ("非表示", HIDDEN)])
def test_press_in_new_section_takes_effect(make_world, button, key):
    """裁定1: 新着の欄で押した印は、その掲載の key で保存され、一覧と新着の両方に効く。"""
    result, ((ua, _), _, (uc, kc)) = _three_with_new(make_world)
    start, pressed = browse(result, ("press", "new", uc, button), tab=IE)
    assert start.urls() == [ua] and start.urls("new") == [uc]
    assert pressed.marks(key) == [kc]
    if button == "★":
        assert pressed.row(ua)["star"] == "★" and pressed.row(uc, "new")["star"] == "★"
        assert pressed.urls("fav") == [uc]
    else:
        assert pressed.urls() == [] and pressed.urls("new") == [] and pressed.urls("hidden") == [uc]


def test_mark_outside_the_three_listings_has_no_effect(make_world):
    """裁定1: 3つのどれでもない掲載の印は、★を点けず行を隠さない。"""
    result, ((ua, _), (_, kb), (uc, _)) = _three_with_new(make_world)
    ie, = browse(result, tab=IE, storage=stored(**{FAV: plain_marks(kb), HIDDEN: plain_marks(kb)}))
    assert ie.urls() == [ua] and ie.urls("new") == [uc]
    assert ie.row(ua)["star"] == "☆" and ie.row(uc, "new")["star"] == "☆"


def test_unstar_clears_all_three_that_light_the_star(make_world):
    """裁定1・4: 欄は掲載ごとに1行。★を消すと3つに当たる印が消え、ほかの掲載の印は残る。"""
    result, ((ua, ka), (ub, kb), (uc, kc)) = _three_with_new(make_world)
    start, off = browse(result, ("press", "main", ua, "★"), tab=IE,
                        storage=stored(**{FAV: plain_marks(ka, kb, kc)}))
    assert sorted(start.urls("fav")) == sorted([ua, ub, uc])
    assert off.marks(FAV) == [kb]
    assert off.row(ua)["star"] == "☆" and off.row(uc, "new")["star"] == "☆" and off.urls("fav") == [ub]


@pytest.mark.parametrize("pressed,left", [(0, [1]), (2, [1]), (1, [])], ids=["代表の欄", "新着側の欄", "3件目の欄"])
def test_restore_removes_pressed_mark_and_marks_hiding_the_row(make_world, pressed, left):
    """裁定1・4: 「戻す」は、押した欄の印と、行を今のタブで隠している印を消して行が出る。"""
    result, at = _three_with_new(make_world)
    urls, keys = [u for u, _ in at], [k for _, k in at]
    start, back = browse(result, ("press", "hidden", urls[pressed], "戻す"), tab=IE,
                         storage=stored(**{HIDDEN: plain_marks(*keys)}))
    assert start.urls() == [] and sorted(start.urls("hidden")) == sorted(urls)
    assert back.marks(HIDDEN) == [keys[i] for i in left]
    assert back.urls() == [urls[0]] and back.urls("new") == [urls[2]]


# ---------------------------------------------------------------- 裁定2（代表の印は今のタブの掲載だけ）
def _first_in_other_tab(make_world, kind):
    """先頭の甲社は別のタブ（キャンプ用の収集先、または住宅の更地）、乙社は中古戸建。同じ行。"""
    tab, other = ("camp", CAMP) if kind == "キャンプ用" else ("home", SARACHI)
    w = make_world([site("s_a", "甲社", tab=tab), site("h_b", "乙社")])
    result = w.run(s_a=ok(land("a1")), h_b=ok(house("b1")))
    assert result.order == ["s_a", "h_b"]
    return result, _at(w, result, ("s_a", "a1"), ("h_b", "b1")), other


@pytest.mark.parametrize("kind", ["キャンプ用", "更地"])
def test_mark_of_first_listing_in_another_tab_is_not_used(make_world, kind):
    """裁定2・4: 別のタブの掲載の印は、このタブの行を消さず★も点けない。その掲載のタブでは効く。"""
    result, ((ua, ka), (ub, _)), other = _first_in_other_tab(make_world, kind)
    ie, there = browse(result, ("tab", other), tab=IE,
                       storage=stored(**{FAV: plain_marks(ka), HIDDEN: plain_marks(ka)}))
    assert ie.urls() == [ub] and ie.row(ub)["star"] == "☆"
    assert ie.urls("fav") == [] and ie.urls("hidden") == []
    assert there.urls() == [] and there.urls("fav") == [ua] and there.urls("hidden") == [ua]


@pytest.mark.parametrize("kind", ["キャンプ用", "更地"])
def test_unstar_and_restore_keep_the_other_tab_mark(make_world, kind):
    """裁定2・4: このタブの★消し・「戻す」は、別のタブの掲載の印を残す。"""
    result, ((_, ka), (ub, kb)), other = _first_in_other_tab(make_world, kind)
    _, off = browse(result, ("press", "main", ub, "★"), tab=IE,
                    storage=stored(**{FAV: plain_marks(ka, kb)}))
    assert off.marks(FAV) == [ka] and off.row(ub)["star"] == "☆"
    start, back, there = browse(result, ("press", "hidden", ub, "戻す"), ("tab", other), tab=IE,
                                storage=stored(**{HIDDEN: plain_marks(ka, kb)}))
    assert start.urls() == [] and start.urls("hidden") == [ub]
    assert back.marks(HIDDEN) == [ka] and back.urls() == [ub]
    assert there.urls() == []


def test_first_listing_of_this_tab_counts_even_when_filtered_out(make_world):
    """裁定2・4: 今のタブに属する代表は、絞り込みで表示されなくても印が効き、「戻す」で消せる。"""
    w = make_world([site("h_a", "甲社"), site("h_b", "乙社")])
    result = w.run(h_a=ok(house("a1")), h_b=ok(house("b1")))
    (ua, ka), (ub, _) = _at(w, result, ("h_a", "a1"), ("h_b", "b1"))
    only_b = ("column", "掲載サイト", ["乙社"])
    _, lit, off = browse(result, only_b, ("press", "main", ub, "★"), tab=IE,
                         storage=stored(**{FAV: plain_marks(ka)}))
    assert lit.row(ub)["star"] == "★" and off.marks(FAV) == []
    _, hid, back = browse(result, only_b, ("press", "hidden", ua, "戻す"), tab=IE,
                          storage=stored(**{HIDDEN: plain_marks(ka)}))
    assert hid.urls() == [] and back.marks(HIDDEN) == [] and back.urls() == [ub]


# ---------------------------------------------------------------- 裁定5（タブ別の下限の保存名）
NAMES = {SARACHI: "minSarachi", IE: "minIe", CAMP: "minCamp", RENT: "minRent"}
CEILINGS = {"maxSarachi": 1500, "maxIe": 3000, "maxCamp": None, "maxRent": None}


def _floors(result, price):
    got = _walk(result, storage=stored(**{PRICE: {**CEILINGS, **price}}))
    return got, {t: got[t]["priceMin"] for t in TABS}


def test_floors_are_saved_under_the_ruled_names(world):
    """裁定5: タブ別の下限は minSarachi・minIe・minCamp・minRent に数で保存する。min は更地。"""
    steps = [_floor("100"), ("tab", RENT), _floor("15"), ("tab", CAMP), _floor("600"), ("tab", IE), _floor("500")]
    price = browse(world.result, *steps, tab=SARACHI)[-1].price()
    assert {n: price.get(n) for n in NAMES.values()} == {
        "minSarachi": 100, "minIe": 500, "minCamp": 600, "minRent": 15}
    assert price["min"] == 100


def test_floors_are_read_from_the_ruled_names(world):
    """裁定5: 4つの名前から読む。null は「下限なし」で、min を引き継がない。"""
    got, inputs = _floors(world.result, {"min": 100, "minSarachi": 100, "minIe": None,
                                         "minCamp": 600, "minRent": 15})
    assert inputs == {SARACHI: "100", IE: "", CAMP: "600", RENT: "15"}
    assert _names(got[IE]) == ALL[IE] and _names(got[CAMP]) == ["C900"] and _names(got[RENT]) == ["R18"]


@pytest.mark.parametrize("bad", ["abc", "300", True, {}, [1]], ids=["文字", "数字の文字列", "真偽値", "辞書", "配列"])
def test_values_that_are_not_numbers_are_absent(world, bad):
    """裁定5・P2: 数でも null でもない値は項目が無い扱い。4つとも無ければ旧い保存として引き継ぐ。"""
    got, inputs = _floors(world.result, {"min": 500, **{n: bad for n in NAMES.values()}})
    assert inputs == {SARACHI: "500", IE: "500", CAMP: "500", RENT: ""}
    assert _names(got[RENT]) == ALL[RENT]


def test_one_broken_item_does_not_inherit_min(world):
    """裁定5・P2: タブ別の項目が1つでもあれば引き継がず、壊れた項目だけが初期値。"""
    _, inputs = _floors(world.result, {"min": 500, "minSarachi": 500, "minIe": "abc",
                                       "minCamp": 600, "minRent": 15})
    assert inputs == {SARACHI: "500", IE: "", CAMP: "600", RENT: "15"}


# ---------------------------------------------------------------- 裁定6（表示中の掲載の値を使う）
def test_sort_uses_the_displayed_listing(make_world):
    """裁定6: 並べ替えは表示中の掲載の値（代表はA社、表示はC社の行が、B社の行の後ろ）。"""
    w = make_world([site("c_a", "A社", tab="camp"), site("h_b", "C社"), site("h_c", "B社")])
    result = w.run(c_a=ok(land("a1", price=400)), h_b=ok(house("b1", price=400)),
                   h_c=ok(house("c1", LOC2, price=900)))
    ub, uc = w.url("h_b", "b1"), w.url("h_c", "c1")
    start, ordered = browse(result, ("sort", "掲載サイト", "昇順"), tab=IE)
    assert start.urls() == [ub, uc]
    assert ordered.urls() == [uc, ub]


@pytest.mark.parametrize("carried", ["h_b", "c_a"], ids=["表示中が前回分", "代表だけが前回分"])
def test_date_note_follows_the_displayed_listing(make_world, carried):
    """裁定6: 「時点」は表示中の掲載が前回分の時だけ、その取得日で出る。"""
    w = make_world([site("c_a", "甲社", tab="camp"), site("h_b", "乙社")])
    w.run(c_a=ok(land("a1")), h_b=ok(house("b1")))
    w.age(carried, 2)
    result = w.run(**{carried: failed()})
    assert result.order == ["c_a", "h_b"]
    ie, = browse(result, tab=IE)
    cell = ie.row(w.url("h_b", "b1"))["cells"]["掲載サイト"]
    if carried == "h_b":
        assert any(f"{d}時点" in cell for d in md_forms(w.days_ago(2))), cell
    else:
        assert "時点" not in cell, cell


_STYLE_STEP = r"""const H_STEP={
  priceStyles:()=>{
    const t=H_need('#mainTbl'), i=t.querySelectorAll('thead th').map(H_head).indexOf('価格'), styles={};
    t.querySelectorAll('tbody tr').forEach(tr=>{
      const a=tr.querySelectorAll('a').find(x=>H_text(x)==='詳細');
      if(a)styles[a.attrs.href]=tr.children[i].attrs.style||'';});
    return {priceStyles:styles};
  },"""


def test_price_color_follows_the_displayed_listing(make_world, monkeypatch):
    """裁定6: 価格の色は表示中の売買掲載の値。代表が賃貸でも、同じ値段の売買だけの行と同じ色。"""
    assert "const H_STEP={" in screen_harness._DRIVER_JS
    monkeypatch.setattr(screen_harness, "_DRIVER_JS",
                        screen_harness._DRIVER_JS.replace("const H_STEP={", _STYLE_STEP))
    w = make_world([site("r_a", "甲社", tab="rent", path="chintai"), site("h_b", "乙社")])
    result = w.run(r_a=ok(rent("r1", price=15, area=500)),
                   h_b=ok(house("mixed", price=15), house("alone", LOC2, price=15)))
    assert result.order == ["r_a", "h_b"]
    _, got = browse(result, ("priceStyles",), tab=IE)
    assert got.total == 2                                         # 前提: 賃貸と mixed は同じ行
    assert sorted(got.urls()) == sorted([w.url("h_b", "mixed"), w.url("h_b", "alone")])
    assert got["priceStyles"][w.url("h_b", "mixed")] == got["priceStyles"][w.url("h_b", "alone")]
