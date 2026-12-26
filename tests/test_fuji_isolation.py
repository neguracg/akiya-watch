# -*- coding: utf-8 -*-
"""富士山可視度 F2: 巡回を丸ごと通した受渡し・障害の隔離・変えない事の独立試験。FUJI-20261226-HO02

根拠は docs/tasks/20261226_fuji_contract.md の「守る物」・V4・V5、設計§7 の X4・X7・X9、
要件 SPEC §14 AKIYA-FUJI-03。watch.run を丸ごと通す（通信・書き込み先・時計だけを差し替える）。
"""
import ast
import contextlib
import io
import re
import subprocess
import sys
from pathlib import Path

import pytest

import fujiview
from carryover_harness import World, item, ok, site
from fuji_harness import city_row, notices, oaza, reset, swap_choose, use_table, write_table

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_OLD = ROOT / "tests" / "fixtures" / "oaza_scores_sample.json"
BASE_LINES = 5251            # 基点 7ba1398e の watch.py の行数
UNREADABLE = "評価データを読めない"
CSV_FUJI = ["富士山可視度(最小〜最大)", "富士山可視度(最大)", "富士山可視度(中央)",
            "富士山の範囲の細かさ", "富士山の評価の状態", "富士山の推定の範囲"]   # 最後の1列は F5 の V13


def _rows():
    return [
        oaza("函南町", "平井", n=100, na=0, mn=12, med=40, mx=95, n60=20, nt=90),
        oaza("函南町", "丹那", n=100, na=0, mn=60, med=70, mx=80, n60=100, nt=100),
        oaza("函南町", "上沢", n=80, na=0, mn=0, med=0, mx=0, n60=0, nt=0),
        oaza("函南町", "間宮", n=50, na=5, mn=0, med=3, mx=20, n60=0, nt=7),
        oaza("函南町", "日守", n=40, na=7, mn=0, med=0, mx=0, n60=0, nt=0),
        city_row("函南町", n=900, na=13, mn=0, med=25, mx=99, n60=50, nt=500, parts=20),
    ]


def _loc(name):
    return f"静岡県田方郡函南町{name}1"


# slug → (所在地, CSVの5列, (fuji_st, fuji, fuji_lv, fuji_why))
CAMP = {
    "p1": (_loc("平井"), ["12〜95", "95", "40", "大字", "評価済み", ""], ("ok", 95, "大字", "")),
    "p2": (_loc("丹那"), ["60〜80", "80", "70", "大字", "評価済み", ""], ("ok", 80, "大字", "")),
    "p3": (_loc("上沢"), ["0", "0", "0", "大字", "評価済み", ""], ("zero", 0, "大字", "")),
    "p4": (_loc("間宮"), ["0〜20＋", "20", "3", "大字", "一部未評価", ""], ("part", 20, "大字", "")),
    "p5": (_loc("日守"), ["不明", "", "", "大字", "不明", ""], ("none", None, "大字", "一部未評価")),
    "p6": ("静岡県田方郡函南町", ["0〜99＋", "99", "25", "市町", "一部未評価", ""], ("part", 99, "市町", "")),
    "p7": ("伊豆高原の山林", ["不明", "", "", "", "不明", ""], ("none", None, "", "場所が読めない")),
    "p8": ("神奈川県足柄下郡箱根町仙石原", ["不明", "", "", "", "不明", ""], ("none", None, "", "対象の市町でない")),
}
SITES = [site("s_c", "丙社", tab="camp"), site("s_a", "甲社")]

TIME = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:[+-]\d{2}:\d{2}|Z)?")


def _behaviors():
    camp = [item(slug, loc, price=500 + i, area=1500) for i, (slug, (loc, _, _)) in enumerate(CAMP.items())]
    return {"s_c": ok(*camp), "s_a": ok(item("h1", _loc("平井"), price=700, area=500))}


def _unchanged_part(result, world):
    """富士山の欄と説明のほかの、書かれた物すべて。"""
    header, rows = result.csv_header, result.csv_rows
    page = re.sub(r"const DATA=.*?;\n", "", result.html)
    page = re.sub(r"<details class='refbox cond fujihelp'>.*?</details>", "", page, flags=re.S)
    return {
        "rc": result.rc,
        "保存": {k: TIME.sub("<時刻>", v.decode("utf-8")) for k, v in world.saved_bytes().items()},
        "CSV": [[c for h, c in zip(header, r) if "富士山" not in h] for r in [header, *rows]],
        "DATA": [{k: v for k, v in d.items() if not k.startswith("fuji")} for d in result.data],
        "ページ": TIME.sub("<時刻>", page),
        "SOURCES": TIME.sub("<時刻>", result.sources_md),
    }


