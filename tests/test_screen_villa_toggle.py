# -*- coding: utf-8 -*-
"""R13 P4「別荘地を除く」切替（D3）の独立試験。AW-20261225-HO02

根拠: docs/tasks/20261225_r13_contract.md の P4（2026-12-25 の裁定を含む）・P7・L2・L3・L5・L8、
villa_filter_design の §2（保存・辞書が無い時）・§4・§7（V4〜V10・V13）。
見るのは画面・localStorage・送信・偽サーバの内容・保存記録・CSV。切替はチェックの横の
「別荘地を除く」の文字で探す。画面の行は価格（○万）で見分ける。
辞書は試験が BASE_DIR/data/villa/villa_areas.csv に作る（名前は架空）。
判定の細かい言い回しは L の試験の範囲。ここは結果が一つに決まる書き方だけを使う。
"""
import re
from types import SimpleNamespace

import pytest

import watch
from carryover_harness import failed, item, ok, site
from sync_harness import NODE, Browser, FakeServer, VillaWorld

_needs_node = pytest.mark.skipif(NODE is None, reason="node が無いので画面側の試験は省略")

HEADER = "id,name,aliases,towns,status,evidence,note\n"
EVIDENCE = "https://example.invalid/ 2026-12-25"
DICT = HEADER + (f"v1,テスト高原,テストヒルズ,三島市,確認済,{EVIDENCE},\n"
                 f"v2,テスト湖畔,,三島市,確認済,{EVIDENCE},\n"
                 f"v3,テスト未確認台,,三島市,未確認,{EVIDENCE},\n")
NEWER = DICT + f"v5,テスト森,,三島市,確認済,{EVIDENCE},\n"
BROKEN = {
    "辞書なし": None,
    "idの重複": DICT + f"v1,テスト森,,三島市,確認済,{EVIDENCE},\n",
    "確認済なのに市町が空": DICT + f"v4,テスト森,,,確認済,{EVIDENCE},\n",
}
DEFAULT_NAMES = ["テスト高原", "テストヒルズ", "テスト　高原"]     # 辞書の確認済の名前・別名・空白違い
OTHER_NAMES = ["テスト町9丁目", "テスト未確認台"]                  # 切替に含まれない除外エリア
EXCLUDE = DEFAULT_NAMES + OTHER_NAMES
QUOTE = "説明だけの目印XYZ"
INSIDE = f"テスト高原内に位置する物件です {QUOTE}"
TOWN = "静岡県三島市"
NO_TOWN = "テスト高原8番地"                        # 市町が空 → 不明
BRACKET = f"{TOWN}テスト町2-9（テスト高原）"        # 括弧の中 → 不明

# 切替ONの更地: 503（打ち消し=不明）・504（なし）・700（大字の無い行は広がらない）
ON = {503, 504, 700}
# OFFで戻る: 501(所在地) 502(説明) 507(別名) 508(市町が空) 509(括弧) 600(同じ行の片方) 900(大きい土地)
BACK = {501, 502, 507, 508, 509, 600, 900}
OFF = ON | BACK
# 切替が無い今の更地（除外エリア既定）。初期OFFで別荘地名を一部残す人は、これに外した分が足される
TODAY = {502, 503, 504, 600, 700}


def _home():
    t = TOWN
    return [
        item("a", f"{t}テスト高原1-1", price=501),
        item("a2", f"{t}テスト高原2-2", price=1800),                     # 価格の上限で常に出ない
        item("b", f"{t}テスト町3-3", price=502, body=INSIDE),
        item("u", f"{t}テスト町5-5", price=503, body="テスト湖畔まで車5分の一般住宅"),
        item("n", f"{t}テスト町1-1", price=504),
        item("k1", f"{t}テスト町9丁目1", price=505),
        item("k2", f"{t}テスト未確認台1", price=506),
        item("al", f"{t}テストヒルズ3-3", price=507),
        item("e1", NO_TOWN, price=508),
        item("e2", BRACKET, price=509),
        item("g1", f"{t}テスト町4-4", price=600),
        item("g2", t, price=700, body=INSIDE),
        item("g3", f"{t}テスト町6-6", price=800, area=None, body=INSIDE),
        item("h1", f"{t}テスト高原7-7", price=511, head="中古戸建 h1", default_type="中古戸建"),
        item("h2", f"{t}テスト町7-7", price=512, head="中古戸建 h2", default_type="中古戸建"),
        item("big", f"{t}テスト高原6-6", price=900, area=1500),
    ]


