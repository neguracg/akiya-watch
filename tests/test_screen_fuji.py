# -*- coding: utf-8 -*-
"""富士山可視度 F3: キャンプ場土地タブの富士山の列の画面の独立試験。FUJI-20261226-HO02

根拠は docs/tasks/20261226_fuji_contract.md の S1〜S8（番号は S の項番）と V6、設計§4の絞り込みの表、
§7 の X4・X5・X8・X9、要件 SPEC §14 AKIYA-FUJI-02・03。
watch.run が書いた報告の script を node で動かし、小窓の操作と画面の表だけを見る。CSSの置き方は対象外。
"""
import json
import re

import pytest

from carryover_harness import item, ok, site
from fuji_harness import (KEYS13, NEW7, chou, city_row, oaza, reset, use_table, write_table)
from fuji_screen_harness import browse
from screen_harness import CAMP, FAV, HIDDEN, IE, NODE, RENT, SARACHI, ScreenWorld, plain_marks, stored

pytestmark = pytest.mark.skipif(NODE is None, reason="node が無いので画面側の試験は省略")

HEAT = {"#1a7d36", "#66bb6a", "#ffe082", "#ffb74d", "#ef9a9a"}
NASTY = re.compile(r"null|undefined|NaN|None|\[object")
K = "静岡県田方郡函南町"


def _rows():
    return [
        oaza("函南町", "平井", mn=0, med=40, mx=95),
        oaza("函南町", "丹那", mn=10, med=30, mx=60),
        oaza("函南町", "桑原", mn=2, med=20, mx=59),
        oaza("函南町", "塚本", mn=0, med=0, mx=61),
        oaza("函南町", "上沢", mn=0, med=0, mx=0, n60=0, nt=0),
        oaza("函南町", "間宮", na=5, mn=0, med=3, mx=20, n60=0),
        oaza("函南町", "仁田", na=1, mn=5, med=30, mx=60),
        oaza("函南町", "肥田", na=3, mn=1, med=44, mx=80),
        oaza("函南町", "大竹", na=2, mn=0, med=0, mx=5, n60=0, nt=0),
        oaza("函南町", "大土肥", mn=78, med=78, mx=78, nt=0),
        oaza("函南町", "軽井沢", n=1000, mn=0, med=0, mx=92, n60=1, nt=3),
        oaza("函南町", "日守", n=40, na=7, mn=0, med=0, mx=0, n60=0, nt=0),
        oaza("函南町", "柏谷", n=0, na=1, g=12.5),
        city_row("函南町", n=900, mn=0, med=25, mx=95, n60=50, nt=500),
        oaza("富士市", "中之郷かぎあな", n=10, mn=0, med=10, mx=40, n60=0, nt=5),
        oaza("富士市", "中之郷宮町", n=30, mn=2, med=12, mx=30, n60=0, nt=20),
        chou("富士市", "今泉1丁目", n=10, mn=5, med=33, mx=65, n60=2, nt=10),
    ]


# id → (所在地, セルの1段目, 2段目, 並べ替え・絞り込みの値, 色)
LISTINGS = {
    "a95": (f"{K}平井1", "0〜95", "中央40・大字", 95, "#1a7d36"),
    "a60": (f"{K}丹那1", "10〜60", "中央30・大字", 60, "#66bb6a"),
    "a59": (f"{K}桑原1", "2〜59", "中央20・大字", 59, "#ffe082"),
    "a61": (f"{K}塚本1", "0〜61", "中央0・大字", 61, "#66bb6a"),
    "z0": (f"{K}上沢1", "0", "見えない（推定）・大字", 0, "#ef9a9a"),
    "p20": (f"{K}間宮1", "0〜20＋", "一部未評価・大字", 20, "#ffb74d"),
    "p60": (f"{K}仁田1", "5〜60＋", "一部未評価・大字", 60, "#66bb6a"),
    "p80": (f"{K}肥田1", "1〜80＋", "一部未評価・大字", 80, "#1a7d36"),
    "p5": (f"{K}大竹1", "0〜5＋", "一部未評価・大字・山頂は隠れる", 5, "#ef9a9a"),
    "s78": (f"{K}大土肥1", "78", "中央78・大字・山頂は隠れる", 78, "#66bb6a"),
    "x92": (f"{K}軽井沢1", "0〜92", "中央0・大字", 92, "#1a7d36"),
    "nz": (f"{K}日守1", "不明", "一部未評価", None, None),
    "np": (f"{K}柏谷1", "不明", "評価できた点が無い", None, None),
    "city": (K, "0〜95", "中央25・市町", 95, None),      # 市町は薄い色（S6）。色の値は別に確かめる
    "nc": ("神奈川県足柄下郡箱根町仙石原", "不明", "対象の市町でない", None, None),
    "nm": ("伊豆高原の山林", "不明", "場所が読めない", None, None),
    "bd": ("静岡県富士市中之郷1234", "0〜40", "大字（束ね）", 40, "#ffe082"),
    "ch": ("静岡県富士市今泉1丁目", "5〜65", "中央33・町丁", 65, "#66bb6a"),
    "h1": (f"{K}丹那2", "10〜60", "中央30・大字", 60, "#66bb6a"),   # 更地の収集先の大きい土地も対象
}
ALL = set(LISTINGS)
NONE = {"nz", "np", "nc", "nm"}
PART = {"p20", "p60", "p80", "p5"}
HOME_SITE = {"h1"}


