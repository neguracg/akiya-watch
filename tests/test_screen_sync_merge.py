# -*- coding: utf-8 -*-
# @owns 画面の同期で、利用者が触っていない★・非表示・条件をサーバから消さない・変えない保証の独立試験
"""R13 契約P9（未送信は「元の値 → 手元の値」の差分だけをサーバの値へ当てる）。AW-20261225-HO03

根拠: docs/tasks/20261225_r13_contract.md の P9（改めた先の P3・P7）・P2・P4、SPEC §7。
見るのは画面・localStorage・送信の内容・偽サーバの内容だけ。控え（pending）の中の形は、
P9-5 の「元の値が無い版」を作る1か所を除いて決め打ちしない。

作り方:
- サーバの元の内容（S0）は、全項目・全タブを初期値と違う値にする（初期値で上書きされたら分かる）。
- 期待値は「元の内容（または、もう1台が変えた後の内容）＋触った所」を操作ごとに書き下す。
  合成の計算器は作らない。比べるのはサーバの内容の全部と、その間の全部の PUT。
- 一覧（★・非表示・除外エリア）は順を問わず、掲載の印・名前ごとに比べる。
"""
import copy
from unittest.mock import ANY

import pytest

import sync_harness
from carryover_harness import item, ok, site
from sync_harness import NODE, Browser, FakeServer, VillaWorld

pytestmark = pytest.mark.skipif(NODE is None, reason="node が無いので画面側の試験は省略")

# 画面の行は価格で見分ける。A〜G＝501〜507万
PRICE = {k: f"{501 + i}万" for i, k in enumerate("ABCDEFG")}
DEFAULT_AREAS = ["テスト高原", "テスト東", "テスト西", "テスト南", "テスト北"]   # urls.yaml の exclude_areas
DICT = ("id,name,aliases,towns,status,evidence,note\n"
        "v1,テスト高原,,三島市,確認済,https://example.invalid/ 2026-12-25,\n")
PEND = "akiyawatch_pending_ken"

# 除外エリアの「×」と入れ切りは button ではないので、見えている名前から押す口を足す
_AREA_JS = r"""
globalThis.__page.areaPress=function(name,what){
  const lab=ROOT.querySelectorAll('label').find(l=>l.textContent.trim()===name&&l.querySelectorAll('input').length===1);
  if(!lab)throw new Error('除外エリアの行が無い: '+name);
  const hit=what==='×'?lab.parentNode.children.find(c=>c.textContent.trim()==='×'):lab.querySelectorAll('input')[0];
  if(!hit)throw new Error('除外エリアの操作の口が無い: '+name+' '+what);
  press(hit);
};
"""


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        w = VillaWorld(tmp_path_factory.mktemp("merge"), mp, [site("s_a", "甲社")],
                       dictionary=DICT, exclude=DEFAULT_AREAS)
        r = w.run(s_a=ok(*[item(k.lower(), f"静岡県三島市テスト町{i}-{i}", price=501 + i)
                           for i, k in enumerate("ABCDEFG")]))
        r.html                                      # tmp を読み終えておく
    return r


@pytest.fixture(scope="module")
def marks(report, tmp_path_factory):
    """画面が実際に保存する形の印（{bdk, snap}）を、別の端末の操作で作る。"""
    server = FakeServer()
    b = Browser(report, server, tmp_path_factory.mktemp("seed"))
    try:
        b.load()
        b.serve()
        for k in "ACEG":
            b.star(PRICE[k])
        for k in "BDF":
            b.hide(PRICE[k])
        b.serve()
        state = server.states["ken"]
        entries = {f"{e['snap']['price']}万": e for e in state["fav"] + state["hidden"]}
        return {k: entries[PRICE[k]] for k in "ABCDEFG"}
    finally:
        b.close()


@pytest.fixture
def device(report, tmp_path, monkeypatch):
    monkeypatch.setattr(sync_harness, "_EXTRA_JS", sync_harness._EXTRA_JS + _AREA_JS)
    made = []

    def _make(server):
        b = Browser(report, server, tmp_path)
        made.append(b)
        return b
    yield _make
    for b in made:
        b.close()


# ---------------------------------------------------------------- サーバの内容
def _rows(*names):
    return [{"name": n, "on": True} if isinstance(n, str) else {"name": n[0], "on": n[1]}
            for n in names]


def _gone(entry, price):
    """今の一覧に無い（消えた）掲載の印。"""
    url = f"https://gone.example/{price}"
    return {"bdk": url, "snap": {**entry["snap"], "url": url, "dk": url, "price": price,
                                 "loc": f"静岡県三島市消滅町{price}"}}


def _s0(m):
    """サーバの元の内容。どの項目も初期値と違う。"""
    return copy.deepcopy({
        "v": 1,
        "tab": "sarachi",
        "price": {"min": 100, "maxSarachi": 1400, "maxIe": 2500, "maxCamp": 4000, "maxRent": 15,
                  "minSarachi": 100, "minIe": 200, "minCamp": 300, "minRent": 5},
        "area": {"min": 100, "max": 2000, "minCamp": 500, "maxCamp": 5000, "minRent": 50,
                 "maxRent": 200},
        "hidden": [m["D"], _gone(m["D"], 778)],
        "fav": [m["C"], _gone(m["C"], 777)],
        "exareas": {"sarachi": _rows("テスト高原", "テスト東", "テスト西", ("テスト北", False), "テスト独自"),
                    "ie": _rows("テスト独自2"), "camp": _rows(("テスト独自3", False)),
                    "rent": _rows("テスト独自4")},
        "villa": {"sarachi": True, "ie": False},
    })


