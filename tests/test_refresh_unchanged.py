# -*- coding: utf-8 -*-
"""引数なし・--only・--dry-run・--rebuild の不変。AW-20261226-HO06

根拠は docs/tasks/20261226_ho06_contract.md の T11（受入 X7）。
「前と同じ」の正解は、変更前のコード（起点 03be7506）が同じ合成の状況で書いた物
（fixtures/refresh_baseline.json）。日付は今日からの差に直して比べる。
入口は、今ある関数（run・rebuild）と main(argv) の両方で同じ正解を使う。
"""
import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

import fetchstate
import watch
from carryover_harness import failed, limited, md_forms, partial, zero
from refresh_harness import RefreshWorld, item, marked, ok, site

BASELINE = Path(__file__).resolve().parent / "fixtures" / "refresh_baseline.json"
MODES = {"引数なし": ([], {}), "only": (["--only=s_a"], {"only": "s_a"}),
         "dry-run": (["--dry-run"], {"dry_run": True}), "rebuild": (["--rebuild"], None)}


def _normalize(value, days):
    if isinstance(value, dict):
        return {k: (days.get(("md", v), v) if k == "asof" else _normalize(v, days)) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalize(v, days) for v in value]
    if isinstance(value, str):
        for (kind, text), label in days.items():
            if kind != "md" and text in value:
                value = value.replace(text, label)
    return value


def _days():
    out = {}
    for n in range(40, -1, -1):
        day = date.today() - timedelta(days=n)
        out[("iso", day.isoformat())] = f"<D-{n}>"
        out[("ymd", day.strftime("%Y%m%d"))] = f"<Y-{n}>"
        for form in md_forms(day.isoformat()):
            out[("md", form)] = f"<M-{n}>"
    return out


def _world(tmp_path, monkeypatch):
    sites = [marked("s_a", "甲社"), site("s_b", "乙社"), site("s_c", "丙社"), site("s_d", "丁社"),
             site("s_e", "戊社", republish="hold"), site("s_f", "己社", tab="camp"),
             site("s_g", "庚社", tab="rent")]
    w = RefreshWorld(tmp_path, monkeypatch, sites)
    everyone = {s["id"]: ok(item(f"{s['id']}-1", f"静岡県三島市テスト町{n}-1", price=500 + n),
                            item(f"{s['id']}-2", f"静岡県三島市テスト町{n}-2", price=600 + n))
                for n, s in enumerate(sites, 1)}
    w.seed({s["id"]: (8 if s["id"] == "s_b" else 2) for s in sites}, everyone)
    w.robots_denied = {"s_d"}
    observed = {"s_a": ok(item("s_a-1", "静岡県三島市テスト町1-1", price=501),
                          item("s_a-3", "静岡県三島市テスト町1-3", price=701)),
                "s_b": failed(), "s_c": partial(), "s_e": failed(),
                "s_f": limited(item("s_f-1", "静岡県三島市テスト町6-1", price=506)), "s_g": zero()}
    return w, observed


def observe(tmp_path, monkeypatch, mode, entry):
    """1回実行し、終了値・送信先・変わったファイル・記録・ページ・CSV・SOURCES.md を返す。"""
    w, behaviors = _world(tmp_path, monkeypatch)
    argv, kwargs = MODES[mode]
    before = w.tree()
    if entry == "main":
        code = w.cli(*argv, behaviors=behaviors)
    elif entry == "sys.argv":
        w._start(behaviors)
        monkeypatch.setattr(sys, "argv", ["watch.py", *argv])
        code = watch.main()
    else:
        w._start(behaviors)
        code = watch.rebuild() if kwargs is None else fetchstate.exit_code(watch.run(**kwargs))
    changed = w.changed(before)
    name = "index.html" if mode == "引数なし" else "_preview.html"
    page = w.page(name)
    csvs = sorted(n for n in changed if n.endswith(".csv"))
    rows = list(csv.reader((w.base / csvs[0]).read_text(encoding="utf-8-sig").splitlines())) if csvs else None
    sources = None
    if "SOURCES.md" in changed:
        text = (w.base / "SOURCES.md").read_text(encoding="utf-8")
        sources = [line for line in text.splitlines() if not line.startswith("最終更新:")]
    result = {"code": code, "sent": sorted(w.sent), "changed": sorted(changed),
              "records": {s["id"]: w.record(s["id"]) for s in w.sites},
              "data": page.data, "summary": list(page.summary.values()), "gone": page.disappeared,
              "csv": rows, "sources": sources}
    return json.loads(json.dumps(_normalize(result, _days()), ensure_ascii=False))


@pytest.mark.parametrize("entry", ["関数", "main", "sys.argv"])
@pytest.mark.parametrize("mode", list(MODES))
def test_same_as_before(tmp_path, monkeypatch, mode, entry):
    """T11・X7: 保存・行・ページの DATA と SUMMARY・CSV・SOURCES.md・終了値が前と同じ。"""
    expected = json.loads(BASELINE.read_text(encoding="utf-8"))[mode]
    assert observe(tmp_path, monkeypatch, mode, entry) == expected


@pytest.mark.parametrize("mode", ["only", "dry-run", "rebuild"])
def test_confirmation_modes_write_only_the_preview_page(mode):
    """T11 の正解そのものの性質: 確認用の3つは reports では _preview.html だけ。SOURCES.md は不変。"""
    expected = json.loads(BASELINE.read_text(encoding="utf-8"))[mode]
    assert [n for n in expected["changed"] if not n.startswith("data/")] == ["reports/_preview.html"]
    assert expected["sources"] is None
    assert bool([n for n in expected["changed"] if n.startswith("data/")]) is (mode == "only")
