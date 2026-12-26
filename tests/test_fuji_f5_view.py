# -*- coding: utf-8 -*-
"""富士山可視度 F5: 項目・状態・CSV・説明・隔離（fujiview と巡回の受渡し）の独立試験。FUJI-20261227-HO03

根拠は docs/tasks/20261227_fuji_f5_contract.md の V8〜V10・V13・V15・V16（番号は V の項番）と冒頭の「守る物」、
設計 docs/tasks/20261226_fuji_f5_design.md の §4-3・§5（Y1・Y4・Y5・Y7）、外部RV01 D1、要件 SPEC §14。
画面（V11・V12・V14）は test_screen_fuji_f5.py。表は試験が作る物だけを読む。
"""
import ast
import contextlib
import io
import re
import sys
from pathlib import Path

import pytest

import fujilot
import fujiview
from carryover_harness import World, item, ok, site
from fuji_f5_cases import install, lot_cities
from fuji_harness import BUNDLE, CITY, KEYS16, OOAZA, PKEYS, notices, reset
from fuji_lot_harness import city_file, lot_notices
from screen_harness import ScreenWorld, land, rent

ROOT = Path(__file__).resolve().parent.parent
NO_LOTS_LINE = "番地・丁目の推定は今回出していません"


def _plain(st, fuji=None, lo=None, med=None, n=None, na=None, n60=None, nt=None, g=None, name=None, lv="", why=""):
    """番地の表が無い時の13項目（F2 のまま）。"""
    return {"fuji": fuji, "fuji_max": fuji, "fuji_lo": lo, "fuji_med": med, "fuji_n": n, "fuji_na": na,
            "fuji_n60": n60, "fuji_nt": nt, "fuji_g": g, "fuji_oaza": name, "fuji_lv": lv, "fuji_st": st,
            "fuji_why": why}


HIRAI = _plain("ok", 95, 12, 40, 100, 0, 20, 90, 50, "平井", OOAZA)
TANNA = _plain("ok", 40, 0, 10, 100, 0, 0, 5, 50, "丹那", OOAZA)
KAMI = _plain("zero", 0, 0, 0, 80, 0, 0, 0, 50, "上沢", OOAZA)
MAMIYA = _plain("part", 20, 0, 3, 50, 5, 0, 7, 50, "間宮", OOAZA)
HIMORI = _plain("none", n=40, na=7, n60=0, nt=0, g=50, name="日守", lv=OOAZA, why="一部未評価")
IMAIZUMI = _plain("ok", 95, 0, 20, 200, 0, 9, 150, 50, "今泉", OOAZA)
NAKA = _plain("ok", 40, 0, None, 40, 0, 0, 25, 50, "中之郷〜（2地区）", BUNDLE)
TOWN = _plain("ok", 99, 0, 25, 900, 0, 50, 500, 50, "函南町", CITY)

K = "静岡県田方郡函南町"
# 名前 → (所在地, 市町, 面積, 表が無い時の13項目, 推定, 推定で変わる項目)
CASES = {
    "広い方より低い": (f"{K}平井1689-55", "函南町", 1500, HIRAI, (0, 3, "100m"), {}),
    "広い方より高い": (f"{K}丹那9", "函南町", 1500, TANNA, (60, 80, "100m"), {"fuji": 80}),
    "zeroと食い違う": (f"{K}上沢5", "函南町", 1500, KAMI, (10, 30, "100m"),
                  {"fuji_st": "ok", "fuji": 30, "fuji_max": 30, "fuji_lo": 0, "fuji_med": None,
                   "fuji_n60": None, "fuji_nt": None}),
    "zeroのまま": (f"{K}上沢6", "函南町", 1500, KAMI, (0, 0, "100m"), {}),
    "一部未評価": (f"{K}間宮7", "函南町", 1500, MAMIYA, (5, 60, "100m"), {"fuji": 60}),
    "不明には出さない": (f"{K}日守8", "函南町", 1500, HIMORI, None, {}),
    "丁目の略": ("静岡県富士市今泉１", "富士市", 1500, IMAIZUMI, (0, 20, "1丁目"), {}),
    "束ね": ("静岡県富士市中之郷11", "富士市", 1500, NAKA, (70, 75, "100m"), {"fuji": 75}),
    "番地の行が無い": (f"{K}平井3000", "函南町", 1500, HIRAI, None, {}),
    "市町の範囲": (K, "函南町", 1500, TOWN, None, {}),
}


def _fields(plain, estimate=None, change=None):
    lo, hi, by = estimate or (None, None, None)
    return {**plain, **(change or {}), "fuji_p_lo": lo, "fuji_p_hi": hi, "fuji_p_by": by}


