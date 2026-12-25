# -*- coding: utf-8 -*-
"""契約P1（行の代表と★・非表示の照合。D0 Q2・Q1の画面側、受入 QA3・QA4）の独立試験。AW-20261225-HO02

表示する掲載は、行の「詳細」のリンク先で見分ける。掲載の key は巡回の結果から取る。
aliases は画面の試験からは作らず、見出しだけ変わったSUUMO売買の掲載を巡回2回で作る（契約O）。
"""
import pytest

from screen_harness import (CAMP, FAV, HIDDEN, IE, LOC, LOC2, NODE, SARACHI, ScreenWorld, browse,
                            house, land, ok, plain_marks, prop, site, stored, zero)

pytestmark = pytest.mark.skipif(NODE is None, reason="node が無いので画面側の試験は省略")


@pytest.fixture
def make_world(tmp_path, monkeypatch):
    def _make(sites):
        return ScreenWorld(tmp_path, monkeypatch, sites)
    return _make


def _camp_and_homes(make_world, homes=1, extra_row=False):
    """甲社（キャンプ用の収集先・土地）が先頭で、乙社（・丙社）の中古戸建が同じ行。

    戻り値は (巡回の結果, {甲/乙/丙/丁: (url, key)})。丁は別の物件の行。
    """
    ids = [("甲", "c_a", "甲社", "camp"), ("乙", "h_b", "乙社", "home"), ("丙", "h_c", "丙社", "home")][:1 + homes]
    w = make_world([site(sid, name, tab=tab) for _, sid, name, tab in ids])
    behaviors, where = {}, {}
    for mark, sid, _, tab in ids:
        items = [land(f"{sid}-1") if tab == "camp" else house(f"{sid}-1")]
        if extra_row and mark == "乙":
            items.append(house("other", LOC2))
            where["丁"] = (sid, "other")
        where[mark] = (sid, f"{sid}-1")
        behaviors[sid] = ok(*items)
    result = w.run(behaviors)
    assert result.order == [sid for _, sid, _, _ in ids]          # 前提: 甲社が報告の順で先頭
    return result, {m: (w.url(sid, slug), prop(result, sid, slug)["key"]) for m, (sid, slug) in where.items()}


def _two_homes(make_world, kind_a="古家付き土地", kind_b="中古戸建"):
    w = make_world([site("h_a", "甲社"), site("h_b", "乙社")])
    result = w.run(h_a=ok(house("a1", kind=kind_a)), h_b=ok(house("b1", kind=kind_b)))
    assert result.order == ["h_a", "h_b"]
    assert [prop(result, "h_a", "a1")["shubetsu"], prop(result, "h_b", "b1")["shubetsu"]] == [kind_a, kind_b]
    return result, (w.url("h_a", "a1"), prop(result, "h_a", "a1")["key"]), (w.url("h_b", "b1"), prop(result, "h_b", "b1")["key"])


# ---------------------------------------------------------------- 今と変わらない保証
def test_single_listing_mark_roundtrip(make_world):
    """P1・受入QA4: 1件だけの行の★・非表示・戻すは、その掲載の key を {bdk, snap} で保存し、読み直しても効く。"""
    w = make_world([site("h_a", "甲社")])
    result = w.run(h_a=ok(house("a1"), house("a2", LOC2)))
    u1, u2 = w.url("h_a", "a1"), w.url("h_a", "a2")
    k1 = prop(result, "h_a", "a1")["key"]
    _, starred, hid = browse(result, ("press", "main", u1, "★"), ("press", "main", u1, "非表示"), tab=IE)
    assert starred.marks(FAV) == [k1] and starred.row(u1)["star"] == "★" and starred.urls("fav") == [u1]
    assert hid.marks(HIDDEN) == [k1] and hid.urls() == [u2] and hid.urls("hidden") == [u1]
    again, restored, off = browse(result, ("press", "hidden", u1, "戻す"), ("press", "main", u1, "★"),
                                  tab=IE, storage=hid["storage"])
    assert again.urls() == [u2] and again.urls("hidden") == [u1]
    assert restored.marks(HIDDEN) == [] and sorted(restored.urls()) == [u1, u2]
    assert off.marks(FAV) == [] and off.row(u1)["star"] == "☆" and off.urls("fav") == []


