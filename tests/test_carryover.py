# -*- coding: utf-8 -*-
"""単位3（前回成功分を取得日つきで表示）の独立試験・サーバ側。AKIYA-20261225-ERV02

根拠は docs/tasks/20261225_contract.md の D（行の項目は C6）と、設計 単位3の受入 C1〜C8。
watch.run を丸ごと通し、emit_reports に渡る行と、実際に書かれた CSV・HTML 内の DATA を見る。
"""
import re

import pytest

import fetchstate
import watch
from carryover_harness import (FAILURES, LOC, LOC2, LOC3, World, failed, item, limited, ok, partial,
                               md_forms, raises, site, zero)
from fuji_harness import city_row, reset, use_table, write_table


@pytest.fixture
def make_world(tmp_path, monkeypatch):
    def _make(sites, stale=7):
        return World(tmp_path, monkeypatch, sites, stale)
    return _make


def _same_day(value, iso):
    """日付の書式が契約に無い所は、YYYY-MM-DD・YYYY/MM/DD・月/日 のどれでも同じ日と見る。"""
    return value in {iso, iso.replace("-", "/")} | md_forms(iso)


def _mentions_day(text, iso):
    return iso in text or any(re.search(rf"(?<![\d/]){m}(?![\d/])", text) for m in md_forms(iso))


def _pair(make_world, stale=7, **a_extra):
    return make_world([site("s_a", "甲社", **a_extra), site("s_b", "乙社")], stale)


def _seed_pair(w, age=2):
    return w.seed({"s_a": age, "s_b": age},
                  s_a=ok(item("a1", LOC), item("a2", LOC2)), s_b=ok(item("b1", LOC3)))


# ---------------------------------------------------------------- D1 設定が無ければ今と同じ
def test_without_stale_setting_nothing_is_carried(make_world):
    """D1: stale_display_days が無ければ前回分を出さない。設定を足せば同じ保存から出る（対照）。"""
    w = _pair(make_world, stale=None)
    _seed_pair(w)
    r = w.run(s_a=failed(), s_b=ok(item("b1", LOC3)))
    assert r.row("s_a")["props"] == []
    assert r.row("s_a")["added_items"] == []
    assert [d["url"] for d in r.data] == r.urls("s_b")
    assert [row[0] for row in r.csv_rows] == ["乙社"]
    assert r.disappeared == []

    w.set_stale(7)
    r = w.run()
    assert len(r.row("s_a")["props"]) == 2


# ---------------------------------------------------------------- D2 失敗・部分・未実行で出す
@pytest.mark.parametrize("kind", list(FAILURES))
def test_failed_site_carries_previous_items_with_as_of(make_world, kind):
    """D2・受入C1: どの失敗の起こり方でも、保存分が as_of つきで props に入る。"""
    w = _pair(make_world)
    before = _seed_pair(w, age=2)
    r = w.run(s_a=FAILURES[kind](), s_b=ok(item("b1", LOC3)))
    a, b = r.row("s_a"), r.row("s_b")
    assert sorted(r.urls("s_a")) == sorted(before.urls("s_a"))
    assert [p["as_of"] for p in a["props"]] == [w.days_ago(2)] * 2
    assert a["last_success"] == w.days_ago(2)
    assert [p["as_of"] for p in b["props"]] == [""]        # 当日取得は空文字
    assert b["last_success"] == w.today.isoformat()
    assert {d["url"] for d in r.data} == set(r.urls("s_a") + r.urls("s_b"))


def test_not_run_sites_carry_previous_items(make_world, monkeypatch):
    """D2: NOT_RUN（実行の時間上限で順番が来ない）でも行があり、保存分が出る。"""
    w = _pair(make_world)
    before = _seed_pair(w, age=1)
    monkeypatch.setattr(watch, "RUN_WALLCLOCK_LIMIT", -1)
    r = w.run()
    assert w.fetched == []
    for sid in ("s_a", "s_b"):
        assert sorted(r.urls(sid)) == sorted(before.urls(sid))
        assert {p["as_of"] for p in r.row(sid)["props"]} == {w.days_ago(1)}


