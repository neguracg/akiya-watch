# -*- coding: utf-8 -*-
"""契約L: 印の欠けた形で掲載中の物件が、数えられずに（または読み違えて対象外になって）消滅しない（AKIYA-20261225-ERV02）。

# @owns 「掲載中の物件を数え漏れ・読み違いで消滅にしない」保証の独立試験（run() の入口）

正本: docs/tasks/20261225_contract.md の L（と K・C3・C4）。根拠: SPEC §9「全カードを数え、捨てるカードは
対象外か読めないかに分ける」。合成HTMLだけ。ネットワーク・実時間は使わない。
物件の番号: 1=そのまま載る物件a / 2=2回目に形が崩れる物件b / 3=一覧から本当に無くなる物件c。
"""
import json
from datetime import date

import pytest

import fetchstate as fs
import pacing
import synth_pages as sp
import watch

OLD_SEEN = "2024-01-05"


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    pacing._RESUME.clear()
    monkeypatch.setattr(watch, "robots_allowed", lambda url, session: True)
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    yield
    pacing._RESUME.clear()


# ================================================================ 実在アダプタ別の合成HTML
# card(n, form) は form="ok" が通常の形。nav は物件の印（詳細リンク・価格欄・物件番号）が1つも無い枠。
class Kind:
    def __init__(self, sid, base, url, card, page, keywords, price=None):
        self.sid, self.base, self.url, self.card, self.page = sid, base, url, card, page
        self.keywords, self.price = keywords, price


def _mano_card(n, form):
    price = "" if form.startswith("価格欄なし") else '<p class="item-price">500 万円</p>'
    title, loc = "中古住宅", f"<tr><th>所在地</th><td>沼津市大岡{n}</td></tr>"
    if form == "価格欄なし・所在地なし":
        title, loc = "海の見える町の中古住宅", ""
    return (f'<li class="estate-item"><h3 class="item-title">{title}</h3>{price}<a href="/estate/post-{n}/">詳細</a>'
            f'<table class="item-table">{loc}<tr><th>土地面積</th><td>400㎡</td></tr></table></li>')


MANO = Kind("mano_t", "https://manokaihatsu.com/estate/", lambda n: f"https://manokaihatsu.com/estate/post-{n}/",
            _mano_card,
            lambda cards: f'<ul>{"".join(cards)}<li class="estate-item"><a href="/purchase/">買取のご案内</a></li></ul>',
            ["沼津"], price=500)


def _juwa_card(n, form):
    price = {"ok": '<span class="yachin">340万円</span>', "価格欄なし": "応相談", "価格欄なし・空": "",
             "価格欄なし・所在地なし": "応相談"}[form]
    address = "" if form == "価格欄なし・所在地なし" else f"御殿場市深沢{n}"
    link = f"syousai/0/{n}dat.html"
    return (f'<tr><td><a href="{link}">Bt{n}</a></td><td>{price}</td><td>{address}</td><td>253m<sup>2</sup></td>'
            f'<td>宅地 無指定</td><td>更地 相談</td><td><a href="{link}">詳細</a></td></tr>')


JUWA = Kind("juwa_t", "https://www.10wa.co.jp/tochi/list.html",
            lambda n: f"https://www.10wa.co.jp/tochi/syousai/0/{n}dat.html", _juwa_card,
            lambda cards: ('<table class="station-table"><tr><th>物件番号</th><th>価格</th><th>住所</th></tr>'
                           f'{"".join(cards)}<tr><td colspan="6">お問い合わせはお電話で</td></tr></table>'),
            ["御殿場"], price=340)


def _yama_card(n, form):
    title = f"山林物件{n} 静岡県周智郡森町{n}"
    link = f'<a href="https://yamaichiba.com/x/{n}/">'
    if form == "見出しが空":
        return f'<article class="list-article"><h2>{link}</a></h2><p>公簿面積 1.00ha</p></article>'
    if form == "見出しが無い":
        return f'<article class="list-article">{link}詳細</a><p>公簿面積 1.00ha</p></article>'
    return f'<article class="list-article"><h2>{link}{title}</a></h2><p>公簿面積 1.00ha</p></article>'


