"""対象を選んだ更新（公開ページを、選んだ収集先だけ取り直して作る経路）。

# @owns 対象を選んだ更新の、対象の選択と、公開物を書く前の守り

契約の正本: docs/tasks/20261226_ho06_contract.md の T・W・Z・AA（後の節が優先）。
対象外のサイトは通信せず、前回分の表示（carryover.py）にそのまま通す。
watch は import しない（スクリプト実行では別の写しになるため、呼ぶ側がモジュールを渡す）。
"""
import hashlib
import json
import re
import threading
import urllib.parse
from functools import cached_property

import requests

import carryover
import fetchstate

UNDECIDED = {"homes.co.jp": "#1355", "resort-estate.com": "#1360"}   # 本人の判断待ち。決まるまでの止め具
SKIPPED = "今回の対象外"
SKIPPED_ROBOTS = f"{fetchstate.ROBOTS}（前回の巡回）"   # robots で始まる理由は carryover が前回分を出さない
_NOT_GOT = (fetchstate.PARTIAL, fetchstate.FAILED, fetchstate.NOT_RUN)
RELEASED = "released"   # サイト別サマリの項目名。値は、不可を解いた時の SOURCES.md の指紋（契約AA）


class Refused(Exception):
    """始める前の条件、または公開物を書く直前の守りに反した。"""


class OffSite(fetchstate.Incomplete):
    """送ってよくない相手への移動（転送・次頁）。送る直前に止めた。そのサイトは取れなかった物になる。"""

    def __init__(self, host: str):
        super().__init__(fetchstate.PARTIAL, f"対象外のドメインへの移動: {host}")

    def at(self, page: int):
        """一覧の何頁目を取る所で止まったか。1頁目なら「失敗」。"""
        self.page, self.state = page, fetchstate.FAILED if page == 1 else fetchstate.PARTIAL
        return self


def _key(url: str) -> tuple:
    """同じ相手・同じURLとみなす形（scheme・ポート・先頭の www.・大文字小文字の違いを除く）。"""
    parts = urllib.parse.urlsplit(requests.utils.requote_uri(url))
    return (parts.hostname or "").rstrip(".").removeprefix("www."), parts.path or "/", parts.query


def _undecided(url: str) -> str:
    """判断待ちのドメイン（下位ドメインを含む。大文字小文字とポートは無視）ならその名前。"""
    host = (urllib.parse.urlsplit(url).hostname or "").rstrip(".")
    return next((d for d in UNDECIDED if host == d or host.endswith("." + d)), "")


def choose(spec: str, sites: list) -> list:
    """`--refresh` の指定を、取り直すサイトの id（urls.yaml の順・重複なし）にする。"""
    ids = [s["id"] for s in sites]
    if len(set(ids)) != len(ids):
        raise Refused("urls.yaml の id が重複している")
    marked = {s["id"] for s in sites if s.get("refresh") == "ok"}
    if spec == "none":
        return []
    if spec == "ok":
        wanted = marked
        if not wanted:
            raise Refused("`refresh: ok` の印があるサイトが無い")
    else:
        wanted = set()
        for token in spec.split(","):
            if token != token.strip() or token in ("", "none", "ok") or token not in ids:
                raise Refused(f"--refresh の指定が読めないか、知らない id: {token!r}")
            if token not in marked:
                raise Refused(f"`refresh: ok` の印が無い id: {token}")
            wanted.add(token)
    held = [s["id"] for s in sites if s["id"] in wanted and _undecided(s["url"])]
    if held:
        raise Refused(f"判断待ちのドメインは選べない: {', '.join(held)}")
    return [i for i in ids if i in wanted]


def add_arguments(parser):
    """`--refresh` と `--publish` を足し、同じ parser を返す。"""
    parser.add_argument("--refresh", help="対象を選んだ更新。none|ok|<id>[,<id>…]。"
                        "選んだサイトだけ取り直し、ほかは保存分を出す。既定は確認用（reports/_preview.html だけ）。")
    parser.add_argument("--publish", action="store_true",
                        help="--refresh の結果を、本番のページと選んだサイトの保存記録に書く（SOURCES.md は書かない）。")
    return parser


