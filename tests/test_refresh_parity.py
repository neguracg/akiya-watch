# -*- coding: utf-8 -*-
"""対象を選んだ更新と通常実行の一致。AW-20261226-HO06

根拠は docs/tasks/20261226_ho06_contract.md の T5・T6（受入 X4・X8）。
正解は通常実行そのもの。同じ前回状態を戻して両方を走らせ、書かれた物を比べる。
"""
import pytest

import watch
from carryover_harness import failed, http, limited, partial, raises, zero
from refresh_harness import RefreshWorld, item, marked, ok, site

LOC = "静岡県三島市テスト町{}-1"


def _items(prefix, *numbers):
    return [item(f"{prefix}{n}", LOC.format(n), price=500 + n) for n in numbers]


@pytest.fixture
def world(tmp_path, monkeypatch):
    """甲社(a)=比べる相手。丁社(d)は常に成功する選んだ物。乙社・丙社・戊社は対象外。"""
    sites = [marked("s_a", "甲社"), site("s_b", "乙社"), site("s_c", "丙社"), marked("s_d", "丁社"),
             site("s_e", "戊社", tab="camp")]
    w = RefreshWorld(tmp_path, monkeypatch, sites)
    everyone = {"s_a": ok(*_items("a", 1, 2, 3, 4)), "s_b": ok(*_items("b", 5, 6)),
                "s_c": ok(*_items("c", 7)), "s_d": ok(*_items("d", 8)), "s_e": ok(*_items("e", 9, 10))}
    w.seed(behaviors=everyone)
    w.normal({"s_a": ok(*_items("a", 1, 2, 3)), "s_b": ok(*_items("b", 5))})   # 消滅の記録を1件ずつ作る
    for sid, n in {"s_a": 3, "s_b": 2, "s_c": 10, "s_d": 1, "s_e": 5}.items():
        w.age(sid, n)
    return w


def _of(page, sid, name):
    keys = ("state", "reason", "declared", "fetched", "raw", "priceCnt", "areaCnt", "fitCnt", "ngCnt",
            "addedCnt", "http", "mode", "note", "carried", "lastSuccess")
    return {"summary": {k: page.summary[sid][k] for k in keys}, "data": page.items(name),
            "gone": page.gone(name)}


SCENARIOS = {
    "完了_新着と消滅": lambda: ok(*_items("a", 1, 11)),
    "上限_範囲制限": lambda: limited(*_items("a", 1, 11)),
    "正常0": zero,
    "部分": partial,
    "失敗": failed,
    "HTTP500": lambda: http(500),
    "HTTP202": lambda: http(202),
    "接続エラー": lambda: http(0),
    "bot対策": lambda: raises(lambda: watch.BotBlocked("試験")),
    "アダプタの例外": lambda: raises(lambda: ValueError("試験")),
    "robots不可": lambda: None,
}


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_chosen_site_behaves_like_a_normal_run(world, name):
    """T6・X4: 記録・新着・消滅・前回分が、同じ状況の通常実行と一致。"""
    w = world
    behaviors = {"s_d": ok(*_items("d", 8))}
    if name == "robots不可":
        w.robots_denied = {"s_a"}
    else:
        behaviors["s_a"] = SCENARIOS[name]()
    start = w.tree()

    w.normal(behaviors)
    expected_record, expected = w.record("s_a"), _of(w.page(), "s_a", "甲社")
    w.restore(start)
    rc = w.refresh("s_a,s_d", publish=True, behaviors=behaviors)

    assert rc in (0, 10)
    assert w.record("s_a") == expected_record
    assert _of(w.page(), "s_a", "甲社") == expected


@pytest.mark.parametrize("name", ["部分", "失敗", "HTTP500", "接続エラー"])
def test_failed_chosen_site_alone_leaves_records_as_a_normal_run(world, name):
    """T6・T7: 全部失敗でも、記録は通常実行と同じ（保存も消滅もしない）。"""
    w = world
    behaviors = {"s_a": SCENARIOS[name]()}
    start = w.tree()
    w.normal(behaviors)
    expected = w.record("s_a")
    w.restore(start)
    assert w.refresh("s_a", publish=True, behaviors=behaviors) == 20
    assert w.record("s_a") == expected


def test_unchosen_sites_are_shown_like_failed_sites_of_a_normal_run(world):
    """T5: 前回分（物件・取得日・消滅の欄・最終成功日）は、今の前回分の表示のまま。"""
    w = world
    start = w.tree()
    others = (("s_b", "乙社"), ("s_c", "丙社"), ("s_e", "戊社"))

    def shown():
        page = w.page()
        return {sid: (page.items(name), page.gone(name), page.summary[sid]["carried"],
                      page.summary[sid]["lastSuccess"]) for sid, name in others}

    w.normal({"s_a": ok(*_items("a", 1)), "s_b": failed(), "s_c": failed(), "s_e": failed()})
    expected = shown()
    assert expected["s_b"][0] and expected["s_b"][1] and expected["s_e"][0]     # 前提
    w.restore(start)
    assert w.refresh("s_a", publish=True, behaviors={"s_a": ok(*_items("a", 1))}) == 0
    assert shown() == expected


def test_normal_run_after_refresh_none_is_the_same_as_without_it(world):
    """X8: 段1の後の通常実行は、保存・新着・消滅が、通らなかった時と同じ。"""
    w = world
    behaviors = {"s_a": ok(*_items("a", 1, 11)), "s_b": ok(*_items("b", 5, 12)), "s_c": failed(),
                 "s_d": ok(*_items("d", 8)), "s_e": limited(*_items("e", 9))}
    start = w.tree()

    def observe():
        page = w.page()
        sources = (w.base / "SOURCES.md").read_text(encoding="utf-8")
        return ({s["id"]: w.record(s["id"]) for s in w.sites}, page.data, page.summary, page.disappeared,
                [line for line in sources.splitlines() if not line.startswith("最終更新:")])

    rc_without = w.normal(behaviors)
    without = observe()
    w.restore(start)
    assert w.refresh("none", publish=True) == 0
    assert w.normal(behaviors) == rc_without
    assert observe() == without