def test_no_row_when_no_listing_passes_and_total_is_unchanged(make_world):
    """P1: 通る掲載が1つも無い行は出さない。「全N件中」は行の総数のまま。"""
    result, at = _camp_and_homes(make_world, extra_row=True)
    start, high = browse(result, ("type", "priceMinInput", "9000"), tab=IE)
    assert start.total == 2 and high.total == 2 and high.urls() == []
    camp, = browse(result, tab=CAMP)
    assert camp.urls() == [at["甲"][0]] and camp.total == 2


def test_mark_on_third_listing_does_not_spread_to_the_row(make_world):
    """P1・受入QA4: 代表でも表示中でもない掲載の印は、行を隠さず★も点けない。"""
    result, at = _camp_and_homes(make_world, homes=2, extra_row=True)
    camp, = browse(result, tab=CAMP, storage=stored(**{FAV: plain_marks(at["丙"][1]),
                                                       HIDDEN: plain_marks(at["丙"][1])}))
    assert camp.urls() == [at["甲"][0]] and camp.row(at["甲"][0])["star"] == "☆"


def test_same_url_different_listing_is_not_matched(make_world):
    """P1・受入QA4: URLが同じというだけでは当てない（共通URL・似た別物件へ広げない）。"""
    w = make_world([site("h_a", "甲社")])
    result = w.run(h_a=ok(house("same", LOC, price=500, headline="売戸建 一号"),
                          house("same", LOC2, price=600, headline="売戸建 二号")))
    k1 = [p["key"] for p in result.row("h_a")["props"] if p["location"] == LOC][0]
    hid, = browse(result, tab=IE, storage=stored(**{HIDDEN: plain_marks(k1)}))
    assert [r["cells"]["価格"] for r in hid["main"]] == ["600万"]
    fav, = browse(result, tab=IE, storage=stored(**{FAV: plain_marks(k1)}))
    assert {r["cells"]["価格"]: r["star"] for r in fav["main"]} == {"500万": "★", "600万": "☆"}


def test_unmatched_mark_keeps_saved_content(make_world):
    """P1: 当たらない印は保存してある内容を出す。aliases が無ければ同じURLの新しい掲載には当てない。"""
    w = make_world([site("h_a", "甲社")])
    first = w.run(h_a=ok(house("a1", price=500, headline="売戸建 旧")))
    url = w.url("h_a", "a1")
    saved = browse(first, ("press", "main", url, "★"), tab=IE)[-1]
    second = w.run(h_a=ok(house("a1", price=480, headline="売戸建 新")))
    start, off = browse(second, ("press", "fav", url, "★"), tab=IE, storage=saved["storage"])
    assert start.row(url)["star"] == "☆" and start.row(url, "fav")["cells"]["価格"] == "500万"
    assert off.marks(FAV) == [] and off.urls("fav") == []


def test_old_string_array_marks_still_work(make_world):
    """P1: 旧形式（key の文字列の配列）で保存した★・非表示も、そのまま効く。"""
    w = make_world([site("h_a", "甲社")])
    result = w.run(h_a=ok(house("a1"), house("a2", LOC2)))
    u1, u2 = w.url("h_a", "a1"), w.url("h_a", "a2")
    k1, k2 = prop(result, "h_a", "a1")["key"], prop(result, "h_a", "a2")["key"]
    ie, = browse(result, tab=IE, storage=stored(**{FAV: [k1], HIDDEN: [k2]}))
    assert ie.urls() == [u1] and ie.row(u1)["star"] == "★"
    assert ie.urls("fav") == [u1] and ie.urls("hidden") == [u2]


# ---------------------------------------------------------------- 是正: 表示する掲載
def test_house_is_shown_when_first_listing_belongs_to_another_tab(make_world):
    """P1・受入QA3: 先頭がキャンプ用・土地でも、同じ行の中古戸建が家付き土地に出る。他のタブは変えない。"""
    result, at = _camp_and_homes(make_world)
    ie, camp, sarachi = browse(result, ("tab", CAMP), ("tab", SARACHI), tab=IE)
    assert ie.urls() == [at["乙"][0]] and ie.row(at["乙"][0])["cells"]["掲載サイト"].startswith("乙社")
    assert camp.urls() == [at["甲"][0]] and sarachi.urls() == []
    assert ie.total == camp.total == 1