def _run(base, rows=None, raw=None, missing=False, patch=None):
    """試験用の表で1回巡回する。"""
    base.mkdir()
    path = base / "fuji_scores.json"
    if raw is not None:
        path.write_bytes(raw)
    elif not missing:
        write_table(path, _rows() if rows is None else rows)
    out = io.StringIO()
    with pytest.MonkeyPatch.context() as mp:
        use_table(mp, path)
        if patch:
            patch(mp)
        world = World(base, mp, SITES)
        with contextlib.redirect_stdout(out):
            result = world.run(_behaviors())
        found = {
            "same": _unchanged_part(result, world),
            "data": {d["url"].rsplit("/", 1)[1]: d for d in result.data},
            "csv": {r[result.csv_header.index("詳細URL")].rsplit("/", 1)[1]: r for r in result.csv_rows},
            "header": result.csv_header,
            "html": result.html,
            "saved": b"".join(world.saved_bytes().values()).decode("utf-8"),
            "notices": notices(out.getvalue()),
        }
    reset()
    return found


@pytest.fixture(scope="module")
def normal(tmp_path_factory):
    return _run(tmp_path_factory.mktemp("fuji") / "normal")


def _fuji_cols(found, slug):
    return [found["csv"][slug][found["header"].index(h)] for h in CSV_FUJI]


def _state(found, slug):
    d = found["data"][slug]
    return d["fuji_st"], d["fuji"], d["fuji_lv"], d["fuji_why"]


def _failure_line(found):
    block = re.search(r"<details class='refbox cond fujihelp'>.*?</details>", found["html"], re.S)
    assert block, "説明の欄が無い"
    return "今回は評価できていません" in block.group(0)


# ---------------------------------------------------------------- X4 埋め込みと CSV（V5）
def test_states_reach_page_data_and_csv(normal):
    """X4: 4つの状態が DATA と CSV でつぶれない。表が正常なら知らせは無い。"""
    for slug, (_, csv_values, state) in CAMP.items():
        assert _state(normal, slug) == state, slug
        assert _fuji_cols(normal, slug) == csv_values, slug
    assert _state(normal, "h1") == ("ok", 95, "大字", "")          # ほかの種別の掲載にも同じ項目
    assert normal["notices"] == []
    assert not _failure_line(normal)


def test_csv_header_places(normal):
    """V5: 今の2列の位置は変えず、右端に3列。F5 V13 でさらに右端に1列。"""
    header = normal["header"]
    assert header[19:21] == CSV_FUJI[:2]
    assert header[21:23] == ["取得日", "別荘地"]
    assert header[23:] == CSV_FUJI[2:]


def test_scores_are_not_saved_to_snapshots(normal):
    """設計§4: 評価は保存記録に書かない（ページを作る時に引く）。"""
    assert "fuji" not in normal["saved"]


# ---------------------------------------------------------------- X7 表が使えない時
TABLES = {
    "表が無い": {"missing": True},
    "壊れたJSON": {"raw": b"{\"version\": 1, \"rows\": ["},
    "版違い": {"raw": b"{\"version\": 2, \"rows\": [{}]}"},
    "rowsが空": {"raw": b"{\"version\": 1, \"rows\": []}"},
}


@pytest.mark.parametrize("kind", list(TABLES))
def test_unusable_table_changes_only_fuji(normal, tmp_path, kind):
    """X7: 巡回・保存・ページ・CSVのほかの列・終了値が同じ。知らせは1回。"""
    base = tmp_path / "broken-world"
    found = _run(base, **TABLES[kind])
    assert found["same"] == normal["same"]
    for slug in found["data"]:
        assert _state(found, slug)[:2] == ("none", None), slug
        assert _fuji_cols(found, slug) == ["不明", "", "", "", "不明", ""], slug
    for slug in found["data"]:                                      # V-ロ: 場所が読めない物件も同じ理由
        assert _state(found, slug)[3] == UNREADABLE, slug
    assert len(found["notices"]) == 1, found["notices"]
    assert _failure_line(found)
    assert "broken-world" not in found["html"]                    # 端末の絶対パスを画面へ出さない


@pytest.mark.parametrize("value", ["高い", None])
def test_one_broken_row_in_a_run(normal, tmp_path, value):
    """X7: 1件の行だけ型が違う。その行の物件だけ不明になる。"""
    rows = _rows()
    rows[1]["max"] = value                                          # 丹那
    found = _run(tmp_path / "broken-row", rows=rows)
    assert found["same"] == normal["same"]
    assert _state(found, "p2") == ("none", None, _state(found, "p2")[2], UNREADABLE)
    assert _fuji_cols(found, "p2")[:2] == ["不明", ""]
    for slug in found["data"]:
        if slug != "p2":
            assert found["data"][slug] == normal["data"][slug], slug
            assert _fuji_cols(found, slug) == _fuji_cols(normal, slug), slug
    assert len(found["notices"]) == 1, found["notices"]
    assert not _failure_line(found)


