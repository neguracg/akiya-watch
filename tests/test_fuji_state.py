# -*- coding: utf-8 -*-
"""富士山可視度 F2: 表の読込・状態・項目・CSVの値・説明（fujiview）の独立試験。FUJI-20261226-HO02

根拠は docs/tasks/20261226_fuji_contract.md の V1〜V7（番号は V の項番）と末尾の裁定 V-イ・V-ロ・P-ホ、
設計§4の状態の表、§7 の X4・X5・X7、
要件 SPEC §14 AKIYA-FUJI-02・03。表は試験が作る物だけを読む（実物の有無で結果は変わらない）。
"""
import re
from pathlib import Path

import pytest

import fujiplace
import fujiview
from fuji_harness import (BUNDLE, CHOU, CITY, KEYS16, OOAZA, chou, city_row, notices, oaza, reset,
                          swap_choose, use_table, write_table)

ROOT = Path(__file__).resolve().parent.parent
UNREADABLE = "評価データを読めない"


def _rows():
    return [
        oaza("函南町", "平井", n=100, na=0, mn=12, med=40, mx=95, n60=20, nt=90),
        oaza("函南町", "丹那", n=100, na=0, mn=60, med=70, mx=80, n60=100, nt=100),
        oaza("函南町", "上沢", n=80, na=0, mn=0, med=0, mx=0, n60=0, nt=0),
        oaza("函南町", "間宮", n=50, na=5, mn=0, med=3, mx=20, n60=0, nt=7),
        oaza("函南町", "日守", n=40, na=7, mn=0, med=0, mx=0, n60=0, nt=0),
        oaza("函南町", "柏谷", n=0, na=1, g=12.5),
        city_row("函南町", n=900, na=13, mn=0, med=25, mx=99, n60=50, nt=500, parts=20),
        chou("富士市", "今泉1丁目", n=10, mn=5, med=33, mx=65, n60=2, nt=10),
        oaza("富士市", "今泉", n=200, mn=0, med=20, mx=75, n60=9, nt=150, parts=2),
        oaza("富士市", "中之郷", n=10, mn=0, med=10, mx=40, n60=0, nt=5),
        oaza("富士市", "中之郷宮町", n=30, mn=2, med=12, mx=30, n60=0, nt=20),
        city_row("富士市", n=500, mn=0, med=18, mx=88, n60=30, nt=300, parts=30),
    ]


@pytest.fixture
def scores(tmp_path, monkeypatch):
    """試験用の表を SCORES_PATH に置く。rows を渡すと差し替える。戻り値は表のパス。"""
    def _use(rows=None, raw=None, version=1):
        path = tmp_path / "fuji_scores.json"
        if raw is not None:
            path.write_bytes(raw)
        else:
            write_table(path, _rows() if rows is None else rows, version)
        use_table(monkeypatch, path)
        return path
    yield _use
    reset()


def _expect(st, fuji=None, lo=None, med=None, n=None, na=None, n60=None, nt=None, g=None,
            name=None, lv="", why=""):
    return {"fuji": fuji, "fuji_max": fuji, "fuji_lo": lo, "fuji_med": med, "fuji_n": n, "fuji_na": na,
            "fuji_n60": n60, "fuji_nt": nt, "fuji_g": g, "fuji_oaza": name, "fuji_lv": lv,
            "fuji_st": st, "fuji_why": why,
            "fuji_p_lo": None, "fuji_p_hi": None, "fuji_p_by": None}   # F5 V8: 番地の表が無い時は3つとも None