def _partner():
    """甲社と同じ行になる乙社の掲載（所在地・面積・価格が一致）。"""
    t = TOWN
    return [item("g1b", f"{t}テスト町4-4", price=600, body=INSIDE),
            item("g2b", t, price=700),
            item("g3b", f"{t}テスト町6-6", price=800, area=None)]


def _sites():
    return [site("s_a", "甲社"), site("s_b", "乙社"), site("s_c", "丙社", tab="camp"),
            site("s_r", "丁社", tab="rent", path="chintai")]


def _behaviors():
    camp = item("c1", f"{TOWN}テスト町8-8", price=2000, area=1500, body=INSIDE)
    rent = item("r1", f"{TOWN}テスト高原9-9", price=10, area=100, shubetsu_override="賃貸戸建",
                madori="4LDK", body=INSIDE)
    return {"s_a": ok(*_home()), "s_b": ok(*_partner()), "s_c": ok(camp), "s_r": ok(rent)}


@pytest.fixture(scope="module")
def reports(tmp_path_factory):
    made = {}

    def _get(name="正常"):
        if name not in made:
            with pytest.MonkeyPatch.context() as mp:
                w = VillaWorld(tmp_path_factory.mktemp("villa"), mp, _sites(),
                               dictionary=DICT if name == "正常" else BROKEN[name], exclude=EXCLUDE)
                made[name] = w.run(_behaviors())
                made[name].html
        return made[name]
    return _get


@pytest.fixture
def device(reports, tmp_path):
    made = []

    def _make(server=None, result=None):
        b = Browser(result or reports(), server or FakeServer(), tmp_path)
        made.append(b)
        return b
    yield _make
    for b in made:
        b.close()


@pytest.fixture
def local(device):
    """?u= 無しの端末（通信しない）。"""
    b = device()
    b.load("")
    return b


def _prices(browser, table="mainTbl"):
    out = []
    for row in browser.view()["rows"][table]:
        m = re.search(r"([\d,]+)万", row)
        out.append(int(m.group(1).replace(",", "")))
    return set(out)


def _row(browser, price):
    rows = [r for r in browser.view()["rows"]["mainTbl"] if f"{price}万" in r]
    assert len(rows) == 1, f"{price}万 の行が {len(rows)} 件"
    return rows[0].replace("：", ":")


def _text(browser):
    return browser.view()["text"]


def _checked(browser):
    state = browser.villa()
    assert state is not None, "「別荘地を除く」のチェックが画面に無い"
    return state["checked"]


def _synced(device):
    server = FakeServer()
    b = device(server)
    b.load()
    b.serve()
    return b, server


def _areas(remove=(), off=()):
    rows = [{"name": n, "on": n not in off} for n in EXCLUDE if n not in remove]
    return {t: [dict(r) for r in rows] for t in ("sarachi", "ie", "camp")} | {"rent": []}


# ---------------------------------------------------------------- V4 ON・OFF と件数
@_needs_node
def test_default_on_hides_confirmed_rows(local):
    """V4・V7: 既定ONで確定の行が一覧と新着から消える。同じ行の片方が確定でも隠れる。"""
    assert local.villa() == {"checked": True, "disabled": False}, "既定ONの切替が無い"
    assert _prices(local) == ON
    assert _prices(local, "newTbl") == ON