def _other_device(state, m):
    """もう1台が、各項目の「試験の端末が触らない所」を変えた後の内容。"""
    s = copy.deepcopy(state)
    s["fav"] = [e for e in s["fav"] if not e["bdk"].endswith("/777")] + [copy.deepcopy(m["E"])]
    s["hidden"] = s["hidden"] + [copy.deepcopy(m["F"])]
    for e in s["hidden"]:
        if e["bdk"].endswith("/778"):
            e["snap"]["price"] = 779                # 触らない印の中身も、もう1台の版のまま残る
    s["price"].update(maxIe=2200, minIe=250, maxCamp=4500, maxRent=16, minCamp=350, minRent=6)
    s["area"].update(minCamp=600, maxCamp=6000, minRent=60, maxRent=210)
    s["exareas"] = {"sarachi": _rows("テスト高原", "テスト東", "テスト西", "テスト北", "テスト他端末"),
                    "ie": _rows("テスト独自2", "テスト他端末2"), "camp": _rows("テスト独自3"), "rent": []}
    s["villa"] = {"sarachi": True, "ie": True}
    return s


def _canon(state):
    """比べる形。印は bdk ごと、除外エリアはタブ・名前ごと（順は問わない）。"""
    state = state or {}
    out = {k: copy.deepcopy(state.get(k)) for k in ("tab", "price", "area", "villa")}
    for k in ("fav", "hidden"):
        rows = state.get(k)
        if rows is None:
            out[k] = None
            continue
        pairs = [(e, None) if isinstance(e, str) else (e["bdk"], e.get("snap")) for e in rows]
        assert len(pairs) == len(dict(pairs)), f"{k} に同じ印が2つある"
        out[k] = copy.deepcopy(dict(pairs))
    areas = state.get("exareas")
    if isinstance(areas, list):                     # 旧い形（全タブ共通の配列。賃貸は空）
        areas = {"sarachi": areas, "ie": areas, "camp": areas, "rent": []}
    if areas is not None:
        for tab, rows in areas.items():
            assert len(rows) == len({a["name"] for a in rows}), f"{tab} に同じ除外エリアが2つある"
        areas = {tab: {a["name"]: a["on"] for a in rows} for tab, rows in areas.items()}
    out["exareas"] = areas
    return out


def _server(server, key="ken"):
    return _canon(server.states.get(key))


# ---------------------------------------------------------------- 操作と、その操作が変える所
def _area_add(b, name):
    b.input("areaInput", name)
    b.press("追加")


def _area_press(b, name, what):
    b.press("除外エリアを編集")
    b._call("areaPress", name, what)


def _restore(b, key):
    b._call("button", "hiddenTbl", PRICE[key], ["戻す"])


def _set(part, **values):
    return lambda c, m: c[part].update(values)


def _mark(part, key):
    return lambda c, m: c[part].__setitem__(m[key]["bdk"], ANY)


def _unmark(part, key):
    return lambda c, m: c[part].pop(m[key]["bdk"])


OPS = {
    "星を足す": (lambda b: b.star(PRICE["A"]), _mark("fav", "A")),
    "星を消す": (lambda b: b.star(PRICE["C"]), _unmark("fav", "C")),
    "非表示": (lambda b: b.hide(PRICE["B"]), _mark("hidden", "B")),
    "戻す": (lambda b: _restore(b, "D"), _unmark("hidden", "D")),
    "価格の上限": (lambda b: b.input("priceMaxInput", 900), _set("price", maxSarachi=900)),
    # min は旧いページ用の同じ下限（P2）なので2つで1項目
    "価格の下限": (lambda b: b.input("priceMinInput", 200), _set("price", min=200, minSarachi=200)),
    "面積の下限": (lambda b: b.input("aminTsuboInput", 50), _set("area", min=165.3)),
    "面積の上限": (lambda b: b.input("amaxTsuboInput", 300), _set("area", max=991.7)),
    "除外を足す": (lambda b: _area_add(b, "テスト追加"),
              lambda c, m: c["exareas"]["sarachi"].update({"テスト追加": True})),
    "除外を消す": (lambda b: _area_press(b, "テスト東", "×"),
              lambda c, m: c["exareas"]["sarachi"].pop("テスト東")),
    "除外を切る": (lambda b: _area_press(b, "テスト西", "切替"),
              lambda c, m: c["exareas"]["sarachi"].update({"テスト西": False})),
    "除外を入れる": (lambda b: _area_press(b, "テスト北", "切替"),
               lambda c, m: c["exareas"]["sarachi"].update({"テスト北": True})),
    "別荘地の切替": (lambda b: b.toggle_villa(), _set("villa", sarachi=False)),
    "タブだけ": (lambda b: b.tab("ie"), lambda c, m: c.update(tab="ie")),
}
TERMINALS = ["新しい端末", "同期済み", "古い内容", "切り替え直後"]
MODES = ["503", "通信断", "時間切れ", "応答の前に操作", "応答の前に操作して再読込"]


def _valid(terminal, op):
    """画面に出ていない物は押せない（新しい・切り替え直後の端末に、サーバの印と独自の項目は無い）。"""
    if op in ("星を消す", "戻す"):
        return terminal in ("同期済み", "古い内容")
    if op == "除外を入れる":
        return terminal == "同期済み"
    return True


def _terminal(kind, device, m, s0=None):
    s0 = s0 or _s0(m)
    server = FakeServer()
    server.states["ken"] = copy.deepcopy(s0)
    b = device(server)
    if kind in ("同期済み", "古い内容"):
        b.load()
        b.serve()
        assert b.puts() == [], "何も操作していないのに送った"
    if kind == "古い内容":
        server.states["ken"] = _other_device(s0, m)
    if kind == "切り替え直後":
        server.states["yumiko"] = {"v": 1, "tab": "sarachi", "fav": [copy.deepcopy(m["G"])]}
        b.load("?u=yumiko")
        b.serve()
    return b, server