# 名前 → (所在地, 市町, embed_fields の16項目, label, csv_fields, csv_extra)
CASES = {
    "ok大字": ("静岡県田方郡函南町平井1689-55", "函南町",
             _expect("ok", 95, 12, 40, 100, 0, 20, 90, 50, "平井", OOAZA),
             "12〜95", ("12〜95", "95"), ("40", OOAZA, "評価済み")),
    "zero大字": ("函南町上沢1", "函南町",
               _expect("zero", 0, 0, 0, 80, 0, 0, 0, 50, "上沢", OOAZA),
               "0", ("0", "0"), ("0", OOAZA, "評価済み")),
    "part大字": ("函南町間宮1", "函南町",
               _expect("part", 20, 0, 3, 50, 5, 0, 7, 50, "間宮", OOAZA),
               "0〜20＋", ("0〜20＋", "20"), ("3", OOAZA, "一部未評価")),
    "評価した所は全部0": ("函南町日守1", "函南町",
                  _expect("none", n=40, na=7, n60=0, nt=0, g=50, name="日守", lv=OOAZA, why="一部未評価"),
                  "不明", ("不明", ""), ("", OOAZA, "不明")),
    "点が無い": ("函南町柏谷1", "函南町",
             _expect("none", n=0, na=1, n60=0, nt=0, g=12.5, name="柏谷", lv=OOAZA, why="評価できた点が無い"),
             "不明", ("不明", ""), ("", OOAZA, "不明")),
    "町丁": ("富士市今泉1丁目", "富士市",
           _expect("ok", 65, 5, 33, 10, 0, 2, 10, 50, "今泉1丁目", CHOU),
           "5〜65", ("5〜65", "65"), ("33", CHOU, "評価済み")),
    "束ね": ("富士市中之郷1234", "富士市",
           _expect("ok", 40, 0, None, 40, 0, 0, 25, 50, "中之郷〜（2地区）", BUNDLE),
           "0〜40", ("0〜40", "40"), ("", BUNDLE, "評価済み")),
    "市町": ("静岡県田方郡函南町", "函南町",
           _expect("part", 99, 0, 25, 900, 13, 50, 500, 50, "函南町", CITY),
           "0〜99＋", ("0〜99＋", "99"), ("25", CITY, "一部未評価")),
    "場所が読めない": ("伊豆高原の山林", "",
                _expect("none", why="場所が読めない"),
                "不明", ("不明", ""), ("", "", "不明")),
    "対象の市町でない": ("神奈川県足柄下郡箱根町仙石原", "箱根町",
                  _expect("none", why="対象の市町でない"),
                  "不明", ("不明", ""), ("", "", "不明")),
    "市町が決まらない": ("函南町・富士市", "函南町",
                  _expect("none", why="市町が決まらない"),
                  "不明", ("不明", ""), ("", "", "不明")),
}


def _text(values):
    """CSVの値。数は文字にする。None は「空文字」でないので通さない。"""
    assert None not in values, f"無い値は空文字（V5）: {values}"
    return tuple(str(v) for v in values)


# ---------------------------------------------------------------- V1 表の読込
def test_table_location_and_version():
    """契約T7・V1: 本番の読み先と版。"""
    reset()
    assert Path(fujiview.SCORES_PATH) == ROOT / "data" / "fujimap" / "fuji_scores.json"
    assert fujiview.SCORES_VERSION == 1


def test_load_scores_builds_index(scores):
    path = scores()
    loaded = fujiview.load_scores(path)
    assert loaded.error == ""
    assert loaded.index["函南町"][OOAZA]["平井"]["max"] == 95
    assert loaded.index["富士市"][CHOU]["今泉1丁目"]["max"] == 65
    assert loaded.index["富士市"][OOAZA]["今泉"]["max"] == 75
    assert loaded.index["函南町"][CITY]["max"] == 99


BROKEN_TABLES = {
    "JSONでない": b"{\"version\": 1, \"rows\": [",
    "文字コードが壊れている": b"\xff\xfe\x00{",
    "版違い": b"{\"version\": 2, \"rows\": [{}]}",
    "版が文字": b"{\"version\": \"1\", \"rows\": [{}]}",
    "版が無い": b"{\"rows\": [{}]}",
    "rowsが並びでない": "{\"version\": 1, \"rows\": {\"函南町\": {}}}".encode(),
    "rowsが無い": b"{\"version\": 1}",
    "rowsが空": b"{\"version\": 1, \"rows\": []}",
    "全体が並び": b"[1, 2]",
}


