# -*- coding: utf-8 -*-
"""単位2の独立判定の差し戻し（A-1・A-2・B-1・B-2・B-3）の再現試験。実装担当が書いた（固定の独立試験ではない）。

合成HTMLと偽の通信だけ。ネットワークに出ない。
"""
import pytest
import requests
from requests.adapters import BaseAdapter
from requests.models import Response

import carryover
import fetchstate as fs
import history
import pacing
import synth_pages as sp
import watch


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    pacing._RESUME.clear()
    monkeypatch.setattr(watch.time, "sleep", lambda s: None)
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    yield
    pacing._RESUME.clear()


# ---------------------------------------------------------------- B-1 転送先の robots
class _Wire(BaseAdapter):
    """requests の実際の転送処理を通すための偽の配線。送った URL を全部記録する。"""

    def __init__(self, moves, robots="User-agent: *\nDisallow: /ng/\n"):
        super().__init__()
        self.moves, self.robots, self.sent = moves, robots, []

    def send(self, req, **kwargs):
        self.sent.append(req.url)
        r = Response()
        r.request, r.url, r.encoding, r._content_consumed = req, req.url, "utf-8", True
        path = req.url.split("h.example", 1)[1]
        if path == "/robots.txt":
            r.status_code, r._content = 200, self.robots.encode()
        elif path in self.moves:
            r.status_code, r._content = 302, b""
            r.headers["Location"] = self.moves[path]
        else:
            r.status_code, r._content = 200, b"<html>body</html>"
        return r

    def close(self):
        pass


_Session = requests.Session   # 差し替え前の本物（run の試験が requests.Session を差し替える）


def _session(wire):
    s = _Session()
    s.trust_env = False
    s.mount("https://", wire)
    return s


@pytest.mark.parametrize("moves", [{"/ok": "/ng/page"}, {"/ok": "/mid", "/mid": "https://h.example/ng/page"}],
                         ids=["1回で不可", "2回目で不可"])
def test_redirect_to_a_denied_url_is_not_sent(moves):
    wire = _Wire(moves)
    with pytest.raises(fs.RobotsDenied) as e:
        watch.fetch("https://h.example/ok", _session(wire))
    assert "/ng/page" in str(e.value)
    assert not [u for u in wire.sent if "/ng/" in u]


def test_redirect_to_an_allowed_url_is_followed():
    wire = _Wire({"/ok": "/next"})
    assert watch.fetch("https://h.example/ok", _session(wire)) == (200, "<html>body</html>")
    assert wire.sent[-1] == "https://h.example/next"


def test_redirect_loop_is_bounded():
    wire = _Wire({"/a": "/b", "/b": "/a"})
    status, _ = watch.fetch("https://h.example/a", _session(wire))
    assert status == 302
    assert len([u for u in wire.sent if not u.endswith("/robots.txt")]) == 6    # 最初の1回＋上限5回


def test_run_treats_a_denied_redirect_as_robots(monkeypatch, tmp_path):
    """1頁目の転送先が不可でも、行は1頁目が不可の時と同じ（前回分を出さない条件に当たる）。"""
    env = sp.setup_run(monkeypatch, tmp_path, [sp.site("u2_t", "https://h.example/ok")])
    wire = _Wire({"/ok": "/ng/page"})
    monkeypatch.setattr(watch.requests, "Session", lambda: _session(wire))
    watch.run()
    (row,) = env["rows"]
    assert (row["http"], row["state"], row["reason"]) == ("robots制限", fs.FAILED, "robots制限")


# ---------------------------------------------------------------- A-2 同じ中身の2頁目
def _rent_page1():
    cards = "".join(sp.SITES["suumo_rent"]["card"](i) for i in (1, 2))
    nav = ('<div class="pagination_set-nav"><ol><li>1</li><li><a href="/list/?page=2">2</a></li></ol>'
           '<p><a href="/list/?page=2">次へ</a></p></div>')
    return sp.doc(cards + nav)