def _expected(case):
    _, _, _, plain, estimate, change = CASES[case]
    return _fields(plain, estimate, change)


def _all(area=True):
    return {k: fujiview.embed_fields(v[0], v[1], v[2]) if area else fujiview.embed_fields(v[0], v[1])
            for k, v in CASES.items()}


def _csv(case):
    location, machi, area = CASES[case][:3]
    main = tuple(str(v) for v in fujiview.csv_fields(location, machi, area))
    extra = tuple(str(v) for v in fujiview.csv_extra(location, machi, area))
    return main, extra              # V13: csv_extra は3列のまま（推定の列は csv_lot）


@pytest.fixture
def world(tmp_path, monkeypatch):
    def _use(lots=True, table_rows=None):
        return install(monkeypatch, tmp_path, table_rows, lots)
    yield _use
    reset()


# ---------------------------------------------------------------- V8・V9・V10
@pytest.mark.parametrize("case", list(CASES))
def test_embed_fields_with_estimate(world, case):
    world()
    location, machi, area = CASES[case][:3]
    got = fujiview.embed_fields(location, machi, area)
    assert set(got) == set(KEYS16)
    assert got == _expected(case)


def test_embed_fields_without_table_are_as_before(world):
    """Y7: 番地の表が無ければ13項目は F2 のまま、推定の3項目は None。"""
    world(lots=False)
    assert _all() == {k: _fields(v[3]) for k, v in CASES.items()}


def test_rv01_d1_chome_guess_never_narrows_the_wide_range(world):
    """RV01 D1: 本番1が資料に漏れていても、「大字１」の1段目・細かさ・状態・fuji は大字のまま。丁目は推定の欄だけ。"""
    world()
    got = fujiview.embed_fields("静岡県富士市今泉１", "富士市")
    assert (got["fuji"], got["fuji_max"], got["fuji_lo"], got["fuji_med"], got["fuji_st"], got["fuji_lv"],
            got["fuji_oaza"]) == (95, 95, 0, 20, "ok", OOAZA, "今泉")
    assert fujiview.label(got) == "0〜95"
    assert (got["fuji_p_lo"], got["fuji_p_hi"], got["fuji_p_by"]) == (0, 20, "1丁目")


def test_without_area_only_the_chome_guess_can_appear(world):
    """守る物: area を渡さない呼び方に番地の推定は付かない（zero も直さない）。"""
    world()
    got = _all(area=False)
    for case, value in got.items():
        estimate = CASES[case][4] if case == "丁目の略" else None
        assert value == _fields(CASES[case][3], estimate), case
    location, machi = CASES["zeroと食い違う"][:2]
    assert tuple(map(str, fujiview.csv_fields(location, machi))) == ("0", "0")


# ---------------------------------------------------------------- V9・V10 の文字と CSV の値（V13）
CSV_VALUES = {
    "広い方より低い": (("12〜95", "95"), ("40", OOAZA, "評価済み")),
    "広い方より高い": (("0〜40", "40"), ("10", OOAZA, "評価済み")),        # 最大の列は1段目の最大
    "zeroと食い違う": (("0〜30", "30"), ("", OOAZA, "評価済み")),
    "zeroのまま": (("0", "0"), ("0", OOAZA, "評価済み")),
    "一部未評価": (("0〜20＋", "20"), ("3", OOAZA, "一部未評価")),
    "不明には出さない": (("不明", ""), ("", OOAZA, "不明")),
    "丁目の略": (("0〜95", "95"), ("20", OOAZA, "評価済み")),
    "束ね": (("0〜40", "40"), ("", BUNDLE, "評価済み")),
}


@pytest.mark.parametrize("case", list(CSV_VALUES))
def test_label_and_csv_use_the_state_after_the_estimate(world, case):
    world()
    main, extra = CSV_VALUES[case]
    assert fujiview.label(fujiview.embed_fields(*CASES[case][:3])) == main[0]
    assert _csv(case) == (main, extra)


@pytest.mark.parametrize("location,machi,text", [
    (f"{K}丹那9", "函南町", "番地の周り100m 60〜80"),
    ("静岡県富士市今泉１", "富士市", "1丁目なら 0〜20"),
    (f"{K}平井200", "函南町", "番地の周り100m 90"),          # 最小＝最大は1つの数字
    (f"{K}平井3000", "函南町", ""),                        # 推定なし（番地の行が無い）
    (f"{K}日守8", "函南町", ""),                          # 推定なし（広い範囲が不明）
])
def test_csv_lot(world, location, machi, text):
    world()
    assert fujiview.csv_lot(location, machi, 1500) == text