@pytest.mark.parametrize("column,value", [("掲載サイト", "乙社"), ("種別", "中古戸建")])
def test_column_filter_shows_the_matching_listing(make_world, column, value):
    """P1・受入QA3: 列の絞り込みは、代表でない掲載でも条件に合えばその掲載を出す。"""
    result, (ua, _), (ub, _) = _two_homes(make_world)
    start, filtered = browse(result, ("column", column, [value]), tab=IE)
    assert start.urls() == [ua]
    assert filtered.urls() == [ub] and filtered.total == 1


def test_new_section_shows_the_recent_listing(make_world):
    """P1: 新着の欄は検出日が7日以内の掲載（境界7日/8日）を表示し、一覧は報告の順の先頭のまま。"""
    w = make_world([site("h_a", "甲社"), site("h_b", "乙社")])
    w.run(h_a=ok(house("a1")), h_b=ok(house("b1")))
    w.age("h_a", 1, first_seen_ago=8)
    w.age("h_b", 1, first_seen_ago=7)
    result = w.run()
    ie, = browse(result, tab=IE)
    assert ie.urls() == [w.url("h_a", "a1")]
    assert ie.urls("new") == [w.url("h_b", "b1")]


def test_new_section_falls_back_to_the_displayed_listing(make_world):
    """P1: 7日以内の掲載が今のタブに無ければ、行は新着に残り、表示する掲載を出す（新着の決まりは不変）。"""
    w = make_world([site("c_a", "甲社", tab="camp"), site("h_b", "乙社"), site("c_c", "丙社", tab="camp")])
    w.run(c_a=ok(land("a1")), h_b=ok(house("b1")), c_c=zero())
    w.age("c_a", 1, first_seen_ago=30)
    w.age("h_b", 1, first_seen_ago=30)
    result = w.run(c_c=ok(land("c1")))
    assert result.order == ["c_a", "h_b", "c_c"]
    ie, = browse(result, tab=IE)
    assert ie.urls() == ie.urls("new") == [w.url("h_b", "b1")]


# ---------------------------------------------------------------- 是正: 印の照合と保存
def test_mark_on_first_listing_still_applies_when_another_is_displayed(make_world):
    """P1・受入QA4: 今までの代表の印は、表示する掲載が替わっても★を点け、行を隠す。"""
    result, at = _camp_and_homes(make_world)
    ka, ub = at["甲"][1], at["乙"][0]
    hid, = browse(result, tab=IE, storage=stored(**{HIDDEN: plain_marks(ka)}))
    assert hid.urls() == [] and hid.urls("new") == []
    fav, = browse(result, tab=IE, storage=stored(**{FAV: plain_marks(ka)}))
    assert fav.urls() == [ub] and fav.row(ub)["star"] == "★"


@pytest.mark.parametrize("button,key", [("★", FAV), ("非表示", HIDDEN)])
def test_press_saves_displayed_listing_and_does_not_spread(make_world, button, key):
    """P1・受入QA4: 押した時は表示中の掲載の key を保存し、行の別の掲載だけが出るタブへは広げない。"""
    result, at = _camp_and_homes(make_world)
    (ua, _), (ub, kb) = at["甲"], at["乙"]
    _, pressed, camp = browse(result, ("press", "main", ub, button), ("tab", CAMP), tab=IE)
    assert pressed.marks(key) == [kb]
    if button == "★":
        assert pressed.row(ub)["star"] == "★" and pressed.urls("fav") == [ub]
    else:
        assert pressed.urls() == [] and pressed.urls("hidden") == [ub]
    assert camp.urls() == [ua] and camp.row(ua)["star"] == "☆"


def test_unstar_clears_only_the_two_listings_of_the_row(make_world):
    """P1: ★を消すと、今までの代表と表示中の掲載の印だけを消す。3件目と別の行の印は残す。"""
    result, at = _camp_and_homes(make_world, homes=2, extra_row=True)
    keys = {m: k for m, (_, k) in at.items()}
    ub = at["乙"][0]
    start, off = browse(result, ("press", "main", ub, "★"), tab=IE,
                        storage=stored(**{FAV: plain_marks(keys["甲"], keys["乙"], keys["丙"], keys["丁"])}))
    assert start.row(ub)["star"] == "★"
    assert sorted(off.marks(FAV)) == sorted([keys["丙"], keys["丁"]])
    assert off.row(ub)["star"] == "☆"


