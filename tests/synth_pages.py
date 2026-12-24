# -*- coding: utf-8 -*-
"""試験専用の合成HTMLと偽の通信。実サイトのHTMLは入れない（構造だけを写す）。

# @owns 単位2の試験が使う合成一覧ページ・偽session・run()を一時フォルダで動かす準備

日本マウント・いなかも・U2・東海ヤジマ・しずなび・アットハウス・CHINTAIの件数表示と頁送りは
契約G（docs/tasks/20261225_contract.md。保存した実ページから写した部品）の形。実ページと同じく
総数でない紛らわしい件数も置く。その他のカードの選択子は変更前の watch.py から読んだもの。
"""
import re
import time

import yaml

import watch

FILTERS = {"price_max_man": 5000, "area_min_sqm": 0}

_PAGE_NO = re.compile(r"(?:[?&](?:p|pg|page|paged)=|/page:|/page/|/page|/p-)(\d+)")


def page_no(url):
    m = _PAGE_NO.search(url)
    return int(m.group(1)) if m else 1


def doc(body, head="", title="物件一覧"):
    """実サイト並みの大きさ（12000B超）にする。小さいと既存のソフトブロック判定に当たる。"""
    return f"<html><head><title>{title}</title>{head}</head><body>{body}<!--{'x' * 13000}--></body></html>"


ERROR_HENTRY = doc('<article class="hentry"><h1>お探しのページは見つかりませんでした</h1><p>42</p></article>',
                   title="ページが見つかりません")
BLANK_200 = doc("<p>ただいま表示できません</p>")


# ---------------------------------------------------------------- 頁送り
def _pager(url_of, page, total, cls="pager"):
    items = []
    for n in range(1, total + 1):
        if n == page:
            items.append(f'<li class="current"><span class="current">{n}</span></li>')
        else:
            items.append(f'<li><a href="{url_of(n)}">{n}</a></li>')
    if page < total:
        items.append(f'<li class="next"><a rel="next" href="{url_of(page + 1)}">次へ</a></li>')
    return f'<div class="pagination"><ul class="{cls}">{"".join(items)}</ul></div>'


def _head_next(url_of, page, total):
    return f'<link rel="next" href="{url_of(page + 1)}">' if page < total else ""


# ---------------------------------------------------------------- サイトごとの形
def _suumo_card(i):
    return (f'<div class="property_unit"><h2 class="property_unit-title"><a href="/tochi/shizuoka/nc_{i}/">'
            f'売地 {i}</a></h2><div class="dottable-line"><dl><dt>販売価格</dt><dd>1000万円</dd></dl>'
            f'<dl><dt>土地面積</dt><dd>100.00m2</dd></dl><dl><dt>所在地</dt><dd>静岡県沼津市大岡{i}</dd></dl>'
            f'</div></div>')


def _suumo_rent_card(i):
    return (f'<div class="cassetteitem"><div class="cassetteitem_content-title">建物{i}</div>'
            f'<div class="cassetteitem_detail-col1">静岡県沼津市大岡{i}</div><table class="cassetteitem_other">'
            f'<tbody><tr><td><span class="cassetteitem_price--rent">5万円</span>'
            f'<a class="cassetteitem_other-linktext" href="/chintai/jnc_{i}/">詳細を見る</a></td></tr></tbody></table></div>')


def _sest_card(i):
    pair = lambda t, v: f'<div class="details__item"><div class="title">{t}</div><div class="text">{v}</div></div>'
    return (f'<article class="buy-results__item"><h2><a href="/buy/{i}/">売地{i}</a></h2>'
            f'{pair("価格", "1000万円")}{pair("所在地", f"静岡県富士市{i}")}{pair("土地面積", "100.00㎡")}</article>')


def _u2_card(i):
    return (f'<li class="result-list__panel"><p class="result-list__address">沼津市 大岡{i}</p>'
            f'<p class="result-list__price">1,000 万円</p><p class="result-list__text">- / 182.00㎡ / -</p>'
            f'<a href="/bkndetail/{i}/room{i}/">詳細</a></li>')


def _resort_estate_card(i):
    return f'<a href="/detail/{i}"><span class="price">1000万円</span> 静岡県沼津市西浦{i} 土地</a>'


