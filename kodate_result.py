"""「/kodate/…/result/<市町>.html」型（地場業者8社が共通で使う配信基盤）の一覧の読み取り。

# @owns 「/kodate/…/result/」型の一覧HTML→物件の生データ

契約の正本: docs/tasks/20261225_contract.md（E）。1頁を読むだけで、頁送りと終わりの判定は
fetchstate が持つ。確信の無い値は None にし、推定で埋めない。
watch の部品は関数の中で import する（watch がこのモジュールを読む側になるため）。
"""
import re
import urllib.parse

from bs4 import BeautifulSoup
from bs4.element import Comment, NavigableString

import fetchstate
import municipality

_WIDE = str.maketrans("０１２３４５６７８９．，（）", "0123456789.,()")
_AREA_NOTE_RE = re.compile(r"(?:公簿|実測|登記簿|登記|台帳)(?:面積)?|[\s()【】\[\]・:：]")   # 面積に添える但し書き
_CARD = "div.article-object"
_HEADER_WORDS = ("間取り", "建物面積", "土地面積")
_USED_KIND = "売戸建住宅"
_ZERO_TEXT = "現在のところ登録がありません"
_COUNT_RE = re.compile(r"(\d[\d,]*)\s*件中")


def _slots(el) -> list:
    """要素の中身を <br> で区切った枠（空の枠も1枠）。"""
    if el is None:
        return []
    slots = [""]
    for node in el.descendants:
        if getattr(node, "name", None) == "br":
            slots.append("")
        elif isinstance(node, NavigableString) and not isinstance(node, Comment):
            slots[-1] += node
    return [s.strip() for s in slots]


def _land_index(soup):
    """見出し行から「土地面積」が何番目の枠かを返す。決められなければ None。

    実物の見出しは語の間の <br> が一部無いので、語は文字の塊ごとに数える。
    列の並びの確認として、直前の見出しが「価格」の欄だけを使う。
    """
    found = set()
    for th in soup.find_all("th"):
        words = list(th.stripped_strings)
        if sorted(words) != sorted(_HEADER_WORDS):
            continue
        prev = th.find_previous_sibling("th")
        if prev is not None and prev.get_text(strip=True) == "価格":
            found.add(words.index("土地面積"))
    return found.pop() if len(found) == 1 else None


def _land_sqm(cell4, index):
    """「土地面積」の枠だけを読む（全角の数字も読む）。
    どれかの枠に面積が2つある・土地の枠が「面積1つと但し書き」だけでなければ None。"""
    import watch

    slots = [slot.translate(_WIDE) for slot in _slots(cell4)]
    if index is None or len(slots) != len(_HEADER_WORDS):
        return None
    if any(len(watch._AREA_RE.findall(slot)) > 1 for slot in slots):
        return None
    area = watch._AREA_RE.search(slots[index])
    if not area or _AREA_NOTE_RE.sub("", slots[index].replace(area.group(0), " ", 1)):
        return None
    return watch._first_sqm(area.group(0)) or None


def _price_man(cell3):
    """価格欄の金額。範囲や複数の金額が書かれていれば None。"""
    import watch

    text = watch._numeric_cell_text(cell3)
    if text.count("万") > 1 or text.count("億") > 1 or any(c in text for c in "～〜~"):
        return None
    return watch.parse_price_man(text)


def _location(cell1) -> str:
    """沿線・駅・バス停・徒歩の行を除き、市町村名で始まる最後の行。違う市町村の行が並べば決めずに空。
    cell1 から駅の行を取り除く。"""
    import watch

    if cell1 is None:
        return ""
    for station in cell1.select("span.bold"):
        station.decompose()
    towns = {line: municipality.leading(line, watch._MACHI_NAMES) for line in _slots(cell1)
             if not line.endswith("駅") and "バス停" not in line and "徒歩" not in line}
    lines = [line for line, town in towns.items() if town]
    return lines[-1] if len({towns[line] for line in lines}) == 1 else ""


def declared_count(soup):
    """「N件中」の件数（同じ配信基盤の一覧に共通）。読めない・頁内で食い違う時は None。"""
    nodes = soup.select("div.count-wrap p.total-count") or [soup]
    found = {int(n.replace(",", ""))
             for node in nodes
             for n in _COUNT_RE.findall(node.get_text(" ", strip=True))}
    return found.pop() if len(found) == 1 else None