@pytest.mark.parametrize("limit,age,clock,shown", [
    (7, 1, "12:00:00", True),
    (7, 7, "00:00:00", True),     # 上限ちょうど（日付で数える）
    (7, 8, "23:59:59", False),    # 1日超過
    (3, 3, "00:00:00", True),     # 値は設定から読む
    (3, 4, "23:59:59", False),
])
def test_age_limit(make_world, limit, age, clock, shown):
    """D2・受入C2: 最終成功日から今日までが上限日数以内なら出し、超えたら出さず last_success は残す。"""
    w = _pair(make_world, stale=limit)
    w.run(s_a=ok(item("a1", LOC), item("a2", LOC2)), s_b=ok(item("b1", LOC3)))
    w.age("s_a", age, clock=clock)
    w.age("s_b", 1)
    r = w.run(s_a=failed(), s_b=failed())
    assert len(r.row("s_b")["props"]) == 1              # 対照: 上限内の別サイトは出る
    assert r.row("s_a")["last_success"] == w.days_ago(age)
    if shown:
        assert [p["as_of"] for p in r.row("s_a")["props"]] == [w.days_ago(age)] * 2
    else:
        assert r.row("s_a")["props"] == []
        assert [row[0] for row in r.csv_rows] == ["乙社"]
        assert _mentions_day(r.sources_md, w.days_ago(age))   # C6: 最終成功日は SOURCES.md に出る


def test_never_succeeded_site_has_empty_last_success(make_world):
    """C6・D2: 一度も保存していないサイトは last_success が空で、出す物も無い。"""
    w = _pair(make_world)
    r = w.run(s_a=failed(), s_b=ok(item("b1")))
    assert r.row("s_a")["props"] == []
    assert r.row("s_a")["last_success"] == ""


def test_only_partial_failed_notrun_restore(make_world):
    """D2・C3: 完了・上限（LIMITED）・正常0の回は、保存にあって今回見えない物を足さない。"""
    sites = [site("s_done", "甲社"), site("s_lim", "乙社"), site("s_zero", "丙社"), site("s_ng", "丁社")]
    w = make_world(sites)
    two = lambda p: ok(item(p + "1", LOC), item(p + "2", LOC2))
    w.seed({s["id"]: 2 for s in sites}, s_done=two("d"), s_lim=two("l"), s_zero=two("z"), s_ng=two("n"))
    r = w.run(s_done=ok(item("d1", LOC)), s_lim=limited(item("l1", LOC)), s_zero=zero(), s_ng=failed())
    assert [u.rsplit("/", 1)[1] for u in r.urls("s_done")] == ["d1"]
    assert [u.rsplit("/", 1)[1] for u in r.urls("s_lim")] == ["l1"]
    assert r.urls("s_zero") == []
    assert sorted(u.rsplit("/", 1)[1] for u in r.urls("s_ng")) == ["n1", "n2"]   # 対照
    assert {p["as_of"] for s in ("s_done", "s_lim") for p in r.row(s)["props"]} == {""}


def test_carried_item_keeps_saved_values(make_world):
    """D2・受入C8: 保存済みの物件を値を変えずに戻す（賃貸タブも同じ）。重複掲載どうしの順も同じ。"""
    w = make_world([site("s_home", "甲社"), site("s_rent", "乙社", tab="rent", path="chintai")])
    rent = item("r1", price=10, area=100, shubetsu_override="賃貸戸建", madori="4LDK")
    before = w.seed({"s_home": 3, "s_rent": 3},
                    s_home=ok(item("h2", LOC2), item("h1", LOC), item("h3", LOC2)), s_rent=ok(rent))
    r = w.run(s_home=failed(), s_rent=partial())
    fields = ("key", "url", "text", "price_man", "area_sqm", "location", "shubetsu", "verdict",
              "tab", "madori")
    for sid in ("s_home", "s_rent"):
        got = {p["key"]: {f: p.get(f) for f in fields} for p in r.row(sid)["props"]}
        want = {p["key"]: {f: p.get(f) for f in fields} for p in before.row(sid)["props"]}
        assert got == want and len(r.row(sid)["props"]) == len(want)
    twins = [u.rsplit("/", 1)[1] for u in r.urls("s_home") if u.endswith(("/h2", "/h3"))]
    assert twins == ["h2", "h3"]                          # 同じ物件の2掲載は代表が変わらない順