def _while_unloaded(b, mode, operate):
    """最初の読み込みが成功していない間に operate し、その後で通信を通す。"""
    mark = b.last_id()
    b.load()
    if mode in ("503", "通信断", "時間切れ"):
        (get,) = b.open("GET")
        if mode == "503":
            b.reply(get, status=503, body={"detail": "x"})
        elif mode == "通信断":
            b.lose(get)
        else:
            b.advance(60_000)
    operate(b)
    b.settle()
    if mode != "応答の前に操作":
        b.load()
    assert b.puts(since=mark) == [], "最初の読み込みが成功する前に送った"
    b.serve()
    return mark


def _check(b, server, m, mark, expected):
    """サーバと、その間の全部の PUT が期待どおり。画面と端末の値も同じになっている。"""
    assert _server(server) == expected
    for r in b.puts("ken", since=mark):
        assert _canon(r.state) == expected, "途中の送信が、触っていない所を消した・変えた"
    if expected["tab"] == "sarachi":                # 画面の★・非表示の欄（タブで絞られる）
        for k in "ACEG":
            assert b.starred(PRICE[k]) == (m[k]["bdk"] in expected["fav"]), f"画面の★が違う {k}"
        for k in "BDF":
            assert b.has(PRICE[k], "hiddenTbl") == (m[k]["bdk"] in expected["hidden"]), \
                f"画面の非表示が違う {k}"
    # 次の操作は端末の値の全部を送る。端末に古い値が残っていれば、ここで出る
    after = copy.deepcopy(expected)
    after["exareas"][after["tab"]]["テスト後続"] = True
    _area_add(b, "テスト後続")
    b.serve()
    assert _server(server) == after, "次の操作の送信で、触っていない所が戻った・消えた"
    b.load()
    b.serve()
    assert _server(server) == after, "再読込で内容が動いた"


# ---------------------------------------------------------------- P9-1 端末×読み込み×操作
@pytest.mark.parametrize("terminal,mode,op",
                         [(t, md, o) for t in TERMINALS for md in MODES for o in OPS if _valid(t, o)])
def test_only_the_touched_part_changes(device, marks, terminal, mode, op):
    """P9-1: サーバの元の内容は、触った所のほかは1つも変わらない（もう1台の変更も残る）。"""
    b, server = _terminal(terminal, device, marks)
    do, patch = OPS[op]
    expected = _server(server)
    patch(expected, marks)
    mark = _while_unloaded(b, mode, do)
    _check(b, server, marks, mark, expected)
    if terminal == "切り替え直後":
        assert [e["bdk"] for e in server.states["yumiko"]["fav"]] == [marks["G"]["bdk"]]


@pytest.mark.parametrize("terminal", TERMINALS)
@pytest.mark.parametrize("mode", MODES)
def test_many_operations_together(device, marks, terminal, mode):
    """P9-1: 全部の項目を続けて触っても、項目ごと・印ごと・名前ごとに当たる。"""
    b, server = _terminal(terminal, device, marks)
    names = [o for o in OPS if _valid(terminal, o)]        # タブは最後
    expected = _server(server)
    for o in names:
        OPS[o][1](expected, marks)

    def operate(browser):
        for o in names:
            OPS[o][0](browser)
    mark = _while_unloaded(b, mode, operate)
    _check(b, server, marks, mark, expected)


OTHER_TABS = {  # タブ: (価格の上限の欄, 下限の欄, 面積の下限の欄, 上限の入力値, 下限の入力値)
    "ie": ("maxIe", "minIe", "min", 1800, 150),
    "camp": ("maxCamp", "minCamp", "minCamp", 1800, 150),
    "rent": ("maxRent", "minRent", "minRent", 9, 3),
}


@pytest.mark.parametrize("tab", list(OTHER_TABS))
@pytest.mark.parametrize("what", ["価格の上限", "価格の下限", "面積の下限"])
@pytest.mark.parametrize("terminal", TERMINALS)
def test_one_condition_on_another_tab(device, marks, terminal, what, tab):
    """P9-1・P2: 別のタブで1項目を触っても、変わるのはタブとその1項目だけ（min は更地の下限）。"""
    b, server = _terminal(terminal, device, marks)
    pmax, pmin, amin, hi, lo = OTHER_TABS[tab]
    expected = _server(server)
    expected["tab"] = tab
    if what == "価格の上限":
        element, value = "priceMaxInput", hi
        expected["price"][pmax] = hi
    elif what == "価格の下限":
        element, value = "priceMinInput", lo
        expected["price"][pmin] = lo
    else:
        element, value = "aminTsuboInput", 70
        expected["area"][amin] = 231.4

    def operate(browser):
        browser.tab(tab)
        browser.input(element, value)
    mark = _while_unloaded(b, "503", operate)
    _check(b, server, marks, mark, expected)


@pytest.mark.parametrize("terminal", ["新しい端末", "古い内容", "切り替え直後"])
@pytest.mark.parametrize("mode", ["503", "応答の前に操作"])
def test_tab_is_not_sent_unless_the_tab_was_operated(device, marks, terminal, mode):
    """P9-1・2: タブを触っていなければ、サーバ（もう1台）のタブのまま。"""
    b, server = _terminal(terminal, device, marks)
    server.states["ken"]["tab"] = "camp"
    expected = _server(server)
    OPS["星を足す"][1](expected, marks)
    _while_unloaded(b, mode, OPS["星を足す"][0])
    assert _server(server) == expected


# ---------------------------------------------------------------- P9-2 値が変わらない保存は送らない
def _noop(terminal, b):
    synced = terminal in ("同期済み", "古い内容")
    b.tab("sarachi")                                       # 今のタブを押す
    b.input("priceMaxInput", 1400 if synced else 1500)     # 画面に出ている値と同じ
    if synced:                                             # 初期値の下限は空欄と0の扱いが未定
        b.input("priceMinInput", 100)
    _area_add(b, "テスト東")                               # 既にある名前
    if not synced:
        b.press("条件をリセット")                          # 既定値の端末では何も変わらない