def test_suumo_rent_repeated_second_page_is_partial(monkeypatch):
    first = _rent_page1()
    monkeypatch.setattr(watch, "fetch", lambda url, session: (200, first))
    with pytest.raises(fs.Incomplete) as e:
        watch.parse_suumo_rent(first, "https://suumo.jp/list/", [], sp.FILTERS, object())
    assert e.value.state == fs.PARTIAL


def test_suumo_rent_two_different_pages_is_done(monkeypatch):
    second = sp.doc(sp.SITES["suumo_rent"]["card"](3) + '<div class="pagination_set-nav"><ol>'
                    '<li><a href="/list/">1</a></li><li>2</li></ol></div>')
    monkeypatch.setattr(watch, "fetch", lambda url, session: (200, second))
    out = watch.parse_suumo_rent(_rent_page1(), "https://suumo.jp/list/", [], sp.FILTERS, object())
    assert (out.state, len(out)) == (fs.DONE, 3)


def _page(keys, **kw):
    return fs.Page(card_keys=list(keys), props=[{"key": k} for k in keys], **kw)


def test_repeated_page_does_not_count_toward_last_page():
    tally = fs.Tally(fs.Source("s", cap=5))
    assert tally.advance(_page("ab", pager=True, last_page=2, next_url="u2"), "u1", {"u1"}) == "u2"
    with pytest.raises(fs.Incomplete) as e:
        tally.advance(_page("ab", pager=True, last_page=2), "u2", {"u1", "u2"})
    assert e.value.state == fs.PARTIAL


# ---------------------------------------------------------------- B-3 件数に足りず、途中の頁が欠けている
# 裁定（2026-12-25 03:15）: 終端で累計が宣言件数に足りず、かつ最後以外の頁に1頁分未満があれば部分
SIZED = fs.Source("s", cap=5, page_size=20, has_declared=True)


def _ids(a, b):
    return [str(i) for i in range(a, b)]


def _walk_pages(source, *pages, **common):
    """頁の中身（識別子の並び）を順に取り込み、終端まで進めた一覧を返す。"""
    tally = fs.Tally(source)
    seen = {"u1"}
    for n, keys in enumerate(pages, 1):
        more = n < len(pages)
        page = _page(keys, pager=True, last_page=len(pages), next_url=f"u{n + 1}" if more else None, **common)
        assert tally.advance(page, f"u{n}", seen) == (f"u{n + 1}" if more else None)
        seen.add(f"u{n + 1}")
    return tally.result()


@pytest.mark.parametrize("pages", [
    [_ids(0, 20), _ids(20, 23), _ids(40, 60)],
    [_ids(0, 3), _ids(20, 40), _ids(40, 60)],
], ids=["途中の頁が短い", "1頁目が短い"])
def test_shortfall_with_a_short_page_before_the_last_is_partial(pages):
    with pytest.raises(fs.Incomplete) as e:
        _walk_pages(SIZED, *pages, declared=60)
    assert e.value.state == fs.PARTIAL


def test_short_page_is_done_when_the_declared_count_is_reached():
    out = _walk_pages(SIZED, _ids(0, 20), _ids(20, 23), _ids(23, 43), declared=43)
    assert (out.state, out.raw, out.declared) == (fs.DONE, 43, 43)


def test_shortfall_from_a_short_last_page_only_is_done():
    out = _walk_pages(SIZED, _ids(0, 20), _ids(20, 24), declared=25)
    assert (out.state, out.raw, out.declared) == (fs.LIMITED, 24, 25)   # 契約M1


def test_duplicate_cards_on_a_full_page_count_as_shown():
    out = _walk_pages(SIZED, _ids(0, 19) + ["0"], _ids(20, 40), declared=40)
    assert (out.state, out.raw) == (fs.DONE, 39)