def test_disappeared_list_is_restored_under_same_conditions(make_world):
    """D2: 消滅（7日以内）も、前回分を出すサイトだけ同じ条件で戻す。"""
    sites = [site("s_in", "甲社"), site("s_over", "乙社"), site("s_old", "丙社")]
    w = make_world(sites, stale=3)
    two = lambda p: ok(item(p + "1", LOC), item(p + "2", LOC2))
    w.run(s_in=two("i"), s_over=two("o"), s_old=two("x"))
    w.run(s_in=ok(item("i1", LOC)), s_over=ok(item("o1", LOC)), s_old=ok(item("x1", LOC)))  # *2 が消滅
    w.age("s_in", 2)
    w.age("s_over", 5)          # 消滅は5日前（7日以内）だが、最終成功が上限3日を超える
    w.age("s_old", 2)
    path = w.archive / "s_old.json"
    path.write_text(path.read_text(encoding="utf-8").replace(
        f'"removed_on": "{w.days_ago(2)}"', f'"removed_on": "{w.days_ago(8)}"'), encoding="utf-8")
    r = w.run(s_in=failed(), s_over=failed(), s_old=failed())
    got = [(name, a["url"].rsplit("/", 1)[1], days, tab) for name, a, days, tab in r.disappeared]
    assert got == [("甲社", "i2", 2, "home")]


# ---------------------------------------------------------------- D3 robots・republish: hold
def _assert_a_hidden_b_carried(w, r):
    assert r.row("s_a")["props"] == []
    assert len(r.row("s_b")["props"]) == 1                       # 対照: 同じ回の別サイトは出る
    assert [d["url"] for d in r.data] == r.urls("s_b")
    assert [row[0] for row in r.csv_rows] == ["乙社"]
    assert [name for name, *_ in r.disappeared if name == "甲社"] == []


def _seed_with_disappeared(w):
    first = w.run(s_a=ok(item("a1", LOC), item("a2", LOC2)), s_b=ok(item("b1", LOC3)))
    assert len(first.row("s_a")["props"]) == 2            # 対照: 取れた日は s_a も普通に出る
    assert {d["url"] for d in first.data} >= set(first.urls("s_a"))
    w.run(s_a=ok(item("a1", LOC)))
    w.age("s_a", 1)
    w.age("s_b", 1)


def test_robots_denied_first_page_is_not_carried(make_world):
    """D3・受入C5: robots.txt で1頁目が不可のサイトは前回分を出さず、そのURLへ送信もしない。"""
    w = _pair(make_world)
    _seed_with_disappeared(w)
    w.robots_denied.add("s_a")
    r = w.run(s_b=failed())
    assert r.row("s_a")["http"] == "robots制限"           # A2: 今と同じ「robots制限」の行
    assert "s_a" not in w.fetched
    _assert_a_hidden_b_carried(w, r)


def test_robots_denied_raised_by_adapter_is_not_carried(make_world):
    """D3: RobotsDenied を受けたサイトは前回分を出さない。"""
    w = _pair(make_world)
    _seed_with_disappeared(w)
    r = w.run(s_a=raises(lambda: fetchstate.RobotsDenied("https://s-a.example/")), s_b=failed())
    _assert_a_hidden_b_carried(w, r)


@pytest.mark.parametrize("kind", ["失敗", "部分", "HTTP500"])
def test_republish_hold_is_not_carried(make_world, kind):
    """D3・受入C5: サイト定義が republish: hold なら、失敗の日に前回分を出さない。"""
    w = _pair(make_world, republish="hold")
    _seed_with_disappeared(w)
    r = w.run(s_a=FAILURES[kind](), s_b=failed())
    _assert_a_hidden_b_carried(w, r)


def test_republish_hold_not_run_is_not_carried(make_world, monkeypatch):
    """D3: 未実行でも republish: hold は出さない。"""
    w = _pair(make_world, republish="hold")
    _seed_with_disappeared(w)
    monkeypatch.setattr(watch, "RUN_WALLCLOCK_LIMIT", -1)
    _assert_a_hidden_b_carried(w, w.run())


# ---------------------------------------------------------------- D4 新着・検出日・key・保存
@pytest.mark.parametrize("first_seen_ago", [3, 30])
def test_carried_is_not_new_and_saved_data_is_untouched(make_world, first_seen_ago):
    """D4・受入C3: 前回分は added に入れず、検出日と key は保存値のまま。保存ファイルは不変。"""
    w = _pair(make_world)
    w.run(s_a=ok(item("a1", LOC, key_suffix="独自の識別子"), item("a2", LOC2)), s_b=zero())
    w.age("s_a", 2, first_seen_ago=first_seen_ago)
    saved = w.saved_keys("s_a")
    files = w.saved_bytes()
    r = w.run(s_a=failed(), s_b=failed())
    a = r.row("s_a")
    assert a["added_items"] == [] and a["added_cnt"] == 0
    assert sorted(p["key"] for p in a["props"]) == sorted(saved)
    assert [p["first_seen"] for p in a["props"]] == [w.days_ago(first_seen_ago)] * 2
    assert {d["dk"] for d in r.data} == set(saved)
    assert w.saved_bytes() == files