@pytest.mark.parametrize("touch", ["開き直すだけ", "値の変わらない操作"])
@pytest.mark.parametrize("terminal", TERMINALS)
@pytest.mark.parametrize("mode", MODES)
def test_nothing_is_sent_without_a_real_change(device, marks, terminal, mode, touch):
    """P9-2: 触っただけで値が変わらない操作は未送信にせず、サーバを変えず、送らない。"""
    b, server = _terminal(terminal, device, marks)
    expected = _server(server)
    operate = (lambda x: None) if touch == "開き直すだけ" else (lambda x: _noop(terminal, x))
    mark = _while_unloaded(b, mode, operate)
    assert _server(server) == expected
    assert b.puts("ken", since=mark) == [], "値が変わっていないのに送った"


@pytest.mark.parametrize("terminal", ["新しい端末", "切り替え直後"])
@pytest.mark.parametrize("mode", ["503", "応答の前に操作"])
def test_added_then_removed_leaves_the_server_as_it_was(device, marks, terminal, mode):
    """P9-1: サーバに無い★・除外を足してすぐ消しても、サーバの内容は元のまま。"""
    b, server = _terminal(terminal, device, marks)
    expected = _server(server)

    def operate(x):
        x.star(PRICE["A"])
        x.star(PRICE["A"])
        _area_add(x, "テスト追加")
        _area_press(x, "テスト追加", "×")
    _while_unloaded(b, mode, operate)
    assert _server(server) == expected


@pytest.mark.parametrize("mode", MODES)
def test_same_value_on_a_stale_device_keeps_the_other_devices_value(device, marks, mode):
    """P9-2: 古い画面の値をそのまま入れ直しても、もう1台が変えた値は戻らない。"""
    b, server = _terminal("古い内容", device, marks)
    server.states["ken"]["price"]["maxSarachi"] = 1100
    expected = _server(server)

    def operate(x):
        x.input("priceMaxInput", 1400)                     # 画面の値と同じ
        _area_add(x, "テスト北")                           # 画面に（切って）ある名前
    mark = _while_unloaded(b, mode, operate)
    assert _server(server) == expected
    assert b.puts("ken", since=mark) == []


# ---------------------------------------------------------------- 条件のリセット
DEFAULT_PRICE = {"min": 0, "maxSarachi": 1500, "maxIe": 3000, "maxCamp": None, "maxRent": None,
                 "minSarachi": 0, "minIe": 0, "minCamp": 0, "minRent": 0}
DEFAULT_AREA = {"min": 330, "max": None, "minCamp": None, "maxCamp": None, "minRent": None,
                "maxRent": None}


@pytest.mark.parametrize("mode", MODES)
def test_reset_on_synced_device_changes_only_conditions(device, marks, mode):
    """P9-1・P2: リセットで変わるのは価格と面積だけ。★・非表示・除外・別荘地の切替は残る。"""
    b, server = _terminal("同期済み", device, marks)
    expected = _server(server)
    expected["price"], expected["area"] = dict(DEFAULT_PRICE), dict(DEFAULT_AREA)
    mark = _while_unloaded(b, mode, lambda x: x.press("条件をリセット"))
    _check(b, server, marks, mark, expected)


@pytest.mark.parametrize("mode", MODES)
def test_reset_on_stale_device_keeps_fields_it_did_not_change(device, marks, mode):
    """P9-1: 古い画面で初期値だった項目はリセットで変わらないので、もう1台の値が残る。"""
    s0 = _s0(marks)
    s0["price"]["maxSarachi"] = 1500                       # この端末の画面では初期値
    s0["area"]["max"] = None
    b, server = _terminal("古い内容", device, marks, s0=s0)
    server.states["ken"]["price"]["maxSarachi"] = 1200
    server.states["ken"]["area"]["max"] = 1500
    expected = _server(server)
    expected["price"] = dict(DEFAULT_PRICE, maxSarachi=1200)
    expected["area"] = dict(DEFAULT_AREA, max=1500)
    mark = _while_unloaded(b, mode, lambda x: x.press("条件をリセット"))
    _check(b, server, marks, mark, expected)


# ---------------------------------------------------------------- 同じ所を両方で変えた
def _other_marks_a(s, m):
    s["fav"].append(copy.deepcopy(m["A"]))


SAME_PLACE = {  # もう1台の変更, この端末の操作, 結果（手元が勝つ）
    "価格の上限": (lambda s, m: s["price"].update(maxSarachi=1100), "価格の上限", None),
    "価格の下限": (lambda s, m: s["price"].update(min=150, minSarachi=150), "価格の下限", None),
    "面積の下限": (lambda s, m: s["area"].update(min=120), "面積の下限", None),
    "両方が★を足す": (_other_marks_a, "星を足す", None),
    "両方が★を消す": (lambda s, m: s.update(fav=[e for e in s["fav"] if e["bdk"] != m["C"]["bdk"]]),
                 "星を消す", "もう消えている"),
    "両方が戻す": (lambda s, m: s.update(hidden=[e for e in s["hidden"] if e["bdk"] != m["D"]["bdk"]]),
              "戻す", "もう消えている"),
    "同じ名前を切って足した": (lambda s, m: s["exareas"]["sarachi"].append({"name": "テスト追加", "on": False}),
                     "除外を足す", None),
    "タブ": (lambda s, m: s.update(tab="camp"), "タブだけ", None),
}


