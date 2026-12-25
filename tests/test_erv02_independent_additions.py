# -*- coding: utf-8 -*-
"""独立の再判定を受けた追補の独立試験（AKIYA-20261225-ERV02）。

# @owns 再判定で挙がった反例（次頁があるのに完了・途中の欠け・転送・I1〜I6・★の残り方）の固定

正本: docs/tasks/20261225_contract.md（A・B・F・H・I と「統括の裁定（2026-12-25 03:15）」）。
既存の固定試験は変えない。合成HTMLだけを使い、ネットワーク・実時間は使わない。
"""
import json
import logging
import re
import subprocess
from datetime import date, timedelta
from urllib.parse import urljoin, urlsplit

import pytest
import requests
import yaml

import fetchstate as fs
import pacing
import synth_pages as sp
import watch
from carryover_harness import LOC, LOC2, World, failed, item, ok, site, zero
from test_carryover_js import _DOM_JS, _NODE, _Tree, _rows
from test_fetchstate import Run, bad, ids, lifull, lifull_html, pg, u


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    pacing._RESUME.clear()
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    monkeypatch.setattr(watch.time, "sleep", lambda s: None)
    yield
    pacing._RESUME.clear()


def no_fetch(monkeypatch):
    monkeypatch.setattr(watch, "fetch", lambda url, session: (404, "not found"))


def parse(name, html, base, keywords=()):
    return getattr(watch, name)(html, base, list(keywords), sp.FILTERS, object())


# ================================================================ 1. 次頁があるのに完了にしない
IEICHIBA = "https://www.ieichiba.com/area/shizuoka"
SNJHKK = "https://www.snjhkk.com/list/1-4/0-230/"


def ieichiba_page(numbers, has_next):
    cards = "".join(
        f'<a class="property__list-item" href="/project/{i}">'
        f'<p class="property__list-item-address">静岡県沼津市大岡{i} 100万円</p>'
        f'<p class="property__list-item-price">100万円</p></a>' for i in numbers)
    return sp.doc(cards + ('<a href="/page/2">次ページ</a>' if has_next else ""))


def snjhkk_page(numbers, has_next, members=0, count=None):
    cards = "".join(
        f'<div class="list_row_border"><a href="../../../s_r_{i:05d}/index.html">写真</a>'
        f'<div class="list_row_right"><span class="list_kakaku">1,000万円</span><table>'
        f'<tr><th>所在地</th><td>沼津市大岡{i}</td></tr><tr><th>土地面積</th><td>200.00㎡</td></tr>'
        f'</table></div></div>' for i in numbers)
    cards += '<div class="list_row_border"><div class="list_row_right"><p>会員限定</p></div></div>' * members
    count = count or f"{len(numbers) + members}件中1～{len(numbers) + members}件"
    pager = ('<ul class="pager"><li><span>1</span></li><li><a href="index_2.html">2</a></li>'
             '<li><a href="index_2.html">次の30件&gt;&gt;</a></li></ul>') if has_next else ""
    return sp.doc(f"<p>{count}</p>{cards}{pager}")


# I: 家いちば「次ページ」があれば完了にせず LIMITED。無ければ完了
def test_ieichiba_with_next_page_is_limited(monkeypatch):
    no_fetch(monkeypatch)
    out = parse("parse_ieichiba", ieichiba_page(range(1, 11), True), IEICHIBA)
    assert (out.state, out.ending, len(out)) == (fs.LIMITED, "cap", 10)
    assert parse("parse_ieichiba", ieichiba_page(range(1, 11), False), IEICHIBA).state == fs.DONE


# I: 家っち「次の30件>>」があれば LIMITED。会員限定の枠は excluded
def test_snjhkk_with_next_page_is_limited_and_members_are_excluded(monkeypatch):
    no_fetch(monkeypatch)
    out = parse("parse_snjhkk", snjhkk_page(range(1, 29), True, members=2, count="133件中1～30件"), SNJHKK, ["沼津"])
    assert (out.state, out.ending, len(out), out.excluded, out.unreadable) == (fs.LIMITED, "cap", 28, 2, 0)
    assert parse("parse_snjhkk", snjhkk_page(range(1, 6), False), SNJHKK, ["沼津"]).state == fs.DONE