@pytest.mark.parametrize("kind", ["無い", *BROKEN_TABLES])
def test_broken_table_is_reported_without_raising(scores, tmp_path, capsys, kind):
    """V1: 例外を出さず error に理由、index は空、[fujiview] の行を1回だけ。"""
    path = scores(raw=BROKEN_TABLES.get(kind, b""))
    if kind == "無い":
        path.unlink()
    capsys.readouterr()
    loaded = fujiview.load_scores()
    fujiview.load_scores()
    assert loaded.error and isinstance(loaded.error, str)
    assert not loaded.index
    assert len(notices(capsys.readouterr().out)) == 1
    for location, machi in (("函南町平井1", "函南町"), ("静岡県田方郡函南町", "函南町"),
                            ("伊豆高原の山林", ""), ("神奈川県足柄下郡箱根町仙石原", "箱根町")):   # V-ロ
        assert fujiview.embed_fields(location, machi) == _expect("none", why=UNREADABLE)
        assert _text(fujiview.csv_fields(location, machi)) == ("不明", "")
        assert _text(fujiview.csv_extra(location, machi)) == ("", "", "不明")
    assert notices(capsys.readouterr().out) == []          # 件数分は出さない
    assert "今回は評価できていません" in fujiview.help_html()
    assert tmp_path.name not in fujiview.help_html()


def test_default_path_is_read_once(scores):
    """V1: path 省略時は SCORES_PATH を1回だけ読む。"""
    path = scores()
    first = fujiview.load_scores()
    path.write_text("こわれた", encoding="utf-8")
    again = fujiview.load_scores()
    assert (first.error, again.error) == ("", "")
    assert fujiview.embed_fields("函南町平井1", "函南町")["fuji"] == 95


# ---------------------------------------------------------------- V2 状態（設計§4）
@pytest.mark.parametrize("n,na,mx,state", [
    (10, 0, 50, "ok"), (1, 0, 1, "ok"),          # 1点・1点数でも0にしない
    (10, 0, 0, "zero"),
    (10, 3, 50, "part"), (10, 1, 1, "part"),
    (10, 3, 0, "none"),
    (0, 0, None, "none"), (0, 1, None, "none"),
])
def test_state_of(n, na, mx, state):
    assert fujiview.state_of(n, na, mx) == state


# ---------------------------------------------------------------- V3・V5・V6 項目・文字・CSV（X4）
@pytest.mark.parametrize("case", list(CASES))
def test_embed_label_and_csv_for_each_state(scores, case):
    location, machi, fields, label, main, extra = CASES[case]
    scores()
    got = fujiview.embed_fields(location, machi)
    assert set(got) == set(KEYS16)
    assert got == fields
    assert fujiview.label(got) == label
    assert _text(fujiview.csv_fields(location, machi)) == main
    assert _text(fujiview.csv_extra(location, machi)) == extra


@pytest.mark.parametrize("st,lo,mx,text", [
    ("ok", 0, 95, "0〜95"), ("ok", 78, 78, "78"), ("ok", 1, 1, "1"),
    ("part", 0, 20, "0〜20＋"), ("part", 40, 40, "40＋"),
    ("zero", 0, 0, "0"), ("none", None, None, "不明"),
])
def test_label(st, lo, mx, text):
    assert fujiview.label(_expect(st, mx, lo, None, 5, 0, 0, 0, 50, "平井", OOAZA)) == text


def test_single_high_point_appears_as_max(scores):
    """X5: 範囲の中の1点だけが高い。中央が0でも最大に出る。"""
    scores([oaza("函南町", "平井", n=1000, na=0, mn=0, med=0, mx=92, n60=1, nt=3), city_row("函南町")])
    got = fujiview.embed_fields("函南町平井1", "函南町")
    assert (got["fuji_st"], got["fuji"], got["fuji_max"], got["fuji_n60"]) == ("ok", 92, 92, 1)
    assert fujiview.label(got) == "0〜92"


def test_one_point_of_score_one_is_not_zero(scores):
    """X12の⑨を F2 で: 1点だけが1点なら範囲は 0〜1（zero にしない）。"""
    scores([oaza("函南町", "平井", n=400, na=0, mn=0, med=0, mx=1, n60=0, nt=0), city_row("函南町")])
    got = fujiview.embed_fields("函南町平井1", "函南町")
    assert got["fuji_st"] == "ok" and fujiview.label(got) == "0〜1"


