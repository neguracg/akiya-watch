# -*- coding: utf-8 -*-
"""対象を選んだ更新の、前回の robots 不可の引き継ぎ（今の公開ページのサイト別サマリ）。AW-20261226-HO06

根拠は docs/tasks/20261226_ho06_contract.md の Z4・Z6。
--publish で分かった不可は SOURCES.md に書かれないので、次の更新は公開ページの SUMMARY で知る。
"""
import json
import logging
import re

import pytest

from refresh_harness import RefreshWorld, item, marked, ok, site

LOC = "静岡県三島市テスト町{}-1"


@pytest.fixture
def world(tmp_path, monkeypatch):
    sites = [marked("s_a", "甲社"), marked("s_b", "乙社"), site("s_c", "丙社")]
    w = RefreshWorld(tmp_path, monkeypatch, sites)
    w.seed({"s_a": 2, "s_b": 2, "s_c": 2},
           {s["id"]: ok(item(s["id"] + "-1", LOC.format(n))) for n, s in enumerate(sites, 1)})
    return w


def _deny_by_publish(w):
    """--publish の回で甲社の robots 不可が分かり、本番のページに書かれる。SOURCES.md は変わらない。"""
    sources = (w.base / "SOURCES.md").read_bytes()
    w.robots_denied = {"s_a"}
    assert w.refresh("s_a,s_b", publish=True) == 10
    w.robots_denied = set()
    assert (w.base / "SOURCES.md").read_bytes() == sources


def _assert_hidden(w, name="index.html"):
    page = w.page(name)
    assert page.items("甲社") == [] and page.gone("甲社") == []
    assert page.summary["s_a"]["reason"] == "robots制限（前回の巡回）"
    assert page.items("丙社")


@pytest.mark.parametrize("publish", [False, True], ids=["確認", "本番"])
def test_z4_denial_found_by_publish_carries_to_the_next_none(world, publish):
    """Z4: 次の --refresh=none でも、不可の分かったサイトの前回分は出さない。"""
    _deny_by_publish(world)
    assert world.refresh("none", publish=publish) == 0
    _assert_hidden(world, "index.html" if publish else "_preview.html")


def test_z4_denial_carries_to_an_update_of_another_id(world):
    """Z4: 別の id の更新でも出さない。"""
    _deny_by_publish(world)
    assert world.refresh("s_b", publish=True) == 0
    _assert_hidden(world)


def test_z4_denial_stays_over_repeated_publishes(world):
    """Z4: 続けて更新しても、引き継ぎは消えない。"""
    _deny_by_publish(world)
    for _ in range(3):
        assert world.refresh("none", publish=True) == 0
        _assert_hidden(world)


def test_z4_denial_is_released_by_fetching_the_site(world):
    """Z4: そのサイトを選んで取れれば解けて、次の更新では前回分として出る。"""
    _deny_by_publish(world)
    assert world.refresh("s_a", publish=True) == 0
    assert world.page().items("甲社")
    assert world.refresh("none", publish=True) == 0
    assert world.page().items("甲社")
    assert world.page().summary["s_a"]["reason"] == "今回の対象外"


def _edit_summary(w, change):
    path = w.reports / "index.html"
    html = path.read_text(encoding="utf-8")
    found = re.search(r"const SUMMARY=(.*?);\n", html)
    path.write_text(html[:found.start()] + change(found) + html[found.end():], encoding="utf-8")


@pytest.mark.parametrize("fields", [{"http": "robots制限"}, {"state": "失敗", "reason": "robots制限（転送先）"}],
                         ids=["http", "reason"])
def test_z4_summary_of_the_public_page_is_enough(world, fields):
    """Z4: SOURCES.md に無くても、公開ページの SUMMARY の http か reason が不可なら出さない。"""
    def change(found):
        rows = json.loads(found.group(1))
        for row in rows:
            if row["id"] == "s_a":
                row.update(fields)
        return "const SUMMARY=" + json.dumps(rows, ensure_ascii=False) + ";\n"

    _edit_summary(world, change)
    assert world.refresh("none", publish=True) == 0
    _assert_hidden(world)


UNREADABLE = {"SUMMARYが無い": lambda found: "", "SUMMARYが壊れている": lambda found: "const SUMMARY=[{;\n"}


@pytest.mark.parametrize("kind", list(UNREADABLE))
def test_z4_unreadable_summary_stops_publish(world, kind):
    """Z4: 公開ページがあるのに SUMMARY を読めなければ、--publish は止める。"""
    _edit_summary(world, UNREADABLE[kind])
    before = world.tree()
    assert world.refresh("s_b", publish=True) == 2
    assert not [n for n in world.changed(before) if n.startswith("reports/") or n == "SOURCES.md"]


@pytest.mark.parametrize("kind", list(UNREADABLE))
def test_z4_unreadable_summary_only_warns_in_preview(world, caplog, kind):
    """Z4: 確認用は警告だけ。"""
    def warnings():
        return [r for r in caplog.records if r.levelno >= logging.WARNING]

    caplog.set_level(logging.WARNING)
    caplog.clear()
    assert world.refresh("s_b") == 0
    clean = len(warnings())
    _edit_summary(world, UNREADABLE[kind])
    caplog.clear()
    assert world.refresh("s_b") == 0
    assert len(warnings()) > clean
    assert (world.reports / "_preview.html").exists()


@pytest.mark.parametrize("denied", [True, False], ids=["SOURCESが不可", "SOURCESが200"])
def test_z4_without_a_public_page_only_sources_md_decides(world, denied):
    """Z4: 公開ページが無ければ SOURCES.md だけで見る（止めない）。"""
    (world.reports / "index.html").unlink()
    if denied:
        world.write_sources({"s_a": {"最終HTTP": "robots制限"}})
    assert world.refresh("none", publish=True) == 0
    if denied:
        _assert_hidden(world)
    else:
        assert world.page().items("甲社")


def test_z6_repeated_id_is_fetched_once(world):
    """Z6: 指定の中の同じ id は1回にまとめる。"""
    assert world.refresh("s_a,s_a", publish=True) == 0
    assert world.sent.count(world.sites[0]["url"]) == 1
    rows = json.loads(re.search(r"const SUMMARY=(.*?);\n", world.page().html).group(1))
    assert sorted(r["id"] for r in rows) == ["s_a", "s_b", "s_c"]