def test_without_a_declared_count_short_pages_do_not_matter():
    out = _walk_pages(fs.Source("s", cap=5, page_size=20), _ids(0, 3), _ids(3, 6))
    assert (out.state, out.raw) == (fs.DONE, 6)


# ---------------------------------------------------------------- LIFULL賃貸は頁送りで終端を見る
_RENT = "https://www.homes.co.jp/chintai/x/list/"


def _lifull_rent(ids, page, total=2):
    rooms = "".join(
        f'<div class="mod-mergeBuilding--rent"><div class="moduleInner prg-building"><span class="bukkenName">b{i}</span>'
        f'<table><tr><th>所在地</th><td>静岡県函南町{i}</td></tr></table></div><table><tr class="prg-room" '
        f'data-href="/chintai/room/{i}/"><td class="price">5万円/-<br>無/無/-/-</td><td class="layout">3DK<br>60m²</td>'
        f'</tr></table></div>' for i in ids)
    nav = "".join(f'<li class="selected"><span>{n}</span></li>' if n == page else
                  f'<li><a data-page="{n}" href="?page={n}">{n}</a></li>' for n in range(1, total + 1))
    head = f'<link rel="next" href="{_RENT}?page={page + 1}">' if page < total else ""
    return sp.doc(f"{rooms}<ul>{nav}</ul>", head=head)


def _lifull_rent_two_pages(second):
    parse = lambda html: watch.parse_lifull_rent(html, _RENT, [], sp.FILTERS, object())
    with pytest.raises(pacing.Continue):
        parse(_lifull_rent([1, 2], 1))
    return parse(second)


def test_lifull_rent_repeated_second_page_is_partial():
    with pytest.raises(fs.Incomplete) as e:
        _lifull_rent_two_pages(_lifull_rent([1, 2], 2))
    assert e.value.state == fs.PARTIAL


def test_lifull_rent_two_different_pages_is_done():
    out = _lifull_rent_two_pages(_lifull_rent([3], 2))
    assert (out.state, len(out), out.declared) == (fs.DONE, 3, None)


# ---------------------------------------------------------------- A-1 次頁があるのに1頁目だけ読むサイト
def _no_fetch(monkeypatch):
    def refuse(url, session):
        raise AssertionError(f"2頁目以降は追わない: {url}")
    monkeypatch.setattr(watch, "fetch", refuse)


def _sn_card(i):
    return (f'<div class="list_row_border"><a href="/s_r_{i}/">物件</a><div class="list_row_right"><table>'
            f'<tr><th>所在地</th><td>静岡県三島市{i}</td></tr><tr><th>価格</th><td>500万円</td></tr></table></div></div>')


def _sn_member(i, link=True):
    title = f'<a href="../../../s_r_{i}/index.html">物件{i}</a>' if link else "会員様限定で公開中！"
    return (f'<div class="list_block3"><h3><span class="bukken_icon_only">会員限定</span> '
            f'<span class="bukken_icon_new">NEW</span>【{title}】</h3></div>')


def _sn_page(cards, declared, pages):
    pager = "".join(f'<li><a href="javascript:jumppage({n})">{n}</a></li>' for n in range(2, pages + 1))
    return sp.doc(f'<div class="kaiinbukken_count2">ご希望の条件で<span class="li-kennsuu">{declared}</span>件見つかりました</div>'
                  f'{"".join(cards)}<ul class="pager">{"<li><strong>1</strong></li>" + pager if pages > 1 else ""}</ul>')


def _parse(name, html, keywords=()):
    return getattr(watch, name)(html, "https://h.example/list/a/b/", list(keywords), sp.FILTERS, object())


def test_snjhkk_with_next_pages_is_limited(monkeypatch):
    _no_fetch(monkeypatch)
    out = _parse("parse_snjhkk", _sn_page([_sn_card(1), _sn_card(2), _sn_member(3)], declared=68, pages=3))
    assert (out.state, out.ending, len(out), out.excluded, out.unreadable) == (fs.LIMITED, "cap", 2, 1, 0)