@pytest.mark.parametrize("members,state,mx,na,why", [
    ([("ok", 80), ("empty", None)], "part", 80, 1, ""),
    ([("zero", 0), ("empty", None)], "none", None, 1, "一部未評価"),
    ([("empty", None), ("empty", None)], "none", None, 2, "評価できた点が無い"),
    ([("zero", 0), ("zero", 0)], "zero", 0, 0, ""),
    ([("zero", 0), ("ok", 7)], "ok", 7, 0, ""),
])
def test_bundle_keeps_unevaluated_and_zero(scores, members, state, mx, na, why):
    """X4: 束ねで、未評価が「全部評価した」や0点に化けない。"""
    kinds = {"ok": lambda name, m: oaza("函南町", name, n=10, mx=m),
             "zero": lambda name, m: oaza("函南町", name, n=10, mn=0, med=0, mx=0, n60=0, nt=0),
             "empty": lambda name, m: oaza("函南町", name, n=0, na=1, g=12.5)}
    names = ["中島", "中島1組"]                       # 大字の行「中島」と、その名前で始まる行（P7 の束ね）
    rows = [kinds[k](name, m) for name, (k, m) in zip(names, members)]
    scores([*rows, city_row("函南町")])
    got = fujiview.embed_fields("函南町中島5", "函南町")
    assert (got["fuji_lv"], got["fuji_st"], got["fuji"], got["fuji_na"], got["fuji_why"]) == \
        (BUNDLE, state, mx, na, why)


# ---------------------------------------------------------------- V4 障害の隔離（X7）
DELETE = object()
BROKEN_VALUES = {
    "nが無い": ("n", DELETE), "naが無い": ("na", DELETE), "maxが無い": ("max", DELETE),
    "nが文字": ("n", "百"), "naが文字": ("na", "無し"), "maxが文字": ("max", "高い"),
    "naがnull": ("na", None), "maxがnull（点はある）": ("max", None),
    # 裁定 V-イ: n・na・min・max・n60・nt・g の欠け・数でない・真偽値、med の数でも null でもない物
    "minが無い": ("min", DELETE), "n60が無い": ("n60", DELETE), "ntが無い": ("nt", DELETE),
    "gが無い": ("g", DELETE),
    "nが数の文字": ("n", "100"), "maxが数の文字": ("max", "95"), "minが文字": ("min", "低い"),
    "n60が文字": ("n60", "20"), "ntが文字": ("nt", "90"), "gが文字": ("g", "50"),
    "nが真偽値": ("n", True), "naが真偽値": ("na", False), "minが真偽値": ("min", False),
    "maxが真偽値": ("max", True), "n60が真偽値": ("n60", True), "ntが真偽値": ("nt", False),
    "gが真偽値": ("g", True),
    "nがnull": ("n", None), "n60がnull": ("n60", None), "ntがnull": ("nt", None), "gがnull": ("g", None),
    "minがnull（点はある）": ("min", None),
    "medが文字": ("med", "40"), "medが真偽値": ("med", True),
    "medが無い": ("med", DELETE), "partsが無い": ("parts", DELETE), "partsが文字": ("parts", "1"),
    "partsが真偽値": ("parts", True), "partsがnull": ("parts", None),
}


def _broken(name, field, value, rows=None):
    rows = rows or _rows()
    for r in rows:
        if r["name"] == name and r["kind"] != CITY:
            if value is DELETE:
                del r[field]
            else:
                r[field] = value
    return rows


def _all_fields():
    return {k: fujiview.embed_fields(v[0], v[1]) for k, v in CASES.items()}


@pytest.mark.parametrize("kind", list(BROKEN_VALUES))
def test_one_broken_row_only_affects_that_listing(scores, capsys, kind):
    """V4: その物件だけ「評価データを読めない」。0点にも評価済みにもならず、知らせは1回。"""
    scores(_broken("平井", *BROKEN_VALUES[kind]))
    capsys.readouterr()
    location, machi = CASES["ok大字"][0], CASES["ok大字"][1]
    for _ in range(3):
        got = fujiview.embed_fields(location, machi)
        assert set(got) == set(KEYS16)
        assert (got["fuji_st"], got["fuji_why"], got["fuji"], got["fuji_max"]) == ("none", UNREADABLE, None, None)
        assert fujiview.label(got) == "不明"
        assert _text(fujiview.csv_fields(location, machi)) == ("不明", "")
        assert _text(fujiview.csv_extra(location, machi))[2] == "不明"
    others = {k: v for k, v in _all_fields().items() if k != "ok大字"}
    assert others == {k: CASES[k][2] for k in CASES if k != "ok大字"}
    assert len(notices(capsys.readouterr().out)) == 1
    assert "今回は評価できていません" not in fujiview.help_html()   # V7: 表は読めている