@pytest.mark.parametrize("case", list(SAME_PLACE))
@pytest.mark.parametrize("mode", ["503", "応答の前に操作"])
def test_same_place_changed_on_both_local_wins(device, marks, case, mode):
    """P9-1: 同じ所を両方で変えていれば手元が勝つ。"""
    edit, op, gone = SAME_PLACE[case]
    b, server = _terminal("古い内容", device, marks)
    edit(server.states["ken"], marks)
    expected = _server(server)
    if not gone:
        OPS[op][1](expected, marks)
    mark = _while_unloaded(b, mode, OPS[op][0])
    _check(b, server, marks, mark, expected)


# ---------------------------------------------------------------- 何度も失敗する・開き直す
def _fail_get(b):
    b.load()
    for r in b.open("GET"):
        b.reply(r, status=503, body={"detail": "x"})


@pytest.mark.parametrize("terminal", TERMINALS)
def test_baseline_is_from_the_first_unsent_operation(device, marks, terminal):
    """P9-1: 元の値は最初の未送信の操作の直前。後の操作で取り直して、先の変更を落とさない。"""
    b, server = _terminal(terminal, device, marks)
    expected = _server(server)
    expected["price"].update(maxSarachi=800, min=200, minSarachi=200)
    for k, part in (("A", "fav"), ("B", "hidden")):
        _mark(part, k)(expected, marks)
    expected["exareas"]["sarachi"]["テスト追加"] = True
    del expected["exareas"]["sarachi"]["テスト東"]
    _fail_get(b)
    b.input("priceMaxInput", 900)
    b.star(PRICE["A"])
    _area_add(b, "テスト追加")
    _fail_get(b)
    b.input("priceMinInput", 200)
    b.hide(PRICE["B"])
    _area_press(b, "テスト東", "×")
    _fail_get(b)
    b.input("priceMaxInput", 800)
    mark = b.last_id()
    b.load()
    b.serve()
    _check(b, server, marks, mark, expected)


def _merged_but_unsent(b):
    """最初の読み込みは成功して差分を当てたが、送信は断られた状態にする（同じ画面のまま）。"""
    b.load(leave=False)
    for r in b.open("GET"):
        b.ok(r)
    b.settle()
    sent = b.open("PUT")
    assert sent, "前提: 差分を当てた後に送る"
    for r in sent:
        b.reply(r, status=503, body={"detail": "x"})


@pytest.mark.parametrize("terminal", TERMINALS)
def test_second_merge_keeps_later_changes_of_the_other_device(device, marks, terminal):
    """P9-1: 当てた後に送れなくても、次の読み込みで、その間のもう1台の変更が残る。"""
    b, server = _terminal(terminal, device, marks)
    _fail_get(b)
    b.star(PRICE["A"])
    b.input("priceMaxInput", 900)
    _merged_but_unsent(b)
    if terminal == "古い内容":          # 準備で1回変えているので、同じ印を2度足さない次の変更にする
        state = server.states["ken"]
        state["fav"] = [e for e in state["fav"] if e["bdk"] != marks["E"]["bdk"]] \
            + [copy.deepcopy(marks["G"])]
        state["hidden"] = [e for e in state["hidden"] if e["bdk"] != marks["F"]["bdk"]]
        state["price"]["maxIe"] = 2100
    else:
        server.states["ken"] = _other_device(server.states["ken"], marks)
    expected = _server(server)
    OPS["星を足す"][1](expected, marks)
    OPS["価格の上限"][1](expected, marks)
    mark = b.last_id()
    b.load(leave=False)
    b.serve()
    _check(b, server, marks, mark, expected)


@pytest.mark.parametrize("terminal", ["新しい端末", "切り替え直後"])
def test_server_marks_can_be_removed_after_they_appear(device, marks, terminal):
    """P9-1: 読み込みで出てきたサーバの★を消し、条件を画面の元の値へ戻す操作も残る。"""
    b, server = _terminal(terminal, device, marks)
    expected = _server(server)
    _fail_get(b)
    b.star(PRICE["A"])
    b.input("priceMaxInput", 900)
    _area_press(b, "テスト南", "×")                        # サーバには無い既定の名前
    _merged_but_unsent(b)
    b.star(PRICE["C"])
    b.input("priceMaxInput", 1500)                         # 読み込み前の画面の値と同じ
    _area_add(b, "テスト南")
    OPS["星を足す"][1](expected, marks)
    OPS["星を消す"][1](expected, marks)
    expected["price"]["maxSarachi"] = 1500
    expected["exareas"]["sarachi"]["テスト南"] = True
    b.load(leave=False)
    b.serve()
    assert _server(server) == expected


# ---------------------------------------------------------------- P9-3 送信中の次の操作・結果不明
def _send_one(b):
    b.settle()
    (req,) = b.open("PUT")
    return req


SECOND = {  # 1回目の操作, 同じ項目の2回目, もう1台が1回目を打ち消す, 確かに届いた時の結果, 不明の時の結果
    "★": (lambda b: b.star(PRICE["A"]), lambda b: b.star(PRICE["E"]),
          lambda s, m: s.update(fav=[e for e in s["fav"] if e["bdk"] != m["A"]["bdk"]]),
          lambda c, m: _mark("fav", "E")(c, m),
          lambda c, m: (_mark("fav", "E")(c, m), _mark("fav", "A")(c, m))),
    "非表示": (lambda b: b.hide(PRICE["B"]), lambda b: b.hide(PRICE["F"]),
            lambda s, m: s.update(hidden=[e for e in s["hidden"] if e["bdk"] != m["B"]["bdk"]]),
            lambda c, m: _mark("hidden", "F")(c, m),
            lambda c, m: (_mark("hidden", "F")(c, m), _mark("hidden", "B")(c, m))),
    "除外": (lambda b: _area_add(b, "テスト追加"), lambda b: _area_add(b, "テスト追加2"),
           lambda s, m: s["exareas"].update(sarachi=[a for a in s["exareas"]["sarachi"]
                                                     if a["name"] != "テスト追加"]),
           lambda c, m: c["exareas"]["sarachi"].update({"テスト追加2": True}),
           lambda c, m: c["exareas"]["sarachi"].update({"テスト追加2": True, "テスト追加": True})),
    "価格": (lambda b: b.input("priceMaxInput", 900), lambda b: b.input("priceMinInput", 200),
           lambda s, m: s["price"].update(maxSarachi=1000),
           lambda c, m: c["price"].update(min=200, minSarachi=200),
           lambda c, m: c["price"].update(min=200, minSarachi=200, maxSarachi=900)),
}