def test_recovery_after_carry_keeps_first_seen(make_world):
    """D4・受入C3: 前回分を出した翌回に取れても、検出日は変わらず新着に数えない。"""
    w = _pair(make_world)
    _seed_pair(w, age=2)
    carried = w.run(s_a=failed())
    r = w.run(s_a=ok(item("a1", LOC), item("a2", LOC2)))
    assert len(carried.row("s_a")["props"]) == 2
    assert r.row("s_a")["added_cnt"] == 0
    assert {p["first_seen"] for p in r.row("s_a")["props"]} == {w.days_ago(22)}
    assert {p["as_of"] for p in r.row("s_a")["props"]} == {""}


# ---------------------------------------------------------------- D5 行の順は取得の順と無関係
ORDER_SITES = [
    site("kodate_result_x", "K社", host="k.example", path="kodate"),
    site("h_tochi", "H土地", host="www.homes.co.jp", path="tochi"),
    site("h_kodate", "H戸建", host="www.homes.co.jp", path="kodate"),
    site("a_one", "A一", host="a.example"),
    site("a_two", "A二", host="a.example"),
    site("b_one", "B一", host="b.example"),
]
# _disperse_by_domain の順は h_tochi, a_one, kodate_result_x, b_one, h_kodate, a_two。
# そこから homes.co.jp を後ろへ、kodate_result_ を最後へ。
EXPECTED_ORDER = ["a_one", "b_one", "a_two", "h_tochi", "h_kodate", "kodate_result_x"]


def _all_ok():
    return {s["id"]: ok(item(s["id"], f"静岡県三島市順{n}")) for n, s in enumerate(ORDER_SITES)}


def test_row_order_is_fixed(make_world):
    """D5: 全部成功の日の行の順。"""
    w = make_world(ORDER_SITES)
    r = w.run(_all_ok())
    assert r.order == EXPECTED_ORDER
    assert [d["site"] for d in r.data] == [r.row(s)["name"] for s in EXPECTED_ORDER]


@pytest.mark.parametrize("retried", ["h_tochi", "h_kodate"])
def test_row_order_does_not_follow_fetch_order(make_world, retried):
    """D5: 202の再試行で取得の順が変わっても、行の順は同じ。"""
    w = make_world(ORDER_SITES)
    w.run(_all_ok())
    normal = list(w.fetched)
    w.status_queue[retried] = [202]
    r = w.run()
    assert w.fetched != normal and w.fetched.count(retried) == 2    # 前提: 取得の順が変わった
    assert r.order == EXPECTED_ORDER


@pytest.mark.parametrize("scenario", ["全部失敗", "全部未実行"])
def test_row_order_is_same_when_carried(make_world, monkeypatch, scenario):
    """D5・D2: 前回分の行も、いつもの位置に載る。"""
    w = make_world(ORDER_SITES)
    w.seed({s["id"]: 1 for s in ORDER_SITES}, **_all_ok())
    if scenario == "全部失敗":
        w.behaviors = {s["id"]: failed() for s in ORDER_SITES}
    else:
        monkeypatch.setattr(watch, "RUN_WALLCLOCK_LIMIT", -1)
    r = w.run()
    assert r.order == EXPECTED_ORDER
    assert [d["site"] for d in r.data] == [r.row(s)["name"] for s in EXPECTED_ORDER]


@pytest.mark.parametrize("fail", ["a_one", "h_tochi", "kodate_result_x"])
def test_representative_is_same_as_all_success_day(make_world, fail):
    """D5・受入C8: 重複掲載の群の先頭（代表）は、どれが前回分でも全部成功の日と同じ。"""
    sites = [ORDER_SITES[0], ORDER_SITES[1], ORDER_SITES[3]]     # yaml 上は K, H, A の順
    w = make_world(sites)
    same = {s["id"]: ok(item(s["id"], LOC)) for s in sites}
    good = w.seed({s["id"]: 2 for s in sites}, **same)
    r = w.run({fail: failed()})
    assert [d["site"] for d in good.data] == ["A一", "H土地", "K社"]
    assert [d["site"] for d in r.data] == ["A一", "H土地", "K社"]
    assert r.data[0]["dk"] == good.data[0]["dk"]


def test_representative_does_not_follow_fetch_order(make_world):
    """D5: 202の再試行で homes.co.jp が後から取れても、群の中の並び（代表）は同じ。"""
    sites = [ORDER_SITES[0], ORDER_SITES[1], ORDER_SITES[3]]
    w = make_world(sites)
    w.run({s["id"]: ok(item(s["id"], LOC)) for s in sites})
    normal = list(w.fetched)
    w.status_queue["h_tochi"] = [202]
    r = w.run()
    assert w.fetched != normal                                  # 前提: 取得の順が変わった
    assert [d["site"] for d in r.data] == ["A一", "H土地", "K社"]