YAMA = Kind("yamaichiba_t", "https://yamaichiba.com/category/sanrin-shizuoka/",
            lambda n: f"https://yamaichiba.com/x/{n}/", _yama_card,
            lambda cards: ("".join(cards) + '<article class="list-article"><h2>'
                           '<a href="https://yamaichiba.com/news/1/">年末年始のお知らせ</a></h2></article>'),
            ["森町"])


def _suumo_rent_card(n, form):
    link = "" if form == "詳細リンクなし" else (
        f'<a class="cassetteitem_other-linktext" href="/chintai/jnc_{n}/">詳細を見る</a>')
    return (f'<div class="cassetteitem"><div class="cassetteitem_content-title">建物{n}</div>'
            f'<div class="cassetteitem_detail-col1">静岡県沼津市大岡{n}</div><table class="cassetteitem_other">'
            '<tbody><tr><th>階</th><th>賃料</th></tr>'
            f'<tr><td><span class="cassetteitem_price--rent">5万円</span>{link}</td></tr></tbody></table></div>')


SUUMO_RENT = Kind("suumo_rent_t", "https://suumo.jp/chintai/shizuoka/sc_numazu/",
                  lambda n: f"https://suumo.jp/chintai/jnc_{n}/", _suumo_rent_card,
                  lambda cards: "".join(cards), ["沼津"])


def _lifull_room(n):
    return (f'<tr class="prg-room" data-href="/chintai/room/b-{n}/"><td class="price">5万円</td>'
            '<td class="layout">4LDK 80m²</td></tr>')


def _lifull_rent_card(n, form):
    head = (f'<div class="moduleInner prg-building"><span class="bukkenName">建物{n}</span><table><tr><th>所在地</th>'
            f'<td>静岡県沼津市大岡{n}</td></tr></table></div>')
    if form == "見出し部なし":
        return f'<div class="mod-mergeBuilding--rent"><table>{_lifull_room(n)}</table></div>'
    if form == "見出し部なし・部屋の行なし":
        return f'<div class="mod-mergeBuilding--rent"><a href="/chintai/b-{n}/">詳細</a></div>'
    return f'<div class="mod-mergeBuilding--rent">{head}<table>{_lifull_room(n)}</table></div>'


LIFULL_RENT = Kind("lifull_rent_t", "https://www.homes.co.jp/chintai/shizuoka/numazu-city/list/",
                   lambda n: f"https://www.homes.co.jp/chintai/room/b-{n}/", _lifull_rent_card,
                   lambda cards: "".join(cards) + '<div class="prg-guide"><p>ご利用の案内</p></div>', ["沼津"])


def _sanrinbank_card(n, form):
    number = "" if form == "物件Noなし" else f"物件No. {n} "
    return (f'<li><a href="/sanrin/{n}.html">詳細</a> {number}所在地 静岡県三島市{n} 地 目 山林 '
            '面 積 100坪 価 格 50万円</li>')


SANRINBANK = Kind("sanrinbank_t", "https://sanrinbank.jp/", lambda n: f"https://sanrinbank.jp/sanrin/{n}.html",
                  _sanrinbank_card,
                  lambda cards: (f'<ul class="advise-list">{"".join(cards)}'
                                 '<li><a href="/guide.html">ご利用の案内</a></li></ul>'),
                  ["三島"])


def _relinked(n, form, body):
    """日本マウント・いなかも: 一覧の直下のリンクが /detail/ でない形。"""
    number = f"物件No.{n} " if "物件No" in form else ""
    price = '<span class="price">1000万円</span> ' if "価格" in form else ""
    return f'<a href="/inquiry/{n}">{price}{number}{body}</a>'


