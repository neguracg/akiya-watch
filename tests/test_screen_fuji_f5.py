# -*- coding: utf-8 -*-
"""富士山可視度 F5: 富士山の列の推定の画面の独立試験。FUJI-20261227-HO03

根拠は docs/tasks/20261227_fuji_f5_contract.md の V9〜V12・V14（番号は V の項番）、設計 §4-3・§5（Y4・Y5・Y6）、
要件 SPEC §14 AKIYA-FUJI-02・03。watch.run が書いた報告の script を node で動かし、画面の表だけを見る。
"""
import json
import re

import pytest

from carryover_harness import item, ok, site
from fuji_f5_cases import install
from fuji_harness import PKEYS, reset
from fuji_screen_harness import browse
from screen_harness import FAV, NODE, ScreenWorld, stored

pytestmark = pytest.mark.skipif(NODE is None, reason="node が無いので画面側の試験は省略")

K = "静岡県田方郡函南町"
NASTY = re.compile(r"null|undefined|NaN|None|\[object")

# slug → (所在地, 1段目, 2段目, 並べ替え・絞り込みの値, 色)
LISTINGS = {
    "lo": (f"{K}平井1689-55", "12〜95", "番地の周り 0〜3（推定）・大字", 95, "#1a7d36"),
    "ch": ("静岡県富士市今泉１", "0〜95", "1丁目なら 0〜20（推定）・大字", 95, "#1a7d36"),
    "one": (f"{K}平井200", "12〜95", "番地の周り 90（推定）・大字", 95, "#1a7d36"),
    "rng": (f"{K}平井201", "12〜95", "番地の周り 90〜91（推定）・大字", 95, "#1a7d36"),
    "no": (f"{K}平井3000", "12〜95", "中央40・大字", 95, "#1a7d36"),
    "hi": (f"{K}丹那9", "0〜40", "番地の周り 60〜80（推定）・大字", 80, "#ffe082"),       # 色は1段目の最大
    "bd": ("静岡県富士市中之郷11", "0〜40", "番地の周り 70〜75（推定）・大字（束ね）", 75, "#ffe082"),
    "pt": (f"{K}間宮7", "0〜20＋", "番地の周り 5〜60（推定）・一部未評価・大字", 60, "#ffb74d"),
    "nt": (f"{K}大竹3", "0〜50", "番地の周り 5〜9（推定）・大字・山頂は隠れる", 50, "#ffe082"),
    "zu": (f"{K}上沢5", "0〜30", "番地の周り 10〜30（推定）・大字", 30, "#ffb74d"),
    "zs": (f"{K}上沢6", "0", "番地の周り 0（推定）・見えない（推定）・大字", 0, "#ef9a9a"),
    "nn": (f"{K}日守8", "不明", "一部未評価", None, None),
}
ALL = set(LISTINGS)
ESTIMATED = ALL - {"no", "nn"}


def _world(tmp_path_factory, name, camp):
    base = tmp_path_factory.mktemp(name)
    with pytest.MonkeyPatch.context() as mp:
        install(mp, base)
        world = ScreenWorld(base, mp, [site("s_c", "丙社", tab="camp")])
        result = world.run({"s_c": ok(*camp)})
        result.html
        urls = {c["slug"]: world.url("s_c", c["slug"]) for c in camp}
    reset()
    return result, urls


@pytest.fixture(scope="module")
def main_report(tmp_path_factory):
    camp = [item(slug, v[0], price=100 + i * 10, area=1500) for i, (slug, v) in enumerate(LISTINGS.items())]
    return _world(tmp_path_factory, "f5-screen", camp)


@pytest.fixture(scope="module")
def gone_report(tmp_path_factory):
    """main_report の掲載が全部消えた後の報告。"""
    return _world(tmp_path_factory, "f5-gone", [item("other", f"{K}平井5", price=3000, area=1500)])


def _ids(page, urls, table="main"):
    back = {u: k for k, u in urls.items()}
    return [back[u] for u in page.urls(table)]


def _plain(text):
    return re.sub(r"&#1[03];|\s", "", text)


# ---------------------------------------------------------------- V11 セル・V9 色
def test_cells_show_the_estimate_beside_the_wide_range(main_report):
    result, urls = main_report
    page = browse(result)[0]
    assert set(_ids(page, urls)) == ALL
    for slug, (_, first, second, _, color) in LISTINGS.items():
        for table in ("main", "new"):
            cell = page.cell(urls[slug], table)
            assert (cell["fujiv"], cell["fujis"]) == (first, second), f"{table} {slug}"
        assert page.cell(urls[slug])["heat"] == ([color] if color else []), slug


