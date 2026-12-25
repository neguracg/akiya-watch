"""1サイトの一覧を最後まで取れたかの判定と、保存・消滅・再掲の可否。

# @owns 1サイトの取得結果の状態（完了・部分・失敗など）と、その状態で保存・消滅・再掲してよいか

契約の正本: docs/tasks/20261225_contract.md（B・C・F・G・K・M）。
アダプタは「1頁を読む関数（Page を返す）」と登録（Source）だけを持ち、頁を追う繰り返しと
終わりの判定はここに置く。watch.py は import しない（依存は watch → ここ の一方向）。
"""
import logging
import math
import random
import re
import urllib.parse
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

DONE, OUT_OF_SCOPE, ZERO, LIMITED = "完了", "対象0件", "正常0", "上限・範囲制限"
PARTIAL, FAILED, NOT_RUN, WATCH = "部分", "失敗", "未実行", "監視のみ"

RETRY_WAIT = 10   # 途中の頁の 5xx・接続エラーを1回だけ取り直すまでの秒数
ROBOTS = "robots制限"   # robots で不可の時の理由と行の http の値（画面・試験が見る固定の文字）

_ERROR_TITLE = re.compile(r"見つかりません|Not Found", re.I)


class RobotsDenied(Exception):
    """robots.txt で不可のURL。送信していない。"""


def fetch_or_skip(fetch, url, session):
    """不可のURLを例外にせず扱いたい所の取得。robots で不可なら送らず (0, 理由) を返す。"""
    try:
        return fetch(url, session)
    except RobotsDenied:
        return 0, ROBOTS


class Incomplete(Exception):
    """一覧を最後まで取れなかった。不完全な物件は持たない（raw・declared は件数だけ）。"""

    def __init__(self, state, reason, page=1, http=None, raw=0, declared=None):
        super().__init__(f"{state}: {reason}（{page}頁目・HTTP {http}）")
        self.state, self.reason, self.page, self.http = state, reason, page, http
        self.raw, self.declared = raw, declared


@dataclass
class Page:
    props: list = field(default_factory=list)
    card_keys: list = field(default_factory=list)
    excluded: int = 0
    unreadable: int = 0
    declared: int | None = None
    next_url: str | None = None
    last_page: int | None = None
    pager: bool = False
    zero_text: bool = False
    error: str = ""

    @classmethod
    def of(cls, soup):
        """題名がエラーページ（HTTP 200 で返る「見つかりません」等）なら error を立てた空の頁。"""
        title = soup.title.get_text(strip=True) if soup.title else ""
        return cls(error=f"エラーページ（題名「{title[:40]}」）" if _ERROR_TITLE.search(title) else "")

    # ---- カードを数える（絞り込みで捨てる物は「対象外」か「読めない」のどちらかに必ず入れる）----
    def card(self, key) -> bool:
        """カード1枚を数える。識別子（詳細URL等）を読めないカードは「読めない」にして False。"""
        self.card_keys.append(key or f"?{len(self.card_keys)}")
        if not key:
            self.unreadable += 1
        return bool(key)

    def skip(self, marked, key) -> None:
        """中身の無い枠1枚を数える。会員限定などの表示（marked）があれば対象外、無ければ「読めない」。"""
        self.card_keys.append(key or f"?{len(self.card_keys)}")
        if marked:
            self.excluded += 1
        else:
            self.unreadable += 1

    def want(self, keywords, hay, location) -> bool:
        """所在地の絞り込み。外すカードは、所在地を読めていれば対象外、読めなければ「読めない」。"""
        if not keywords or any(kw in hay for kw in keywords):
            return True
        if location:
            self.excluded += 1
        else:
            self.unreadable += 1
        return False

    def hollow(self, body, *marks) -> None:
        """中身（部屋の行・詳細リンク）が無い枠は、印（建物名・所在地・価格）があれば「読めない」1枚。"""
        if not body and any(marks):
            self.card("")

    def out_of_scope(self, cond) -> bool:
        """数え終えたカードが対象外の条件に当たれば excluded に数えて True。"""
        self.excluded += bool(cond)
        return bool(cond)

    def read_paging(self, soup, url, *, count=None, count_re=r"([\d,]+)\s*件", pager=None, nxt=None,
                    zero=None, join=urllib.parse.urljoin):
        """登録した部品（CSS選択子・0件の文）から次頁の根拠を読む。無い部品は読めないまま。self を返す。
        count は件数の欄の選択子か、soup から件数（読めなければ None）を返す関数。"""
        self.zero_text = bool(zero) and zero in soup.get_text()
        if callable(count):
            self.declared, count = count(soup), None
        el = soup.select_one(count) if count else None
        m = re.search(count_re, el.get_text(" ", strip=True)) if el else None
        if m:
            self.declared = int(m.group(1).replace(",", ""))
        box = soup.select_one(pager) if pager else None
        if box:
            self.pager = True
            self.last_page = max((int(t) for t in box.stripped_strings if t.isdecimal()), default=None)
        a = soup.select_one(nxt) if nxt else None
        if a and a.get("href"):
            self.next_url = join(url, a["href"])
        return self