def _resort_bukken_card(i):
    return f'<a href="/detail/{i}">☆ 沼津市 西浦{i} 土地 1000万円</a>'


def _tokai_card(i):
    return (f'<article class="hentry"><a href="https://tokaiyajima.com/fudo/{i}/">物件{i}</a> '
            f'価格 500万円 坪単価 1万円 所在地:静岡県下田市{i} 交通:バス</article>')


def chintai_values(i):
    """i番のカードに載せる（家賃の万円, 間取り, 面積㎡）。"""
    return round(4 + i / 10, 1), "3DK" if i % 2 else "4LDK", 40.5 + i


def _chintai_card(i):
    rent, madori, area = chintai_values(i)
    return (f'<article class="c-cassette-list"><h2>アパート 建物{i}</h2><a href="/detail/bk/{i:08d}/">詳細</a>'
            f'<p><span class="c-cassette-list__price-num">{rent}</span>万円'
            f'<span class="c-cassette-list__price-sub">（1,000円）</span></p>'
            f'<p>敷<span class="c-cassette-list__deposit-num">1ヶ月</span>'
            f'礼<span class="c-cassette-list__deposit-num">無</span></p>'
            f'<p><span>{madori}</span><span class="c-cassette-list__area-num">{area}</span>m²</p></article>')


def _athouse_card(i):
    return (f'<div class="article-object"><p class="object-name"><a href="/bukken/{i}.html">土地{i}</a></p>'
            f'<table><tr><td class="cell1">静岡県御殿場市{i}</td><td class="cell3">1,000万円</td>'
            f'<td class="cell4">275.00㎡</td></tr></table></div>')


def _jmty_card(i):
    return (f'<li class="p-articles-list-item"><a href="/shizuoka/est-land/article-{i}"><span class="p-item-title">'
            f'土地{i}</span></a><div class="p-item-most-important">100万円</div>'
            f'<div class="p-item-secondary-important">静岡</div><div class="p-item-supplementary-info">沼津市</div></li>')


def _housedo_card(i):
    return (f'<table class="bukkendetails"><tr><th class="bukken-tit"><a href="/bukken/{i}/">物件{i}</a></th></tr>'
            f'<tr><th>価格</th><td>1000万円</td></tr><tr><th>所在地</th><td>静岡県御殿場市{i}</td></tr></table>')


def _eheya_card(i):
    return (f'<div class="styles_buildingCassetteWrapper__a"><a class="styles_cassetteTitle__a"><h2>建物{i}</h2></a>'
            f'<div data-testid="InfoContent_address">静岡県三島市{i}</div>'
            f'<div data-testid="BuildingCassette_propertyCassette"><a href="/detail/{i}/">詳細</a>'
            f'<span class="styles_rentPrice__a">5</span><span class="styles_rentUnit__a">万円</span></div></div>')


def _itemblock_card(i):
    return (f'<li class="item-block"><a href="/物件/{i}/">詳細</a><div class="item-block_header pc">'
            f'<span class="cat">売土地</span><p class="title">静岡県沼津市大岡{i}</p>'
            f'<p class="price"><span class="num01">500</span><span class="num02">万円</span></p></div></li>')


def _izu_sougou_card(i):
    return (f'<div class="list_simple_box"><a href="/?post_type=fudo&p={i}">物件{i}</a><div class="dpoint2">100.00㎡</div>'
            f'<dl class="list_price"><dt>価格</dt><dd>500万円</dd></dl>'
            f'<div class="list_detail">所在地 静岡県伊豆市{i} 交通 バス</div></div>')


# ---------------------------------------------------------------- 契約Gの件数表示と頁送り
# どれも (url_of, page, total, declared, cards, shown) -> (head, body)。shown はその頁のカード数。
def _numbers(url_of, page, total, tag="li"):
    wrap = (lambda x: f"<li>{x}</li>") if tag == "li" else (lambda x: x + " ")
    return "".join(wrap(f'<span class="current">{n}</span>' if n == page else f'<a href="{url_of(n)}">{n}</a>')
                   for n in range(1, total + 1))


def _next_li(url_of, page, total, text):
    return f'<li class="next"><a href="{url_of(page + 1)}">{text}</a></li>' if page < total else ""