@pytest.mark.parametrize("delivered", [True, False], ids=["確かに届いた", "結果不明"])
@pytest.mark.parametrize("case", list(SECOND))
def test_baseline_advances_only_on_confirmed_delivery(device, marks, case, delivered):
    """P9-3: 確かに届いた分は元の値を進め、もう1台の打ち消しが残る。不明なら同じ差分を当て直す。"""
    first_op, second_op, undo, if_delivered, if_unknown = SECOND[case]
    b, server = _terminal("同期済み", device, marks)
    first_op(b)
    first = _send_one(b)
    if delivered:
        second_op(b)
        b.settle()
        b.ok(first)
    else:
        server.arrive(first)
        b.lose(first)
        second_op(b)
    second = _send_one(b)
    b.reply(second, status=503, body={"detail": "x"})
    undo(server.states["ken"], marks)
    expected = _server(server)
    (if_delivered if delivered else if_unknown)(expected, marks)
    b.load(leave=False)
    b.serve()
    assert _server(server) == expected


REVERT = {  # 操作と、それを打ち消す操作
    "★を足して消す": (lambda b: b.star(PRICE["A"]), lambda b: b.star(PRICE["A"])),
    "★を消して足す": (lambda b: b.star(PRICE["C"]), lambda b: b.star(PRICE["C"])),
    "非表示にして戻す": (lambda b: b.hide(PRICE["B"]), lambda b: _restore(b, "B")),
    "除外を足して消す": (lambda b: _area_add(b, "テスト追加"), lambda b: _area_press(b, "テスト追加", "×")),
    "価格を変えて戻す": (lambda b: b.input("priceMaxInput", 900), lambda b: b.input("priceMaxInput", 1400)),
    "別荘地を切って入れる": (lambda b: b.toggle_villa(), lambda b: b.toggle_villa()),
    "タブを移って戻る": (lambda b: b.tab("ie"), lambda b: b.tab("sarachi")),
}


def _same_marks(canon, original):
    """★を消して足し直すと中身の写しは今の掲載から作り直すので、印の有無で比べる。"""
    for k in ("fav", "hidden"):
        assert set(canon[k]) == set(original[k]), f"{k} の印が違う"
    for k in ("tab", "price", "area", "villa", "exareas"):
        assert canon[k] == original[k], f"{k} が違う"


@pytest.mark.parametrize("case", list(REVERT))
def test_reverting_while_the_first_send_is_delivered(device, marks, case):
    """P9-3: 送信中に打ち消し、前の送信が届いた時は、打ち消しが残る。"""
    do, undo = REVERT[case]
    b, server = _terminal("同期済み", device, marks)
    original = _server(server)
    do(b)
    first = _send_one(b)
    undo(b)
    b.settle()
    b.ok(first)
    b.load(leave=False)
    b.serve()
    _same_marks(_server(server), original)


@pytest.mark.parametrize("kind", ["通信断", "時間切れ"])
@pytest.mark.parametrize("case", list(REVERT))
def test_reverting_after_an_unknown_result_that_arrived(device, marks, case, kind):
    """P3（後の操作は消えない）: 届いたが結果不明の後に打ち消した操作が、サーバに反映される。

    注意: P9-1・3 を字面どおり（元の値と手元の値の差だけ）に作ると、差が空になって落ちる。
    """
    do, undo = REVERT[case]
    b, server = _terminal("同期済み", device, marks)
    original = _server(server)
    do(b)
    first = _send_one(b)
    server.arrive(first)
    if kind == "通信断":
        b.lose(first)
    else:
        b.advance(60_000)
    undo(b)
    b.load(leave=False)
    b.serve()
    _same_marks(_server(server), original)


@pytest.mark.parametrize("arrived", [True, False], ids=["届いていた", "届かなかった"])
@pytest.mark.parametrize("kind", ["通信断", "時間切れ"])
@pytest.mark.parametrize("op", ["星を足す", "星を消す", "戻す", "価格の上限", "除外を消す"])
def test_resend_after_unknown_result_keeps_the_other_devices_changes(device, marks, op, kind, arrived):
    """P9-1・3・P3: 結果不明の後の再送は、その間にもう1台が変えた所を残す。"""
    b, server = _terminal("同期済み", device, marks)
    OPS[op][0](b)
    first = _send_one(b)
    if arrived:
        server.arrive(first)
    if kind == "通信断":
        b.lose(first)
    else:
        b.advance(60_000)
    state = server.states["ken"]                           # もう1台の変更（試験の端末が触らない所）
    state["fav"] = [e for e in state["fav"] if not e["bdk"].endswith("/777")] + [marks["E"]]
    state["hidden"] = state["hidden"] + [marks["F"]]
    state["price"]["maxIe"] = 2200
    state["exareas"]["ie"] = _rows("テスト他端末2")
    expected = _server(server)
    if not (arrived and op in ("星を消す", "戻す", "除外を消す")):
        OPS[op][1](expected, marks)
    b.load(leave=False)
    b.serve()
    assert _server(server) == expected