def _page_key(url: str):
    """同じ頁かを比べる鍵。page の指定が無いURLは1頁目。"""
    parts = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qs(parts.query, keep_blank_values=True)
    number = query.pop("page", ["1"])
    return parts.netloc, parts.path, number, sorted(query.items())


def _next_url(soup, page_url: str):
    """次頁の実リンク。最終頁の「次へ」は今の頁を指すので None。"""
    import watch

    link = soup.select_one("li.pager-next a[href]")
    if link is None:
        return None
    url = watch.normalize_url(link["href"], page_url)
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        return None
    return None if _page_key(url) == _page_key(page_url) else url


def _list_town(soup, filter_keywords):
    """この一覧の市町（見出しから）。一つに決まらなければ None。"""
    heading = soup.select_one("h2.heading-article")
    text = heading.get_text(strip=True) if heading else ""
    hits = [kw for kw in filter_keywords if kw in text]
    return hits[0] if len(hits) == 1 else None


def parse_kodate_result(first_html, base_url, filter_keywords, filters, session):
    """id が kodate_result_ で始まるサイトのアダプタ（上限10頁・1頁30件・宣言件数が必ず出る）。"""
    import watch

    if not filter_keywords:
        raise fetchstate.Incomplete(fetchstate.FAILED, "filter_keywords が無い（対象の市町で絞れない）")
    return watch._walk(first_html, base_url, session, lambda html, url: read(html, url, filter_keywords, filters),
                       fetchstate.Source("kodate_result", cap=10, page_size=30, has_declared=True, wait=(2, 5)))


def read(html, page_url, filter_keywords, filters):
    """1頁を読んで fetchstate.Page を返す。"""
    import watch

    if not filter_keywords:
        # 絞り込みなしは対象市町の外へ広がり、全件対象外は保存分が消える。どちらもせず失敗にする
        raise ValueError(f"kodate_result: filter_keywords が無い: {page_url}")

    soup = BeautifulSoup(html, "html.parser")
    index = _land_index(soup)
    town = _list_town(soup, filter_keywords)
    page = fetchstate.Page(
        declared=declared_count(soup),
        next_url=_next_url(soup, page_url),
        pager=soup.select_one("ul.article-pager") is not None,
    )
    numbers = [int(t) for li in soup.select("ul.article-pager li")
               if re.fullmatch(r"\d+", t := li.get_text(strip=True))]
    page.last_page = max(numbers, default=None)

    new_builds = other_town = unknown_kind = 0
    cards = soup.select(_CARD)
    for card in cards:
        link = card.select_one('a[href*="/kodate/detail-"]')
        url = watch.normalize_url(link["href"], page_url) if link else ""
        page.card_keys.append(url or card.get("data-bukken-no") or card.get_text(" ", strip=True))

        kind = (_slots(card.select_one("td.cell5")) or [""])[0]
        if kind.startswith("新築"):
            new_builds += 1
            page.excluded += 1
            continue
        location = _location(card.select_one("td.cell1"))
        if not location:
            page.unreadable += 1
            continue
        if not any(kw in location for kw in filter_keywords):
            page.excluded += 1
            continue
        if not url:
            page.unreadable += 1
            continue

        other_town += town is not None and town not in location
        unknown_kind += not (kind == _USED_KIND or kind.startswith("中古"))
        text = card.get_text(" ", strip=True)
        record = watch._make_record(
            url, location, _price_man(card.select_one("td.cell3")),
            _land_sqm(card.select_one("td.cell4"), index), False,
            text, filters, location=location, default_type="中古戸建")
        if not watch._CHIMOKU_LABEL_RE.search(text):
            # この一覧に地目の欄は無い。地名（田方郡・畑毛など）の字を地目にしない
            record["chimoku"] = "—"
        page.props.append(record)

    if page.props and index is None:
        watch.log.warning(f"[kodate_result] 見出し行が読めず、土地面積が全{len(page.props)}件とも不明: {page_url}")

    if not cards:
        page.zero_text = _ZERO_TEXT in soup.get_text()
        if page.declared is None and not page.zero_text and watch._page_blocked(html, soup, _CARD):
            page.error = f"カードも件数も無い小さなページ（遮断・エラーの疑い・{len(html)}B）"

    watch.log.info(
        f"[kodate_result] カード={len(cards)} 物件={len(page.props)} 新築除外={new_builds} "
        f"市町が対象外={page.excluded - new_builds} 読めない={page.unreadable} "
        f"一覧と違う市町={'不明' if town is None else other_town} 種別未確認={unknown_kind}: {page_url}")
    return page