@_needs_node
def test_off_brings_rows_back_and_on_hides_again(local):
    """V4・V8: OFFで他の条件に合う行が全部戻り、ONで元に戻る。"""
    local.toggle_villa()
    assert _prices(local) == OFF and _prices(local, "newTbl") == OFF
    local.toggle_villa()
    assert _prices(local) == ON


@_needs_node
def test_unknown_rows_hidden_today_do_not_come_back_while_on(local):
    """P4裁定: 市町が空・括弧の中の不明は、除外エリアに名前があればONの間は出ない。OFFで出る。"""
    assert not {508, 509} & _prices(local), "今隠れている不明の物件がONで一覧に戻った"
    assert not {508, 509} & _prices(local, "newTbl")
    assert local.villa() == {"checked": True, "disabled": False}
    local.toggle_villa()
    assert {508, 509} <= _prices(local), "OFFにしても戻らない"
    assert "別荘地かも" in _row(local, 508) and "別荘地かも" in _row(local, 509)


@_needs_node
@pytest.mark.parametrize("how", ["外した", "消した"])
def test_item_the_user_removed_does_not_work_even_while_on(device, how):
    """P4裁定: 利用者が自分で外した・消した項目はONでも働かない。確定は切替が隠す。"""
    names = ("テスト高原", "テスト　高原")
    b = device()
    b.set_storage("akiyawatch_exareas", _areas(off=names) if how == "外した" else _areas(remove=names))
    b.load("")
    b.toggle_villa()                                  # 初期OFF → 自分でON
    assert _checked(b) is True
    assert {508, 509} <= _prices(b), "外した項目がONで働いた"
    assert not {501, 502, 507} & _prices(b)


@_needs_node
def test_row_without_area_is_not_spread(local):
    """V7・L5: 面積が空の行へは広げない（大字の無い所在地は 700万 の行で確認）。"""
    local.input("aminTsuboInput", "")
    shown = _prices(local)
    assert {700, 800} <= shown and 600 not in shown


@_needs_node
def test_excluded_counts(local):
    """V4・P4: Nは切替だけをOFFにした時に増える行数（除外エリアの照合で隠れた行も含む）。"""
    assert "別荘地7件を除外中" in _text(local)
    assert _text(local).count("7件を除外中") >= 2, "切替の横の「N件を除外中」が無い"
    assert "該当3件" in _text(local)
    local.toggle_villa()
    assert "除外中" not in _text(local), "OFFなのに除外中の表示がある"
    local.hide("501万")                              # 非表示の行は、戻る行に数えない
    local.toggle_villa()
    assert "別荘地6件を除外中" in _text(local)
    local.input("priceMaxInput", 502)                # 他の条件で出ない行は数えない
    assert "別荘地1件を除外中" in _text(local)
    local.input("priceMaxInput", 1)
    assert "除外中" not in _text(local), "0件なのに除外中の表示がある"


@_needs_node
def test_favorite_stays_and_other_sections_do_not_change(local):
    """V5: ★を付けた別荘地の物件はお気に入りに残る。非表示の欄・NGログ・サイト別サマリは不変。"""
    local.toggle_villa()
    local.star("501万")
    local.hide("503万")

    def others():
        v = local.view()
        return v["rows"]["hiddenTbl"], [v["markup"][s] for s in ("secNg", "secGone", "secSummary")]
    off = others()
    assert off[0] and all(off[1])                    # 前提: 欄が描かれている
    local.toggle_villa()
    assert 501 not in _prices(local) and _prices(local, "favTbl") == {501}
    assert others() == off


@_needs_node
def test_ie_tab_has_its_own_switch(local):
    """P4・§4: 家付き土地にも切替があり、タブごとに持つ。"""
    local.tab("ie")
    assert _checked(local) and _prices(local) == {512}
    assert "別荘地1件を除外中" in _text(local)
    local.toggle_villa()
    assert _prices(local) == {511, 512}
    assert local.stored("akiyawatch_villa") == {"ie": False}
    local.tab("sarachi")
    assert _checked(local) and _prices(local) == ON