def test_restore_clears_first_and_displayed_marks(make_world):
    """P1: 非表示の欄の「戻す」は、押した欄の印と、行を隠している今までの代表の印を消す。ほかは残す。"""
    result, at = _camp_and_homes(make_world, homes=2, extra_row=True)
    keys = {m: k for m, (_, k) in at.items()}
    ub, uc, ud = at["乙"][0], at["丙"][0], at["丁"][0]
    start, back = browse(result, ("press", "hidden", ub, "戻す"), tab=IE,
                         storage=stored(**{HIDDEN: plain_marks(keys["甲"], keys["乙"], keys["丙"], keys["丁"])}))
    assert start.urls() == [] and sorted(start.urls("hidden")) == sorted([ub, uc, ud])
    assert sorted(back.marks(HIDDEN)) == sorted([keys["丙"], keys["丁"]])
    assert back.urls() == [ub] and sorted(back.urls("hidden")) == sorted([uc, ud])


# ---------------------------------------------------------------- 是正: 旧い key（aliases。契約Oと合わせて通る）
def _renamed(make_world, renames=1):
    """見出し（と価格）だけが変わっていくSUUMO売買の掲載。戻り値は (url, 各回の (結果, key, 価格))。"""
    w = make_world([site("suumo_tochi_test", "SUUMO 土地 試験", host="suumo.jp")])
    url, runs = w.url("suumo_tochi_test", "nc_12345678/"), []
    for n in range(renames + 1):
        price = 500 - 20 * n
        result = w.run(suumo_tochi_test=ok(house("nc_12345678/", price=price, headline=f"売戸建 宣伝文{n}")))
        key = result.row("suumo_tochi_test")["props"][0]["key"]
        runs.append((result, key, f"{price}万"))
    assert len({k for _, k, _ in runs}) == renames + 1          # 前提: 見出しが変わると key が変わる
    return url, runs


@pytest.mark.parametrize("renames", [1, 2])
def test_star_on_old_key_follows_the_renamed_listing(make_world, renames):
    """P1・O3・O4・受入QA1: 旧い key の★が新しい掲載に当たり、欄は最新の内容。印は書き換えず、★を消せば消える。"""
    url, runs = _renamed(make_world, renames)
    first, old_key, _ = runs[0]
    saved = browse(first, ("press", "main", url, "★"), tab=IE)[-1]
    last, _, price = runs[-1]
    start, off = browse(last, ("press", "main", url, "★"), tab=IE, storage=saved["storage"])
    assert start.row(url)["star"] == "★"
    assert start.row(url, "fav")["cells"]["価格"] == price
    assert start.marks(FAV) == [old_key]
    assert off.marks(FAV) == [] and off.row(url)["star"] == "☆" and off.urls("fav") == []


def test_hidden_on_old_key_follows_the_renamed_listing(make_world):
    """P1・O3・受入QA1: 旧い key の非表示が新しい掲載を隠し、「戻す」でその印が消える。"""
    url, runs = _renamed(make_world)
    (first, old_key, _), (second, _, price) = runs
    saved = browse(first, ("press", "main", url, "非表示"), tab=IE)[-1]
    start, back = browse(second, ("press", "hidden", url, "戻す"), tab=IE, storage=saved["storage"])
    assert start.urls() == []
    assert start.row(url, "hidden")["cells"]["価格"] == price and start.marks(HIDDEN) == [old_key]
    assert back.marks(HIDDEN) == [] and back.urls() == [url]


def test_old_and_new_marks_make_one_row(make_world):
    """P1: 旧い key と今の key の2つの印が同じ掲載に当たれば、欄は1行。★を消すと両方消える。"""
    url, runs = _renamed(make_world)
    (_, old_key, _), (second, new_key, price) = runs
    start, off = browse(second, ("press", "main", url, "★"), tab=IE,
                        storage=stored(**{FAV: plain_marks(old_key, new_key)}))
    assert [r["cells"]["価格"] for r in start["fav"]] == [price]
    assert off.marks(FAV) == []