# ---------------------------------------------------------------- V15 説明
def _help():
    return re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", fujiview.help_html()))


@pytest.mark.parametrize("must", [
    r"推定", r"目安", r"敷地の位置", r"外れ", r"(並べ替え|絞り込み)[^。]{0,30}(狭め|広い)", r"特定できた物件は[^。]{0,8}(無|な|ありません)",
    r"地番マスター", r"登記所備付地図",
])
def test_help_explains_the_estimate(world, must):
    world()
    assert re.search(must, _help()), f"説明に必須の事が無い: {must}"


def test_help_has_no_failure_line_when_both_tables_read(world):
    world()
    assert NO_LOTS_LINE not in fujiview.help_html() and "今回は評価できていません" not in fujiview.help_html()


def test_help_says_when_the_lot_table_is_not_used(world):
    world(lots=False)
    html = fujiview.help_html()
    assert NO_LOTS_LINE in html and "今回は評価できていません" not in html


def test_help_keeps_the_two_failures_apart(world):
    world(table_rows=[])                     # 富士山の表だけが使えない
    html = fujiview.help_html()
    assert "今回は評価できていません" in html and NO_LOTS_LINE not in html


# ---------------------------------------------------------------- V16・Y7 隔離（項目）
def _break(folder, kind):
    if kind == "壊れたindex":
        (folder / "index.json").write_bytes(b"{\"version\": 1,")
    elif kind == "版違い":
        (folder / "index.json").write_bytes(b"{\"version\": 2, \"cities\": {}, \"chomes\": {}, \"guess\": {}}")
    elif kind == "indexが無い":
        (folder / "index.json").unlink()
    elif kind == "函南町のファイルが壊れた":
        city_file(folder, "函南町").write_bytes(b"plain text")


@pytest.mark.parametrize("kind", ["壊れたindex", "版違い", "indexが無い"])
def test_unusable_lot_table_changes_nothing_else(world, capsys, kind):
    folder = world()
    _break(folder, kind)
    capsys.readouterr()
    assert _all() == {k: _fields(v[3]) for k, v in CASES.items()}
    for case in CSV_VALUES:
        assert _csv(case)[0][1] == ("" if CASES[case][3]["fuji"] is None else str(CASES[case][3]["fuji"])), case
    out = capsys.readouterr().out
    assert len(lot_notices(out)) == 1 and notices(out) == []


def test_one_broken_city_file_only_drops_that_citys_lot_estimates(world, capsys):
    folder = world()
    _break(folder, "函南町のファイルが壊れた")
    capsys.readouterr()
    got = _all()
    for case, (_, machi, _, plain, _, _) in CASES.items():
        assert got[case] == (_fields(plain) if machi == "函南町" else _expected(case)), case
    assert len(lot_notices(capsys.readouterr().out)) == 1


def _swap(mp, name, replacement):
    """fujilot の関数を差し替える。fujiview が名前で取り込んでいても同じ物に差し替える。"""
    original = getattr(fujilot, name)
    mp.setattr(fujilot, name, replacement)
    for attr, value in list(vars(fujiview).items()):
        if value is original:
            mp.setattr(fujiview, attr, replacement)


@pytest.mark.parametrize("name", ["estimate", "load_lots"])
def test_exception_in_fujilot_only_removes_the_estimate(world, monkeypatch, name):
    """V16: 13項目は推定が無い時と同じ。例外は外へ出さない。"""
    world()
    calls = []

    def boom(*args, **kwargs):
        calls.append(1)
        raise RuntimeError("試験の例外")

    _swap(monkeypatch, name, boom)
    assert _all() == {k: _fields(v[3]) for k, v in CASES.items()}
    for case in CSV_VALUES:
        assert _csv(case)[0][1] == ("" if CASES[case][3]["fuji"] is None else str(CASES[case][3]["fuji"])), case
    assert "fujihelp" in fujiview.help_html()
    assert calls, f"fujilot.{name} が呼ばれていない（推定は fujilot が持つ）"


def test_exception_for_one_listing_leaves_the_others(world, monkeypatch):
    world()
    original = fujilot.estimate

    def boom(location, *args, **kwargs):
        if "丹那" in location:
            raise RuntimeError("試験の例外")
        return original(location, *args, **kwargs)

    _swap(monkeypatch, "estimate", boom)
    got = _all()
    for case, value in got.items():
        assert value == (_fields(TANNA) if case == "広い方より高い" else _expected(case)), case