# ---------------------------------------------------------------- V6 キャンプ場土地・賃貸は不変
@_needs_node
@pytest.mark.parametrize("tab", ["camp", "rent"])
def test_camp_and_rent_are_unchanged(device, reports, tab):
    """V6・P4: キャンプ場土地・賃貸は、辞書の有無で画面が1文字も変わらず、切替も件数も無い。"""
    seen = []
    for name in ("辞書なし", "正常"):
        b = device(result=reports(name))
        b.load("")
        b.tab(tab)
        v = b.view()
        seen.append((v["rows"], v["markup"], re.sub(r"\d\d:\d\d", "", v["text"])))
        assert b.villa() is None, "対象外のタブに切替がある"
        assert not any(w in v["text"] for w in ("別荘地を除く", "除外中", "判定し直", "別荘地かも"))
    assert seen[0] == seen[1]


# ---------------------------------------------------------------- V8 除外エリアとの関係
@_needs_node
def test_confirmed_names_in_exclude_list_follow_the_switch(local):
    """V8・裁定: 確認済の名前・別名は切替に従う。他の除外と camp は今のまま。データ不変。"""
    before = local.stored("akiyawatch_exareas")
    local.toggle_villa()
    assert {501, 507, 508} <= _prices(local), "OFFにしても除外エリアに残る別荘地名で隠れたまま"
    assert not {505, 506} & _prices(local), "切替に含まれない除外エリアが働かなくなった"
    local.tab("camp")
    assert 900 not in _prices(local), "キャンプ場土地の除外エリアは今のまま働く"
    local.tab("sarachi")
    local.toggle_villa()
    assert local.stored("akiyawatch_exareas") == before, "除外エリアの保存データを書き換えた"


@_needs_node
def test_switch_does_not_hide_on_camp_tab(device):
    """V6・§4: 更地で隠れる大きい別荘地の土地も、キャンプ場土地では切替で隠さない。"""
    areas = _areas()
    areas["camp"] = []                               # キャンプ場土地の除外エリアは空
    b = device()
    b.set_storage("akiyawatch_exareas", areas)
    b.load("")
    assert 900 not in _prices(b)
    b.tab("camp")
    assert {900, 2000} <= _prices(b)


@_needs_node
def test_area_editor_explains_delegated_names(local):
    """P4: 編集画面で「別荘地の切替に含まれます」。キャンプ場土地では出さない。"""
    local.press("除外エリアを編集")
    assert "別荘地の切替に含まれます" in _text(local) and "切替を使うと" not in _text(local)
    local.tab("camp")
    local.press("除外エリアを編集")
    assert "テストヒルズ" in _text(local) and "別荘地の切替に含まれます" not in _text(local)


# ---------------------------------------------------------------- V9 初期値・保存・同期
@_needs_node
@pytest.mark.parametrize("areas,expected,shown", [
    (None, True, ON),
    (_areas(), True, ON),
    (_areas(remove=("テストヒルズ",)), False, TODAY | {507}),
    (_areas(remove=("テスト高原", "テスト　高原")), False, TODAY | {501, 508, 509, 900}),
    (_areas(off=("テストヒルズ",)), False, TODAY | {507}),
    (_areas(remove=("テスト町9丁目",)), True, ON | {505}),
    (_areas(remove=("テスト未確認台",)), True, ON | {506}),
], ids=["未保存", "既定のまま", "別名を消した", "正式名を消した", "別名を外した",
        "別荘地でない地名を消した", "未確認の名前を消した"])
def test_initial_value(device, areas, expected, shown):
    """V9・§4の表・P7-2: 別荘地名を自分で外した人は初期OFFで、今の見え方のまま。他はON。"""
    b = device()
    if areas is not None:
        b.set_storage("akiyawatch_exareas", areas)
    b.load("")
    assert _checked(b) is expected
    assert _prices(b) == shown
    if not expected:
        assert "除外中" not in _text(b)
    assert b.stored("akiyawatch_villa") is None, "操作していないのに初期値を保存した"


