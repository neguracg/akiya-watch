# -*- coding: utf-8 -*-
"""契約L6・L7: 横展開で残った数え漏れ（形が崩れた掲載を消滅にしない・二重に数えない）（AKIYA-20261225-ERV02）。

# @owns 契約L6の各項目（日本マウント・LIFULL賃貸・SUUMO賃貸・いい部屋ネット・山林売買.net・山林バンク）の独立試験

正本: docs/tasks/20261225_contract.md の L5・L6・L7（と K・C3・C4）。合成HTMLだけ。ネットワーク・実時間は使わない。
筋書きと道具は test_uncounted_cards と同じ。物件の番号: 1=そのまま / 2=形が崩れる / 3=本当に無くなる。
"""
import pytest

import fetchstate as fs
import pacing
import synth_pages as sp
import watch
from test_uncounted_cards import (LIFULL_RENT, MOUNT, SANRINBANK, SUUMO_RENT, Kind, Site, _lifull_room, settles)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    pacing._RESUME.clear()
    monkeypatch.setattr(watch, "robots_allowed", lambda url, session: True)
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    yield
    pacing._RESUME.clear()


def _like(kind, card, keywords=None):
    """同じサイトで、カードの作り方だけを変える。"""
    return Kind(kind.sid, kind.base, kind.url, card, kind.page, keywords or kind.keywords, price=kind.price)


# ---------------------------------------------------------------- 日本マウント
def _mount_card(n, form):
    address = {"ok": f"静岡県沼津市西浦{n}", "別荘地名だけ": "静岡県「架空高原別荘地」",
               "山梨の別荘地名だけ": "山梨県「架空高原別荘地」", "対象外の市町": f"静岡県熱海市架空{n}",
               "別荘地名に対象の語": "静岡県「沼津高原別荘地」", "別荘地名に市の名": "静岡県「沼津市の別荘地」",
               "市町の後ろに別荘地名": f"静岡県沼津市西浦{n}「架空別荘地」",
               "対象外の市町と別荘地名": f"静岡県熱海市架空{n}「沼津高原別荘地」"}[form]
    return f'<a href="/detail/{n}"><span class="price">1000万円</span> {address} 土地</a>'


MOUNT6 = _like(MOUNT, _mount_card)


def _yamanashi_card(n, form):
    address = {"ok": f"山梨県南都留郡山中湖村平野{n}", "別荘地名だけ": "山梨県「架空高原別荘地」",
               "対象外の市町": f"山梨県北杜市架空{n}"}[form]
    return f'<a href="/detail/{n}"><span class="price">1000万円</span> {address} 土地</a>'


YAMANASHI = _like(MOUNT, _yamanashi_card, ["山中湖"])


# ---------------------------------------------------------------- LIFULL賃貸
def _lifull_header(n, name=True, address=True):
    title = f'<span class="bukkenName">建物{n}</span>' if name else ""
    row = f"<tr><th>所在地</th><td>静岡県沼津市大岡{n}</td></tr>" if address else ""
    return f'<div class="moduleInner prg-building">{title}<table>{row}</table></div>'


def _lifull_building(inner):
    return f'<div class="mod-mergeBuilding--rent">{inner}</div>'


def _lifull_card(n, form):
    if form == "ok":
        return _lifull_building(f"{_lifull_header(n)}<table>{_lifull_room(n)}</table>")
    if form == "data-hrefなし":
        room = _lifull_room(n).replace(f' data-href="/chintai/room/b-{n}/"', "")
        return _lifull_building(f"{_lifull_header(n)}<table>{room}</table>")
    name, address = {"部屋の行なし・名前と所在地": (True, True), "部屋の行なし・名前だけ": (True, False),
                     "部屋の行なし・所在地だけ": (False, True), "部屋の行なし・名前も所在地もなし": (False, False)}[form]
    return _lifull_building(f"{_lifull_header(n, name, address)}<table></table>")


LIFULL6 = _like(LIFULL_RENT, _lifull_card)