def test_snjhkk_single_page_counts_member_only_blocks(monkeypatch):
    _no_fetch(monkeypatch)
    cards = [_sn_card(1), _sn_member(2), _sn_member(3, link=False), _sn_member(4, link=False)]
    out = _parse("parse_snjhkk", _sn_page(cards, declared=4, pages=1))
    assert (out.state, len(out), out.excluded, out.unreadable, out.raw) == (fs.DONE, 1, 3, 0, 4)


def test_snjhkk_block_without_member_mark_is_unreadable(monkeypatch):
    blank = '<div class="list_block3"><h3>お知らせ</h3></div>'
    out = _parse("parse_snjhkk", _sn_page([_sn_card(1), blank], declared=2, pages=1))
    assert (out.excluded, out.unreadable) == (0, 1)


def test_ieichiba_with_next_link_is_limited(monkeypatch):
    _no_fetch(monkeypatch)
    card = ('<a class="property__list-item" href="/project/1"><div class="property__list-item-price">500万円</div>'
            '<div class="property__list-item-address">静岡県三島市 500万円</div></a>')
    nav = '<div class="pagination__next-prev"><a href="/area/shizuoka/page/2"><span>次ページ</span></a></div>'
    out = _parse("parse_ieichiba", sp.doc(card + nav))
    assert (out.state, out.ending, len(out)) == (fs.LIMITED, "cap", 1)
    last = '<div class="pagination__next-prev"><a href="/area/shizuoka"><span>前ページ</span></a></div>'
    assert _parse("parse_ieichiba", sp.doc(card + last)).state == fs.DONE


@pytest.mark.parametrize("name,card,more", [
    ("parse_sanrinbank",
     '<ul class="advise-list"><li><a href="/sanrin/1.html">詳細</a> 物件No. 1 所在地 静岡県三島市1 地 目 山林 面 積 100坪 価 格 50万円</li></ul>',
     '<div class="more"><a href="/information03/page/2/"><img alt="もっと山林を見る"></a></div>'),
    ("parse_sanrin_net",
     '<div class="floatleft"><a href="forest_detail?id=1">詳細</a><dl><dt>所在地:</dt><dd>静岡県三島市1</dd></dl></div>',
     '<a href="buy.php">山林をもっと見る</a>'),
], ids=["山林バンク", "山林売買.net"])
def test_forest_top_pages_with_more_link_are_limited(monkeypatch, name, card, more):
    _no_fetch(monkeypatch)
    out = _parse(name, sp.doc(card + more))
    assert (out.state, out.ending, len(out)) == (fs.LIMITED, "cap", 1)
    assert _parse(name, sp.doc(card)).state == fs.DONE


# ---------------------------------------------------------------- B-2 高根不動産の物件ごとの見出し行
def _takane(i, price):
    head = (f'<tr><td rowspan="2"><a href="p{i}/details.html" title="物件詳細"><img src="p{i}.jpg"></a></td>'
            '<td>詳細種別</td><td>所在地／名称</td><td>土地面積</td><td>販売価格</td></tr>')
    data = (f'<tr><td>売土地</td><td><a href="p{i}/details.html" title="静岡県御殿場市{i} 売地">静岡県御殿場市{i}</a></td>'
            f'<td>400.00㎡</td><td>{price}</td></tr>')
    return head + data


def test_takane_header_rows_are_not_cards():
    out = _parse("parse_takane", sp.doc(f'<table>{_takane(1, "500 万円")}{_takane(2, "成約済")}</table>'))
    assert (out.state, len(out), out.raw, out.excluded, out.unreadable) == (fs.DONE, 1, 2, 1, 0)