@_needs_node
def test_only_operated_off_stops_the_names_the_user_kept(device):
    """P7-2: 残した別荘地名の除外が止まるのは、切替を操作してOFFにした時だけ。"""
    b = device()
    b.set_storage("akiyawatch_exareas", _areas(remove=("テストヒルズ",)))
    b.load("")
    assert _prices(b) == TODAY | {507}, "未操作のOFFで、残した別荘地名が働かなくなった"
    b.toggle_villa()                                  # 操作してON
    assert _checked(b) is True and _prices(b) == ON
    b.toggle_villa()                                  # 操作してOFF
    assert _checked(b) is False and {501, 508, 509, 900} <= _prices(b), "操作のOFFで止まらない"
    b.load("")
    assert {501, 508, 509, 900} <= _prices(b)


@_needs_node
def test_area_editor_wording_before_the_switch_is_used(device):
    """P7-2: 未操作のOFFの間の説明は「切替を使うと、…」。操作した後は通常の説明。"""
    b = device()
    b.set_storage("akiyawatch_exareas", _areas(remove=("テストヒルズ",)))
    b.load("")
    b.press("除外エリアを編集")
    assert "切替を使うと、別荘地の切替に含まれます" in _text(b)
    b.press("閉じる")
    b.toggle_villa()
    b.toggle_villa()
    b.press("閉じる")
    b.press("除外エリアを編集")
    assert "別荘地の切替に含まれます" in _text(b) and "切替を使うと" not in _text(b)


@_needs_node
@pytest.mark.parametrize("raw", ["null", '"x"', "[1]", '{"sarachi":null,"ie":null}',
                                 '{"sarachi":"false"}', "garbage{"])
def test_broken_saved_value_falls_back_to_initial(device, raw):
    """V9: 値なし・null・壊れた値・真偽値でない値は初期値で、0件表示にならない。"""
    b = device()
    b.set_storage("akiyawatch_villa", raw, raw=True)
    b.load("")
    assert _checked(b) is True and _prices(b) == ON


@_needs_node
def test_only_operated_value_is_saved_and_shared(device):
    """V9: 操作するまで保存・送信しない。操作したOFFは再読込と別の端末に保たれる。"""
    b, server = _synced(device)
    b.input("priceMaxInput", 1400)                   # 別の操作
    b.serve()
    assert b.puts() and all("villa" not in r.state for r in b.puts())
    assert b.stored("akiyawatch_villa") is None
    b.toggle_villa()
    b.serve()
    assert b.stored("akiyawatch_villa") == {"sarachi": False}
    assert server.states["ken"].get("villa") == {"sarachi": False}
    b.load()
    b.serve()
    assert _checked(b) is False and 501 in _prices(b)
    other = device(server)
    other.load()
    other.serve()
    assert _checked(other) is False and 501 in _prices(other)


@_needs_node
def test_value_lost_on_server_is_restored_from_device(device):
    """V9・§4: 古いページの送信でサーバの villa が消えても、端末の操作済みの値を保ち、戻す。"""
    b, server = _synced(device)
    b.toggle_villa()
    b.star("504万")
    b.serve()
    del server.states["ken"]["villa"]                # 古いページは villa を知らずに全体を置き換える
    b.load()
    b.serve()
    assert _checked(b) is False
    assert server.states["ken"].get("villa") == {"sarachi": False}, "サーバへ戻していない"
    assert server.states["ken"]["fav"], "他の項目が失われた"