# ---------------------------------------------------------------- SUUMO賃貸
def _suumo_card(n, form):
    title = f'<div class="cassetteitem_content-title">建物{n}</div>'
    address = f'<div class="cassetteitem_detail-col1">静岡県沼津市大岡{n}</div>'
    row = (f'<tr><td><span class="cassetteitem_price--rent">5万円</span>'
           f'<a class="cassetteitem_other-linktext" href="/chintai/jnc_{n}/">詳細を見る</a></td></tr>')
    table = f'<table class="cassetteitem_other"><tbody>{row}</tbody></table>'
    if form != "ok":
        table = '<table class="cassetteitem_other"><tbody></tbody></table>'
    if form == "名前だけ":
        address = ""
    if form == "所在地だけ":
        title = ""
    if form == "表が無い":
        table = ""
    if form == "thの行だけ":
        table = '<table class="cassetteitem_other"><tbody><tr><th>階</th></tr></tbody></table>'
    if form == "名前も所在地もなし":
        title = address = ""
    return f'<div class="cassetteitem">{title}{address}{table}</div>'


SUUMO6 = _like(SUUMO_RENT, _suumo_card)


# ---------------------------------------------------------------- 山林売買.net
def _net_card(n, form):
    link = f'<a href="forest_detail?id={n}">詳細</a>' if form in ("ok", "対象外") else ""
    town = "熱海市" if form == "対象外" else "三島市"
    address = f"<dt>所在地:</dt><dd>静岡県{town}{n}</dd>" if form != "リンクなし・価格だけ" else ""
    price = "<dt>価格:</dt><dd>100万円</dd>" if form != "リンクなし・所在地だけ" else ""
    return f'<div class="floatleft">{link}<dl>{address}{price}<dt>面積:</dt><dd>100坪</dd></dl></div>'


NET = Kind("sanrin_net_t", "https://www.sanrin.net/", lambda n: f"https://www.sanrin.net/forest_detail?id={n}",
           _net_card,
           lambda cards: ("".join(cards) + '<div class="floatright"><p>山林の売り方ガイド</p></div>'
                          '<div class="floatleft"><dl><dt>営業時間:</dt><dd>9時から</dd></dl></div>'),
           ["三島"], price=100)


# ---------------------------------------------------------------- 山林バンク
def _bank_card(n, form):
    card = SANRINBANK.card(n, "ok")
    return card.replace(f'<a href="/sanrin/{n}.html">詳細</a> ', "") if form == "リンクなし" else card


BANK = _like(SANRINBANK, _bank_card)


# ================================================================ 形が崩れた掲載は unseen に残る
BROKEN = {
    "日本マウント-別荘地名だけ": (MOUNT6, "別荘地名だけ"),
    "日本マウント-別荘地名に対象の語": (MOUNT6, "別荘地名に対象の語"),          # L7: 「」の中では決めない
    "日本マウント-別荘地名に市の名": (MOUNT6, "別荘地名に市の名"),
    "日本マウント-山梨の別荘地名だけ": (MOUNT6, "山梨の別荘地名だけ"),
    "日本マウント山梨-別荘地名だけ": (YAMANASHI, "別荘地名だけ"),
    "LIFULL賃貸-data-hrefなし": (LIFULL6, "data-hrefなし"),
    "LIFULL賃貸-部屋の行なし・名前と所在地": (LIFULL6, "部屋の行なし・名前と所在地"),
    "LIFULL賃貸-部屋の行なし・名前だけ": (LIFULL6, "部屋の行なし・名前だけ"),
    "LIFULL賃貸-部屋の行なし・所在地だけ": (LIFULL6, "部屋の行なし・所在地だけ"),
    "SUUMO賃貸-部屋の行なし・名前と所在地": (SUUMO6, "部屋の行なし"),
    "SUUMO賃貸-部屋の行なし・名前だけ": (SUUMO6, "名前だけ"),
    "SUUMO賃貸-部屋の行なし・所在地だけ": (SUUMO6, "所在地だけ"),
    "SUUMO賃貸-表が無い": (SUUMO6, "表が無い"),
    "SUUMO賃貸-thの行だけ": (SUUMO6, "thの行だけ"),
    "山林売買.net-リンクなし・価格と所在地": (NET, "リンクなし・価格と所在地"),
    "山林売買.net-リンクなし・価格だけ": (NET, "リンクなし・価格だけ"),
    "山林売買.net-リンクなし・所在地だけ": (NET, "リンクなし・所在地だけ"),
    "山林バンク-物件Noありリンクなし": (BANK, "リンクなし"),
}