# ---------------------------------------------------------------- V12 並び
def test_sort_puts_higher_estimate_first_in_both_directions(main_report):
    """fuji が同じ行は、推定の最大（無ければ1段目の最大）の高い順。昇順・降順とも。不明は最後。"""
    result, urls = main_report
    pages = browse(result, ("sort", "富士山", "昇順"), ("sort", "富士山", "降順"))
    tie = ["no", "rng", "one", "ch", "lo"]                      # fuji=95。推定の最大 95(無し)・91・90・20・3
    rest = ["hi", "bd", "pt", "nt", "zu", "zs"]                  # 80・75・60・50・30・0
    assert _ids(pages[1], urls) == rest[::-1] + tie + ["nn"]
    assert _ids(pages[2], urls) == tie + rest + ["nn"]


# ---------------------------------------------------------------- V9・Y4・Y5 絞り込み
FILTERS = [   # (下限, 上限, 「評価できていない所がある物件も出す」, 残る物件)
    ("60", "", True, {"lo", "ch", "one", "rng", "no", "hi", "bd", "pt", "nn"}),
    ("60", "", False, {"lo", "ch", "one", "rng", "no", "hi", "bd", "pt"}),      # 推定が低くても残る（Y4）
    ("61", "", False, {"lo", "ch", "one", "rng", "no", "hi", "bd"}),            # pt の値は60
    ("1", "", False, ALL - {"zs", "nn"}),                                      # zero の食い違いは残る（Y5）
]


def test_lower_bound_uses_fuji(main_report):
    result, urls = main_report
    pages = browse(result, *[("apply", lo, hi, unk) for lo, hi, unk, _ in FILTERS])
    for page, (lo, hi, unk, expected) in zip(pages[1:], FILTERS):
        assert set(_ids(page, urls)) == expected, f"下限{lo!r} 出す={unk}"


# 裁定 V-ニ: 下限は fuji、上限は fuji_max（1段目の最大）。推定だけを理由に行が落ちない
EDGE = {
    "far": (f"{K}丹那950", "0〜40", "番地の周り 90〜95（推定）・大字"),        # 広い方40・推定95
    "lo": (f"{K}平井1689-55", "12〜95", "番地の周り 0〜3（推定）・大字"),      # 広い方95・推定0〜3
    "zu": (f"{K}上沢5", "0〜30", "番地の周り 10〜30（推定）・大字"),          # V10: 1段目が 0〜30 になる
}
EDGE_FILTERS = [
    ("", "50", True, {"far", "zu"}),        # far は推定95でも残る。lo は広い方95で消える
    ("", "50", False, {"far", "zu"}),
    ("60", "", True, {"far", "lo"}),        # far は推定で、lo は広い方で残る
    ("60", "", False, {"far", "lo"}),
    ("60", "50", True, {"far"}),
    ("", "30", True, {"zu"}),               # V10 の例外は 0〜30 の30で比べる
    ("", "29", True, set()),
]


@pytest.fixture(scope="module")
def edge_report(tmp_path_factory):
    camp = [item(slug, v[0], price=100 + i * 10, area=1500) for i, (slug, v) in enumerate(EDGE.items())]
    return _world(tmp_path_factory, "f5-edge", camp)


def test_upper_bound_uses_the_wide_maximum(edge_report):
    result, urls = edge_report
    pages = browse(result, *[("apply", lo, hi, unk) for lo, hi, unk, _ in EDGE_FILTERS])
    for slug, (_, first, second) in EDGE.items():
        cell = pages[0].cell(urls[slug])
        assert (cell["fujiv"], cell["fujis"]) == (first, second), slug
    for page, (lo, hi, unk, expected) in zip(pages[1:], EDGE_FILTERS):
        assert set(_ids(page, urls)) == expected, f"下限{lo!r} 上限{hi!r} 出す={unk}"


# ---------------------------------------------------------------- V11 説明
@pytest.fixture(scope="module")
def tips(main_report):
    result, urls = main_report
    pages = browse(result, *[("hit", "main", urls[s]) for s in LISTINGS])
    out = {}
    for page, slug in zip(pages[1:], LISTINGS):
        found = page.cell(urls[slug])["tips"]
        assert len(found) == 1, f"{slug} の説明が {len(found)} 個"
        assert _plain(found[0]) in [_plain(t) for t in page.cell(urls[slug])["titles"]], slug
        out[slug] = _plain(found[0])
    return out