def _mount_card(n, form):
    body = f"静岡県沼津市西浦{n} 土地"
    if form == "ok":
        return f'<a href="/detail/{n}"><span class="price">1000万円</span> {body}</a>'
    return _relinked(n, form, body)


MOUNT = Kind("resort_estate_t", "https://resort-estate.com/select/mode:shizuoka",
             lambda n: f"https://resort-estate.com/detail/{n}", _mount_card,
             lambda cards: f'<div class="bukken-items">{"".join(cards)}<a href="/guide">ご利用案内</a></div>', ["沼津"])


def _inaka_card(n, form):
    body = f"沼津市 西浦{n} 土地 1000万円"
    if form == "市町村名なし":
        return f'<a href="/detail/{n}">☆ 値下げしました 別荘地 土地 1000万円</a>'
    if form.startswith("前置き "):
        return f'<a href="/detail/{n}">☆ {form[4:]} {body}</a>'
    if form == "対象外の市町":
        return f'<a href="/detail/{n}">☆ 富士市 大淵{n} 土地 1000万円</a>'
    if form == "ok":
        return f'<a href="/detail/{n}">☆ {body}</a>'
    return _relinked(n, form, f"沼津市 西浦{n} 土地")


def _inaka_page(cards):
    n = len(cards)   # 宣言件数は印の欠けた掲載も含む
    return (f'<div class="serch-result">検索結果{n}件 {n}件を表示</div><div class="bukken-items">{"".join(cards)}'
            '<a href="/guide">ご利用案内</a></div>'
            '<nav class="pager"><ul class="pagination"><li><span class="current">1</span></li></ul></nav>')


INAKA = Kind("resortbukken_t", "https://resort-bukken.com/izu", lambda n: f"https://resort-bukken.com/detail/{n}",
             _inaka_card, _inaka_page, ["沼津", "三島", "函南"])


def _takane_card(n, form):
    price, note = "500 万円", ""
    if form.startswith("備考 "):
        price, note = "応相談", form[3:]
    elif form.startswith("価格欄 "):
        price = form[4:]
    elif form.startswith("現況欄 "):
        price, note = "-", form[4:]
    elif form.startswith("価格あり・現況欄 "):
        note = form.split(" ", 1)[1]
    head = (f'<tr><td rowspan="2"><a href="p{n}/details.html" title="物件詳細"><img src="p{n}.jpg"></a></td>'
            '<td>詳細種別</td><td>所在地／名称</td><td>土地面積</td><td>販売価格</td><td>備考</td></tr>')
    return head + (f'<tr><td>売土地</td><td><a href="p{n}/details.html" title="静岡県御殿場市大岡{n} 売地">'
                   f'静岡県御殿場市大岡{n}</a></td><td>400.00㎡</td><td>{price}</td><td>{note}</td></tr>')


TAKANE = Kind("takane_t", "http://www.takane-re.jp/tochi/gotenba.html",
              lambda n: f"http://www.takane-re.jp/tochi/p{n}/details.html", _takane_card,
              lambda cards: f'<table><tr><td>物件一覧</td></tr>{"".join(cards)}</table>', ["御殿場"])

KINDS = {"真野": MANO, "住和": JUWA, "山いちば": YAMA, "SUUMO賃貸": SUUMO_RENT, "LIFULL賃貸": LIFULL_RENT,
         "山林バンク": SANRINBANK, "日本マウント": MOUNT, "いなかも": INAKA, "高根": TAKANE}