@dataclass(frozen=True)
class Source:
    tag: str
    cap: int = 1
    page_size: int | None = None
    has_declared: bool = False
    verified: bool = True
    wait: tuple | None = None   # 次の頁を取る前に空ける秒数の範囲


class Cards(list):
    """最後まで取れた一覧。list として扱え、根拠を属性に持つ。"""
    declared = None
    raw = excluded = unreadable = pages = 0
    ending = state = ""
    shortfall = ""   # 宣言件数に足りずに「上限・範囲制限」にした時の理由（行と備考に出す）


def saves(state: str) -> bool:
    return state in (DONE, OUT_OF_SCOPE, ZERO, LIMITED)


def vanishes(state: str) -> bool:
    return state in (DONE, OUT_OF_SCOPE, ZERO)


def limited_reason(ending: str) -> str:
    """「上限・範囲制限」になった理由（行の理由と備考に出す文）。"""
    return {"robots": "robots制限で続きを取らない",
            "end": "読めないカードがあるため消滅を確定しない"}.get(ending, "上限頁で停止（続きあり）")


def exit_code(rc: int) -> int:
    """run() の戻り値(0・1・2)をプロセスの終了コード(0・10・20)へ。1 は想定外の停止だけに使う。"""
    return {0: 0, 1: 10, 2: 20}[rc]


class Tally:
    """頁を順に取り込み、終わりと状態を決める（walk・single・pacing.step の共通の判定）。"""

    def __init__(self, source: Source):
        self.source, self.n, self.taken, self.ending = source, 0, 0, ""
        self.props, self.keys, self.sets = {}, set(), []
        self.declared = None
        self.cards = self.excluded = self.unreadable = 0
        self.listed = 0   # 宣言件数と比べる枚数。前の頁にあった識別子は数えず、同じ頁の中の重複は枚数どおり
        self.first_size = self.first_cards = 0   # 1頁目の枚数（重複を除く／込み）
        self.short = ""   # 次の頁があるのに1頁分に満たなかった頁（終端で宣言件数に足りない時だけ効く）

    def abort(self, reason, state=None, http=None, page=None) -> Incomplete:
        n = page or max(self.n, 1)
        return Incomplete(state or (FAILED if n == 1 else PARTIAL), reason, n, http,
                          raw=len(self.keys), declared=self.declared)

    def take(self, page: Page) -> str:
        """1頁を取り込む。戻り値 "zero"（正常0）・"repeat"（取得済みと同じ中身）・""。"""
        self.n += 1
        if page.error:
            raise self.abort(page.error)
        if page.declared is not None:
            self.declared = page.declared if self.declared is None else max(self.declared, page.declared)
        if not page.card_keys:
            if self.n == 1 and (page.declared == 0 or (page.declared is None and page.zero_text)):
                return "zero"
            raise self.abort("カード0枚（0件の根拠なし）" if self.n == 1 else "カード0枚")
        keys = frozenset(page.card_keys)
        if keys in self.sets:
            return "repeat"
        self.sets.append(keys)
        self.taken += 1
        # 仮の識別子（?n。card・skip が付ける頁内の番号）は、頁が違えば別のカード
        self.listed += sum(k not in self.keys or (isinstance(k, str) and k[:1] == "?" and k[1:].isdecimal()) for k in page.card_keys)
        self.keys |= keys
        self.first_size = self.first_size or len(keys)
        self.first_cards = self.first_cards or len(page.card_keys)
        self.cards += len(page.card_keys)
        self.excluded += page.excluded
        self.unreadable += page.unreadable
        for p in page.props:
            self.props.setdefault(p["key"], p)
        return ""

    def judge(self, page: Page) -> None:
        """次頁が無い時の終端判定（契約B 手順6）。根拠が足りなければ Incomplete。"""
        src, declared, got = self.source, self.declared, len(self.keys)
        if declared is not None and got >= declared:
            return
        if declared is None and src.has_declared:
            raise self.abort("宣言件数が読めない（終端の根拠なし）")
        if declared is not None:
            if self.short:   # 件数に足りず、途中の頁が欠けて返っている
                raise self.abort(f"宣言{declared}件に対し取得{got}件（{self.short}）", PARTIAL)
            if page.pager and math.ceil(declared / (src.page_size or self.first_size)) <= self.taken:
                return
            raise self.abort(f"宣言{declared}件に対し取得{got}件（終端の根拠なし）")
        # 同じ中身だった頁は数えない（taken＝中身の違う頁の数）。2頁目が1頁目の中身なら届かない
        if (self.n == 1 and not page.pager) or (page.pager and page.last_page is not None and self.taken >= page.last_page):
            return
        raise self.abort("終端の根拠なし")

    def advance(self, page: Page, url: str, seen=(), time_left=lambda: True) -> str | None:
        """1頁を取り込み、続きを取るならそのURL、ここで終わりなら None（結果は result()）。"""
        kind = self.take(page)
        if kind == "zero":
            self.ending = "zero"
            return None
        nxt = page.next_url if page.next_url != url else None
        if kind != "repeat" and (nxt or (page.last_page or 0) > self.n):
            if not nxt:
                raise self.abort(f"{page.last_page}頁まであるはずだが次のリンクが無い", PARTIAL)
            if nxt not in seen:
                size, shown = self.source.page_size or self.first_cards, len(page.card_keys)
                if self.source.has_declared and shown < size:
                    self.short = self.short or f"{self.n}頁目は次の頁があるのにカード{shown}枚（1頁{size}枚）"
                if not time_left():
                    raise self.abort("サイトの時間予算切れ", PARTIAL)
                if self.n >= self.source.cap:
                    self.ending = "cap"
                    return None
                return nxt
        self.judge(page)
        self.ending = "end"
        return None

    def result(self, ending: str = "") -> Cards:
        ending = ending or self.ending

        def fail(reason):   # robots で不可の頁があるサイトは、失敗でも理由を「robots制限」で始める（前回分を出さない）
            return self.abort(f"{ROBOTS}（{reason}）" if ending == "robots" else reason, FAILED)

        if not self.source.verified:
            raise fail("根拠未登録（終端の根拠を実物で確かめていないサイト）")
        state = {"cap": LIMITED, "robots": LIMITED, "zero": ZERO}.get(ending, DONE)
        if self.cards and not self.props:
            if self.unreadable or self.excluded < self.cards:
                raise fail(f"物件0件（カード{self.cards}枚が対象外と言えない。読めない{self.unreadable}枚）")
            if state == DONE:
                state = OUT_OF_SCOPE
        elif self.unreadable and state == DONE:   # 読めないカードは前回の物件かもしれない＝消滅を確定できない
            state = LIMITED
        shortfall = ""
        if ending == "end" and self.declared is not None and self.listed < self.declared:   # 頁の終わりまで取っても件数に足りない（契約M）
            state = LIMITED
            shortfall = f"宣言{self.declared}件に対し取得{self.listed}件のため消滅を確定しない"
            if self.unreadable:
                shortfall += f"・読めないカード{self.unreadable}件"
        out = Cards(self.props.values())
        out.shortfall = shortfall
        out.declared, out.raw, out.pages = self.declared, len(self.keys), max(self.taken, 1)
        out.excluded, out.unreadable, out.ending, out.state = self.excluded, self.unreadable, ending, state
        log.info(f"[{self.source.tag}] {state} pages={out.pages} cards={len(out)} raw={out.raw} "
                 f"declared={out.declared} excluded={out.excluded} unreadable={out.unreadable} ending={ending}")
        return out