@pytest.mark.parametrize("name,location,machi", [
    ("今泉1丁目", "富士市今泉1丁目", "富士市"),        # 町丁の行が壊れても大字の値で埋めない
    ("中之郷宮町", "富士市中之郷1234", "富士市"),      # 束ねの1行が壊れたら、残りだけで評価済みにしない
])
def test_broken_row_is_not_replaced_by_another_range(scores, name, location, machi):
    scores(_broken(name, "max", "高い"))
    got = fujiview.embed_fields(location, machi)
    assert (got["fuji_st"], got["fuji_why"], got["fuji"]) == ("none", UNREADABLE, None)


def test_null_median_is_a_normal_row(scores, capsys):
    """V-イ: med の null は正常。中央だけが無しになる。"""
    rows = _rows()
    rows[0]["med"] = None                                              # 平井
    scores(rows)
    capsys.readouterr()
    location, machi, fields = CASES["ok大字"][:3]
    got = fujiview.embed_fields(location, machi)
    assert got == {**fields, "fuji_med": None}
    assert fujiview.label(got) == "12〜95"
    assert _text(fujiview.csv_extra(location, machi)) == ("", OOAZA, "評価済み")
    assert notices(capsys.readouterr().out) == []


@pytest.mark.parametrize("field,value", [("n60", DELETE), ("min", None), ("g", "50"),
                                         ("med", DELETE), ("parts", DELETE)])
def test_broken_city_row_only_affects_city_range(scores, field, value):
    """V-イ: 市町の行が壊れたら、市町の範囲になる物件だけ不明。"""
    rows = _rows()
    city = next(r for r in rows if r["kind"] == CITY and r["city"] == "函南町")
    if value is DELETE:
        del city[field]
    else:
        city[field] = value
    scores(rows)
    got = _all_fields()
    assert (got["市町"]["fuji_st"], got["市町"]["fuji_why"], got["市町"]["fuji"]) == ("none", UNREADABLE, None)
    assert {k: v for k, v in got.items() if k != "市町"} == {k: CASES[k][2] for k in CASES if k != "市町"}


@pytest.mark.parametrize("field,value", [("n60", DELETE), ("min", None), ("nt", True), ("med", "12"),
                                         ("med", DELETE), ("parts", "1")])
def test_broken_member_breaks_the_bundle(scores, field, value):
    """V-イ: 束ねの1行が壊れたら、残りの行だけで値を出さない。"""
    rows = _rows()
    member = next(r for r in rows if r["name"] == "中之郷宮町")
    if value is DELETE:
        del member[field]
    else:
        member[field] = value
    scores(rows)
    got = fujiview.embed_fields("富士市中之郷1234", "富士市")
    assert (got["fuji_st"], got["fuji_why"], got["fuji"]) == ("none", UNREADABLE, None)


@pytest.mark.parametrize("field", ["min", "med", "max", "parts"])
def test_missing_key_on_row_without_points_is_broken(scores, field):
    """V-イ: n=0 の行は min・med・max が null で正常。キーそのものが無ければ壊れた行。"""
    rows = _rows()
    del next(r for r in rows if r["name"] == "柏谷")[field]
    scores(rows)
    got = fujiview.embed_fields("函南町柏谷1", "函南町")
    assert (got["fuji_st"], got["fuji_why"], got["fuji"]) == ("none", UNREADABLE, None)


@pytest.mark.parametrize("field", ["kind", "city", "name"])
def test_row_without_identity_is_left_out_and_range_widens(scores, field):
    """V-イ: kind・city・name の欠けた行は索引に入れない。大字の物件は市町の範囲になる。"""
    scores(_broken("平井", field, DELETE))
    got = _all_fields()
    assert got["ok大字"] == CASES["市町"][2]
    assert {k: v for k, v in got.items() if k != "ok大字"} == {k: CASES[k][2] for k in CASES if k != "ok大字"}


@pytest.mark.parametrize("field", ["kind", "city", "name"])
def test_chou_row_without_identity_widens_to_oaza(scores, field):
    scores(_broken("今泉1丁目", field, DELETE))
    assert fujiview.embed_fields("富士市今泉1丁目", "富士市") == \
        _expect("ok", 75, 0, 20, 200, 0, 9, 150, 50, "今泉", OOAZA)