def test_takane_all_sold_is_out_of_scope():
    out = _parse("parse_takane", sp.doc(f'<table>{_takane(1, "成約済")}{_takane(2, "売止")}</table>'))
    assert (out.state, len(out), out.unreadable) == (fs.OUT_OF_SCOPE, 0, 0)


# ---------------------------------------------------------------- (1) 会員限定・続きがあると分かるサイト・読めないカード
def _u2(i, address, member=False):
    body = ('<div class="md-members-only-img"><p>会員限定</p></div>' if member else
            f'<p class="result-list__address">{address}</p>')
    return f'<li class="result-list__panel">{body}<a href="/bkndetail/{i}/room{i}/">詳細</a></li>'


def test_u2_member_only_card_is_excluded_only_with_the_mark():
    html = sp.doc('<p class="result__cnt">3件（会員物件 1件）</p>'
                  f'{_u2(1, "三島市 青木")}{_u2(2, "", member=True)}{_u2(3, "")}')
    out = _parse("parse_u2", html, keywords=["三島"])
    assert (out.state, len(out), out.excluded, out.unreadable) == (fs.LIMITED, 1, 1, 1)


@pytest.mark.parametrize("more", [False, True])
def test_known_more_pages_is_limited(more):
    out = fs.single_list("s", _page(["a"]), [{"key": "a"}], more=more)
    assert out.state == (fs.LIMITED if more else fs.DONE)


def test_known_more_pages_without_evidence_of_zero_still_fails():
    with pytest.raises(fs.Incomplete) as e:
        fs.single_list("s", fs.Page(), [], more=True)
    assert e.value.state == fs.FAILED


def test_juwa_card_under_negotiation_uses_the_row_link():
    row = ('<table><tr><td>Bt1515</td><td><span class="yachin">1,720万円</span></td><td>御殿場市深沢</td>'
           '<td>411m<sup>2</sup></td><td><a href="syousai/0/1515dat.html">詳細</a></td></tr></table>')
    out = _parse("parse_juwa", sp.doc(row))
    assert (len(out), out.unreadable, out[0]["url"]) == (1, 0, "https://h.example/list/a/b/syousai/0/1515dat.html")


def _mano(i, title, table):
    return (f'<li class="estate-item"><h3 class="item-title">{title}</h3><p class="item-price">1,000万円</p>'
            f'<a href="/estate/post-{i}/">詳細</a><table class="item-table">{table}</table></li>')


# ---------------------------------------------------------------- 単位3: 前回分の復元で落とさない事
def test_denied_continuation_without_props_is_marked_as_robots():
    """継続頁が robots で不可で一覧にできない時も、理由は robots（前回分を出さない条件）。"""
    tally = fs.Tally(fs.Source("s", cap=5))
    tally.advance(fs.Page(card_keys=["a"], unreadable=1, next_url="u2", pager=True, last_page=2), "u1", {"u1"})
    pacing._RESUME["u"] = {"tally": tally}
    assert pacing.denied("u").reason.startswith(fs.ROBOTS)


def test_estimated_area_survives_save_and_restore():
    rec = watch._make_record("https://h.example/1", "売地 100坪", 500, 330.6, True, "売地", sp.FILTERS,
                             location="静岡県三島市1")
    keys, _, _ = history.merge({}, {}, [rec], "2026-01-01", "s", True)
    (back,) = carryover.restore({"keys": keys}, {"id": "s"}, sp.FILTERS)
    assert (back["area_estimated"], back["key"]) == (True, rec["key"])


def test_mano_house_without_address_column_uses_the_title():
    house = "<tr><th>土地面積</th><th>建物面積</th></tr><tr><td>205.96㎡</td><td>105.99㎡</td></tr>"
    out = _parse("parse_mano", sp.doc(_mano(1, "沼津市宮本", house) + _mano(2, "売土地", house)), keywords=["沼津"])
    assert [(p["location"], p["shubetsu"]) for p in out] == [("沼津市宮本", "中古戸建")]
    assert out.unreadable == 1