# ================================================================ run() を回す道具
class Site:
    def __init__(self, kind, monkeypatch, tmp_path):
        self.kind, self.listing = kind, []
        self.env = sp.setup_run(monkeypatch, tmp_path,
                                [sp.site(kind.sid, kind.base, filter_keywords=list(kind.keywords))])

        def fetch(url, session):
            if url != kind.base:             # 詳細頁（山いちば）は取れない扱い
                return 404, ""
            return 200, sp.doc(kind.page([kind.card(n, form) for n, form in self.listing]))

        monkeypatch.setattr(watch, "fetch", fetch)

    def run(self, *listing):
        """listing は (番号, 形) の並び。番号だけなら通常の形。"""
        self.listing = [(x, "ok") if isinstance(x, int) else x for x in listing]
        pacing._RESUME.clear()
        self.env["rc"] = watch.run(dry_run=False, only="")
        (self.row,) = self.env["rows"]
        return self.row

    def urls(self, *nums):
        return {self.kind.url(n) for n in nums}

    def _read(self, folder):
        path = self.env[folder] / f"{self.kind.sid}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def records(self, name):
        """保存された記録を url→記録 で返す。name は keys / unseen / archive。"""
        data = self._read("arch") if name == "archive" else self._read("snap").get(name, {})
        return {r["url"]: r for r in data.values()}

    def first_run(self, *nums):
        """全件が通常の形の初回。印の無い枠は数えない。検出日は過去にしておく。"""
        row = self.run(*nums)
        assert (row["state"], row["fetched"]) == (fs.DONE, len(nums))
        assert "読めないカード" not in row["note"]
        assert set(self.records("keys")) == self.urls(*nums)
        if self.kind.price is not None:
            assert {r["price_man"] for r in self.records("keys").values()} == {self.kind.price}
        data = self._read("snap")
        for r in data["keys"].values():
            r["first_seen"] = OLD_SEEN
        (self.env["snap"] / f"{self.kind.sid}.json").write_text(json.dumps(data, ensure_ascii=False),
                                                                encoding="utf-8")

    def first_seen(self, name):
        return {u: r["first_seen"] for u, r in self.records(name).items()}


def settles(site):
    """bが通常の形に戻り、cは無いままの完了の回。cだけが消滅で、bは元の検出日のまま新着でない。"""
    row = site.run(1, 2)
    assert (row["state"], row["added_cnt"], site.env["rc"]) == (fs.DONE, 0, 0)
    assert set(site.records("archive")) == site.urls(3) and site.records("unseen") == {}
    assert site.first_seen("keys") == {u: OLD_SEEN for u in site.urls(1, 2)}
    assert {r["removed_on"] for r in site.records("archive").values()} == {date.today().isoformat()}


# ================================================================ L1・L2: 掲載中なのに形が崩れた → 読めない
UNREADABLE = {
    "真野-価格欄なし・所在地なし": ("真野", "価格欄なし・所在地なし"),
    "住和-価格欄なし・所在地なし": ("住和", "価格欄なし・所在地なし"),
    "山いちば-見出しが空": ("山いちば", "見出しが空"),
    "山いちば-見出しが無い": ("山いちば", "見出しが無い"),
    "SUUMO賃貸-詳細リンクなし": ("SUUMO賃貸", "詳細リンクなし"),
    "LIFULL賃貸-見出し部なし": ("LIFULL賃貸", "見出し部なし"),
    "LIFULL賃貸-見出し部も部屋の行もなし": ("LIFULL賃貸", "見出し部なし・部屋の行なし"),
    "山林バンク-物件Noなし": ("山林バンク", "物件Noなし"),
    "日本マウント-物件Noと価格": ("日本マウント", "物件No・価格"),
    "日本マウント-物件Noだけ": ("日本マウント", "物件No"),
    "日本マウント-価格だけ": ("日本マウント", "価格"),
    "いなかも-物件Noと価格": ("いなかも", "物件No・価格"),
    "いなかも-物件Noだけ": ("いなかも", "物件No"),
    "いなかも-価格だけ": ("いなかも", "価格"),
    "いなかも-市町村名なし": ("いなかも", "市町村名なし"),        # L2
    "高根-備考に成約済の文": ("高根", "備考 成約済の区画もあります"),   # L2
    "高根-備考に売止の文": ("高根", "備考 売止の予定はありません"),
    "高根-備考に申込の文": ("高根", "備考 申込順に受け付けます"),
}