def _world(tmp_path_factory, name, rows, camp, home):
    base = tmp_path_factory.mktemp(name)
    with pytest.MonkeyPatch.context() as mp:
        use_table(mp, write_table(base / "fuji_scores.json", rows))
        world = ScreenWorld(base, mp, [site("s_c", "丙社", tab="camp"), site("s_a", "甲社")])
        result = world.run({"s_c": ok(*camp), "s_a": ok(*home)})
        result.html
        urls = {slug: world.url("s_c", slug) for slug in [c["slug"] for c in camp]}
        urls.update({h["slug"]: world.url("s_a", h["slug"]) for h in home})
    reset()
    return result, urls


def _items():
    camp, home = [], []
    for i, (slug, spec) in enumerate(LISTINGS.items()):
        target, area = (home, 1200) if slug in HOME_SITE else (camp, 1500)
        target.append(item(slug, spec[0], price=100 + i * 10, area=area))
    return camp, home


@pytest.fixture(scope="module")
def main_report(tmp_path_factory):
    camp, home = _items()
    home.append(item("small", f"{K}平井8", price=900, area=300))   # 更地の欄だけに出る
    return _world(tmp_path_factory, "screen", _rows(), camp, home)


@pytest.fixture(scope="module")
def gone_report(tmp_path_factory):
    """main_report の掲載が全部消えた後の報告。"""
    return _world(tmp_path_factory, "gone", _rows(),
                  [item("other", f"{K}平井5", price=3000, area=1500)], [])


def _ids(page, urls, table="main"):
    back = {u: k for k, u in urls.items()}
    return [back[u] for u in page.urls(table)]


def _plain(text):
    return re.sub(r"&#1[03];|\s", "", text)


# ---------------------------------------------------------------- S1 セル・S6 色
def test_cells_show_two_lines_for_each_state(main_report):
    result, urls = main_report
    page = browse(result)[0]
    assert set(_ids(page, urls)) == ALL
    for slug, (_, first, second, _, _) in LISTINGS.items():
        for table in ("main", "new"):
            cell = page.cell(urls[slug], table)
            assert (cell["fujiv"], cell["fujis"]) == (first, second), f"{table} {slug}"


def test_color_follows_max_and_city_is_paler(main_report):
    result, urls = main_report
    page = browse(result)[0]
    for slug, (_, _, _, value, color) in LISTINGS.items():
        cell = page.cell(urls[slug])
        if value is None:
            assert cell["bg"] not in HEAT, f"不明に色が付いた: {slug} {cell['bg']}"
        elif color:
            assert cell["bg"] == color, f"{slug}: {cell['bg']}"
    assert page.cell(urls["city"])["look"] != page.cell(urls["a95"])["look"], "市町が大字と同じ濃さ"


def test_hidden_and_favorite_tables_show_the_same_cell(main_report):
    result, urls = main_report
    pages = browse(result, ("press", "main", urls["p20"], "非表示"), ("press", "main", urls["nz"], "★"))
    for slug, table in (("p20", "hidden"), ("nz", "fav")):
        cell = pages[-1].cell(urls[slug], table)
        assert (cell["fujiv"], cell["fujis"]) == LISTINGS[slug][1:3]


