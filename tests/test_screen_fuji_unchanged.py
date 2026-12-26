# -*- coding: utf-8 -*-
"""富士山可視度 F2・F3 の前後で、富士山の列のほかが同じである事の独立試験。FUJI-20261226-HO02

根拠は docs/tasks/20261226_fuji_contract.md の「守る物」と設計§7 の X9
（4タブの行・順・件数・★・非表示・同期の中身が、富士山の列のほかは前後で同じ）。
tests/fixtures/fuji_x9_baseline.json は実装前のコード（基点 7ba1398e）の画面を写した物。
実装の後で作り直さない。富士山と関係の無い変更を先に取り込んだ時だけ、その変更を含む
実装前のコードで作り直す（collect() の結果を json.dumps(ensure_ascii=False, indent=1) で書く）。
"""
import json
import re
from datetime import date
from pathlib import Path

import pytest

from carryover_harness import ok, site
from fuji_harness import city_row, oaza, reset, use_table, write_table
from fuji_screen_harness import browse
from screen_harness import CAMP, IE, NODE, RENT, SARACHI, ScreenWorld, house, land, rent

BASELINE = Path(__file__).resolve().parent / "fixtures" / "fuji_x9_baseline.json"
K = "静岡県田方郡函南町"
M = "静岡県三島市"
TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:[+-]\d{2}:\d{2}|Z)?")


def _listings():
    home = [land("s1", f"{K}平井1", price=300, area=400), land("s2", f"{M}大場2", price=500, area=350),
            land("s3", f"{M}テスト除外町3", price=600, area=500), land("big", f"{K}丹那4", price=700, area=1800),
            house("h1", f"{K}平井5", price=800, area=300), house("h2", f"{M}大場6", price=900, area=320),
            land("sgone", f"{K}平井7", price=450, area=330)]
    camp = [land("c1", f"{K}平井8", price=1000, area=1500), land("c2", f"{K}丹那9", price=800, area=2500),
            land("c3", "伊豆高原の山林", price=600, area=3000), land("c4", f"{M}テスト町1", price=1200, area=2000),
            house("ch", f"{K}上沢2", price=1500, area=1600), land("cgone", f"{K}丹那3", price=400, area=1100)]
    lease = [rent("r1", f"{K}平井9", price=9, area=100), rent("r2", f"{M}大場9", price=12, area=120)]
    return home, camp, lease


def _world(base, mp):
    use_table(mp, write_table(base / "fuji_scores.json",
                              [oaza("函南町", "平井"), city_row("函南町"), city_row("三島市")]))
    world = ScreenWorld(base, mp, [site("s_a", "甲社"), site("s_c", "丙社", tab="camp"),
                                   site("s_r", "丁社", tab="rent", path="chintai")])
    world.set_filters(exclude_areas=["テスト除外町"], interest_keywords=["大場"], caution_keywords=["山林"],
                      interest_groups={}, price_max_man=1500, area_min_sqm=300)
    return world


def _strip(value):
    """富士山の項目と、送信の順の番号（時刻由来の seq）を外す。保存の文字列（JSON）は中を開いて外す。"""
    if isinstance(value, dict):
        return {k: _strip(v) for k, v in value.items() if not (k.startswith("fuji") or k in ("富士山", "seq"))}
    if isinstance(value, list):
        return [_strip(v) for v in value]
    if isinstance(value, str) and value[:1] in "[{":
        try:
            return _strip(json.loads(value))
        except ValueError:
            return value
    return value


TABLES = ("main", "new", "fav", "hidden")


def _view(page):
    keys = ("cnt", "cntTop", "ng", "gone", "summary", "carry", "priceMin", "priceMax",
            "headers", "chips", "storage", "puts")
    seen = {k: page[k] for k in keys}
    for table in TABLES:   # 1行は「url | 富士山のほかの欄」
        seen[table] = [" | ".join([row["url"], row["star"],
                                   *(v for h, v in row["cells"].items() if h != "富士山")])
                       for row in page[table]]
    text = json.dumps(_strip(seen), ensure_ascii=False, sort_keys=True)
    return json.loads(TIME.sub("<時刻>", text).replace(date.today().isoformat(), "<今日>"))


def _changes(views):
    """記録を小さくするため、前の手から変わった所だけにする。送信は増えた分だけ。"""
    out, before = [], {}
    for view in views:
        now = {k: v for k, v in view.items() if k != "puts" and before.get(k) != v}
        now["puts"] = view["puts"][len(before.get("puts", [])):]
        out.append(now)
        before = view
    return out


def collect(base):
    """4タブを操作しながら、富士山の列のほかに見える物と、保存・送信の中身を写す。"""
    with pytest.MonkeyPatch.context() as mp:
        world = _world(base, mp)
        home, camp, lease = _listings()
        world.run({"s_a": ok(*home), "s_c": ok(*camp), "s_r": ok(*lease)})
        result = world.run({"s_a": ok(*home[:-1]), "s_c": ok(*camp[:-1]), "s_r": ok(*lease)})  # 消滅を1件ずつ
        result.html
        a, c, r = (lambda s: world.url("s_a", s)), (lambda s: world.url("s_c", s)), (lambda s: world.url("s_r", s))
        steps = [
            ("press", "main", a("s1"), "★"), ("press", "main", a("s2"), "非表示"),
            ("tab", IE), ("press", "main", a("h1"), "★"), ("press", "main", a("h2"), "非表示"),
            ("tab", CAMP), ("press", "main", c("c1"), "★"), ("press", "main", c("c3"), "★"),
            ("press", "main", c("c2"), "非表示"), ("press", "main", a("big"), "★"),
            ("range", "坪単価", "", "2"), ("column", "市町", ["函南町"]), ("range", "坪単価", "", ""),
            ("sort", "面積", "降順"), ("type", "priceMaxInput", "1100"), ("sort", "価格", "昇順"),
            ("type", "priceMaxInput", ""), ("press", "hidden", c("c2"), "戻す"), ("press", "main", c("c1"), "★"),
            ("tab", RENT), ("press", "main", r("r1"), "★"), ("press", "main", r("r2"), "非表示"),
            ("tab", SARACHI), ("tab", CAMP),
        ]
        pages = browse(result, *steps, tab=SARACHI, server={})
    reset()
    names = [["開く"], *([s[0], str(s[1])] for s in steps)]
    return [{"手順": name, "画面": view} for name, view in zip(names, _changes([_view(p) for p in pages]))]


@pytest.mark.skipif(NODE is None, reason="node が無いので画面側の試験は省略")
def test_everything_but_fuji_column_is_unchanged(tmp_path):
    expected = json.loads(BASELINE.read_text(encoding="utf-8"))
    got = collect(tmp_path)
    assert len(got) == len(expected)
    for index, (now, before) in enumerate(zip(got, expected)):
        assert now["手順"] == before["手順"]
        assert set(now["画面"]) == set(before["画面"]), f"{index}手目 {before['手順']} の変わった所が違う"
        for name, value in before["画面"].items():
            assert now["画面"][name] == value, f"{index}手目 {before['手順']} の {name} が変わった"