@pytest.mark.parametrize("order", ["古い方が先に届く", "離脱の送信が先に届く"])
def test_resend_after_overlapping_sends_keeps_the_other_devices_changes(device, marks, order):
    """P9-4・P3: 重なった送信の後の再送も、もう1台が間に変えた内容を残す。"""
    b, server = _terminal("同期済み", device, marks)
    b.star(PRICE["A"])
    old = _send_one(b)
    b.hide(PRICE["B"])
    mark = b.last_id()
    b.leave("hidden")
    (flush,) = b.puts("ken", since=mark)
    for r in ([old, flush] if order == "古い方が先に届く" else [flush, old]):
        server.arrive(r)
    b.reply(old)
    b.reply(flush)
    state = server.states["ken"]
    state["fav"] = [e for e in state["fav"] if e["bdk"] != marks["C"]["bdk"]] + [marks["E"]]
    state["price"]["maxIe"] = 2200
    expected = _server(server)
    OPS["星を足す"][1](expected, marks)
    OPS["非表示"][1](expected, marks)
    b.load(leave=False)
    b.serve()
    assert _server(server) == expected


# ---------------------------------------------------------------- 利用者の切り替えと未送信
@pytest.mark.parametrize("mode", MODES)
def test_back_to_a_user_with_unsent_changes(device, marks, mode):
    """P9-1・4: 戻った利用者の未送信は差分として当て、もう1台の変更も、別の利用者も変えない。"""
    b, server = _terminal("同期済み", device, marks)
    b.star(PRICE["A"])
    b.input("priceMaxInput", 900)
    b.offline()
    server.states["yumiko"] = {"v": 1, "tab": "sarachi", "fav": [copy.deepcopy(marks["G"])]}
    b.load("?u=yumiko")
    b.serve()
    b.star(PRICE["E"])
    b.serve()
    theirs = _server(server, "yumiko")
    assert set(theirs["fav"]) == {marks["G"]["bdk"], marks["E"]["bdk"]}
    server.states["ken"] = _other_device(server.states["ken"], marks)
    expected = _server(server)
    for o in ("星を足す", "価格の上限", "除外を足す"):
        OPS[o][1](expected, marks)
    mark = _while_unloaded(b, mode, OPS["除外を足す"][0])
    assert _server(server, "yumiko") == theirs
    _check(b, server, marks, mark, expected)


# ---------------------------------------------------------------- P9-5 元の値が無い控え
def _old_pending(b, items, flag):
    """元の値を持たない版の控え（P9の直前の版が書く形）。"""
    b.set_storage(PEND, {"seq": 1000, "unsure": flag == "不明", "flying": flag == "送信中",
                         "items": {n: {"v": 1000, "val": v} for n, v in items.items()}})


def _only_add(part, key):
    return lambda m: {part: [copy.deepcopy(m[key])]}, _mark(part, key)


NO_BASE = {  # 控えの中身, 期待する変化
    "★は足すだけ": _only_add("fav", "A"),
    "非表示は足すだけ": _only_add("hidden", "B"),
    "★が空でも消さない": (lambda m: {"fav": []}, lambda c, m: None),
    "非表示が空でも消さない": (lambda m: {"hidden": []}, lambda c, m: None),
    "除外は足すだけ": (lambda m: {"exareas": {"sarachi": _rows("テスト追加"), "ie": [], "camp": [], "rent": []}},
                lambda c, m: c["exareas"]["sarachi"].update({"テスト追加": True})),
    "価格は手元": (lambda m: {"price": dict(_s0(m)["price"], maxSarachi=900, maxIe=2000)},
              lambda c, m: c["price"].update(maxSarachi=900, maxIe=2000)),
    "面積は手元": (lambda m: {"area": dict(_s0(m)["area"], min=120)},
              lambda c, m: c["area"].update(min=120)),
    "タブは手元": (lambda m: {"tab": "ie"}, lambda c, m: c.update(tab="ie")),
    "切替は手元": (lambda m: {"villa": {"sarachi": False, "ie": True}},
              lambda c, m: c.update(villa={"sarachi": False, "ie": True})),
}


@pytest.mark.parametrize("flag", ["未着手", "不明", "送信中"])
@pytest.mark.parametrize("first_load", ["成功", "失敗してから"])
@pytest.mark.parametrize("case", list(NO_BASE))
def test_pending_without_baseline(device, marks, case, first_load, flag):
    """P9-5: 元の値が無い控えは、★・非表示・除外は足すだけ、ほかは手元の値。"""
    items, patch = NO_BASE[case]
    b, server = _terminal("同期済み", device, marks)
    expected = _server(server)
    patch(expected, marks)
    _old_pending(b, items(marks), flag)
    if first_load == "失敗してから":
        b.load(leave=False)
        for r in b.open("GET"):
            b.lose(r)
        b.settle()
    b.load(leave=False)
    b.serve()
    assert _server(server) == expected


def test_operation_on_top_of_pending_without_baseline(device, marks):
    """P9-5: 元の値が無いまま次の操作をしても、前の未送信分を落とさず、サーバの物を消さない。"""
    b, server = _terminal("同期済み", device, marks)
    expected = _server(server)
    _mark("fav", "A")(expected, marks)
    _mark("fav", "E")(expected, marks)
    expected["exareas"]["sarachi"].update({"テスト追加": True, "テスト追加2": True})
    _old_pending(b, {"fav": [marks["A"]],
                     "exareas": {"sarachi": _rows("テスト追加"), "ie": [], "camp": [], "rent": []}}, "未着手")
    b.load(leave=False)
    for r in b.open("GET"):
        b.lose(r)
    b.star(PRICE["E"])
    _area_add(b, "テスト追加2")
    b.load()
    b.serve()
    assert _server(server) == expected


# ---------------------------------------------------------------- サーバが空・項目が無い
EMPTY = {"レコードなし": None, "版だけ": {"v": 1},
         "全部null": {"v": 1, "tab": None, "price": None, "area": None, "hidden": None,
                    "fav": None, "exareas": None, "villa": None}}


