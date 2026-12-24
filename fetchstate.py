"""1サイトの一覧を最後まで取れたかの判定と、保存・消滅・再掲の可否。

# @owns 1サイトの取得結果の状態（完了・部分・失敗など）と、その状態で保存・消滅・再掲してよいか

契約の正本: docs/tasks/20261225_contract.md（B・C）。
"""
from dataclasses import dataclass, field

DONE, OUT_OF_SCOPE, ZERO, LIMITED = "完了", "対象0件", "正常0", "上限・範囲制限"
PARTIAL, FAILED, NOT_RUN, WATCH = "部分", "失敗", "未実行", "監視のみ"


class RobotsDenied(Exception):
    """robots.txt で不可のURL。送信していない。"""


def fetch_or_skip(fetch, url, session):
    """補足の頁（詳細頁など）の取得。robots で不可なら送らず (0, "") を返す。"""
    try:
        return fetch(url, session)
    except RobotsDenied:
        return 0, ""


class Incomplete(Exception):
    """一覧を最後まで取れなかった。不完全な物件は持たない。"""

    def __init__(self, state, reason, page=1, http=None):
        super().__init__(f"{state}: {reason}（{page}頁目・HTTP {http}）")
        self.state, self.reason, self.page, self.http = state, reason, page, http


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


@dataclass(frozen=True)
class Source:
    tag: str
    cap: int = 1
    page_size: int | None = None
    has_declared: bool = False
    verified: bool = True


class Cards(list):
    """最後まで取れた一覧。list として扱え、根拠を属性に持つ。"""
    declared = None
    raw = excluded = unreadable = pages = 0
    ending = state = ""


def saves(state: str) -> bool:
    raise NotImplementedError


def vanishes(state: str) -> bool:
    raise NotImplementedError


def walk(first_html, base_url, session, read, source, *, fetch, sleep, time_left) -> Cards:
    raise NotImplementedError


def single(page: Page, source: Source) -> Cards:
    raise NotImplementedError


def exit_code(rc: int) -> int:
    raise NotImplementedError