# ---------------------------------------------------------------- S4 並べ替え
def test_sort_by_max_keeps_unknown_last(main_report):
    result, urls = main_report
    pages = browse(result, ("sort", "富士山", "昇順"), ("sort", "富士山", "降順"))
    values = [0, 5, 20, 40, 59, 60, 60, 60, 61, 65, 78, 80, 92, 95, 95]
    for page, expected in ((pages[1], values), (pages[2], values[::-1])):
        got = [LISTINGS[s][3] for s in _ids(page, urls)]
        assert got == expected + [None] * len(NONE)


# ---------------------------------------------------------------- S5 絞り込み（X8 の全部のます）
MATRIX = [   # (下限, 上限, 「評価できていない所がある物件も出す」, 残る物件)
    ("60", "", True, {"a95", "a60", "a61", "s78", "x92", "city", "ch", "h1"} | PART | NONE),
    ("60", "", False, {"a95", "a60", "a61", "s78", "x92", "city", "ch", "h1", "p60", "p80"}),
    ("", "60", True, {"a60", "a59", "z0", "bd", "h1"} | PART | NONE),
    ("", "60", False, {"a60", "a59", "z0", "bd", "h1", "p20", "p60", "p5"}),
    ("20", "60", True, {"a60", "a59", "bd", "h1"} | PART | NONE),
    ("20", "60", False, {"a60", "a59", "bd", "h1", "p20", "p60"}),
    ("", "", True, ALL),
    ("", "", False, ALL - NONE),
    ("61", "", False, {"a95", "a61", "s78", "x92", "city", "ch", "p80"}),   # 境界の1つ上
    ("", "59", False, {"a59", "z0", "bd", "p20", "p5"}),                  # 境界の1つ下
    ("", "0", True, {"z0"} | PART | NONE),
    ("", "0", False, {"z0"}),
    ("0", "", False, ALL - NONE),
    ("90", "", False, {"a95", "x92", "city"}),                           # X5 1点だけ高い物件が残る
]


def test_filter_matrix(main_report):
    result, urls = main_report
    pages = browse(result, *[("apply", lo, hi, unk) for lo, hi, unk, _ in MATRIX])
    for page, (lo, hi, unk, expected) in zip(pages[1:], MATRIX):
        label = f"下限{lo!r} 上限{hi!r} 評価できていない所も出す={unk}"
        assert set(_ids(page, urls)) == expected, label
        assert set(_ids(page, urls, "new")) == expected, f"新着の欄 {label}"


def test_popup_remembers_applied_condition_and_clear_resets(main_report):
    result, urls = main_report
    steps = [("popup",),
             ("apply", "60", "", None), ("popup",),        # 触らずに適用＝オン
             ("apply", "60", "", False), ("popup",),
             ("apply", "", "", False), ("popup",),
             ("clear",), ("popup",),
             ("apply", "", "", False), ("reset",), ("tab", CAMP), ("popup",)]   # リセットは更地の欄へ戻る
    pages = browse(result, *steps)
    assert pages[1]["popup"] == {"fmin": "", "fmax": "", "unk": True}
    assert pages[3]["popup"] == {"fmin": "60", "fmax": "", "unk": True}
    assert pages[5]["popup"] == {"fmin": "60", "fmax": "", "unk": False}
    assert pages[7]["popup"] == {"fmin": "", "fmax": "", "unk": False}
    assert set(_ids(pages[7], urls)) == ALL - NONE                      # 両方空でオフは残る
    assert set(_ids(pages[8], urls)) == ALL
    assert pages[9]["popup"] == {"fmin": "", "fmax": "", "unk": True}
    assert set(_ids(pages[12], urls)) == ALL                            # 条件をリセット
    assert pages[13]["popup"]["unk"] is True


def test_condition_stays_in_camp_tab_only(main_report):
    result, urls = main_report
    before = browse(result, tab=SARACHI)[0]
    pages = browse(result, ("apply", "90", "", False), ("tab", SARACHI), ("tab", CAMP), ("popup",))
    assert pages[2].urls() == before.urls()
    assert set(_ids(pages[3], urls)) == {"a95", "x92", "city"}
    assert pages[4]["popup"] == {"fmin": "90", "fmax": "", "unk": False}