# C3・I: 新しい掲載に押されて1頁目から外れても、2日通して消滅が0
@pytest.mark.parametrize("sid,url,page", [("ieichiba_t", IEICHIBA, ieichiba_page), ("snjhkk_t", SNJHKK, snjhkk_page)],
                         ids=["家いちば", "家っち"])
def test_two_days_of_pushed_out_items_vanish_nothing(monkeypatch, tmp_path, sid, url, page):
    env = sp.setup_run(monkeypatch, tmp_path, [sp.site(sid, url, filter_keywords=["沼津"])])
    monkeypatch.setattr(watch, "robots_allowed", lambda u_, s: True)
    for first in (1, 3, 5):                                   # 1回目で保存し、続く2日で2件ずつ押し出される
        monkeypatch.setattr(watch, "fetch", lambda u_, s, first=first: (200, page(range(first, first + 10), True)))
        watch.run(dry_run=False, only="")
        assert (env["rows"][0]["state"], env["gone"]) == (fs.LIMITED, [])
    saved = json.loads((env["snap"] / f"{sid}.json").read_text(encoding="utf-8"))
    assert (len(saved["keys"]), len(saved["unseen"])) == (10, 4)
    path = env["arch"] / f"{sid}.json"
    assert not path.exists() or json.loads(path.read_text(encoding="utf-8")) == {}


# ================================================================ 2. 宣言件数なしで2頁目が1頁目と同じ
# F14・手順4と6: 全2頁なのに2頁目が同じ中身なら部分（walk 直接）
@pytest.mark.parametrize("second_links_back", [False, True], ids=["次リンクなし", "次が自分"])
def test_walk_same_second_page_without_declared_is_partial(second_links_back):
    one = pg(["a", "b"], nxt=2, pager=True, last_page=2)
    two = pg(["a", "b"], nxt=2 if second_links_back else None, pager=True, last_page=2)
    assert bad(Run([one, two])).state == fs.PARTIAL
    assert Run([one, pg(["c", "d"], pager=True, last_page=2)])().state == fs.DONE      # 対照


# F13: SUUMO賃貸も、2頁目が1頁目と同じ中身なら部分
def test_suumo_rent_same_second_page_is_partial(monkeypatch):
    one = sp.listing("suumo_rent", 1, declared=58)
    monkeypatch.setattr(watch, "fetch", lambda url, s: (200, one))
    with pytest.raises(fs.Incomplete) as e:
        parse("parse_suumo_rent", one, sp.SITES["suumo_rent"]["base"])
    assert e.value.state == fs.PARTIAL


# F13: SUUMO賃貸の件数表示（まとめる前の総数）は数えない。頁送りで完了にする
def test_suumo_rent_ignores_the_count_display(monkeypatch):
    monkeypatch.setattr(watch, "fetch", lambda url, s: (200, sp.listing("suumo_rent", 2, declared=58)))
    out = parse("parse_suumo_rent", sp.listing("suumo_rent", 1, declared=58), sp.SITES["suumo_rent"]["base"])
    assert (out.state, len(out), out.declared) == (fs.DONE, 4, None)


RENT = "https://www.homes.co.jp/chintai/theme/14175/shizuoka/atami-city/list/"


def lifull_rent_page(n):
    cards = (f'<div class="mod-mergeBuilding--rent"><div class="moduleInner prg-building">'
             f'<span class="bukkenName">建物{n}</span><table><tr><th>所在地</th><td>静岡県熱海市{n}</td></tr></table></div>'
             f'<table><tr class="prg-room" data-href="/chintai/room/b-{n}/"><td class="price">7.1万円/7,700円 無/1ヶ月/-/-</td>'
             f'<td class="layout">3LDK 60.00m²</td></tr></table></div>')
    pager = ('<ul class="pagination"><li class="current"><span>1</span></li>'
             f'<li><a href="{RENT}?page=2">2</a></li><li class="next"><a href="{RENT}?page=2">次へ</a></li></ul>')
    return sp.doc(cards + pager, head=f'<link rel="next" href="{RENT}?page=2">')