# L1・L2・K1・C3: 消滅にせず unseen に残し、読めないカードに数える。戻れば元の検出日・新着0
@pytest.mark.parametrize("name", UNREADABLE)
def test_broken_but_still_listed_stays_unseen(monkeypatch, tmp_path, name):
    kind_name, form = UNREADABLE[name]
    site = Site(KINDS[kind_name], monkeypatch, tmp_path)
    site.first_run(1, 2, 3)
    row = site.run(1, (2, form))                       # c は本当に無い
    assert not site.urls(2) & set(site.records("archive"))
    assert (row["state"], site.records("archive"), site.env["gone"]) == (fs.LIMITED, {}, [])
    assert set(site.records("keys")) == site.urls(1)
    assert site.first_seen("unseen") == {u: OLD_SEEN for u in site.urls(2, 3)}
    assert "読めないカード1件" in row["note"] and (row["added_cnt"], site.env["rc"]) == (0, 0)
    settles(site)


# L1: 見出し部の無い建物は、部屋の行の数だけ読めない
def test_lifull_rent_building_without_header_counts_each_room(monkeypatch, tmp_path):
    site = Site(LIFULL_RENT, monkeypatch, tmp_path)
    site.first_run(1, 2, 4)
    two_rooms = f'<div class="mod-mergeBuilding--rent"><table>{_lifull_room(2)}{_lifull_room(4)}</table></div>'
    monkeypatch.setattr(watch, "fetch", lambda url, s: (200, sp.doc(_lifull_rent_card(1, "ok") + two_rooms)))
    row = site.run(1)
    assert not site.urls(2, 4) & set(site.records("archive"))
    assert row["state"] == fs.LIMITED and "読めないカード2件" in row["note"]
    assert set(site.records("unseen")) == site.urls(2, 4)


# ================================================================ L1: 価格の印だけ欠けた → 価格不明で残る
@pytest.mark.parametrize("kind_name,form", [("真野", "価格欄なし"), ("住和", "価格欄なし"), ("住和", "価格欄なし・空")],
                         ids=["真野", "住和-数値でない", "住和-空欄"])
def test_priceless_but_still_listed_is_kept_without_price(monkeypatch, tmp_path, kind_name, form):
    site = Site(KINDS[kind_name], monkeypatch, tmp_path)
    site.first_run(1, 2, 3)
    row = site.run(1, (2, form))
    assert not site.urls(2) & set(site.records("archive"))
    kept = site.records("keys")
    assert set(kept) == site.urls(1, 2)
    assert (kept[site.kind.url(2)]["price_man"], kept[site.kind.url(1)]["price_man"]) == (None, site.kind.price)
    assert (row["state"], row["added_cnt"], row["fetched"], site.env["rc"]) == (fs.DONE, 0, 2, 0)
    assert "読めないカード" not in row["note"]
    assert site.first_seen("keys") == {u: OLD_SEEN for u in site.urls(1, 2)}
    assert set(site.records("archive")) == site.urls(3)          # 本当に無い c だけが消滅
    settles(site)


# ================================================================ 本当に消えた掲載は消滅になる
# 印の無いナビ・案内の枠があっても完了のまま（数えない）で、無くなった物件は消滅
@pytest.mark.parametrize("name", KINDS)
def test_really_gone_listing_vanishes_and_navigation_is_not_counted(monkeypatch, tmp_path, name):
    site = Site(KINDS[name], monkeypatch, tmp_path)
    site.first_run(1, 2, 3)
    row = site.run(1)
    assert (row["state"], row["fetched"], row["added_cnt"]) == (fs.DONE, 1, 0)
    assert "読めないカード" not in row["note"]
    assert set(site.records("archive")) == site.urls(2, 3) and site.records("unseen") == {}
    assert set(site.records("keys")) == site.urls(1)


# ================================================================ L2: 高根の「欄全体がその表示」
# L2: 欄（td）全体が成約・売止・申込の表示なら、今までどおり対象外＝完了で消滅
@pytest.mark.parametrize("form", [f"{column} {word}" for column in ("価格欄", "現況欄")
                                  for word in ("成約済", "売止", "申込あり", "申込中", "申込済")])