def check_rebuild(args) -> None:
    if args.refresh is not None or args.publish:
        raise Refused("--refresh・--publish は --rebuild と併用できない")


def plan(w, spec, publish: bool, other_mode: bool, config: dict, sites: list, tab_filters: dict, today: str, session):
    """通常実行なら None。w は watch のモジュール。条件に反すれば、送信も書き込みもする前に Refused。"""
    if spec is None:
        if publish:
            raise Refused("--publish は --refresh と一緒に使う")
        return None
    if other_mode:
        raise Refused("--refresh は --only・--dry-run と併用できない")
    return Plan(w, choose(spec, config["sites"]), publish, sites, tab_filters, today, session)


def embed(row: dict) -> dict:
    """この経路の行だけが持つ項目を、ページのサイト別サマリへ渡す（通常実行の行には何も無い）。"""
    return {k: row[k] for k in ("skipped", RELEASED) if row.get(k)}


def _robots_row(row: dict) -> bool:
    """サイト別サマリ・実行の行が robots 不可か（契約Z4・Z7）。"""
    return row.get("http") == fetchstate.ROBOTS or (
        row.get("state") in _NOT_GOT and str(row.get("reason", "")).startswith(fetchstate.ROBOTS))


def _previous_robots(path) -> tuple:
    """直前の通常実行が robots 不可だったURL（SOURCES.md の表を、列の見出しの名前で読む）と、本文の指紋。"""
    try:
        text = path.read_text(encoding="utf-8")   # 改行は LF に揃う（CRLF との違いは指紋に出ない）
    except (OSError, UnicodeDecodeError) as e:
        raise Refused(f"SOURCES.md が読めない: {type(e).__name__}") from e
    lines = text.splitlines()
    table = [[c.strip() for c in line.split("|")[1:-1]] for line in lines if line.startswith("|")]
    if not table or not {"URL", "最終HTTP"} <= set(table[0]):
        raise Refused("SOURCES.md に URL・最終HTTP の列を持つ表が無い")
    denied = set()
    for cells in table[1:]:
        if len(cells) != len(table[0]):
            raise Refused("SOURCES.md の表に、列の数が見出しと違う行がある")
        row = dict(zip(table[0], cells))
        if row["最終HTTP"] == fetchstate.ROBOTS or (
                row.get("取得状態") in _NOT_GOT and row.get("理由", "").startswith(fetchstate.ROBOTS)):
            denied.add(row["URL"])
    return denied, hashlib.sha256(text.encode("utf-8")).hexdigest()


def _public_page(html: str, *names) -> list:
    """今の公開ページに埋め込まれた一覧（DATA 等）を names の順に。読めなければ ValueError。"""
    lists = []
    for name in names:
        found = re.search(rf"const {name}=(.*?);\n", html)
        if not found:
            raise ValueError(f"公開ページに {name} が無い")
        rows = json.loads(found.group(1))
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows) or (
                name == "SUMMARY" and not all(isinstance(r.get("id"), str) for r in rows)):   # 契約AA10
            raise ValueError(f"公開ページの {name} の形が違う")
        lists.append(rows)
    return lists