# F14: LIFULL賃貸（pacing の継続頁）も、2頁目が1頁目と同じ中身なら部分
def test_lifull_rent_same_second_page_is_partial():
    with pytest.raises(pacing.Continue):
        parse("parse_lifull_rent", lifull_rent_page(1), RENT)
    with pytest.raises(fs.Incomplete) as e:
        parse("parse_lifull_rent", lifull_rent_page(1), RENT)
    assert e.value.state == fs.PARTIAL


# ================================================================ 3. 途中の頁の欠け（03:15・I3）
def three(sizes, declared, *, has=True, page_size=20, unique=None):
    """3頁の一覧。sizes は各頁のカード枚数。unique を渡すと1頁目はその数だけが別物（残りは重複）。"""
    start, pages = 1, []
    for n, size in enumerate(sizes, 1):
        real = unique if (n == 1 and unique) else size
        keys = ids(start, start + real - 1)
        keys = keys + keys[:size - real]
        start += real
        pages.append(pg(keys, nxt=n + 1 if n < 3 else None, declared=declared, pager=True, last_page=3))
    return Run(pages, has_declared=has, page_size=page_size)


def test_short_middle_page_with_shortfall_is_partial():
    e = bad(three([20, 3, 20], 60))
    assert e.state == fs.PARTIAL


@pytest.mark.parametrize("sizes,declared,state", [([20, 3, 20], 43, fs.DONE), ([20, 20, 19], 60, fs.LIMITED)],  # 契約M1
                         ids=["宣言どおりの短い途中頁", "最後の頁だけ短い"])
def test_short_page_that_is_not_a_gap_is_done(sizes, declared, state):
    assert three(sizes, declared)().state == state


# 03:15: 枚数は重複込みで数える
def test_middle_page_size_counts_duplicates():
    r = Run([pg(ids(1, 20), nxt=2, declared=60, pager=True, last_page=3),
             pg(ids(21, 38) + ids(21, 22), nxt=3, declared=60, pager=True, last_page=3),
             pg(ids(39, 58), declared=60, pager=True, last_page=3)], has_declared=True, page_size=20)
    assert r().state == fs.DONE


# I3: has_declared でない登録には当てない
def test_gap_check_is_only_for_has_declared():
    assert three([20, 3, 20], 60, has=False)().state == fs.LIMITED   # 契約M1（部分にはしない）


# I3: page_size の無い登録は、1頁目のカード枚数（重複込み）を使う
@pytest.mark.parametrize("sizes,declared,unique", [([5, 2, 5], 15, None), ([5, 4, 3], 12, 4)],
                         ids=["欠け", "1頁目の重複込みで判定"])
def test_gap_check_without_page_size_uses_first_page(sizes, declared, unique):
    assert bad(three(sizes, declared, page_size=None, unique=unique)).state == fs.PARTIAL


def athouse_three(monkeypatch, sizes, declared):
    n = iter(range(1, 100))
    pages = [[next(n) for _ in range(size)] for size in sizes]
    html = [sp.listing("athouse", p, total=3, declared=declared, ids=pages[p - 1]) for p in (1, 2, 3)]
    monkeypatch.setattr(watch, "fetch", sp.Web({2: (200, html[1]), 3: (200, html[2])}).fetch)
    return parse("parse_athouse", html[0], sp.SITES["athouse"]["base"])


def test_athouse_short_middle_page_is_partial(monkeypatch):
    with pytest.raises(fs.Incomplete) as e:
        athouse_three(monkeypatch, [5, 2, 5], 15)
    assert e.value.state == fs.PARTIAL


def test_athouse_short_last_page_is_done(monkeypatch):
    out = athouse_three(monkeypatch, [5, 5, 4], 15)
    assert (out.state, len(out)) == (fs.LIMITED, 14)   # 契約M1