def walk(first_html, base_url, session, read, source, *, fetch, sleep, time_left) -> Cards:
    """1頁目のHTMLから、次頁の根拠がある間だけ追う。最後まで取れたら Cards、異常なら Incomplete。"""
    tally, html, url, seen = Tally(source), first_html, base_url, {base_url}
    while True:
        nxt = tally.advance(read(html, url), url, seen, time_left)
        if nxt is None:
            return tally.result()
        if source.wait:
            sleep(random.uniform(*source.wait))
        try:
            status, html = fetch(nxt, session)
            if status == 0 or 500 <= status < 600:
                sleep(RETRY_WAIT)
                status, html = fetch(nxt, session)
        except RobotsDenied:
            log.warning(f"[{source.tag}] 次頁は robots で不可のため取らない: {nxt}")
            return tally.result("robots")
        if status != 200:
            raise tally.abort(f"HTTP {status}", PARTIAL, status, tally.n + 1)
        url = nxt
        seen.add(nxt)


def single(page: Page, source: Source, more: bool = False) -> Cards:
    """頁を追わないアダプタの判定。次頁の根拠があるか、続きがあると分かっている（more）なら上限・範囲制限。"""
    tally = Tally(source)
    if tally.take(page) == "zero":
        return tally.result("zero")
    if more or page.next_url or (page.last_page or 0) > 1:
        return tally.result("cap")
    tally.judge(page)
    return tally.result("end")


def single_list(tag: str, page: Page, props: list, *, counted: bool = False, more: bool = False) -> Cards:
    """1頁目だけを読むアダプタ。counted＝宣言件数が必ず出る。more＝2頁目以降があるが取らないと決めたサイト。"""
    page.props = props
    return single(page, Source(tag, has_declared=counted), more)
