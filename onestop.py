"""ワンストップ（熱海）の売買一覧の読み取り。1頁だけを読み、通信しない。

# @owns ワンストップの売買一覧HTML→物件の生データ

契約の正本: docs/tasks/20261228_ho10_parse_contract.md（単位2）。
終わりの判定は fetchstate.single_list が持つ。確信の無い値は None にし、推定で埋めない。
watch の部品は関数の中で import する（watch がこのモジュールを読む側になるため）。
"""
import re
import urllib.parse

from bs4 import BeautifulSoup

import fetchstate
import kodate_result
import municipality

_CARD = "article.sales-card"
_USED_KIND = "中古戸建"
# 件数の文「物件数：A件／B件」。A＝この一覧の件数、B＝会社全体
_COUNT_RE = re.compile(r"物件数\s*[:：]\s*([\d,]+)\s*件\s*[／/]\s*([\d,]+)\s*件")
# それだけが書かれた部品があれば形が未知の掲載（題名や説明の文の中の語は当てない）
_CLOSED_RE = re.compile(r"【?(?:ご?(?:成約|売約)(?:済み?|御礼)?|会員様?限定(?:物件)?|非公開(?:物件)?|SOLD(?:\s*OUT)?)】?", re.I)
_PAGER = '[rel~="next"][href], [class*="pagination"] a[href], [class*="pager"] a[href]'


def _count(soup):
    """(A, B)。件数の文が無い・頁内で食い違う時は None。"""
    found = {tuple(int(n.replace(",", "")) for n in m.groups())
             for p in soup.find_all("p") if (m := _COUNT_RE.fullmatch(p.get_text(strip=True)))}
    return found.pop() if len(found) == 1 else None


def _next_url(soup, page_url):
    """頁送りの実リンク（rel=next・頁送りの枠・同じ一覧の page 指定）。無ければ None。"""
    import watch

    link = soup.select_one(_PAGER)
    if link is None:
        path = urllib.parse.urlparse(page_url).path
        for a in soup.select("a[href]"):
            parts = urllib.parse.urlparse(urllib.parse.urljoin(page_url, a["href"]))
            if parts.path == path and "page" in urllib.parse.parse_qs(parts.query):
                link = a
                break
    return None if link is None else watch.normalize_url(link["href"], page_url)


def _land_sqm(card):
    """「土地」の欄の面積。建物の値で代用しない。欄の形が違う・㎡が3つ以上なら None。"""
    import watch

    detail = "／".join(watch._numeric_cell_text(p) for p in card.select("p.sales-card__detail-text"))
    land = [part for part in re.split(r"[／/|｜]", detail) if "土地" in part]
    if (len(watch._AREA_RE.findall(detail)) > 2 or len(land) != 1
            or len(watch._AREA_RE.findall(land[0])) != 1 or any(c in land[0] for c in "～〜~")):
        return None
    return watch._first_sqm(land[0])


def _price_man(card):
    """金額が1つだけの時の価格。"""
    el = card.select_one("span.sales-card__price-content")
    if el is None:
        return None
    text = el.get_text(strip=True)
    # 数が2個で1つの金額なのは「1億2,000万円」だけ。「480-580万円」「9,800万円-1億円」は範囲
    if len(re.findall(r"\d[\d,.]*", text)) > 1 + bool(re.search(r"億円?\s*\d", text)):
        return None
    return kodate_result._price_man(el)


def _scan(html, page_url, filter_keywords, filters):
    """1頁を読んで (Page, 続きがあるかもしれない理由のリスト) を返す。"""
    import watch

    if not filter_keywords:
        raise ValueError(f"onestop: filter_keywords が無い: {page_url}")

    soup = BeautifulSoup(html, "html.parser")
    page = fetchstate.Page.of(soup)
    cards = soup.select(_CARD)
    count = _count(soup)
    page.declared = count[0] if count else None
    page.next_url = _next_url(soup, page_url)
    if not page.error:
        if count is None:
            page.error = f"件数の文が読めない（遮断・構造の変化の疑い・カード{len(cards)}枚）"
        elif not cards and page.next_url:   # 続きがあるのに空＝明示の0件とみなさない
            page.error = f"カード0枚なのに頁送りがある（{count[0]}件／{count[1]}件）"
        elif count[1] == 0 or count[0] > count[1] or (count[0] > len(cards) and not (cards and page.next_url)):
            page.error = f"件数の文が一覧と合わない（{count[0]}件／{count[1]}件・カード{len(cards)}枚）"

    urls, new_builds, unknown_kind = [], 0, 0
    for card in cards:
        link = card.select_one("a.sales-card__title-link[href]")
        url = watch.normalize_url(link["href"], page_url) if link else ""
        if not page.card(url):
            continue
        urls.append(url)
        if any(_CLOSED_RE.fullmatch(s) for s in card.stripped_strings):
            page.unreadable += 1
            continue
        label = card.select_one("span.sales-card__type-label")
        kind = label.get_text(strip=True) if label else ""
        if page.out_of_scope(kind.startswith("新築")):
            new_builds += 1
            continue
        address = card.select_one("p.sales-card__address")
        location = address.get_text(strip=True) if address else ""
        town = municipality.leading(location, watch._MACHI_NAMES)
        if town not in filter_keywords:   # 先頭の市町だけで決める（「伊東市清水町」は伊東市）
            if town:
                page.excluded += 1
            else:
                page.unreadable += 1
            continue
        unknown_kind += kind != _USED_KIND
        page.props.append(watch._make_record(
            url, location, _price_man(card), _land_sqm(card), False,
            card.get_text(" ", strip=True), filters, location=location, default_type=_USED_KIND))

    reasons = []
    if count and count[0] < len(cards):
        reasons.append(f"件数{count[0]}件を超えるカード{len(cards)}枚")
    if len(set(urls)) < len(urls):
        reasons.append(f"詳細URLの重複{len(urls) - len(set(urls))}件")
    if page.next_url:
        reasons.append("頁送りあり（続きの頁は未読）")

    watch.log.info(
        f"[onestop] カード={len(cards)} 物件={len(page.props)} 新築除外={new_builds} "
        f"市町が対象外={page.excluded - new_builds} 読めない={page.unreadable} "
        f"知らない種別={unknown_kind}件: {page_url}")
    return page, reasons


def read(html, page_url, filter_keywords, filters):
    """1頁を読んで fetchstate.Page を返す。"""
    return _scan(html, page_url, filter_keywords, filters)[0]


def parse_onestop(first_html, base_url, filter_keywords, filters, session):
    """id が onestop_ で始まるサイトのアダプタ（1頁だけ・宣言件数が必ず出る）。"""
    if not filter_keywords:
        raise fetchstate.Incomplete(fetchstate.FAILED, "filter_keywords が無い（対象の市町で絞れない）")
    page, reasons = _scan(first_html, base_url, filter_keywords, filters)
    out = fetchstate.single_list("onestop", page, page.props, counted=True, more=bool(reasons))
    if reasons and out.state == fetchstate.LIMITED:
        if out.unreadable:
            reasons.append(f"読めないカード{out.unreadable}件")
        out.shortfall = "・".join(reasons) + "のため消滅を確定しない"
    return out
