# -*- coding: utf-8 -*-
"""対象を選んだ更新の、件数の下の1行。AW-20261226-HO06

根拠は docs/tasks/20261226_ho06_contract.md の T10。書かれたページの script を node で動かし、
タブを押して描画された文の数を見る（test_carryover_js と同じ動かし方）。
"""
import re

import pytest

from carryover_harness import failed
from refresh_harness import RefreshWorld, item, marked, ok, site
from test_carryover_js import _NODE, _text, render

pytestmark = pytest.mark.skipif(_NODE is None, reason="node が無いので画面側の試験は省略")

SKIPPED = re.compile(r"今回取り直したのは(\d+)件。ほかは前回の内容（表示(\d+)件・表示なし(\d+)件）")
FAILED = re.compile(r"今日取れなかったサイトが(\d+)件あります（前回の内容を表示(\d+)件・表示なし(\d+)件）")
TABS = ("sarachi", "ie", "camp", "rent")


@pytest.fixture
def make(tmp_path, monkeypatch):
    def _make(ages):
        sites = [marked("h_a", "甲社"), marked("h_b", "乙社"), site("h_c", "丙社"), site("h_d", "丁社"),
                 site("h_e", "戊社"),
                 marked("c_a", "山社", tab="camp"), site("c_b", "川社", tab="camp"),
                 site("r_a", "貸社", tab="rent"), site("r_b", "無社", tab="rent")]
        w = RefreshWorld(tmp_path, monkeypatch, sites)
        behaviors = {s["id"]: ok(item(s["id"] + "-1", f"静岡県三島市テスト町{n}-1", price=500 + n))
                     for n, s in enumerate(sites, 1)}
        behaviors["r_b"] = failed()      # 一度も取れていない
        w.seed({"h_c": 2, "h_d": 3, "h_e": 8, "c_b": 8, "r_a": 2, **ages}, behaviors)
        return w
    return _make


def _counts(w, name="index.html"):
    """タブごとの (対象外の文の数, 失敗の文の数, 2つの順)。文が無ければ None。"""
    views = render(w.page(name), "sarachi", clicks=TABS[1:])
    out = {}
    for tab, view in zip(TABS, views):
        text = _text(view["view"])
        skipped, failures = list(SKIPPED.finditer(text)), list(FAILED.finditer(text))
        assert len(skipped) <= 1 and len(failures) <= 1, (tab, text[:300])
        if skipped and failures:
            assert skipped[0].end() <= failures[0].start(), "失敗の文は対象外の文の後ろに続ける"
        out[tab] = tuple(tuple(int(g) for g in m[0].groups()) if m else None for m in (skipped, failures))
    return out


def test_nothing_chosen_counts_per_tab(make):
    """T10: N=選んで取れた数、M=対象外で前回分を載せた数、K=対象外で載せていない数（タブごと）。"""
    w = make({})
    assert w.refresh("none", publish=True) == 0
    assert _counts(w) == {
        "sarachi": ((0, 4, 1), None), "ie": ((0, 4, 1), None),
        "camp": ((0, 1, 1), None), "rent": ((0, 1, 1), None)}


@pytest.mark.parametrize("publish", [True, False], ids=["本番", "確認"])
def test_chosen_failures_follow_and_are_counted_among_chosen_only(make, publish):
    """T10: 選んで取れなかった物は、後ろに今の文を選んだ物だけで数えて続ける。"""
    w = make({"h_b": 2})
    assert w.refresh("h_a,h_b,c_a", publish=publish, behaviors={"h_b": failed()}) == 10
    assert _counts(w, "index.html" if publish else "_preview.html") == {
        "sarachi": ((1, 2, 1), (1, 1, 0)), "ie": ((1, 2, 1), (1, 1, 0)),
        "camp": ((1, 0, 1), None), "rent": ((0, 1, 1), None)}


def test_chosen_failure_without_a_saved_listing(make):
    """T10: 前回分も出せない失敗は、失敗の文の「表示なし」。対象外の K には入れない。"""
    w = make({"h_b": 8})
    assert w.refresh("h_a,h_b,c_a", publish=True, behaviors={"h_b": failed()}) == 10
    assert _counts(w)["sarachi"] == ((1, 2, 1), (1, 0, 1))


def test_normal_run_line_is_unchanged(make):
    """T10・T11: 対象外の行が無い通常実行は、文も数も今と同じ。"""
    w = make({})
    w.normal({"h_b": failed(), "h_e": failed()})
    assert _counts(w) == {
        "sarachi": (None, (2, 1, 1)), "ie": (None, (2, 1, 1)),
        "camp": (None, None), "rent": (None, (1, 0, 1))}