def test_fuji_passes_treats_missing_unk_as_on(main_report):
    """S5: 判定は fujiPasses(cf, d)。cf に unk が無ければオンと同じ。"""
    result, urls = main_report
    cases = [("p20", {}, True), ("nz", {}, True), ("a59", {}, False), ("a60", {}, True),
             ("p20", {"unk": False}, False), ("nz", {"unk": False}, False), ("p80", {"unk": False}, True),
             ("nz", {"unk": True}, True)]
    steps = [("passes", {"t": "range", "min": 60, "max": None, **extra}, urls[slug])
             for slug, extra, _ in cases]
    pages = browse(result, *steps)
    assert [p["passes"] for p in pages[1:]] == [want for _, _, want in cases]


def test_other_columns_have_no_unknown_box_and_work_as_before(main_report):
    result, urls = main_report
    pages = browse(result, ("hasUnk", "坪単価"), ("hasUnk", "市町"), ("hasUnk", "富士山"),
                   ("range", "坪単価", "", "0"), ("range", "坪単価", "", ""))
    assert [pages[1]["hasUnk"], pages[2]["hasUnk"], pages[3]["hasUnk"]] == [False, False, True]
    assert "評価できていない所がある物件も出す" in pages[3]["popText"]
    assert pages[4].urls() == []                              # 範囲の列は条件に合わない行を残さない
    assert set(_ids(pages[5], urls)) == ALL                   # 両方空なら条件を消す


# ---------------------------------------------------------------- S2 説明の開閉
def _open(page, urls, slug, table="main"):
    return len(page.cell(urls[slug], table)["tips"])


def test_tip_opens_and_closes(main_report):
    result, urls = main_report
    a, b = urls["a95"], urls["a60"]
    pages = browse(result, ("hit", "main", a), ("hit", "main", a), ("hit", "main", a), ("outside",),
                   ("hit", "main", a), ("hit", "main", b), ("outside",), ("hit", "new", a))
    assert [_open(p, urls, "a95") for p in pages[:8]] == [0, 1, 0, 1, 0, 1, 0, 0]
    assert [_open(p, urls, "a60") for p in pages[:8]] == [0, 0, 0, 0, 0, 0, 1, 0]
    assert _open(pages[9], urls, "a95", "new") == 1
    shown = _plain(pages[1].cell(a)["tips"][0])
    assert shown in [_plain(t) for t in pages[0].cell(a)["titles"]], "title が説明と同じ文でない"


def test_tip_does_not_move_row_mark(main_report):
    result, urls = main_report
    a, b = urls["a95"], urls["a60"]
    pages = browse(result, ("hit", "main", b), ("hitLoc", "main", a), ("hit", "main", a),
                   ("hitTip", "main", a), ("hit", "main", a), ("hit", "main", b))
    assert pages[1].cell(b)["marked"] is False                 # 説明を押しても印が付かない
    assert pages[2].cell(a)["marked"] is True                  # 対照: ほかの欄を押すと付く
    for page in pages[3:]:
        assert page.cell(a)["marked"] is True
        assert page.cell(b)["marked"] is False


# ---------------------------------------------------------------- S2 説明の中身
TIP_ROWS = [
    oaza("函南町", "平井", n=800, na=37, mn=3, med=17, mx=94, n60=1, nt=400),
    oaza("函南町", "丹那", n=800, mn=3, med=70, mx=94, n60=799, nt=1),
    oaza("函南町", "桑原", n=800, mn=61, med=70, mx=94, n60=800, nt=799),
    oaza("函南町", "上沢", n=321, mn=0, med=0, mx=0, n60=0, nt=0, g=12.5),
    oaza("函南町", "塚本", n=88, mn=0, med=0, mx=0, n60=0, nt=0, g=50),
    oaza("函南町", "日守", n=44, na=7, mn=0, med=0, mx=0, n60=0, nt=0),
    city_row("函南町", n=900, mn=0, med=25, mx=95, n60=50, nt=500),
    oaza("富士市", "中之郷かぎあな", n=10, mn=0, med=10, mx=40, n60=0, nt=5),
    oaza("富士市", "中之郷宮町", n=30, mn=2, med=12, mx=30, n60=0, nt=20),
]
TIP_LOCS = {"few": f"{K}平井1", "most": f"{K}丹那1", "all": f"{K}桑原1", "zero": f"{K}上沢1",
            "zero50": f"{K}塚本1", "allzero": f"{K}日守1", "town": K, "bundle": "静岡県富士市中之郷1",
            "lost": "伊豆高原の山林"}


