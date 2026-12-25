# -*- coding: utf-8 -*-
"""契約P8-1: LIFULL売買の除外エリアの照合は、所在地に加えて掲載名（見出し）も見る。AW-20261225-HO02

# @owns LIFULL売買の所在地が住所に変わっても、今隠れている物件が戻らない事の独立試験

根拠: docs/tasks/20261225_r13_contract.md の P8-1（と P4・P7-2・P1）。
LIFULL売買は本物の parse_lifull に合成ページを読ませる（所在地＝住所、見出し＝掲載名になる）。
ほかの収集先は偽のアダプタ。通信しない。画面の行は価格（○万）で見分ける。
"""
from types import SimpleNamespace

import pytest

import synth_pages as sp
import watch
from carryover_harness import http, item, ok, site
from sync_harness import NODE, Browser, FakeServer, VillaWorld
from test_screen_villa_toggle import HEADER, EVIDENCE, _checked, _prices, _text

pytestmark = pytest.mark.skipif(NODE is None, reason="node が無いので画面側の試験は省略")

DICT = HEADER + f"v1,テスト高原,テストヒルズ,三島市,確認済,{EVIDENCE},\n"
EXCLUDE = ["テスト高原", "テストヒルズ", "東大場"]
ADDED = "テスト追加名"                               # 利用者が自分で足す除外エリア

# 更地の行。801 は別の収集先と同じ行になる掲載（P1が要る）なので、専用の試験で見る
ALL = {601, 602, 603, 604, 605, 606, 607, 701, 702, 703}
BY_DEFAULT = ALL - {601, 602, 605, 606}              # 601/606=別荘地名 602=東大場 605=確定
WITH_ADDED = BY_DEFAULT - {603}
OPERATED_OFF = WITH_ADDED | {601, 605, 606}          # 戻るのは別荘地名の分だけ

LIFULL_LAND, LIFULL_HOUSE = "lifull_tochi_t", "lifull_chuko_t"


def _card(kind, n, name, area=500):
    """掲載名と、交通所在地の欄の住所が別の LIFULL 売買カード。住所に除外の名前は入れない。"""
    return (f'<div class="mod-mergeBuilding--sale"><span class="bukkenName">{name}</span>'
            f'<table class="unitSummary"><tr><td><table><tr><th>価格</th><td>{n}万円</td></tr>'
            f'<tr><th>土地面積</th><td>{area}.00m²</td></tr><tr><th>交通所在地</th>'
            f'<td colspan="3">JR 三島駅 徒歩20分<br/>静岡県三島市テスト町{n}</td></tr></table>'
            f'</td></tr></table><a href="/{kind}/b-{n}/">詳細</a></div>')


def _page(*cards):
    return sp.doc(f'<p class="resultNum">{len(cards)}件</p>' + "".join(cards))


PAGES = {
    LIFULL_LAND: _page(
        _card("tochi", 601, "テスト高原の眺めの土地"), _card("tochi", 602, "東大場の土地"),
        _card("tochi", 603, f"{ADDED}の土地"), _card("tochi", 604, "ふつうの土地"),
        _card("tochi", 605, "テスト高原内の土地"), _card("tochi", 606, "テスト高原の広い土地", 1500),
        _card("tochi", 607, "ふつうの広い土地", 1500), _card("tochi", 801, "東大場の角地")),
    LIFULL_HOUSE: _page(_card("kodate", 611, "東大場の家"), _card("kodate", 612, "ふつうの家")),
}


class LifullWorld(VillaWorld):
    """LIFULL売買の2サイトだけ、本物のアダプタに PAGES を読ませる。"""

    def __init__(self, tmp_path, monkeypatch, dictionary=DICT):
        real = watch.get_adapter
        sites = [site(LIFULL_LAND, "甲社", host="www.homes.co.jp", path="tochi"),
                 site(LIFULL_HOUSE, "丙社", host="www.homes.co.jp", path="kodate"),
                 site("s_other", "乙社"),
                 site("lifull_rent_t", "丁社", host="www.homes.co.jp", path="chintai", tab="rent")]
        super().__init__(tmp_path, monkeypatch, sites, dictionary=dictionary, exclude=EXCLUDE)
        monkeypatch.setattr(watch, "get_adapter",
                            lambda sid: real(sid) if sid in PAGES else self._adapter)

    def _get(self, url):
        response = super()._get(url)
        sid = self.by_url.get(url)
        if sid in PAGES and response.status_code == 200:
            response.text = PAGES[sid]
        return response

    def crawl(self):
        other = ok(item("o1", "静岡県三島市テスト町701", price=701, head="テスト高原を望む土地"),
                   item("o2", "静岡県三島市テスト町702", price=702, head="東大場まで車5分の土地"),
                   item("o3", "静岡県三島市テスト町703", price=703, head=f"{ADDED}の土地"),
                   item("o8", "静岡県三島市テスト町801", price=801, head="角の土地"))
        rent = ok(item("r1", "静岡県三島市テスト町901", price=10, area=100, head="東大場の家",
                       shubetsu_override="賃貸戸建", madori="4LDK"))
        return self.run({LIFULL_LAND: ok(), LIFULL_HOUSE: ok(), "s_other": other,
                         "lifull_rent_t": rent})


@pytest.fixture(scope="module")
def reports(tmp_path_factory):
    made = {}

    def _get(dictionary=DICT):
        if dictionary not in made:
            with pytest.MonkeyPatch.context() as mp:
                w = LifullWorld(tmp_path_factory.mktemp("lifull"), mp, dictionary)
                made[dictionary] = w.crawl()
                made[dictionary].html
        return made[dictionary]
    return _get