# ---------------------------------------------------------------- 守る物: 巡回の経路
def test_fujilot_uses_the_standard_library_only():
    tree = ast.parse((ROOT / "fujilot.py").read_text(encoding="utf-8"))
    names = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
    names += [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module]
    tops = {name.split(".")[0] for name in names}
    local = {top for top in tops if (ROOT / f"{top}.py").exists()}      # 表を作る側(fuji_table)は含まない
    assert not tops - local - set(sys.stdlib_module_names), tops


# ---------------------------------------------------------------- 巡回を丸ごと（V8・V13・Y7）
# slug → (所在地, 面積, 推定の3項目, fuji, CSV右端)
RUN = {
    "lo": (f"{K}平井1689-55", 1500, (0, 3, "100m"), 95, "番地の周り100m 0〜3"),
    "hi": (f"{K}丹那9", 1500, (60, 80, "100m"), 80, "番地の周り100m 60〜80"),
    "zu": (f"{K}上沢5", 1500, (10, 30, "100m"), 30, "番地の周り100m 10〜30"),
    "pt": (f"{K}間宮7", 1500, (5, 60, "100m"), 60, "番地の周り100m 5〜60"),
    "nn": (f"{K}日守8", 1500, (None, None, None), None, ""),
    "big": (f"{K}平井100", 5000, (80, 100, "200m"), 100, "番地の周り200m 80〜100"),   # watch が面積を渡す
    "ch": ("静岡県富士市今泉１", 1500, (0, 20, "1丁目"), 95, "1丁目なら 0〜20"),
    "no": (f"{K}平井3000", 1500, (None, None, None), 95, ""),
}
FUJI_HEADERS = ["富士山可視度(最小〜最大)", "富士山可視度(最大)", "富士山可視度(中央)",
                "富士山の範囲の細かさ", "富士山の評価の状態", "富士山の推定の範囲"]
TIME = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:[+-]\d{2}:\d{2}|Z)?")


def _run(base, lots=True, broken=None, patch=None):
    base.mkdir()
    out = io.StringIO()
    with pytest.MonkeyPatch.context() as mp:
        folder = install(mp, base, lots=lots)
        if broken:
            _break(folder, broken)
        if patch:
            patch(mp)
        crawl = World(base, mp, [site("s_c", "丙社", tab="camp")])
        camp = [item(slug, v[0], price=500 + i, area=v[1]) for i, (slug, v) in enumerate(RUN.items())]
        with contextlib.redirect_stdout(out):
            result = crawl.run({"s_c": ok(*camp)})
        header, table = result.csv_header, result.csv_rows
        page = re.sub(r"<details class='refbox cond fujihelp'>.*?</details>", "", result.html, flags=re.S)
        found = {
            "rc": result.rc,
            "data": {d["url"].rsplit("/", 1)[1]: d for d in result.data},
            "header": header,
            "csv": {r[header.index("詳細URL")].rsplit("/", 1)[1]: r for r in table},
            "page": TIME.sub("<時刻>", page),
            "saved": {k: TIME.sub("<時刻>", v.decode("utf-8")) for k, v in crawl.saved_bytes().items()},
            "sources": TIME.sub("<時刻>", result.sources_md),
            "lot_notices": lot_notices(out.getvalue()),
        }
    reset()
    return found


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    base = tmp_path_factory.mktemp("f5-run")
    return {"with": _run(base / "with"), "without": _run(base / "without", lots=False)}


def _col(found, slug, header):
    return found["csv"][slug][found["header"].index(header)]


def test_run_passes_area_and_writes_the_estimate(runs):
    found = runs["with"]
    for slug, (_, _, estimate, fuji, _) in RUN.items():
        d = found["data"][slug]
        assert tuple(d[k] for k in PKEYS) == estimate, slug
        assert d["fuji"] == fuji, slug


def test_run_csv_has_the_estimate_as_the_last_column(runs):
    """V13: 右端に1列。今までの列の位置は変えない。zero の食い違いは直した値で出る。"""
    found = runs["with"]
    header = found["header"]
    assert header[19:21] == FUJI_HEADERS[:2] and header[21:23] == ["取得日", "別荘地"]
    assert header[23:] == FUJI_HEADERS[2:]
    for slug, (_, _, _, _, column) in RUN.items():
        assert len(found["csv"][slug]) == len(header)
        assert _col(found, slug, "富士山の推定の範囲") == column, slug
    assert [_col(found, "zu", h) for h in FUJI_HEADERS[:5]] == ["0〜30", "30", "", "大字", "評価済み"]
    assert [_col(found, "hi", h) for h in FUJI_HEADERS[:5]] == ["0〜40", "40", "10", "大字", "評価済み"]
    assert [_col(found, "zu", h) for h in FUJI_HEADERS[:2]] == ["0〜30", "30"]