def lifull_three(sizes, declared):
    """LIFULL売買の継続頁を3頁分通す。"""
    start = 1
    for n, size in enumerate(sizes, 1):
        numbers = range(start, start + size)
        start += size
        links = "".join(f'<li><a href="?page={p}">{p}</a></li>' if p != n else f'<li class="current"><span>{p}</span></li>'
                        for p in (1, 2, 3))
        html = lifull_html(numbers, nxt=n + 1 if n < 3 else None, declared=declared).replace(
            "</body>", f'<ul class="pagination">{links}</ul></body>')
        if n < 3:
            with pytest.raises(pacing.Continue):
                lifull(html)
        else:
            return lifull(html)


def test_lifull_short_middle_page_is_partial():
    with pytest.raises(fs.Incomplete) as e:
        lifull_three([30, 3, 30], 90)
    assert e.value.state == fs.PARTIAL


def test_lifull_short_middle_page_matching_declared_is_done():
    out = lifull_three([30, 3, 30], 63)
    assert (out.state, len(out)) == (fs.DONE, 63)


# ================================================================ 4. robots不可のURLへの転送
class Redirecting:
    """requests.Session の代わり。allow_redirects を省くと本物と同じく自分で追う（送った分を全部記録）。"""

    def __init__(self, routes, robots=None):
        self.routes, self.robots, self.calls = routes, robots or {}, []

    def get(self, url, *args, allow_redirects=True, **kwargs):
        if url.endswith("/robots.txt"):
            return self._response(200, self.robots.get(urlsplit(url).netloc, ""), url)
        for _ in range(31):
            self.calls.append(url)
            status, payload = self.routes(url)
            if status not in (301, 302, 303, 307, 308):
                return self._response(status, payload, url)
            if not allow_redirects:
                return self._response(status, "", url, {"Location": payload})
            url = urljoin(url, payload)
        raise requests.TooManyRedirects(url)

    @staticmethod
    def _response(status, text, url, headers=None):
        r = sp.Resp(status, text)
        r.url, r.headers = url, requests.structures.CaseInsensitiveDict(headers or {})
        r.is_redirect = "location" in r.headers
        return r


DENY = {"h.example": "User-agent: *\nDisallow: /private/\n",
        "other.example": "User-agent: *\nDisallow: /private/\n"}


def redirect(table):
    return Redirecting(lambda url: table.get(url, (200, "BODY")), DENY)


# A1: 転送先が不可なら、不可の先へは送らない（同じホストの相対指定・別ホスト・2段）
@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
@pytest.mark.parametrize("table,sent", [
    ({"https://h.example/a": "/private/x"}, ["https://h.example/a"]),
    ({"https://h.example/a": "https://other.example/private/x"}, ["https://h.example/a"]),
    ({"https://h.example/a": "/b", "https://h.example/b": "/private/x"},
     ["https://h.example/a", "https://h.example/b"]),
], ids=["同じホスト", "別ホスト", "2段目"])
def test_redirect_to_a_denied_url_is_not_sent(status, table, sent):
    s = redirect({k: (status, v) for k, v in table.items()})
    with pytest.raises(fs.RobotsDenied):
        watch.fetch("https://h.example/a", s)
    assert s.calls == sent


# 許可された転送は今までどおり届く
@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
@pytest.mark.parametrize("target,final", [("/b", "https://h.example/b"),
                                          ("https://other.example/b", "https://other.example/b")],
                         ids=["同じホスト", "別ホスト"])
def test_allowed_redirect_is_followed(status, target, final):
    s = redirect({"https://h.example/a": (status, target)})
    assert watch.fetch("https://h.example/a", s) == (200, "BODY")
    assert s.calls == ["https://h.example/a", final]


# 転送の回数に上限がある（終わらない転送でも止まり、成功にしない）
@pytest.mark.parametrize("routes", [
    lambda url: (302, "/loop"),
    lambda url: (302, f"/r/{int(url.rsplit('/', 1)[1]) + 1}"),
], ids=["同じURL", "毎回別のURL"])
def test_redirects_are_bounded(routes):
    s = Redirecting(routes)
    try:
        status, _ = watch.fetch("https://h.example/r/0", s)
    except Exception:
        status = None
    assert status != 200 and 1 <= len(s.calls) <= 100