@_needs_node
@pytest.mark.parametrize("bad", [None, "x", [1], {"sarachi": None}, {"sarachi": "false"}])
def test_broken_server_value_is_not_applied(device, bad):
    """V9・P4: サーバの null・真偽値でない値は無い物として扱う。端末の操作済みの値は残る。"""
    server = FakeServer()
    server.states["ken"] = {"v": 1, "tab": "sarachi", "villa": bad}
    b = device(server)
    b.load()
    b.serve()
    assert _checked(b) is True and _prices(b) == ON
    b.toggle_villa()
    b.serve()
    server.states["ken"]["villa"] = bad
    b.load()
    b.serve()
    assert _checked(b) is False and _prices(b) == OFF


@_needs_node
def test_offline_switch_survives_reload(device):
    """V9×P3: 通信できない間の切替は、再読込でサーバの古い値に戻らず、後で届く。"""
    b, server = _synced(device)
    b.toggle_villa()
    b.serve()
    b.toggle_villa()
    b.serve()
    assert server.states["ken"].get("villa") == {"sarachi": True}
    b.toggle_villa()
    b.offline()
    b.load()
    b.serve()
    assert _checked(b) is False, "未送信の切替が再読込でサーバの古い値に戻った"
    assert server.states["ken"]["villa"] == {"sarachi": False}


@_needs_node
def test_switch_value_does_not_cross_users(device):
    """V9・P4: 利用者を切り替えると前の利用者の値は使わず、送らない。戻ると戻る。"""
    b, server = _synced(device)
    b.toggle_villa()
    b.serve()
    server.states["yumiko"] = {"v": 1, "tab": "sarachi"}
    b.load("?u=yumiko")
    b.serve()
    assert _checked(b) is True
    assert all("villa" not in r.state for r in b.puts("yumiko"))
    b.load("?u=ken")
    b.serve()
    assert _checked(b) is False


@_needs_node
def test_switch_works_without_user_key(local):
    """V9・守り: ?u= が無くても切替は端末に保たれ、送信は0。"""
    local.toggle_villa()
    local.load("")
    local.advance(60_000)
    assert _checked(local) is False and 501 in _prices(local)
    assert local.log == []


# ---------------------------------------------------------------- 目印と根拠
@_needs_node
def test_marks_after_location(local):
    """P4: 確定はOFFの時に「別荘地: 名前」、不明は「別荘地かも」、該当なしは何も無い。"""
    assert "別荘地かも" in _row(local, 503)
    assert "別荘地" not in _row(local, 504)
    local.toggle_villa()
    for price in (501, 502, 507):
        assert "別荘地:テスト高原" in _row(local, price), f"{price}万に確定の目印が無い"
    assert "別荘地かも" in _row(local, 503)
    assert "別荘地" not in _row(local, 504)


@_needs_node
@pytest.mark.parametrize("price,word,name,basis", [
    (501, "別荘地:", "テスト高原", "所在地"),
    (502, "別荘地:", "テスト高原", "説明"),
    (503, "別荘地かも", "テスト湖畔", None),
])
def test_mark_shows_name_and_kind_of_basis_without_quote(local, reports, price, word, name, basis):
    """P4・R13-V2: 目印を押すと名前と根拠の種類。原文の引用は画面にも生成HTMLにも無い。"""
    local.toggle_villa()
    before = _text(local)
    local.mark(f"{price}万", word)
    after = _text(local)
    assert after.count(name) > before.count(name), "押しても名前が出ない"
    if basis:                                         # 打ち消しの根拠の言い回しは契約に無い
        assert after.count(basis) > before.count(basis), "根拠の種類（どこに書かれていたか）が出ない"
    assert QUOTE not in after and QUOTE not in reports().html


# ---------------------------------------------------------------- V10 辞書が無い・壊れている
@_needs_node
@pytest.mark.parametrize("name", list(BROKEN))
def test_broken_dictionary_leaves_exclude_areas_as_before(device, reports, name):
    """V10: 辞書が使えない時は、除外エリアが全部今のとおり働く（保存がOFFでも）。"""
    b = device(result=reports(name))
    b.set_storage("akiyawatch_villa", {"sarachi": False})
    b.load("")
    assert _prices(b) == TODAY
    assert not any(w in _text(b) for w in ("除外中", "別荘地かも"))