def test_exception_during_matching_in_a_run(normal, tmp_path):
    """X7: 照合の途中の例外（全件）でも、富士山の欄のほかは同じ。知らせは件数分出さない。"""
    calls = []

    def boom(*args, **kwargs):
        calls.append(1)
        raise RuntimeError("試験の例外")

    found = _run(tmp_path / "raising", patch=lambda mp: swap_choose(mp, boom))
    assert calls, "巡回が fujiplace.choose を通っていない"
    assert found["same"] == normal["same"]
    for slug in found["data"]:
        assert _state(found, slug)[:2] == ("none", None), slug
        assert _state(found, slug)[3] == UNREADABLE, slug
    assert len(found["notices"]) == 1, found["notices"]


# ---------------------------------------------------------------- X9 変えない事
def test_watch_py_does_not_grow():
    assert len((ROOT / "watch.py").read_text(encoding="utf-8").splitlines()) <= BASE_LINES


def _local_imports():
    """watch・fujiview・fujiplace から辿れる、このリポジトリのモジュールの import 先。"""
    todo, seen, found = ["watch", "fujiview", "fujiplace"], set(), {}
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        for node in ast.walk(ast.parse((ROOT / f"{name}.py").read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for imported in names:
                top = imported.split(".")[0]
                found.setdefault(top, set()).add(name)
                if (ROOT / f"{top}.py").exists():
                    todo.append(top)
    return found


def test_crawl_path_does_not_import_table_builder_or_numpy():
    banned = {"fuji_table", "numpy", "shapely", "shapefile"}
    assert not banned & set(_local_imports())
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    assert not [w for w in ("numpy", "shapely", "shapefile", "pyshp") if w in requirements]


def test_fuji_calls_do_not_load_banned_modules():
    """動かした時にも読み込まない（関数の中の import を含む）。"""
    code = (
        "import sys, watch, fujiview, fujiplace\n"
        "args = ('静岡県田方郡函南町平井1', '函南町')\n"
        "fujiview.embed_fields(*args); fujiview.csv_fields(*args); fujiview.help_html()\n"
        "getattr(fujiview, 'csv_extra', lambda *a: None)(*args)\n"
        "bad = sorted({m.split('.')[0] for m in sys.modules} & {'fuji_table','numpy','shapely','shapefile'})\n"
        "sys.stderr.write('BAD=' + ','.join(bad))\n"
    )
    done = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=ROOT, capture_output=True,
                          encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr[-1500:]
    assert done.stderr.rsplit("BAD=", 1)[1] == ""


@pytest.fixture
def fresh():
    reset()
    yield
    reset()


def test_load_table_behaves_as_before(fresh, tmp_path, capsys):
    assert fujiview.DEFAULT_TABLE_PATH == ROOT / "data" / "fujimap" / "oaza_scores.json"
    loaded = fujiview.load_table(path=FIXTURE_OLD)
    assert loaded["函南町"]["平井"]["p90"] == 80
    assert fujiview.load_table() is loaded                     # 明示の読込が以後の覚えになる
    assert fujiview.load_table(path=tmp_path / "none.json") == {}
    assert len(notices(capsys.readouterr().out)) == 1
    partial_table = tmp_path / "partial.json"
    partial_table.write_text('{"rows":[{"city":"","oaza":"x"},{"city":"函南町","oaza":""},'
                             '{"city":"函南町","oaza":"平井"}]}', encoding="utf-8")
    assert fujiview.load_table(path=partial_table) == {"函南町": {"平井": {"city": "函南町", "oaza": "平井"}}}


def test_load_scores_does_not_touch_load_table(fresh, tmp_path, monkeypatch):
    old = fujiview.load_table(path=FIXTURE_OLD)
    path = write_table(tmp_path / "fuji_scores.json", _rows())
    monkeypatch.setattr(fujiview, "SCORES_PATH", path, raising=False)
    fujiview.load_scores(path)
    fujiview.embed_fields(_loc("平井"), "函南町")
    assert fujiview.load_table() is old


@pytest.mark.parametrize("name,text,hit", [
    ("神山", "神山123", True), ("神山", "神山平", False), ("深沢", "深沢字二子", True),
    ("神山", "神山平と神山5", True), ("神山", "御殿場", False), ("平井", "平井ニュータウン", True),
])
def test_oaza_hit_is_unchanged(name, text, hit):
    assert fujiview.oaza_hit(name, text) is hit


@pytest.mark.parametrize("text,head", [
    ("中之郷1234", "中之郷"), ("中之郷１", "中之郷"), ("仁科-1", "仁科"), ("井ノ口字上", "井ノ口"),
    ("富士ヶ嶺（南）", "富士ヶ嶺"), ("リゾート平井", "リゾ"), ("平井駅", "平井駅"),
])
def test_head_cut_is_unchanged(text, head):
    assert fujiview._HEAD_CUT_RE.split(text, 1)[0] == head