# 次頁が不可の先へ転送されても送らず、範囲制限になる
def test_next_page_redirected_to_denied_is_limited():
    cfg = sp.SITES["resort_bukken"]
    second = cfg["url"](cfg["base"], 2)
    s = Redirecting(lambda url: (302, "/private/x") if url == second else (404, ""),
                    {"resort-bukken.com": "User-agent: *\nDisallow: /private/\n"})
    out = watch.parse_resort_bukken(sp.listing("resort_bukken", 1), cfg["base"], [], sp.FILTERS, s)
    assert (out.state, out.ending, len(out), s.calls) == (fs.LIMITED, "robots", 2, [second])


# 1頁目が不可の先へ転送されたら失敗。前回分は変えない
def test_run_first_page_redirected_to_denied_changes_nothing(monkeypatch, tmp_path):
    env = sp.setup_run(monkeypatch, tmp_path, [sp.site("u2_t", "https://h.example/a")])
    s = redirect({"https://h.example/a": (302, "/private/x")})
    monkeypatch.setattr(watch.requests, "Session", lambda: s)
    seed_site(env, "u2_t", age=1)
    before = (env["snap"] / "u2_t.json").read_bytes()
    watch.run(dry_run=False, only="")
    row = env["rows"][0]
    assert (row["state"], env["gone"], s.calls) == (fs.FAILED, [], ["https://h.example/a"])
    assert "robots" in row["reason"] + row["note"] and (env["snap"] / "u2_t.json").read_bytes() == before


# ================================================================ 5. I1
def days_ago(n):
    return (date.today() - timedelta(days=n)).isoformat()


def saved(name):
    return {"first_seen": "2024-01-05", "last_seen": days_ago(1), "location": "静岡県沼津市大岡",
            "price_man": 500, "area_sqm": 500.0, "url": f"https://p.example/{name}", "text": name,
            "verdict": "適合"}


def seed_site(env, sid, age):
    """前回の成功分（掲載中1件・消滅1件）を置く。"""
    snap = {"keys": {"old|k": saved("old")}, "hash": "x", "fetched_at": f"{days_ago(age)}T07:00:00"}
    (env["snap"] / f"{sid}.json").write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
    gone = {"gone|k": {**saved("gone"), "removed_on": days_ago(1), "site_name": f"名前-{sid}"}}
    (env["arch"] / f"{sid}.json").write_text(json.dumps(gone, ensure_ascii=False), encoding="utf-8")


def denied(url, session):
    raise fs.RobotsDenied(url)


# I1: walk で次頁が不可になり結果が失敗の時も、理由は「robots制限」で始まる
@pytest.mark.parametrize("src,page_kw", [
    ({"verified": False}, {}),
    ({}, {"props": [], "unreadable": 2}),
    ({}, {"props": [], "excluded": 1}),
], ids=["根拠未登録", "所在地が読めない", "対象外が全部でない"])
def test_failed_with_denied_next_page_starts_with_robots(src, page_kw):
    r = Run([pg(["a", "b"], nxt=2, **page_kw), pg(["c"])], responses={2: [fs.RobotsDenied(u(2))]}, **src)
    e = bad(r)
    assert e.state == fs.FAILED and e.reason.startswith("robots制限")


# I1・D3: 上限日数を設定していても、前回分も消滅の一覧も出さない
@pytest.mark.parametrize("key,sid", [("jmty", "jmty_t"), ("housedo", "housedo_t")])
def test_denied_next_page_failure_shows_no_previous_items(monkeypatch, tmp_path, key, sid):
    env = sp.setup_run(monkeypatch, tmp_path, [sp.site(sid, sp.SITES[key]["base"])])
    path = tmp_path / "urls.yaml"
    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    cfg["filters"]["stale_display_days"] = 7
    path.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(watch, "robots_allowed", lambda u_, s: True)
    seed_site(env, sid, age=2)

    monkeypatch.setattr(watch, "fetch",
                        lambda url, s: denied(url, s) if sp.page_no(url) == 2 else (200, sp.listing(key, 1)))
    watch.run(dry_run=False, only="")
    row = env["rows"][0]
    assert (row["state"], row["props"], env["gone"]) == (fs.FAILED, [], [])
    assert row["reason"].startswith("robots制限")

    monkeypatch.setattr(watch, "fetch", lambda url, s: (500, ""))       # 対照: ふつうの失敗なら前回分が出る
    watch.run(dry_run=False, only="")
    assert [p["url"] for p in env["rows"][0]["props"]] == ["https://p.example/old"]
    assert [a["url"] for _, a, _, _ in env["gone"]] == ["https://p.example/gone"]