def _rel_links(url_of, page, total, prev=False):
    head = f'<link rel="next" href="{url_of(page + 1)}">' if page < total else ""
    return head + (f'<link rel="prev" href="{url_of(page - 1)}">' if prev and page > 1 else "")


def _resort_estate_shell(url_of, page, total, declared, cards, shown):     # 件数表示なし
    return "", (f'<div class="bukken-items">{cards}</div><ul class="pagination">{_numbers(url_of, page, total)}'
                f'{_next_li(url_of, page, total, "»")}</ul>')


def _resort_bukken_shell(url_of, page, total, declared, cards, shown):
    return _rel_links(url_of, page, total), (
        '<ul class="touroku-value"><li>登録物件837件</li></ul>'
        f'<div class="serch-result">検索結果{declared}件 {shown}件を表示</div><div class="bukken-items">{cards}</div>'
        f'<nav class="pager"><ul class="pagination">{_numbers(url_of, page, total)}'
        f'{_next_li(url_of, page, total, "»")}</ul></nav>')


def _u2_shell(url_of, page, total, declared, cards, shown):
    return _rel_links(url_of, page, total, prev=True), (
        f'<p class="result__cnt">{declared}件（会員物件{shown}件）</p><ul>{cards}</ul>'
        f'<div class="md-pager"><ol class="md-pager__list">{_numbers(url_of, page, total)}</ol></div>')


def _tokai_shell(url_of, page, total, declared, cards, shown):
    prev = f'<a href="{url_of(page - 1)}">«</a> ' if page > 1 else ""
    nxt = f'<a href="{url_of(page + 1)}">»</a>' if page < total else ""
    return "", (f'<div class="navigation"><div class="nav-next">{declared}件 {prev}'
                f'{_numbers(url_of, page, total, tag="")}{nxt}</div></div>{cards}')


def _sest_shell(url_of, page, total, declared, cards, shown):
    return "", ('<p>おかげさまで取扱5,000件</p>'
                f'<div class="buy-results__pager"><p>{declared}件</p><div class="buy-results__pager__pagination">'
                f'<ul>{_numbers(url_of, page, total)}{_next_li(url_of, page, total, "次へ")}</ul></div></div>{cards}')


def _athouse_shell(url_of, page, total, declared, cards, shown):
    nxt = page + 1 if page < total else page            # 最終頁の「次へ」は今の頁（?page=N）を指す
    base = url_of(1)
    first = (page - 1) * shown + 1
    return "", ('<form class="search"><p class="total-count">1,234件</p></form>'
                f'<div class="count-wrap"><p class="total-count">{declared} 件中 {first}〜{first + shown - 1}件を表示</p></div>'
                f'{cards}<ul class="article-pager">{_numbers(url_of, page, total)}'
                f'<li class="pager-next"><a href="{base}?page={nxt}">次へ</a></li></ul>')


def _chintai_shell(url_of, page, total, declared, cards, shown):
    path = lambda n: f"/list/area/shizuoka/22225/?p={n}"
    prev = f'<a class="c-pagination__nav" aria-label="前へ" href="{path(page - 1)}">前へ</a>' if page > 1 else ""
    nxt = f'<a class="c-pagination__nav" aria-label="次へ" href="{path(page + 1)}">次へ</a>' if page < total else ""
    return "", (f'<p class="p-property-list__count">{declared}件見つかりました！</p>{cards}'
                f'<nav class="c-pagination">{prev}<ul>{_numbers(path, page, total)}</ul>{nxt}</nav>')