@_needs_node
@pytest.mark.parametrize("name", list(BROKEN))
def test_broken_dictionary_disables_switch(device, reports, name):
    """V10・P4: 切替は押せない表示になり、押しても何も変わらない。"""
    b = device(result=reports(name))
    b.load("")
    state = b.villa()
    assert state is not None and state["disabled"], "押せない表示の切替が無い"
    before = (_prices(b), b.stored("akiyawatch_villa"))
    b.toggle_villa()
    assert (_prices(b), b.stored("akiyawatch_villa")) == before


# ---------------------------------------------------------------- 巡回・保存・再判定・CSV
THREE = (item("a", f"{TOWN}テスト高原1-1", price=501),
         item("b", f"{TOWN}テスト町3-3", price=502, body=INSIDE),
         item("n", f"{TOWN}テスト町1-1", price=504))
NEW_FIELDS = ("villa", "villa_dict", "villa_unnamed")


@pytest.fixture
def small(tmp_path, monkeypatch):
    """1サイトの世界。THREE は 501=所在地で確定、502=説明で確定、504=なし。"""
    def _make(dictionary=DICT, sub="w", exclude=()):
        base = tmp_path / sub
        base.mkdir()
        return VillaWorld(base, monkeypatch, [site("s_a", "甲社")], dictionary=dictionary,
                          exclude=exclude)
    return _make


@pytest.fixture
def browse(tmp_path):
    made = []

    def _make(result):
        b = Browser(result, FakeServer(), tmp_path)
        made.append(b)
        b.load("")
        return b
    yield _make
    for b in made:
        b.close()


def test_saved_records_keep_three_fields(tmp_path, monkeypatch):
    """V13・P4: 更地・家付き（キャンプ用の収集先を含む）の保存に3項目。賃貸には付けない。"""
    w = VillaWorld(tmp_path, monkeypatch, _sites(), dictionary=DICT, exclude=EXCLUDE)
    w.run(_behaviors())
    records = {sid: {v["url"].rsplit("/", 1)[1]: v for v in w.saved_keys(sid).values()}
               for sid in ("s_a", "s_c", "s_r")}
    home = records["s_a"]
    for slug, rec in home.items():
        assert set(NEW_FIELDS) <= set(rec), f"{slug} の保存に別荘地の3項目が無い"
    assert [v["id"] for v in home["a"]["villa"]] == ["v1"]
    assert [v["id"] for v in home["b"]["villa"]] == ["v1"]
    assert home["n"]["villa"] == [] and home["n"]["villa_unnamed"] is False
    assert len(home["a"]["villa_dict"]) == 12
    assert all(set(v) == {"id", "basis", "where"} for r in home.values() for v in r["villa"])
    camp = records["s_c"]["c1"]
    assert set(NEW_FIELDS) <= set(camp), "キャンプ用の収集先の保存に3項目が無い"
    assert [v["id"] for v in camp["villa"]] == ["v1"]
    assert not set(NEW_FIELDS) & set(records["s_r"]["r1"]), "賃貸に付けた"


def test_description_quote_is_never_stored_or_published(tmp_path, monkeypatch):
    """V13・R13-V2: 説明文の引用は、保存記録・CSV・生成HTMLのどこにも残らない。"""
    w = VillaWorld(tmp_path, monkeypatch, _sites(), dictionary=DICT, exclude=EXCLUDE)
    r = w.run(_behaviors())
    saved = list(w.base.glob("data/**/*.json"))
    assert saved and len(r.csv_rows) > 10            # 前提: 説明文つきの掲載が保存・出力されている
    for path in saved + list(r.reports.glob("*.csv")) + list(r.reports.glob("*.html")):
        assert QUOTE not in path.read_text(encoding="utf-8-sig"), f"引用が残った: {path.name}"