# L6・K1・C3: 消滅にせず unseen に残し、読めないカード1件。戻れば元の検出日・新着0
@pytest.mark.parametrize("name", BROKEN)
def test_broken_but_still_listed_stays_unseen(monkeypatch, tmp_path, name):
    kind, form = BROKEN[name]
    site = Site(kind, monkeypatch, tmp_path)
    site.first_run(1, 2, 3)
    row = site.run(1, (2, form))
    assert not site.urls(2) & set(site.records("archive"))
    assert kind.base not in site.records("keys")                 # 一覧のURLを物件のURLにしない
    assert (row["state"], site.records("archive"), site.env["gone"]) == (fs.LIMITED, {}, [])
    assert set(site.records("keys")) == site.urls(1)
    assert set(site.records("unseen")) == site.urls(2, 3)
    assert "読めないカード1件" in row["note"] and (row["added_cnt"], site.env["rc"]) == (0, 0)
    settles(site)


# L6: 同じ建物の一部の部屋だけ data-href が無い。読めた部屋は残り、無い部屋は unseen
def test_lifull_rent_one_room_without_href_in_a_building(monkeypatch, tmp_path):
    site = Site(LIFULL6, monkeypatch, tmp_path)
    site.first_run(1, 2, 4)
    bare = _lifull_room(4).replace(' data-href="/chintai/room/b-4/"', "")
    mixed = _lifull_building(f"{_lifull_header(2)}<table>{_lifull_room(2)}{bare}</table>")
    monkeypatch.setattr(watch, "fetch", lambda url, s: (200, sp.doc(_lifull_card(1, "ok") + mixed)))
    row = site.run(1)
    assert not site.urls(4) & set(site.records("archive"))
    assert row["state"] == fs.LIMITED and "読めないカード1件" in row["note"]
    assert set(site.records("keys")) == site.urls(1, 2) and set(site.records("unseen")) == site.urls(4)


# ================================================================ 数えない物・本当に消えた掲載
# L5・L6: 印も名前も所在地も無い枠は数えない。完了のままで、無くなった物件は消滅
@pytest.mark.parametrize("kind,form", [
    (LIFULL6, "部屋の行なし・名前も所在地もなし"), (SUUMO6, "名前も所在地もなし"),
], ids=["LIFULL賃貸", "SUUMO賃貸"])
def test_building_without_any_mark_is_not_counted(monkeypatch, tmp_path, kind, form):
    site = Site(kind, monkeypatch, tmp_path)
    site.first_run(1, 2, 3)
    row = site.run(1, (2, form))
    assert (row["state"], row["fetched"]) == (fs.DONE, 1) and "読めないカード" not in row["note"]
    assert set(site.records("archive")) == site.urls(2, 3)


@pytest.mark.parametrize("kind", [MOUNT6, YAMANASHI, LIFULL6, SUUMO6, NET, BANK],
                         ids=["日本マウント", "日本マウント山梨", "LIFULL賃貸", "SUUMO賃貸", "山林売買.net", "山林バンク"])
def test_really_gone_listing_vanishes(monkeypatch, tmp_path, kind):
    site = Site(kind, monkeypatch, tmp_path)
    site.first_run(1, 2, 3)
    row = site.run(1)
    assert (row["state"], row["fetched"], row["added_cnt"]) == (fs.DONE, 1, 0)
    assert "読めないカード" not in row["note"]
    assert set(site.records("archive")) == site.urls(2, 3) and set(site.records("keys")) == site.urls(1)