SITES = {
    "suumo": dict(
        fn="parse_suumo", base="https://suumo.jp/tochi/shizuoka/sc_numazu/", card=_suumo_card,
        url=lambda b, n: b if n == 1 else f"{b}?page={n}",
        count=lambda c: f'<div class="pagination_set-hit">{c}<span>件</span></div>',
        pager_wrap=lambda p: f'<div class="pagination_set-nav">{p}</div>'),
    "suumo_rent": dict(
        fn="parse_suumo_rent", base="https://suumo.jp/chintai/shizuoka/sc_numazu/", card=_suumo_rent_card,
        url=lambda b, n: b if n == 1 else f"{b}?page={n}",
        count=lambda c: f'<div class="pagination_set-hit">{c}<span>件</span></div>',
        pager_wrap=lambda p: f'<div class="pagination_set-nav">{p}</div>'),
    "sest": dict(
        fn="parse_sest", base="https://buy.s-est.co.jp/area/fujishi/land/", card=_sest_card,
        url=lambda b, n: b if n == 1 else f"{b}?page={n}", shell=_sest_shell),
    "u2": dict(
        fn="parse_u2", base="https://www.u2japan-mishima-k.com/land/", card=_u2_card,
        url=lambda b, n: b if n == 1 else f"{b}?pg={n}", shell=_u2_shell),
    "resort_estate": dict(
        fn="parse_resort_estate", base="https://resort-estate.com/select/mode:shizuoka", card=_resort_estate_card,
        url=lambda b, n: b if n == 1 else f"{b}/page:{n}", shell=_resort_estate_shell),
    "resort_bukken": dict(
        fn="parse_resort_bukken", base="https://resort-bukken.com/izu", card=_resort_bukken_card,
        url=lambda b, n: b if n == 1 else f"{b}/page:{n}", shell=_resort_bukken_shell),
    "tokaiyajima": dict(
        fn="parse_tokaiyajima", base="https://tokaiyajima.com/bukken/os2", card=_tokai_card,
        url=lambda b, n: b if n == 1 else f"https://tokaiyajima.com/?bukken=os2&paged={n}&so=kak&ord=&s=",
        shell=_tokai_shell),
    "chintai_net": dict(
        fn="parse_chintai_net", base="https://www.chintai.net/sizuoka/area/22225/list/", card=_chintai_card,
        url=lambda b, n: b if n == 1 else f"https://www.chintai.net/list/area/shizuoka/22225/?p={n}",
        shell=_chintai_shell),
    "athouse": dict(
        fn="parse_athouse", base="https://www.at-house.jp/uri-tochi/shizuoka/result/gotemba-city.html",
        card=_athouse_card, url=lambda b, n: b if n == 1 else f"{b}?page={n}", shell=_athouse_shell),
    "jmty": dict(
        fn="parse_jmty", base="https://jmty.jp/shizuoka/est-land", card=_jmty_card,
        url=lambda b, n: b if n == 1 else f"{b}/p-{n}", count=lambda c: "", wrap=lambda s: f"<ul>{s}</ul>"),
    "housedo": dict(
        fn="parse_housedo", base="https://www.housedo.com/tochi/shizuoka/list/", card=_housedo_card,
        url=lambda b, n: b if n == 1 else f"{b}?pageNum={n}&page={n}", count=lambda c: ""),
    "eheya": dict(
        fn="parse_eheya", base="https://www.eheya.net/shizuoka/area/22206/search/", card=_eheya_card,
        url=lambda b, n: b if n == 1 else f"{b}?page={n}", count=lambda c: "",
        wrap=lambda s: f'<div class="logs_bukken_list">{s}</div>'),
    "izu_sougou": dict(
        fn="parse_izu_sougou", base="https://izu-sougou.example/?bukken=shizuoka", card=_izu_sougou_card,
        url=lambda b, n: b if n == 1 else f"{b}&paged={n}", count=lambda c: ""),
}

# 頁番号をJavaScriptの .load() で辿る3アダプタ（takken系）
for _key, _fn, _base in (
        ("takken", "parse_takken", "https://akiya-bank.shizuoka.fudohsan.jp/list/"),
        ("sumaimy_rent", "parse_sumaimy_rent", "https://shizuoka.fudohsan.jp/rent/"),
        ("sumaimy_land", "parse_sumaimy_land", "https://shizuoka.fudohsan.jp/land/")):
    SITES[_key] = dict(fn=_fn, base=_base, card=_itemblock_card, count=lambda c: "", ajax=True,
                       url=lambda b, n: b if n == 1 else f"{b}page/{n}", wrap=lambda s: f"<ul>{s}</ul>")