# ================================================================ 6. I2（真野）・高根
MANO = "https://manokaihatsu.com/estate/"
TOWNS = ["三島", "函南", "清水町", "沼津"]


def mano_card(i, title="中古住宅", location="三島市大場", note=""):
    loc = "" if location is None else f"<tr><th>所在地</th><td>{location}</td></tr>"
    return (f'<li class="estate-item"><h3 class="item-title"><a href="/estate/post-{i}/">{title}</a></h3>'
            f'<p class="item-price">500 万円</p><table class="item-table">{loc}'
            f'<tr><th>土地面積</th><td>400㎡</td></tr></table><p>{note}</p></li>')


def mano(monkeypatch, *cards_):
    no_fetch(monkeypatch)
    return parse("parse_mano", sp.doc(f"<ul>{''.join(cards_)}</ul>"), MANO, TOWNS)


# I2: 完成予定・工事中・建築中・新築の建物は excluded
@pytest.mark.parametrize("note", ["2027年3月完成予定", "只今工事中", "建築中の住宅です", "新築住宅"])
def test_mano_building_under_construction_is_excluded(monkeypatch, note):
    out = mano(monkeypatch, mano_card(1, note=note), mano_card(2))
    assert ([p["url"] for p in out], out.excluded, out.unreadable) == ([MANO + "post-2/"], 1, 0)
    assert mano(monkeypatch, mano_card(1, note=note)).state == fs.OUT_OF_SCOPE


# I2: 見出しが市町村名（郡・県が前に付く形を含む）で始まる時は、見出しから所在地を読む
@pytest.mark.parametrize("title", ["三島市大場の中古住宅", "田方郡函南町の中古住宅", "駿東郡清水町の中古住宅",
                                   "静岡県沼津市の中古住宅"])
def test_mano_location_from_heading_starting_with_municipality(monkeypatch, title):
    out = mano(monkeypatch, mano_card(1, title=title, location=None))
    assert (len(out), out.unreadable) == (1, 0)


# I2: 宣伝文の見出しは所在地とみなさず unreadable
def test_mano_advertising_heading_is_unreadable(monkeypatch):
    out = mano(monkeypatch, mano_card(1), mano_card(2, title="海の見える町の中古住宅", location=None))
    assert (out.state, len(out), out.unreadable, out.excluded) == (fs.LIMITED, 1, 1, 0)


TAKANE = "http://www.takane-re.jp/tochi/gotenba.html"


def takane_rows(i, price="500万円", photo_price=False):
    href = f"../details.html?no={i}"
    extra = f"<td>御殿場市大岡{i}</td><td>{price}</td>" if photo_price else ""
    return (f'<tr><td><a title="物件詳細" href="{href}"><img src="p{i}.jpg"></a></td>{extra}</tr>'
            f'<tr><td><a title="御殿場市大岡{i}" href="{href}">御殿場市大岡{i}</a></td>'
            f'<td>{price}</td><td>400.00㎡</td></tr>')


def takane(monkeypatch, *rows_):
    no_fetch(monkeypatch)
    return parse("parse_takane", sp.doc(f"<table>{''.join(rows_)}</table>"), TAKANE, ["御殿場"])


# I: 1物件2行。写真の行は物件として数えない
@pytest.mark.parametrize("photo_price", [False, True], ids=["写真行に価格なし", "写真行にも価格"])
def test_takane_two_rows_are_one_property(monkeypatch, photo_price):
    out = takane(monkeypatch, takane_rows(1, photo_price=photo_price), takane_rows(2, photo_price=photo_price))
    assert (out.state, len(out), out.raw, out.excluded, out.unreadable) == (fs.DONE, 2, 2, 0, 0)
    assert [p["location"] for p in out] == ["御殿場市大岡1", "御殿場市大岡2"]