# L6: 市町村名を読めて対象外の掲載は、今までどおり対象外＝完了で消滅
@pytest.mark.parametrize("kind,form", [(MOUNT6, "対象外の市町"), (MOUNT6, "対象外の市町と別荘地名"),
                                       (YAMANASHI, "対象外の市町"), (NET, "対象外")],
                         ids=["日本マウント", "日本マウント-別荘地名に対象の語", "日本マウント山梨", "山林売買.net"])
def test_readable_out_of_area_is_still_excluded(monkeypatch, tmp_path, kind, form):
    site = Site(kind, monkeypatch, tmp_path)
    site.first_run(1, 2)
    row = site.run(1, (2, form))
    assert row["state"] == fs.DONE and "読めないカード" not in row["note"]
    assert set(site.records("archive")) == site.urls(2)


# ================================================================ LIFULL賃貸: 内側の枠は建物に数えない
def _nested(shape):
    def card(n, form):
        head, rooms = _lifull_header(n), f"<table>{_lifull_room(n)}</table>"
        inner = lambda body: f'<div class="mod-mergeBuilding__inner">{body}</div>'
        if shape == "内側に部屋の表":
            return _lifull_building(head + inner(rooms))
        if shape == "内側にリンクだけ":
            return _lifull_building(head + rooms + inner(f'<a href="/chintai/b-{n}/">建物の詳細</a>'))
        if shape == "内側に価格だけ":
            return _lifull_building(head + rooms + inner('<span class="price">5万円</span>'))
        return _lifull_building(inner(head) + rooms)           # 内側に見出し部（部屋の行は外側）
    return card


# L6: 別の建物の枠の内側にある mergeBuilding は建物として数えない（毎回「上限・範囲制限」にしない）
@pytest.mark.parametrize("shape", ["内側に部屋の表", "内側にリンクだけ", "内側に価格だけ", "内側に見出し部"])
def test_lifull_rent_inner_block_is_not_another_building(monkeypatch, tmp_path, shape):
    site = Site(_like(LIFULL_RENT, _nested(shape)), monkeypatch, tmp_path)
    site.first_run(1, 2, 3)              # 完了・3件・読めないカードなし
    row = site.run(1)
    assert (row["state"], row["fetched"]) == (fs.DONE, 1) and "読めないカード" not in row["note"]
    assert set(site.records("archive")) == site.urls(2, 3)


# ================================================================ いい部屋ネット（根拠未登録＝読み取りの段の数だけ）
EHEYA = "https://www.eheya.net/shizuoka/area/22206/search/"


def _eheya_building(name, address, room=None):
    title = '<a class="styles_cassetteTitle__a"><h2>建物x</h2></a>' if name else ""
    where = '<div data-testid="InfoContent_address">静岡県三島市9</div>' if address else ""
    rooms = "" if room is None else (
        f'<div data-testid="BuildingCassette_propertyCassette"><a href="/detail/{room}/">詳細</a>'
        '<span class="styles_rentPrice__a">5</span><span class="styles_rentUnit__a">万円</span></div>')
    return f'<div class="styles_buildingCassetteWrapper__a">{title}{where}{rooms}</div>'


# L6: 部屋の行が0の建物は、建物名か所在地があれば「読めない」1枚。どちらも無ければ数えない
@pytest.mark.parametrize("name,address,unreadable", [(True, True, 1), (True, False, 1), (False, True, 1),
                                                     (False, False, 0)],
                         ids=["名前と所在地", "名前だけ", "所在地だけ", "どちらも無い"])
def test_eheya_building_without_rooms_is_counted(monkeypatch, name, address, unreadable):
    pages, take = [], fs.Tally.take

    def observe(self, page):
        pages.append(page)
        return take(self, page)

    def refuse(url, session):
        raise AssertionError(f"取りに行かない: {url}")

    monkeypatch.setattr(fs.Tally, "take", observe)
    monkeypatch.setattr(watch, "fetch", refuse)
    cards = _eheya_building(True, True, room=1) + _eheya_building(name, address)
    with pytest.raises(fs.Incomplete) as e:
        watch.parse_eheya(sp.doc(f'<div class="logs_bukken_list">{cards}</div>'), EHEYA, [], sp.FILTERS, object())
    assert "根拠未登録" in e.value.reason
    (page,) = pages
    assert (len(page.props), page.unreadable, page.excluded, len(page.card_keys)) == (
        1, unreadable, 0, 1 + unreadable)