@pytest.fixture(scope="module")
def tips(tmp_path_factory):
    camp = [item(slug, loc, price=100 + i, area=1500) for i, (slug, loc) in enumerate(TIP_LOCS.items())]
    result, urls = _world(tmp_path_factory, "tips", TIP_ROWS, camp, [])
    pages = browse(result, *[("hit", "main", urls[s]) for s in TIP_LOCS])
    out = {}
    for page, slug in zip(pages[1:], TIP_LOCS):
        found = page.cell(urls[slug])["tips"]
        assert len(found) == 1, f"{slug} の説明が {len(found)} 個"
        assert _plain(found[0]) in [_plain(t) for t in page.cell(urls[slug])["titles"]], slug
        out[slug] = _plain(found[0])
    return out


def _number(text, value):
    return re.search(rf"(?<![\d.]){value}(?![\d.%])", text)


def test_tip_has_range_values_and_counts(tips):
    text = tips["few"]
    assert "平井" in text and "大字" in text
    for value in (3, 17, 94, 800, 37):
        assert _number(text, value), f"{value} が説明に無い: {text}"


@pytest.mark.parametrize("slug,has,has_not", [
    ("few", ["1%未満", "50%"], [r"(?<![\d.])0%", r"(?<!\d)100%"]),
    ("most", ["99%以上", "1%未満"], [r"(?<![\d.])0%", r"(?<!\d)100%"]),
    ("all", ["100%", "99%以上"], [r"(?<![\d.])0%"]),
])
def test_tip_never_rounds_share_to_none_or_all(tips, slug, has, has_not):
    for piece in has:
        assert piece in tips[slug], f"{piece} が無い: {tips[slug]}"
    for pattern in has_not:
        assert not re.search(pattern, tips[slug]), f"{pattern}: {tips[slug]}"


@pytest.mark.parametrize("slug,sentence", [
    ("zero", "12.5mおきの321点のどこからも、地形に隠れて見えないという計算です。点の間は確かめていません"),
    ("zero50", "50mおきの88点のどこからも、地形に隠れて見えないという計算です。点の間は確かめていません"),
    ("allzero", "評価した44点は見えません。残り7点は評価できていません"),
])
def test_tip_states_zero_and_partial_zero(tips, slug, sentence):
    assert sentence in tips[slug], tips[slug]


def test_tip_writes_only_what_exists(tips):
    assert "函南町" in tips["town"] and "市町" in tips["town"]
    assert "大字（束ね）" in tips["bundle"] and "中之郷〜（2地区）" in tips["bundle"]
    assert "中央" not in tips["bundle"]
    assert "場所が読めない" in tips["lost"] and "%" not in tips["lost"]
    for slug, text in tips.items():
        assert not NASTY.search(text), f"{slug}: {text}"


# ---------------------------------------------------------------- S7 ★の保存（X4）・X9 の大きさ
@pytest.fixture(scope="module")
def starred(main_report):
    result, urls = main_report
    return browse(result, *[("press", "main", urls[s], "★") for s in LISTINGS])[-1]


def _snaps(page):
    return {e["bdk"]: e["snap"] for e in json.loads(page["storage"][FAV])}


def test_favorite_snapshot_keeps_all_fuji_fields(main_report, starred):
    result, _ = main_report
    data = {d["dk"]: d for d in result.data}
    snaps = _snaps(starred)
    assert len(snaps) == len(LISTINGS)
    for key, snap in snaps.items():
        for field in KEYS13:
            assert field in snap, f"保存に {field} が無い"
            assert snap[field] == data[key][field], field