# I: 価格欄が「成約済」等なら excluded。全部なら「対象0件」
def test_takane_all_sold_is_out_of_scope(monkeypatch):
    out = takane(monkeypatch, takane_rows(1, price="成約済"), takane_rows(2, price="成約済"))
    assert (list(out), out.state, out.excluded, out.unreadable) == ([], fs.OUT_OF_SCOPE, 2, 0)
    mixed = takane(monkeypatch, takane_rows(1, price="成約済"), takane_rows(2))
    assert (len(mixed), mixed.excluded) == (1, 1)


# ================================================================ 7. I4・I5（kodate_result）
def kodate(cell1="函南町架空1", land="352.00㎡"):
    import kodate_result
    html = ('<html><body><table><tr><th class="cell1">物件写真</th><th class="cell2">交通/所在地</th>'
            '<th class="cell3">駅徒歩</th><th class="cell4">価格</th><th class="cell5">間取り<br>建物面積<br>土地面積</th>'
            '<th class="cell6">物件種目<br>築年月</th></tr></table>'
            '<div class="article-object kodate"><p class="object-name"><a href="/kodate/detail-T1/">架空の家</a></p>'
            f'<table><tr><td class="cell1">{cell1}</td><td class="cell2">距離1,500m</td>'
            '<td class="cell3"><span class="price num">480</span><span class="price">万円</span></td>'
            f'<td class="cell4">2LDK<br/>396.00㎡<br/>{land}</td><td class="cell5">売戸建住宅<br/>1990年4月</td>'
            '</tr></table></div></body></html>')
    return kodate_result.read(html, "https://fudosan.example.test/kodate/list.html", ["函南", "三島"], sp.FILTERS)


ST = '<span class="bold">架空鉄道架空線 / 架空駅</span><br/>'


# I4: 沿線・駅・バス停・徒歩の行を除き、市町村名を含む最後の行
@pytest.mark.parametrize("cell1", [
    ST + "函南町架空1<br/>詳しくはお問合せください",
    "函南町架空1<br/>架空鉄道架空線 / 架空駅",
    ST + "函南町架空1<br/>バス停 三島市役所前",
    ST + "函南町架空1<br/>三島駅 徒歩12分",
], ids=["後に別の行", "駅の行が後ろ", "バス停の行が後ろ", "徒歩の行が後ろ"])
def test_i4_location_is_the_last_municipality_line(cell1):
    p = kodate(cell1=cell1)
    assert ([r["location"] for r in p.props], p.excluded, p.unreadable) == (["函南町架空1"], 0, 0)


@pytest.mark.parametrize("cell1", [ST + "架空ニュータウン1丁目", ST + "架空の丘<br/>詳しくはお問合せください",
                                   "バス停 三島市役所前"], ids=["市町村名なし", "宣伝文", "バス停だけ"])
def test_i4_no_municipality_line_is_unreadable(cell1):
    p = kodate(cell1=cell1)
    assert (p.props, p.excluded, p.unreadable) == ([], 0, 1)


# I5: 但し書きと1つの面積だけなら読む。全角数字も読む
@pytest.mark.parametrize("land", ["公簿 352.00㎡", "352.00㎡（実測）", "（公簿）352.00㎡", "３５２．００㎡", "実測３５２㎡"])
def test_i5_note_and_fullwidth_area_is_read(land):
    assert kodate(land=land).props[0]["area_sqm"] == 352.0


@pytest.mark.parametrize("land", ["公簿352.00㎡ 実測350.00㎡", "３５２㎡ ４１㎡"])
def test_i5_two_areas_in_one_slot_is_unknown(land):
    assert kodate(land=land).props[0]["area_sqm"] is None