# L7: 市町村名が「」の外にあれば、別荘地名が付いても今までどおり残る
def test_mount_municipality_before_resort_name_is_listed(monkeypatch, tmp_path):
    site = Site(MOUNT6, monkeypatch, tmp_path)
    site.first_run(1, 2)
    row = site.run(1, (2, "市町の後ろに別荘地名"))
    assert (row["state"], row["fetched"]) == (fs.DONE, 2) and "読めないカード" not in row["note"]
    assert set(site.records("keys")) == site.urls(1, 2)


# ================================================================ LIFULL賃貸: 包む枠・内側の枠・見出し部の無い建物（L7）
def _wrapped(shape):
    """一覧全体を mergeBuilding の枠が包み、建物の中にも mergeBuilding の枠がある一覧。"""
    def inner(body):
        return f'<div class="mod-mergeBuilding__inner">{body}</div>'

    def card(n, form):
        rooms = f"<table>{_lifull_room(n)}</table>"
        if form == "見出し部なし":
            return _lifull_building(rooms)
        if form == "見出し部なし・内側に部屋の表":
            return _lifull_building(inner(rooms))
        if form == "部屋の行なし":
            return _lifull_building(_lifull_header(n) + "<table></table>")
        body = inner(rooms) if shape == "内側に部屋の表" else rooms + inner(f'<a href="/chintai/b-{n}/">建物の詳細</a>')
        return _lifull_building(_lifull_header(n) + body)

    return Kind(LIFULL_RENT.sid, LIFULL_RENT.base, LIFULL_RENT.url, card,
                lambda cards: f'<div class="mod-mergeBuildingList">{"".join(cards)}</div>', LIFULL_RENT.keywords)


def _saved(site):
    """保存された記録の (url, 所在地)。同じ部屋が別の建物の名で二重に保存されれば増える。"""
    return sorted((r["url"], r["location"]) for r in site._read("snap")["keys"].values())


def _own(site, *nums):
    return sorted((site.kind.url(n), f"静岡県沼津市大岡{n}") for n in nums)


SHAPES = ["内側にリンクだけ", "内側に部屋の表"]


# L7: 見出し部1つにつき建物1つ。包む枠は建物に数えず、各部屋は自分の建物の所在地で1回だけ
@pytest.mark.parametrize("shape", SHAPES)
def test_lifull_rent_wrapper_is_not_a_building(monkeypatch, tmp_path, shape):
    site = Site(_wrapped(shape), monkeypatch, tmp_path)
    site.first_run(1, 2, 3)
    assert _saved(site) == _own(site, 1, 2, 3)
    row = site.run(1)
    assert (row["state"], row["fetched"]) == (fs.DONE, 1) and "読めないカード" not in row["note"]
    assert _saved(site) == _own(site, 1) and set(site.records("archive")) == site.urls(2, 3)


# L7・L6: 包む枠の中でも、見出し部の無い建物・部屋の行の無い建物は「読めない」1枚（内側の枠で二重に数えない）
@pytest.mark.parametrize("form", ["見出し部なし", "見出し部なし・内側に部屋の表", "部屋の行なし"])
@pytest.mark.parametrize("shape", SHAPES)
def test_lifull_rent_broken_building_inside_wrapper(monkeypatch, tmp_path, shape, form):
    site = Site(_wrapped(shape), monkeypatch, tmp_path)
    site.first_run(1, 2, 3)
    row = site.run(1, (2, form))
    assert not site.urls(2) & set(site.records("archive"))
    assert (row["state"], site.records("archive")) == (fs.LIMITED, {})
    assert "読めないカード1件" in row["note"] and _saved(site) == _own(site, 1)
    assert set(site.records("unseen")) == site.urls(2, 3)
    settles(site)