def test_oaza_row_and_missing_head_name_reach_page_fields(scores):
    """T-ワ・P-チ: 大字の行がある細分の名前は大字（中央あり）。行の無い名前は市町（似た名前の町へ狭めない）。"""
    scores([oaza("富士市", "中之郷", n=40, mn=1, med=17, mx=55, n60=0, nt=25),
            chou("富士市", "中之郷宮町", n=30, mx=30), oaza("富士市", "増川新町", n=10, mx=20),
            city_row("富士市", n=500, mn=0, med=18, mx=88, n60=30, nt=300)])
    assert fujiview.embed_fields("富士市中之郷1234", "富士市") == \
        _expect("ok", 55, 1, 17, 40, 0, 0, 25, 50, "中之郷", OOAZA)
    assert fujiview.embed_fields("富士市増川1", "富士市") == \
        _expect("ok", 88, 0, 18, 500, 0, 30, 300, 50, "富士市", CITY)


def test_bundle_range_name_counts_rows(scores):
    """P-ホ: 画面とCSVへ渡る範囲の名前の N は、束ねた大字の行の数（parts の合計ではない）。"""
    scores([oaza("函南町", "中島", parts=2), oaza("函南町", "中島下", parts=3), city_row("函南町")])
    assert fujiview.embed_fields("函南町中島5", "函南町")["fuji_oaza"] == "中島〜（2地区）"


@pytest.mark.parametrize("junk", ["文字", None, 7, [], {}, {"kind": "大字"}])
def test_junk_entry_in_rows_leaves_other_listings(scores, junk):
    """V4: rows に行でない物が混ざっても、例外を外へ出さず、ほかの物件は同じ。"""
    scores([junk, *_rows(), junk])
    assert _all_fields() == {k: v[2] for k, v in CASES.items()}


def test_exception_while_choosing_is_contained(scores, monkeypatch, capsys):
    """V4: 途中の例外は外へ出さず、その物件だけ none。知らせは1回。"""
    scores()
    fujiview.load_scores()
    original = fujiplace.choose
    calls = []

    def choose(index, location, machi):
        calls.append(location)
        if "平井" in location:
            raise RuntimeError("試験の例外")
        return original(index, location, machi)

    swap_choose(monkeypatch, choose)
    capsys.readouterr()
    location, machi = CASES["ok大字"][0], CASES["ok大字"][1]
    for _ in range(2):
        got = fujiview.embed_fields(location, machi)
        assert (got["fuji_st"], got["fuji_why"], got["fuji"]) == ("none", UNREADABLE, None)
        assert _text(fujiview.csv_fields(location, machi)) == ("不明", "")
        assert _text(fujiview.csv_extra(location, machi)) == ("", "", "不明")
    assert calls, "embed_fields が fujiplace.choose を通っていない（所在地の規則は fujiplace が持つ）"
    assert fujiview.embed_fields(*CASES["part大字"][:2]) == CASES["part大字"][2]
    assert len(notices(capsys.readouterr().out)) == 1


def test_help_does_not_raise_when_loading_raises(scores, monkeypatch):
    scores()

    def boom(*a, **k):
        raise RuntimeError("試験の例外")

    monkeypatch.setattr(fujiview, "load_scores", boom)
    assert "fujihelp" in fujiview.help_html()


# ---------------------------------------------------------------- V7 説明
def _help_text():
    return re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", fujiview.help_html()))


@pytest.mark.parametrize("must", [
    r"最大", r"50m", r"不明", r"0点で(は)?(な|ありません)", r"＋", r"町丁", r"大字", r"市町",
    r"正確な位置", r"木", r"建物", r"天気", r"現地", r"点差|点の差|点数の差", r"国土地理院標高タイル",
    r"e-Stat国勢調査2020小地域境界", r"加工", r"(前|旧|古)[のい]?(の)?計算",
    r"並べ替え", r"絞り込み", r"点と点の間|点の間|間は確かめ", r"地形だけ|地形のみ",
])
def test_help_has_required_items(scores, must):
    scores()
    assert re.search(must, _help_text()), f"説明に必須の事が無い: {must}"


def test_help_readable_table_has_no_failure_line(scores):
    scores()
    html = fujiview.help_html()
    assert "<details class='refbox cond fujihelp'>" in html
    assert "今回は評価できていません" not in html
    assert "大字ごとの可視度" not in html and "メッシュ数" not in html   # 旧い意味の説明が残らない