@pytest.mark.parametrize("empty", list(EMPTY))
@pytest.mark.parametrize("op", [None, "星を足す", "価格の上限"], ids=["操作なし", "★", "価格"])
def test_empty_server_receives_everything_on_the_device(device, marks, empty, op):
    """P9-4: サーバが空なら今のとおり、手元の値の全部を送る。"""
    b, server = _terminal("同期済み", device, marks)
    expected = _server(server)
    server.states["ken"] = copy.deepcopy(EMPTY[empty])
    if op:
        OPS[op][1](expected, marks)
    _while_unloaded(b, "503", OPS[op][0] if op else (lambda x: None))
    assert _server(server) == expected


MISSING = {"tab": "タブだけ", "price": "価格の上限", "area": "面積の下限", "fav": "星を足す",
           "hidden": "非表示", "exareas": "除外を足す", "villa": "別荘地の切替"}


@pytest.mark.parametrize("name", list(MISSING))
def test_item_missing_on_server_gets_the_whole_local_value(device, marks, name):
    """P9-1: サーバにその項目が無ければ、差分ではなく手元の値の全部を送る。"""
    b, server = _terminal("同期済み", device, marks)
    do, patch = OPS[MISSING[name]]
    expected = _server(server)
    patch(expected, marks)
    del server.states["ken"][name]
    _while_unloaded(b, "503", do)
    assert _server(server) == expected


# ---------------------------------------------------------------- 旧い形
OLD_PRICE = {"min": 100, "maxSarachi": 1400, "maxIe": 2500, "maxCamp": 4000, "maxRent": 15}


def _reading(price):
    """P2の読み方: タブ別の下限が1つも無ければ min が売買3タブの下限で、賃貸は0。"""
    names = ("minSarachi", "minIe", "minCamp", "minRent")
    floors = ({n: price.get(n, 0) for n in names} if any(n in price for n in names)
              else {"minSarachi": price["min"], "minIe": price["min"], "minCamp": price["min"],
                    "minRent": 0})
    return {**{k: price.get(k) for k in ("maxSarachi", "maxIe", "maxCamp", "maxRent")}, **floors}


OLD_CHANGE = {"価格の上限": {"maxSarachi": 900}, "価格の下限": {"minSarachi": 200}, "星を足す": {}}


@pytest.mark.parametrize("terminal", ["新しい端末", "同期済み", "切り替え直後"])
@pytest.mark.parametrize("op", list(OLD_CHANGE))
def test_old_form_price_on_server(device, marks, terminal, op):
    """P9-1・P2: サーバの価格が旧い形でも、触らない下限は読み方が変わらない。"""
    s0 = _s0(marks)
    s0["price"] = dict(OLD_PRICE)
    b, server = _terminal(terminal, device, marks, s0=s0)
    _while_unloaded(b, "503", OPS[op][0])
    assert _reading(server.states["ken"]["price"]) == {**_reading(OLD_PRICE), **OLD_CHANGE[op]}


@pytest.mark.parametrize("terminal", ["新しい端末", "切り替え直後"])
def test_old_form_area_on_server(device, marks, terminal):
    """P9-1: サーバの面積に別のタブの項目が無くても、触った1項目だけが変わる。"""
    s0 = _s0(marks)
    s0["area"] = {"min": 100, "max": 2000}
    b, server = _terminal(terminal, device, marks, s0=s0)
    _while_unloaded(b, "503", OPS["面積の上限"][0])
    area = server.states["ken"]["area"]
    assert (area["min"], area["max"]) == (100, 991.7)
    assert [area.get(k) for k in ("minCamp", "maxCamp", "minRent", "maxRent")] == [None] * 4


@pytest.mark.parametrize("terminal", ["新しい端末", "切り替え直後"])
def test_old_form_areas_on_server(device, marks, terminal):
    """P9-1: サーバの除外エリアが旧い配列でも、名前と入れ切りを消さずに足す。"""
    s0 = _s0(marks)
    s0["exareas"] = _rows("テスト東", ("テスト西", False), "テスト独自")
    b, server = _terminal(terminal, device, marks, s0=s0)
    expected = _server(server)
    OPS["除外を足す"][1](expected, marks)
    _while_unloaded(b, "503", OPS["除外を足す"][0])
    assert _server(server) == expected


@pytest.mark.parametrize("terminal", ["新しい端末", "切り替え直後"])
def test_old_string_marks_on_server_are_not_lost(device, marks, terminal):
    """P9-1: サーバの旧い形（印が文字列）の★も消さない。"""
    s0 = _s0(marks)
    s0["fav"] = [e["bdk"] for e in s0["fav"]]
    b, server = _terminal(terminal, device, marks, s0=s0)
    _while_unloaded(b, "503", OPS["星を足す"][0])
    assert set(_server(server)["fav"]) == {*s0["fav"], marks["A"]["bdk"]}


@pytest.mark.parametrize("op", ["タブを押すだけ", "価格の上限"])
def test_old_form_price_on_device_is_not_a_change(device, marks, op):
    """P9-2: 端末の旧い保存に新しい項目が足されるだけなら変更ではない。"""
    b, server = _terminal("古い内容", device, marks)
    b.set_storage("akiyawatch_price", {"min": 100, "maxSarachi": 1400, "maxIe": 2500,
                                       "maxCamp": 4000, "maxRent": 15})
    expected = _server(server)
    if op == "価格の上限":
        OPS[op][1](expected, marks)
        mark = _while_unloaded(b, "503", OPS[op][0])
        assert _server(server) == expected
    else:
        mark = _while_unloaded(b, "503", lambda x: x.tab("sarachi"))
        assert _server(server) == expected
        assert b.puts(since=mark) == []