def test_favorite_snapshot_grows_little(starred):
    """X9: 足す7項目は1件あたり約100バイト（同期の上限256KB）。200バイトを超えたら落とす。"""
    for snap in _snaps(starred).values():
        size = lambda o: len(json.dumps(o, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        assert size(snap) - size({k: v for k, v in snap.items() if k not in NEW7}) <= 200


def test_states_survive_after_listing_disappears(main_report, gone_report, starred):
    """X4: 掲載が消えた後の★の欄でも、4つの状態・2段・説明の文が同じ。"""
    _, urls = main_report
    result, _ = gone_report
    page = browse(result, storage={FAV: starred["storage"][FAV]})[0]
    for slug, (_, first, second, _, color) in LISTINGS.items():
        now, then = page.cell(urls[slug], "fav"), starred.cell(urls[slug], "fav")
        assert (now["fujiv"], now["fujis"]) == (first, second), slug
        assert [_plain(t) for t in now["titles"]] == [_plain(t) for t in then["titles"]], slug
        assert now["bg"] == then["bg"], slug


def test_tip_works_on_disappeared_listing(main_report, gone_report, starred):
    _, urls = main_report
    result, _ = gone_report
    pages = browse(result, ("hit", "fav", urls["p5"]), storage={FAV: starred["storage"][FAV]})
    shown = pages[1].cell(urls["p5"], "fav")["tips"]
    assert len(shown) == 1 and "大竹" in shown[0]


# ---------------------------------------------------------------- S3 旧い保存
def _old_entry(slug, loc, price, fuji):
    values = (5, 40, 95, 123, "平井") if fuji is not None else (None,) * 5
    snap = {"url": f"https://old.example/{slug}", "dk": f"old|{slug}", "loc": loc, "price": price,
            "area": 1500, "tsubo": 1, "shubetsu": "更地", "machi": "函南町", "site": "丙社", "tab": "camp",
            "first_seen": "2026-12-01", "rb": "不明", "rbreason": "", "interests": [], "cautions": [],
            "fuji": fuji, **dict(zip(("fuji_lo", "fuji_med", "fuji_max", "fuji_n", "fuji_oaza"), values))}
    return {"bdk": f"old|{slug}", "snap": snap}


OLD = [_old_entry("old1", f"{K}平井90", 111, 80), _old_entry("old2", f"{K}平井91", 112, None)]
OLD_URLS = [e["snap"]["url"] for e in OLD]


def test_old_snapshot_is_shown_as_unknown(main_report):
    result, _ = main_report
    pages = browse(result, ("hit", "fav", OLD_URLS[0]), storage=stored(**{FAV: OLD}))
    for url in OLD_URLS:
        cell = pages[0].cell(url, "fav")
        assert (cell["fujiv"], cell["fujis"]) == ("不明", "旧い計算")
        assert cell["bg"] not in HEAT
    cell = pages[1].cell(OLD_URLS[0], "fav")
    assert len(cell["tips"]) == 1 and "旧い計算" in cell["tips"][0]
    for text in [cell["tips"][0], *cell["titles"]]:
        for number in (95, 40, 80, 123):
            assert not _number(text, number), f"旧い数字 {number} が説明に出る: {text}"


def test_old_snapshot_sorts_as_unknown(main_report):
    result, urls = main_report
    marks = OLD + plain_marks(*[next(d["dk"] for d in result.data if d["url"] == urls[s])
                                for s in ("z0", "a60")])
    pages = browse(result, ("sort", "富士山", "昇順"), ("sort", "富士山", "降順"),
                   storage=stored(**{FAV: marks}))
    for page, live in ((pages[1], ["z0", "a60"]), (pages[2], ["a60", "z0"])):
        got = page.urls("fav")
        assert got[:2] == [urls[s] for s in live], got
        assert set(got[2:]) == set(OLD_URLS)


def test_old_snapshot_of_live_listing_shows_new_values(main_report):
    """設計§5: 掲載が今もあれば新しい値を出す。"""
    result, urls = main_report
    key = next(d["dk"] for d in result.data if d["url"] == urls["a59"])
    entry = _old_entry("x", f"{K}桑原1", 999, 80)
    entry["bdk"] = entry["snap"]["dk"] = key
    page = browse(result, storage=stored(**{FAV: [entry]}))[0]
    cell = page.cell(urls["a59"], "fav")
    assert (cell["fujiv"], cell["fujis"]) == ("2〜59", "中央20・大字")


# ---------------------------------------------------------------- S8 凡例・説明欄・他のタブ（X9）
def test_camp_legend_and_help(main_report):
    result, _ = main_report
    page = browse(result)[0]
    assert "富士山" in page["legend"] and "大字ごとの可視度" not in page["legend"]
    assert page["helpShown"] is True


@pytest.mark.parametrize("tab", [SARACHI, IE, RENT])
def test_other_tabs_have_no_fuji_column_or_text(main_report, tab):
    result, _ = main_report
    for page in (browse(result, tab=tab)[0], browse(result, ("tab", tab))[1]):
        assert "富士山" not in page["headers"] + page["chips"]
        assert "富士山" not in page["legend"]
        assert page["helpShown"] is False
        assert all(cell is None for cells in page["fuji"].values() for cell in cells.values())
