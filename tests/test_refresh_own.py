# -*- coding: utf-8 -*-
"""対象を選んだ更新の、実装者が足した試験（固定の独立試験が見ていない所）。AW-20261226-HO06

根拠は docs/tasks/20261226_ho06_contract.md の Z1・Z7〜Z9。通信はしない。
"""
import json
import re
import threading

import pytest

import refresh
from carryover_harness import http, partial
from refresh_harness import RefreshWorld, item, marked, ok, site
from test_refresh_domain import A, B, CHOSEN, _listing, net  # noqa: F401（net は fixture）

LOC = "静岡県三島市テスト町{}-1"


@pytest.fixture
def world(tmp_path, monkeypatch):
    sites = [marked("s_a", "甲社"), site("s_c", "丙社")]
    w = RefreshWorld(tmp_path, monkeypatch, sites)
    w.seed({"s_a": 2, "s_c": 2}, {s["id"]: ok(item(s["id"] + "-1", LOC.format(n))) for n, s in enumerate(sites, 1)})
    return w


def _edit_index(w, change):
    path = w.reports / "index.html"
    path.write_text(change(path.read_text(encoding="utf-8")), encoding="utf-8")


def test_z7_limited_by_robots_on_a_later_page_is_not_hidden(world):
    """Z7: 「上限・範囲制限」（2頁目以降だけ不可）の前回分は隠さない。"""
    def change(html):
        found = re.search(r"const SUMMARY=(.*?);\n", html)
        rows = json.loads(found.group(1))
        for row in rows:
            row.update(state="上限・範囲制限", reason="robots制限で続きを取らない", http="200")
        return html[:found.start(1)] + json.dumps(rows, ensure_ascii=False) + html[found.end(1):]

    _edit_index(world, change)
    assert world.refresh("none", publish=True) == 0
    assert world.page().items("甲社") and world.page().items("丙社")


def test_z8_unreadable_summary_stops_before_anything(world):
    """Z8: SUMMARY を読めずに --publish を止めるのは、1本も送る前・何も書く前。"""
    _edit_index(world, lambda html: re.sub(r"const SUMMARY=.*?;\n", "", html))
    before = world.tree()
    assert world.refresh("s_a", publish=True) == 2
    assert world.sent == []
    assert world.changed(before) == set()


@pytest.mark.parametrize("target", [B.replace("https://", "http://www."), B.replace("a.example.test", "A.Example.Test:443")],
                         ids=["httpとwww", "大文字とポート"])
def test_z1_unchosen_url_written_differently_is_not_requested(net, target):  # noqa: F811
    """Z1: 対象外サイトの設定URLは、書き方を変えた次頁リンクでも送らない。"""
    net.serve(A, _listing(1, 2, total=4, next_url=target))   # 部品の arrange は ?page=2 を付けるので使わない
    net.serve(target, _listing(43, 44, total=4, page=2, of=2))
    record = net.record("kodate_result_a")
    assert net.refresh(CHOSEN, publish=True) == 10
    assert not [u for u in net.sent if "mishima" in u.lower()], net.sent
    row = net.page().summary["kodate_result_a"]
    assert row["state"] == "部分" and "対象外のドメインへの移動" in row["reason"]
    assert net.record("kodate_result_a") == record


def test_z1_a_thread_left_behind_keeps_its_own_site():
    """Z1: 時間切れで放置した通信スレッドは、次のサイトの相手へも送れない。取っていない間は何も送れない。"""
    plan = object.__new__(refresh.Plan)
    plan.others, plan._bound, plan.now = set(), threading.local(), None
    with pytest.raises(refresh.OffSite):
        plan._allow("https://a.example.test/")

    plan.now = {"url": "https://a.example.test/list"}
    started, moved, seen = threading.Event(), threading.Event(), []

    def late():
        plan._allow("https://a.example.test/list")
        started.set()
        moved.wait(5)
        try:
            plan._allow("https://d.example.test/list")
            seen.append("送れた")
        except refresh.OffSite:
            seen.append("止まった")

    worker = threading.Thread(target=late)
    worker.start()
    assert started.wait(5)
    plan.now = {"url": "https://d.example.test/list"}
    moved.set()
    worker.join(5)
    assert seen == ["止まった"]
    plan._allow("https://d.example.test/list")   # 今のサイトは送れる


@pytest.mark.parametrize("failure", [lambda: http(500), lambda: http(0), partial], ids=["HTTP500", "接続エラー", "部分"])
def test_z9_a_denied_site_that_could_not_be_checked_stays_hidden(tmp_path, monkeypatch, failure):
    """Z9: 不可だったサイトを選んで取れなければ、前回分を出さず、不可の引き継ぎも続く。取れれば解ける。"""
    good = {sid: ok(item(sid + "-1", LOC.format(n))) for n, sid in enumerate(("s_a", "s_b"), 1)}
    w = RefreshWorld(tmp_path, monkeypatch, [marked("s_a", "甲社"), marked("s_b", "乙社")])
    w.seed({"s_a": 2, "s_b": 2}, good)
    w.robots_denied = {"s_a"}
    assert w.refresh("s_a,s_b", publish=True) == 10
    w.robots_denied = set()
    saved = w.record("s_a")
    assert w.refresh("s_a,s_b", publish=True, behaviors={**good, "s_a": failure()}) == 10
    for spec in (None, "none"):
        if spec:
            assert w.refresh(spec, publish=True) == 0
        page = w.page()
        assert page.items("甲社") == [] and page.gone("甲社") == []
        assert page.summary["s_a"]["reason"].startswith("robots制限（前回の巡回）")
    assert w.record("s_a") == saved
    assert w.refresh("s_a", publish=True, behaviors=good) == 0
    assert w.page().items("甲社")