# ---------------------------------------------------------------- D6 埋め込みデータは当日なら空
def test_data_asof_is_empty_for_todays_items(make_world):
    """D6・受入C6: 全部成功の日は DATA の asof がすべて空。"""
    w = _pair(make_world)
    r = _seed_pair(w)
    assert [d["asof"] for d in r.data] == ["", "", ""]
    assert {p["as_of"] for s in ("s_a", "s_b") for p in r.row(s)["props"]} == {""}


# ---------------------------------------------------------------- D8 CSV
OLD_HEADER = ["サイト", "市町", "種別", "種別根拠", "所在地", "価格(万円)", "土地面積(㎡)",
              "坪単価(万円/坪)", "種別上限(万円)", "地目", "都市計画", "接道", "建築可否",
              "建築可否理由", "属人性", "検出日", "フラグ", "詳細URL", "判定",
              "富士山可視度(最小〜最大)", "富士山可視度(最大)"]
# 右端に足す3列（富士山の契約 docs/tasks/20261226_fuji_contract.md の V5）と、F5 の1列（20261227_fuji_f5_contract.md の V13）
FUJI_TAIL_HEADER = ["富士山可視度(中央)", "富士山の範囲の細かさ", "富士山の評価の状態", "富士山の推定の範囲"]
FUJI_TAIL = ["40", "市町", "評価済み", ""]


@pytest.fixture
def fuji_city_table(tmp_path, monkeypatch):
    """CSVの富士山の欄を、表の実物の有無で変えない（表の場所を差し替える）。LOC は三島市の全体になる。"""
    use_table(monkeypatch, write_table(tmp_path / "fuji_scores.json",
                                       [city_row("三島市", n=10, mn=3, med=40, mx=88)]))
    yield
    reset()


def _old_values(first_seen):
    """変更前の write_csv_report が item("g1") に出す21列。"""
    return ["甲社", "三島市", "更地", "土地カテゴリ（建物表記なし）", LOC, "500", "500", "3.3", "1500",
            "—", "—", "", "不明", "接道・区分情報なし、詳細/役場で要確認", "", first_seen, "",
            "https://s-a.example/tochi/s_a/g1", "適合", "3〜88", "88"]


@pytest.mark.parametrize("stale", [None, 7])
def test_csv_existing_columns_are_unchanged(make_world, stale, fuji_city_table):
    """D8・受入C6: 全部成功の日は、既存列の名前・順・値が変わらない。"""
    w = make_world([site("s_a", "甲社")], stale)
    r = w.run(s_a=ok(item("g1")))
    assert r.csv_header[:21] == OLD_HEADER
    assert [row[:21] for row in r.csv_rows] == [_old_values(w.today.isoformat())]


@pytest.mark.parametrize("stale", [None, 7])
def test_csv_last_column_is_fetch_date_for_today(make_world, stale, fuji_city_table):
    """D8: 列「取得日」を足し、当日分は実行日。後ろは R13 の「別荘地」（契約P7-1）と富士山の4列。"""
    w = make_world([site("s_a", "甲社")], stale)
    r = w.run(s_a=ok(item("g1")))
    assert r.csv_header == OLD_HEADER + ["取得日", "別荘地"] + FUJI_TAIL_HEADER
    assert [len(row) for row in r.csv_rows] == [27]
    assert _same_day(r.csv_rows[0][21], w.today.isoformat())
    assert r.csv_rows[0][23:] == FUJI_TAIL


def test_csv_carried_row_has_saved_date(make_world, fuji_city_table):
    """D8・D2・D4: 前回分の行の取得日は保存の日。既存列の値（検出日を含む）は保存値。"""
    w = _pair(make_world)
    w.run(s_a=ok(item("g1")), s_b=ok(item("b1", LOC3)))
    w.age("s_a", 4)
    r = w.run(s_a=failed())
    assert r.csv_header == OLD_HEADER + ["取得日", "別荘地"] + FUJI_TAIL_HEADER
    by_site = {row[0]: row for row in r.csv_rows}
    assert by_site["甲社"][:21] == _old_values(w.days_ago(24))
    assert _same_day(by_site["甲社"][21], w.days_ago(4))
    assert _same_day(by_site["乙社"][21], w.today.isoformat())