def test_run_estimate_changes_nothing_but_the_documented_items(runs):
    """守る物: 推定は横に添えるだけ。zero の食い違いの1件を除き、13項目は fuji のほか同じ。巡回と保存は同じ。"""
    with_, without = runs["with"], runs["without"]
    assert (with_["rc"], with_["saved"], with_["sources"]) == (without["rc"], without["saved"], without["sources"])
    for slug, d in with_["data"].items():
        before = without["data"][slug]
        skip = {"fuji", *PKEYS}
        if slug == "zu":
            skip |= {"fuji_st", "fuji_max", "fuji_lo", "fuji_med", "fuji_n60", "fuji_nt"}
        assert {k: v for k, v in d.items() if k not in skip} == {k: v for k, v in before.items() if k not in skip}, slug
        assert before["fuji"] is None or d["fuji"] >= before["fuji"], slug           # Y9: 下がる行は無い
        assert all(before[k] is None for k in PKEYS), slug
        others = [h for h in with_["header"] if "富士山" not in h]
        assert [_col(with_, slug, h) for h in others] == [_col(without, slug, h) for h in others], slug


@pytest.mark.parametrize("broken", ["壊れたindex", "版違い"])
def test_run_with_unusable_lot_table_is_as_without(runs, tmp_path, broken):
    found = _run(tmp_path / "broken-lot-world", broken=broken)
    without = runs["without"]
    for key in ("rc", "data", "header", "csv", "page", "saved", "sources"):
        assert found[key] == without[key], key
    assert len(found["lot_notices"]) == 1, found["lot_notices"]
    assert "broken-lot-world" not in found["page"]


def test_run_with_one_broken_city_file(runs, tmp_path):
    found = _run(tmp_path / "city-broken", broken="函南町のファイルが壊れた")
    without, with_ = runs["without"], runs["with"]
    assert (found["rc"], found["saved"], found["sources"]) == (without["rc"], without["saved"], without["sources"])
    for slug, (location, *_rest) in RUN.items():
        source = with_ if "富士市" in location else without
        assert found["data"][slug] == source["data"][slug], slug
        assert found["csv"][slug] == source["csv"][slug], slug
    assert len(found["lot_notices"]) == 1


def test_run_with_failing_estimate_is_as_without(runs, tmp_path):
    def boom(*args, **kwargs):
        raise RuntimeError("試験の例外")

    found = _run(tmp_path / "raising", patch=lambda mp: _swap(mp, "estimate", boom))
    without = runs["without"]
    for key in ("rc", "data", "header", "csv", "saved", "sources"):
        assert found[key] == without[key], key


# ---------------------------------------------------------------- V8・裁定 V-ホ: 賃貸の面積は土地の面積でないので、番地の推定を付けない
def test_run_gives_rent_listings_no_lot_estimate(tmp_path):
    """同じ番地・同じ面積の更地・キャンプ場土地には付く。賃貸にも丁目の略の推定は付く。"""
    with pytest.MonkeyPatch.context() as mp:
        install(mp, tmp_path)
        crawl = ScreenWorld(tmp_path, mp, [site("s_c", "丙社", tab="camp"), site("s_a", "甲社"),
                                           site("s_r", "丁社", tab="rent", path="chintai")])
        result = crawl.run({
            "s_c": ok(land("cl", f"{K}丹那9", price=600, area=1500)),
            "s_a": ok(land("hl", f"{K}丹那9", price=700, area=1500)),
            "s_r": ok(rent("rl", f"{K}丹那9", price=9, area=1500),
                      rent("rc", "静岡県富士市今泉１", price=10, area=1500))})
        data = {d["url"].rsplit("/", 1)[1]: d for d in result.data}
        header, table = result.csv_header, result.csv_rows
    reset()
    column = {r[header.index("詳細URL")].rsplit("/", 1)[1]: r[header.index("富士山の推定の範囲")] for r in table}
    got = {slug: (tuple(data[slug][k] for k in PKEYS), data[slug]["fuji"], column[slug]) for slug in data}
    lot = ((60, 80, "100m"), 80, "番地の周り100m 60〜80")
    assert got == {"cl": lot, "hl": lot, "rl": ((None, None, None), 40, ""),
                   "rc": ((0, 20, "1丁目"), 95, "1丁目なら 0〜20")}