def listing(key, page=1, total=2, declared=None, per_page=2, ids=None):
    """total頁ある一覧の page 頁目。ids を渡すと載せるカードを指定できる。"""
    s = SITES[key]
    url_of = lambda n: s["url"](s["base"], n)
    ids = list(ids if ids is not None else range((page - 1) * per_page + 1, page * per_page + 1))
    html_cards = "".join(s["card"](i) for i in ids)
    declared = declared if declared is not None else total * per_page
    if "shell" in s:
        head, body = s["shell"](url_of, page, total, declared, html_cards, len(ids))
        return doc(body, head=head)
    cards = s.get("wrap", lambda x: x)(html_cards)
    count = s["count"](declared)
    head = ""
    if s.get("ajax"):
        base_path = "/" + s["base"].split("/", 3)[3]
        pager = f'<span class="pageAll">{total}</span>' + "".join(
            f'<a class="page-number" onclick="$(\'#list_update\').load(\'{base_path}page/{n}\')">{n}</a>'
            for n in range(1, total + 1) if n != page)
    else:
        pager = s.get("pager_wrap", lambda p: p)(_pager(url_of, page, total))
        head = _head_next(url_of, page, total)
    return doc(count + cards + pager, head=head)


# ---------------------------------------------------------------- 偽の通信
class Web:
    """watch.fetch の代わり。頁番号ごとの応答を返し、要求された頁を記録する。"""

    def __init__(self, pages):
        self.pages, self.asked = pages, []      # pages: 頁番号 -> (status, html) かその並び
        self.urls = []

    def fetch(self, url, session):
        self.urls.append(url)
        n = page_no(url)
        self.asked.append(n)
        r = self.pages.get(n, (404, "<html>not found</html>"))
        if isinstance(r, list):
            r = r.pop(0) if len(r) > 1 else r[0]
        return r


class Resp:
    def __init__(self, status, text):
        self.status_code, self.text = status, text
        self.encoding = self.apparent_encoding = "utf-8"


class Session:
    """requests.Session の代わり。get の呼び出しを全部記録する＝実際に送った本数。"""

    def __init__(self, robots="", pages=None, robots_status=200, robots_raises=False):
        self.robots, self.pages = robots, pages or {}
        self.robots_status, self.robots_raises, self.calls = robots_status, robots_raises, []

    def get(self, url, *args, **kwargs):
        self.calls.append(url)
        if url.endswith("/robots.txt"):
            if self.robots_raises:
                raise ConnectionError("robots.txt unreachable")
            return Resp(self.robots_status, self.robots)
        return Resp(*self.pages.get(page_no(url), (200, BLANK_200)))

    @property
    def sent(self):
        """robots.txt 以外に送った要求。"""
        return [u for u in self.calls if not u.endswith("/robots.txt")]


# ---------------------------------------------------------------- run() を一時フォルダで動かす
def setup_run(monkeypatch, tmp_path, sites):
    """urls.yaml・data・reports を tmp_path に向け、時計を早送りにする。戻り値に実行結果が入る。"""
    env = {"snap": tmp_path / "snapshots", "arch": tmp_path / "archive", "rep": tmp_path / "reports",
           "base": tmp_path, "rows": None, "gone": None, "offset": [0.0], "slept": []}
    for k in ("snap", "arch", "rep"):
        env[k].mkdir(exist_ok=True)
    cfg = {"sites": sites, "filters": FILTERS, "sources_extra": []}
    (tmp_path / "urls.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(watch, "BASE_DIR", tmp_path)
    monkeypatch.setattr(watch, "DATA_DIR", env["snap"])
    monkeypatch.setattr(watch, "ARCHIVE_DIR", env["arch"])
    monkeypatch.setattr(watch, "REPORTS_DIR", env["rep"])
    monkeypatch.setattr(watch, "_MACHI_NAMES", watch._MACHI_NAMES)   # run() が書き換えるので後で戻す

    real, off = time.time, env["offset"]

    def fake_sleep(s):
        env["slept"].append(s)
        off[0] += s

    monkeypatch.setattr(time, "time", lambda: real() + off[0])
    monkeypatch.setattr(time, "sleep", fake_sleep)

    emit = watch.emit_reports

    def capture(results, config, filters, disappeared, *a, **k):
        env["rows"], env["gone"] = results, disappeared
        return emit(results, config, filters, disappeared, *a, **k)

    monkeypatch.setattr(watch, "emit_reports", capture)
    return env


def site(sid, url, **kw):
    return {"id": sid, "name": f"名前-{sid}", "url": url, "channel": 1, "kind": "x", "status": "verified", **kw}