WIDE_WINS = r"広い方の数字で(も)?効"


def test_tip_of_lot_estimate(tips):
    for must in (r"100m", r"敷地", r"正確な位置", r"外れ", WIDE_WINS):
        assert re.search(must, tips["lo"]), f"{must}: {tips['lo']}"
    for value in (12, 40, 95):                                  # 広い範囲の内訳（中央を含む）は説明に残る
        assert re.search(rf"(?<![\d.]){value}(?![\d.%])", tips["lo"]), value


def test_tip_of_chome_guess(tips):
    for must in (r"丁目の略", r"番地かもしれない", WIDE_WINS):
        assert re.search(must, tips["ch"]), f"{must}: {tips['ch']}"


def test_tip_of_zero_turned_ok_does_not_say_invisible(tips):
    assert "どこからも" not in tips["zu"] and "%" not in tips["zu"], tips["zu"]
    assert "100m" in tips["zu"]


def test_tip_without_estimate_says_nothing_about_it(tips):
    for slug in ("no", "nn"):
        for absent in ("丁目の略", "番地かもしれない", "広い方"):
            assert absent not in tips[slug], f"{slug}: {tips[slug]}"
    for slug, text in tips.items():
        assert not NASTY.search(text), f"{slug}: {text}"


# ---------------------------------------------------------------- V14 保存
@pytest.fixture(scope="module")
def starred(main_report):
    result, urls = main_report
    return browse(result, *[("press", "main", urls[s], "★") for s in LISTINGS])[-1]


def test_favorite_snapshot_keeps_the_estimate(main_report, starred):
    result, urls = main_report
    for slug in LISTINGS:
        cell = starred.cell(urls[slug], "fav")
        assert (cell["fujiv"], cell["fujis"]) == LISTINGS[slug][1:3], slug
    data = {d["dk"]: d for d in result.data}
    size = lambda o: len(json.dumps(o, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    entries = json.loads(starred["storage"][FAV])
    assert len(entries) == len(LISTINGS)
    for entry in entries:
        snap = entry["snap"]
        for key in PKEYS:
            assert key in snap and snap[key] == data[entry["bdk"]][key], key
        assert size(snap) - size({k: v for k, v in snap.items() if k not in PKEYS}) <= 100   # Y10: 約40バイト


def test_estimate_survives_after_listing_disappears(main_report, gone_report, starred):
    _, urls = main_report
    result, _ = gone_report
    page = browse(result, storage={FAV: starred["storage"][FAV]})[0]
    for slug, (_, first, second, _, color) in LISTINGS.items():
        now, then = page.cell(urls[slug], "fav"), starred.cell(urls[slug], "fav")
        assert (now["fujiv"], now["fujis"]) == (first, second), slug
        assert [_plain(t) for t in now["titles"]] == [_plain(t) for t in then["titles"]], slug
        assert now["heat"] == then["heat"], slug


def test_snapshot_without_estimate_items_is_not_unknown(main_report, gone_report, starred):
    """F3 の時の保存（fuji_p_by が無い）は、推定が無い物として出す。"""
    _, urls = main_report
    result, _ = gone_report
    wanted = {"lo": ("12〜95", "中央40・大字"), "hi": ("0〜40", "中央10・大字"), "ch": ("0〜95", "中央20・大字")}
    entries = []
    for entry in json.loads(starred["storage"][FAV]):
        if any(entry["snap"]["url"] == urls[s] for s in wanted):
            snap = {k: v for k, v in entry["snap"].items() if k not in PKEYS}
            snap["fuji"] = snap["fuji_max"]                      # F3 の保存の fuji は1段目の最大
            entries.append({"bdk": entry["bdk"], "snap": snap})
    assert len(entries) == len(wanted)
    page = browse(result, storage=stored(**{FAV: entries}))[0]
    for slug, expected in wanted.items():
        cell = page.cell(urls[slug], "fav")
        assert (cell["fujiv"], cell["fujis"]) == expected, slug
        for absent in ("番地の周り", "丁目の略", "番地かもしれない", "広い方"):
            assert not any(absent in t for t in cell["titles"]), f"{slug}: {absent}"