def test_takane_whole_cell_status_is_excluded_and_vanishes(monkeypatch, tmp_path, form):
    site = Site(TAKANE, monkeypatch, tmp_path)
    site.first_run(1, 2)
    row = site.run(1, (2, form))
    assert (row["state"], row["fetched"]) == (fs.DONE, 2)
    assert "読めないカード" not in row["note"]
    assert set(site.records("archive")) == site.urls(2) and set(site.records("keys")) == site.urls(1)


# L2: 価格が数値の行は、申込などの表示があっても今までどおり残す
def test_takane_priced_row_with_status_is_kept(monkeypatch, tmp_path):
    site = Site(TAKANE, monkeypatch, tmp_path)
    site.first_run(1, 2)
    row = site.run(1, (2, "価格あり・現況欄 申込済"))
    assert (row["state"], set(site.records("keys"))) == (fs.DONE, site.urls(1, 2))


# ================================================================ L2: いなかもの所在地
def _parse_inaka(monkeypatch, body):
    monkeypatch.setattr(watch, "fetch", lambda url, s: (404, ""))
    html = sp.doc(_inaka_page([f'<a href="/detail/2">☆ {body}</a>']))
    return watch.parse_resort_bukken(html, INAKA.base, list(INAKA.keywords), sp.FILTERS, object())


# L2: 所在地は最初の市町村名の語とその次の語。前置きが付いても同じ。text・key は今の作り方のまま
@pytest.mark.parametrize("prefix", ["", "新着 ", "値下げ ", "新着 値下げ ", "三島市まで10分 "],
                         ids=["なし", "新着", "値下げ", "2語", "市町村名だが住所でない語"])
def test_inaka_location_ignores_leading_words(monkeypatch, prefix):
    body = f"{prefix}沼津市 西浦2 土地 1000万円"
    out = _parse_inaka(monkeypatch, body)
    assert (len(out), out.excluded, out.unreadable) == (1, 0, 0)
    assert out[0]["location"] == "沼津市 西浦2"
    assert (out[0]["text"], out[0]["key"]) == (body, f"{INAKA.url(2)}|{body}")


# L2: 今読めている形の所在地は変えない
@pytest.mark.parametrize("address", ["沼津市 西浦2", "函南町 畑毛", "田方郡函南町 畑毛", "静岡県沼津市 大岡"])
def test_inaka_readable_location_is_unchanged(monkeypatch, address):
    out = _parse_inaka(monkeypatch, f"{address} 土地 1000万円")
    assert [p["location"] for p in out] == [address]


# L2: 前置きが付いた掲載中の物件は、対象外にならず一覧に残る
@pytest.mark.parametrize("prefix", ["新着", "新着 値下げ"])
def test_inaka_prefixed_listing_stays_listed(monkeypatch, tmp_path, prefix):
    # key は本文の先頭を含み、L2 は key を変えないので、ここでは旧 key の消滅欄は固定しない（契約の穴）
    site = Site(INAKA, monkeypatch, tmp_path)
    site.first_run(1, 2)
    row = site.run(1, (2, f"前置き {prefix}"))
    assert set(site.records("keys")) == site.urls(1, 2)
    assert site.records("keys")[site.kind.url(2)]["location"] == "沼津市 西浦2"
    assert (row["state"], row["fetched"]) == (fs.DONE, 2)


# L2: 市町村名を読めて対象外の掲載は、今までどおり対象外＝完了で消滅
def test_inaka_out_of_area_is_still_excluded(monkeypatch, tmp_path):
    site = Site(INAKA, monkeypatch, tmp_path)
    site.first_run(1, 2)
    row = site.run(1, (2, "対象外の市町"))
    assert row["state"] == fs.DONE and "読めないカード" not in row["note"]
    assert set(site.records("archive")) == site.urls(2)