@pytest.fixture
def device(reports, tmp_path):
    made = []

    def _make(result=None):
        b = Browser(result or reports(), FakeServer(), tmp_path)
        made.append(b)
        b.load("")
        return b
    yield _make
    for b in made:
        b.close()


def _land(browser):
    return _prices(browser) - {801}


def _add_name(browser, name=ADDED):
    browser.input("areaInput", name)
    browser.press("追加")


def test_report_reads_address_and_keeps_listing_name(reports):
    """前提（契約N6）: LIFULL売買の所在地は住所で、除外の名前は掲載名にだけある。"""
    r = reports()
    loc, url = r.csv_header.index("所在地"), r.csv_header.index("詳細URL")
    (row,) = [x for x in r.csv_rows if x[url].endswith("/b-602/")]
    assert "テスト町602" in row[loc] and "東大場" not in row[loc]


def test_listing_name_hides_as_before_on_every_tab(device):
    """P8-1: 掲載名の除外エリア名（別荘地名・東大場）で、更地・家付き土地・キャンプ場土地とも隠れる。"""
    b = device()
    assert _land(b) == BY_DEFAULT
    b.tab("ie")
    assert _prices(b) == {612}
    b.tab("camp")
    assert 607 in _prices(b) and 606 not in _prices(b)


def test_name_added_by_user_hides_lifull_only(device):
    """P8-1: 利用者が足した名前も掲載名で隠れる。ほかの収集先は見出しにあっても隠れない。"""
    b = device()
    _add_name(b)
    assert _land(b) == WITH_ADDED


def test_lifull_rent_heading_is_not_matched(device):
    """P8-1: 対象はLIFULL売買だけ。LIFULL賃貸は見出しに名前があっても隠れない。"""
    b = device()
    b.tab("rent")
    assert _prices(b) == {10}
    _add_name(b, "東大場")
    assert _prices(b) == {10}


@pytest.mark.parametrize("dictionary", [None, DICT + f"v1,重複,,三島市,確認済,{EVIDENCE},\n"],
                         ids=["辞書なし", "壊れた辞書"])
def test_hidden_without_a_usable_dictionary(device, reports, dictionary):
    """P8-1・P4: 辞書が使えなくても、掲載名の照合は今と同じに働く。"""
    b = device(reports(dictionary))
    _add_name(b)
    assert _land(b) == WITH_ADDED


def test_unoperated_off_keeps_the_names_left_in_the_list(device):
    """P8-1・P7-2: 別荘地名を1つ外した未操作の人も、残した名前は掲載名で隠れる。"""
    rows = [{"name": n, "on": True} for n in EXCLUDE if n != "テストヒルズ"]
    b = device()
    b.set_storage("akiyawatch_exareas", {"sarachi": rows, "ie": rows, "camp": rows, "rent": []})
    b.load("")
    _add_name(b)
    assert _land(b) == WITH_ADDED
    assert _checked(b) is False


def test_operated_off_brings_back_only_villa_names(device):
    """P8-1・P4: 操作してOFFで戻るのは別荘地名の分だけ。東大場・足した名前は隠れたまま。"""
    b = device()
    _add_name(b)
    assert _land(b) == WITH_ADDED
    assert "別荘地3件を除外中" in _text(b)
    b.toggle_villa()
    assert _checked(b) is False and _land(b) == OPERATED_OFF
    b.tab("ie")
    assert _prices(b) == {612}
    b.tab("camp")
    assert 606 not in _prices(b)                     # キャンプ場土地の除外は今のまま
    b.tab("sarachi")
    b.toggle_villa()
    assert _land(b) == WITH_ADDED


def test_row_shared_with_another_source_stays(tmp_path, monkeypatch, device):
    """P8-1・P1: 代表だったLIFULLが掲載名で隠れても、同じ行の別の収集先の掲載は今どおり出る。"""
    w = LifullWorld(tmp_path, monkeypatch)
    last = w.crawl()
    assert watch.rebuild() == 0                      # 並びがサイトの定義順（LIFULLが先）になる
    html = (last.reports / "_preview.html").read_text(encoding="utf-8")
    at = {u: html.index(u) for u in ("homes.co.jp/tochi/b-801/", "s-other.example/tochi/s_other/o8")}
    assert at["homes.co.jp/tochi/b-801/"] < at["s-other.example/tochi/s_other/o8"], "前提: LIFULLが代表"
    b = device(SimpleNamespace(html=html))
    rows = [r for r in b.view()["rows"]["mainTbl"] if "801万" in r]
    assert len(rows) == 1, "同じ行の別の収集先の掲載まで隠れた"
    assert "乙社" in rows[0] and "甲社" not in rows[0], "掲載名が除外に当たるLIFULLが表示されたまま"


@pytest.mark.parametrize("how", ["前回分", "rebuild"])
def test_carried_and_rebuilt_listings_are_hidden_too(tmp_path, monkeypatch, device, how):
    """P8-1: 取得できなかった回の前回分と --rebuild でも、掲載名の照合は同じ。"""
    w = LifullWorld(tmp_path, monkeypatch)
    last = w.crawl()
    if how == "前回分":
        w.age(LIFULL_LAND, 1)
        w.age(LIFULL_HOUSE, 1)
        last = w.run({LIFULL_LAND: http(500), LIFULL_HOUSE: http(500)})
        result = last
    else:
        assert watch.rebuild() == 0
        result = SimpleNamespace(html=(last.reports / "_preview.html").read_text(encoding="utf-8"))
    b = device(result)
    assert _prices(b) & {604, 607} == {604, 607}, "前提: LIFULLの掲載が出ている"
    _add_name(b)
    assert _land(b) == WITH_ADDED
    b.tab("ie")
    assert _prices(b) == {612}