def test_dictionary_changes_no_existing_field(small):
    """V5・P4: 辞書の有無で、key・検出日・種別・ng_areas・消滅は変わらない。"""
    seen = []
    for sub, dictionary in (("with", DICT), ("without", None)):
        w = small(dictionary, sub)
        w.run(s_a=ok(*THREE))
        r = w.run(s_a=ok(*THREE[:2]))                # 1件が消える
        keys = {k: {f: x for f, x in v.items() if f not in NEW_FIELDS}
                for k, v in w.saved_keys("s_a").items()}
        seen.append((keys, r.disappeared, [p["ng_areas"] for p in r.rows["s_a"]["props"]]))
    assert seen[0] == seen[1]


@_needs_node
def test_old_dictionary_version_is_recounted_until_next_crawl(small, browse):
    """V13・L3: 版が違う前回分は所在地・見出しで決まる物だけ確定、他は「未再判定」の件数に入る。"""
    w = small()
    w.run(s_a=ok(*THREE))
    w.age("s_a", 1)
    w.write_dictionary(NEWER)
    b = browse(w.run(s_a=failed()))
    assert _prices(b) == {502, 504}, "所在地で決まる確定は隠し、決まらない物は出す"
    assert "2件は次の巡回で判定し直します" in _text(b)
    b.input("priceMaxInput", 502)
    assert "1件は次の巡回で判定し直します" in _text(b)
    b = browse(w.run(s_a=ok(*THREE)))
    assert _prices(b) == {504} and "判定し直" not in _text(b)


@_needs_node
def test_unjudged_row_hidden_today_stays_hidden_while_on(small, browse):
    """P4裁定: 未再判定でも、除外エリアに名前がある所在地はONの間は出ない。OFFで出て数に入る。"""
    w = small(exclude=("テスト高原",))
    listings = (item("e2", BRACKET, price=509), THREE[2])
    w.run(s_a=ok(*listings))
    w.age("s_a", 1)
    w.write_dictionary(NEWER)
    b = browse(w.run(s_a=failed()))
    assert b.villa() == {"checked": True, "disabled": False}
    assert _prices(b) == {504}, "今隠れている未再判定の物件がONで一覧に戻った"
    assert "1件は次の巡回で判定し直します" in _text(b)
    assert "別荘地1件を除外中" in _text(b)
    b.toggle_villa()
    assert _prices(b) == {504, 509}
    assert "2件は次の巡回で判定し直します" in _text(b)


@_needs_node
def test_rebuild_uses_saved_judgement(small, browse):
    """P4: --rebuild の物件も保存の判定で隠す（説明文だけの確定も）。"""
    w = small()
    last = w.run(s_a=ok(*THREE))
    assert watch.rebuild() == 0
    preview = SimpleNamespace(html=(last.reports / "_preview.html").read_text(encoding="utf-8"))
    assert _prices(browse(preview)) == {504}


def test_csv_gets_villa_column_and_keeps_all_rows(small):
    """V5・P4: CSVの「別荘地」（確定の名前。複数は「・」）の右に富士山の4列（契約§V5・裁定V-ハ・F5の§V13）。行は減らさない。"""
    w = small()
    r = w.run(s_a=ok(
        *THREE,
        item("two", f"{TOWN}テスト高原5-5", price=509, body="テスト湖畔内に位置する物件です"),
        item("u", f"{TOWN}テスト町5-5", price=503, body="テスト湖畔まで車5分の一般住宅")))
    assert r.csv_header[-5:] == ["別荘地", "富士山可視度(中央)", "富士山の範囲の細かさ", "富士山の評価の状態",
                                 "富士山の推定の範囲"]
    assert all(len(row) == len(r.csv_header) for row in r.csv_rows)
    by_price = {row[r.csv_header.index("価格(万円)")]: row[-5] for row in r.csv_rows}
    assert by_price == {"501": "テスト高原", "502": "テスト高原", "504": "", "503": "",
                        "509": "テスト高原・テスト湖畔"}