class Plan:
    """1回の「対象を選んだ更新」。作る時に、始める前の条件を全部確かめる。"""

    def __init__(self, w, chosen: list, publish: bool, sites: list, tab_filters: dict, today: str, session):
        self.w, self.publish, self.all = w, publish, sites
        self.tab_filters, self.today = tab_filters, today
        self.limit = tab_filters["home"].get(carryover.STALE_KEY)
        if not (type(self.limit) is int and self.limit >= 0):
            raise Refused(f"filters.{carryover.STALE_KEY} が0以上の整数でない（対象外が全部消える）")
        urls, self.stamp = _previous_robots(w.BASE_DIR / "SOURCES.md")
        self.listed = {s["id"] for s in sites if s["url"] in urls}   # SOURCES.md で不可のサイト
        public, marks = self._public_denied()
        self.released = {i for i in self.listed if marks.get(i) == self.stamp}   # 今の SOURCES.md に対して解いた物
        self.denied = (self.listed - self.released) | public
        self.ids = set(chosen)
        self.sites = [s for s in sites if s["id"] in self.ids]   # 取りに行く物（順は通常実行のまま）
        self.others = {_key(s["url"]) for s in sites if s["id"] not in self.ids}
        self.now, self._bound = None, threading.local()   # 今取っているサイト
        self._guard(session)
        self.before = self._records()
        unpublished = self._unpublished()
        if unpublished:
            self._stop(unpublished)
        w.log.info(f"対象を選んだ更新（{'本番' if publish else '確認用'}）: 取り直す{len(self.sites)}サイト・"
                   f"対象外{len(sites) - len(self.sites)}サイト（保存分を出す）")

    def _stop(self, text: str) -> None:
        """本番は止める。確認用は止めずに、本番なら止まる理由を警告に出す。"""
        if self.publish:
            raise Refused(text)
        self.w.log.warning(f"本番（--publish）なら止まる: {text}")

    @cached_property
    def _public_html(self) -> str:
        """今の公開ページの本文（1回だけ読む）。"""
        return (self.w.REPORTS_DIR / "index.html").read_text(encoding="utf-8")

    def _public_denied(self) -> tuple:
        """今の公開ページのサイト別サマリから、robots 不可だった id の集合と、{id: 解いた時の指紋}。"""
        if not (self.w.REPORTS_DIR / "index.html").exists():
            return set(), {}
        try:
            rows = _public_page(self._public_html, "SUMMARY")[0]
        except (OSError, ValueError) as e:
            self._stop(f"今の公開ページのサイト別サマリが読めず、前回の robots 不可を確かめられない（{type(e).__name__}）")
            return set(), {}
        return {r.get("id") for r in rows if _robots_row(r)}, {r.get("id"): r.get(RELEASED) for r in rows}

    def _guard(self, session) -> None:
        """送る直前の1か所（契約Z1・Z2）。requests は robots.txt と、転送の1回ごとも send を通る。"""
        name = "send" if hasattr(session, "send") else "get"   # get しか無いのは試験の代役
        real = getattr(session, name)

        def checked(request, *args, **kwargs):
            self._allow(getattr(request, "url", request))
            return real(request, *args, **kwargs)

        setattr(session, name, checked)

    def _allow(self, url: str) -> None:
        if threading.current_thread() is threading.main_thread():
            site = self.now
        else:   # 時間切れで放置した通信スレッドは、始めた時のサイトのまま判定する
            site = self._bound.__dict__.setdefault("site", self.now)
        target = _key(url)
        own = _key(site["url"]) if site else None
        if own is None or target[0] != own[0] or (target != own and target in self.others):
            raise OffSite(urllib.parse.urlsplit(url).hostname or "")

    def follow(self, scheduler):
        """待ち行列をそのまま回しながら、今取っているサイトを覚える（送ってよい相手が変わる）。"""
        for site in scheduler:
            self.now = site
            yield site

    def skipped(self, site: dict) -> dict:
        """対象外のサイトの行。前回分を載せるかは carryover.finish が決める。"""
        row = self.w._new_row(site)
        reason = SKIPPED_ROBOTS if site["id"] in self.denied else SKIPPED
        row.update(state=fetchstate.NOT_RUN, reason=reason, http="—", skipped=True,
                   note=f"{reason}（前回データ保持）",
                   last_success=str(self.w.load_snapshot(site["id"]).get("fetched_at", ""))[:10])
        return row

    def keep_denied(self, rows: list) -> list:
        """前回の robots 不可の扱いを、今回の行に決める。

        - 不可だった物を選んで取れなかった時は、不可が続いているとみなす（契約Z9。前回分を出さない）。
        - SOURCES.md で不可の物は、選んで取れた時に行へ SOURCES.md の指紋を付け、その後は robots 不可の行に
          ならない限り引き継ぐ。次の更新は、指紋が今の SOURCES.md と同じ間だけ不可を外す（契約AA）。
        """
        for row in rows:
            if (row["id"] in self.ids & self.denied and row["state"] in _NOT_GOT
                    and not row["reason"].startswith(fetchstate.ROBOTS)):
                row["reason"] = f"{SKIPPED_ROBOTS}・{row['reason']}"
            got = row["id"] in self.ids and fetchstate.saves(row["state"])
            if row["id"] in self.listed and (got or row["id"] in self.released) and not _robots_row(row):
                row[RELEASED] = self.stamp
        return rows

    def denied_again(self, rows: list) -> bool:
        """解除が残るサイトが今回 robots 不可になったか。全部失敗でも本番のページを書いて残す（契約AA9）。

        書かないと解除が公開ページに残り、次の更新が今分かった不可を忘れる。keep_denied の後の行で見る。
        """
        found = any(r["id"] in self.released and _robots_row(r) for r in rows)
        if found:
            self.w.log.warning("解除していたサイトが robots 不可のため、本番のページを書いて解除を消す")
        return found

    def _records(self) -> dict:
        """選んでいないサイトの保存記録（snapshots・archive）の中身。"""
        mine = {f"{i}.json" for i in self.ids}
        return {str(p): p.read_bytes() for folder in (self.w.DATA_DIR, self.w.ARCHIVE_DIR)
                for p in folder.rglob("*") if p.is_file() and p.name not in mine}

    def _unpublished(self) -> str:
        """守り4: 判断待ちのドメインの前回分・消滅の欄に、今の公開ページに無い掲載があれば、その説明。"""
        shown = {}   # ドメイン -> 載せる掲載の url
        for site in self.all:
            domain = _undecided(site["url"])
            if not domain:
                continue
            rows, gone = carryover.finish([self.skipped(site)], [], self.all, self.today, self.tab_filters)
            urls = {p["url"] for p in rows[0]["props"]} | {a.get("url", "") for _, a, _, _ in gone}
            if urls:
                shown.setdefault(domain, set()).update(urls)
        if not shown:
            return ""

        def counts(by_domain):
            return "・".join(f"{d}（{UNDECIDED[d]}）{len(u)}件" for d, u in by_domain.items())

        try:
            lists = _public_page(self._public_html, "DATA", "DISAPPEARED")
            public = {r.get("url") for rows in lists for r in rows}
        except (OSError, ValueError) as e:
            return (f"今の公開ページが読めず、判断待ちのドメインの掲載が公開済みか確かめられない"
                    f"（{type(e).__name__}。載せる掲載: {counts(shown)}）")
        missing = {d: urls - public for d, urls in shown.items() if urls - public}
        return f"判断待ちのドメインに、今の公開ページに無い掲載がある: {counts(missing)}" if missing else ""

    def check(self, rows: list) -> list:
        """守り1〜3。公開物を書く直前に呼ぶ。戻り値は取りに行った行。"""
        problems = []
        if sorted(r["id"] for r in rows) != sorted(s["id"] for s in self.all):
            problems.append("行が urls.yaml の全サイト分、1つずつになっていない")
        if self._records() != self.before:
            problems.append("選んでいないサイトの保存記録が、実行中に変わった")
        shown = {r["id"]: len(r["props"]) for r in rows}
        short = []
        for site in self.all:
            if site["id"] in self.ids or site.get("republish") == "hold" or site["id"] in self.denied:
                continue
            snapshot = self.w.load_snapshot(site["id"])
            age = carryover._age(snapshot, self.today)[1]
            if age is not None and 0 <= age <= self.limit:
                saved = sum(isinstance(v, dict) for v in (snapshot.get("keys") or {}).values())
                if shown.get(site["id"]) != saved:
                    short.append(site["id"])
        if short:
            problems.append(f"保存した件数が載らない対象外のサイトがある: {', '.join(short)}")
        if problems:
            self._stop(f"公開物を書く前の守り: {'。'.join(problems)}。起きないはずの異常のため、本番のページは書かない。"
                       "選んだサイトの保存記録は巻き戻さないので、この作業フォルダごと捨ててやり直す")
        return [r for r in rows if not r.get("skipped")]