# ================================================================ 7. I6
# I6: 0以上の整数でない上限日数は、設定が無いのと同じ出力で、警告を1行出す
@pytest.mark.parametrize("value", ["7", 7.5, -1, True, False], ids=["文字列", "小数", "負", "真", "偽"])
def test_i6_invalid_stale_days_behaves_as_unset(monkeypatch, tmp_path, caplog, value):
    w = World(tmp_path, monkeypatch, [site("s_a", "甲社")], stale=7)
    w.run(s_a=ok(item("a1", LOC), item("a2", LOC2)))
    w.run(s_a=ok(item("a1", LOC)))                       # a2 は消滅
    w.age("s_a", 1)
    shown = w.run(s_a=failed())
    assert shown.urls("s_a") and shown.disappeared       # 対照: 正しい値なら前回分と消滅が出る
    w.set_stale(None)
    unset = w.run(s_a=failed())
    w.set_stale(value)
    with caplog.at_level(logging.WARNING):
        got = w.run(s_a=failed())
    assert (got.data, got.urls("s_a"), got.disappeared, got.csv_rows, got.rc) == (
        unset.data, unset.urls("s_a"), unset.disappeared, unset.csv_rows, unset.rc)
    warned = [r for r in caplog.records if r.levelno >= logging.WARNING and "stale_display_days" in r.getMessage()]
    assert len(warned) == 1


# ================================================================ 8. ★を付けた前回分が消えた後
def press(result, fav=(), click=None):
    """生成HTMLを動かす。click を渡すと、その物件の★を画面の処理どおりに押す。"""
    tree = _Tree()
    tree.feed(result.html)
    script = "\n;\n".join(re.findall(r"<script[^>]*>(.*?)</script>", result.html, re.S))
    store = {"akiyawatch_tab": json.dumps("sarachi"), "akiyawatch_fav": json.dumps(list(fav))}
    js = "\n".join([
        "const TREE=" + json.dumps(tree.root, ensure_ascii=False) + ";",
        "const STORE=" + json.dumps(store, ensure_ascii=False) + ";",
        _DOM_JS,
        "const CLICK=[];document.addEventListener=(t,f)=>{if(t==='click')CLICK.push(f);};",
        script,
        "const bdk=" + json.dumps(click, ensure_ascii=False) + ";",
        "if(bdk){const b=new El('button',{class:'favbtn','data-bdk':bdk});"
        "CLICK.forEach(f=>f({target:b,stopPropagation(){},preventDefault(){}}));}",
        "process.stdout.write(JSON.stringify({main:document.getElementById('mainTbl').innerHTML,"
        "fav:document.getElementById('favTbl').innerHTML,store:localStorage.getItem('akiyawatch_fav')}));",
    ])
    out = subprocess.run([_NODE, "-"], input=js, capture_output=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr[-1500:]
    return json.loads(out.stdout)


# D6・I: 前回分に★を付け、次の回のデータから消えても、お気に入り欄に出て掲載サイト欄が壊れない
@pytest.mark.skipif(_NODE is None, reason="node が無いので画面側の試験は省略")
@pytest.mark.parametrize("pair", [False, True], ids=["1サイト", "当日分と同じ群"])
def test_starred_carried_item_stays_after_it_leaves_the_data(monkeypatch, tmp_path, pair):
    sites = [site("s_a", "甲社")] + ([site("s_b", "乙社")] if pair else [])
    w = World(tmp_path, monkeypatch, sites, stale=7)
    first = {"s_a": ok(item("a1", LOC), item("a2", LOC2))}
    if pair:
        first["s_b"] = ok(item("b1", LOC))
    w.run(first)
    w.age("s_a", 2)
    carried = w.run(s_a=failed())
    bdk = next(d["dk"] for d in carried.data if d["url"].endswith("/a1"))
    assert bdk in _rows(press(carried)["main"])                  # 前提: 前回分が一覧にある
    starred = press(carried, click=bdk)
    stored = json.loads(starred["store"])
    assert [e["bdk"] for e in stored] == [bdk]

    second = {"s_a": ok(item("a2", LOC2))}
    if pair:
        second["s_b"] = zero()
    later = w.run(second)
    assert not [d for d in later.data if d["url"].endswith(("/a1", "/b1"))]     # 前提: データから消えた
    view = press(later, fav=stored)
    rows = _rows(view["fav"])
    assert list(rows) == [bdk] and rows[bdk]["fav"]
    assert "甲社" in rows[bdk]["text"]
    for broken in ("undefined", "NaN", "null"):
        assert broken not in rows[bdk]["text"] + rows[bdk]["title"]
