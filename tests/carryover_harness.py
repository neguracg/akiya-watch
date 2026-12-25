# -*- coding: utf-8 -*-
"""単位3（前回成功分の表示）の独立試験の部品。期待値の根拠は docs/tasks/20261225_contract.md の D。

watch.run を丸ごと通す。差し替えるのは、書き込み先（tmp_path）・通信（requests.Session）・
時計（time.time/time.sleep）・アダプタの選択（watch.get_adapter）だけ。
data/・reports/・SOURCES.md・urls.yaml（本番）は読むのも urls.yaml の filters だけで、書かない。
"""
import copy
import csv
import functools
import json
import re
import time
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

import requests
import yaml

import fetchstate
import pacing
import watch

ROOT = Path(__file__).resolve().parent.parent
LOC = "静岡県三島市テスト町1-1"
LOC2 = "静岡県三島市テスト町2-2"
LOC3 = "静岡県三島市テスト町3-3"


@functools.lru_cache(maxsize=None)
def _real_filters():
    """本番 urls.yaml の filters（読むだけ）。全サイト分の解析が重いので1回だけ読む。"""
    return yaml.safe_load((ROOT / "urls.yaml").read_text(encoding="utf-8"))["filters"]


def site(sid, name, host=None, path="tochi", tab="home", **extra):
    host = host or f"{sid.replace('_', '-')}.example"
    return {"id": sid, "name": name, "url": f"https://{host}/{path}/{sid}/", "tab": tab,
            "status": "ok", "kind": "試験", **extra}


def item(slug, loc=LOC, price=500, area=500, key_suffix=None, **extra):
    """アダプタが返す物件1件の指定。key_suffix を渡すと url|text[:60] では作れない key にする。"""
    return {"slug": slug, "loc": loc, "price": price, "area": area, "key_suffix": key_suffix,
            "extra": extra}


# ---- 1回の巡回でのサイトの振る舞い ----
def ok(*items):
    return {"items": items, "state": fetchstate.DONE, "ending": "end", "status": 200, "raises": None}


def limited(*items):
    return {**ok(*items), "state": fetchstate.LIMITED, "ending": "cap"}


def zero():
    return {**ok(), "state": fetchstate.ZERO, "ending": "zero"}


def raises(factory):
    return {**ok(), "raises": factory}


def http(status):
    """1頁目が HTTP status（0 は接続エラー）。"""
    return {**ok(), "status": status}


def failed():
    return raises(lambda: fetchstate.Incomplete(fetchstate.FAILED, "試験の失敗"))


def partial():
    return raises(lambda: fetchstate.Incomplete(fetchstate.PARTIAL, "試験の部分", page=2, http=500))


# 前回分を出すべき失敗の起こし方（契約 C1・D2。1頁目の異常は「失敗」＝設計 単位2の2-2）
FAILURES = {
    "失敗": failed,
    "部分": partial,
    "HTTP500": lambda: http(500),
    "HTTP202": lambda: http(202),
    "接続エラー": lambda: http(0),
    "アダプタの例外": lambda: raises(lambda: ValueError("試験の例外")),
    "bot対策ページ": lambda: raises(lambda: watch.BotBlocked("試験")),
}


class _Response:
    def __init__(self, status, text):
        self.status_code, self.text = status, text
        self.encoding = self.apparent_encoding = "utf-8"


class Result:
    """1回の巡回の結果。書かれた報告は回ごとの別フォルダに残り、見る時だけ読む。"""

    def __init__(self, reports, rc, rows, disappeared):
        self.reports, self.rc = reports, rc
        self.order = [r["id"] for r in rows]
        self.rows = {r["id"]: r for r in rows}
        self.disappeared = disappeared

    @functools.cached_property
    def html(self):
        return (self.reports / "index.html").read_text(encoding="utf-8")

    @functools.cached_property
    def sources_md(self):
        return (self.reports / "SOURCES.md").read_text(encoding="utf-8")

    @functools.cached_property
    def _csv(self):
        csvs = sorted(self.reports.glob("*.csv"))
        assert csvs, "CSVが書かれていない"
        with csvs[-1].open(encoding="utf-8-sig", newline="") as f:
            return list(csv.reader(f))

    @property
    def csv_header(self):
        return self._csv[0]

    @property
    def csv_rows(self):
        return self._csv[1:]

    def row(self, sid):
        assert sid in self.rows, f"emit_reports に {sid} の行が無い（契約 C6: 未実行にも行を作る）"
        return self.rows[sid]

    def urls(self, sid):
        return [p["url"] for p in self.row(sid)["props"]]

    @property
    def data(self):
        """書かれたHTMLに埋め込まれた DATA。"""
        m = re.search(r"const DATA=(.*?);\n", self.html)
        assert m, "HTMLに const DATA= が無い"
        return json.loads(m.group(1))


class World:
    def __init__(self, tmp_path, monkeypatch, sites, stale=7):
        self.base = tmp_path
        self.data = tmp_path / "data" / "snapshots"
        self.archive = tmp_path / "data" / "archive"
        self.runs = 0
        for d in (self.data, self.archive):
            d.mkdir(parents=True, exist_ok=True)
        self.sites = sites
        self.by_url = {s["url"]: s["id"] for s in sites}
        self.set_stale(stale)

        self.behaviors = {s["id"]: zero() for s in sites}
        self.status_queue = {}        # sid -> 先に返すHTTP状態の列
        self.robots_denied = set()    # robots.txt で1頁目を不可にする sid
        self.fetched = []             # 取得した順の sid
        self.unexpected = []
        self._captured = None

        mp = monkeypatch
        mp.setattr(watch, "BASE_DIR", tmp_path)
        mp.setattr(watch, "DATA_DIR", self.data)
        mp.setattr(watch, "ARCHIVE_DIR", self.archive)
        self.monkeypatch = mp
        if yaml.__with_libyaml__:   # 速さのためだけ。読み方は safe_load と同じ
            mp.setattr(watch.yaml, "safe_load", lambda s: yaml.load(s, Loader=yaml.CSafeLoader))
        mp.setattr(watch, "_MACHI_NAMES", watch._MACHI_NAMES)   # run() が書き換える。後で戻す
        mp.setattr(watch, "_SITE_DEADLINE", [0.0])
        mp.setattr(watch.handler, "emit", lambda record: None)  # 実ログ logs/watch.log へ書かない
        mp.setattr(watch, "get_adapter", lambda sid: self._adapter)

        world = self

        class FakeSession:
            def get(self, url, **kwargs):
                return world._get(url)

        def _no_network(*a, **k):
            raise AssertionError("試験がネットワークに出ようとした")

        mp.setattr(requests.sessions.Session, "request", _no_network)
        mp.setattr(watch.requests, "Session", FakeSession)

        now = [time.time()]
        mp.setattr(time, "time", lambda: now[0])
        mp.setattr(time, "sleep", lambda s: now.__setitem__(0, now[0] + max(s, 0)))

        real_emit = watch.emit_reports

        def spy(results, config, filters, disappeared, *a, **k):
            self._captured = (list(results), list(disappeared))
            return real_emit(results, config, filters, disappeared, *a, **k)

        mp.setattr(watch, "emit_reports", spy)
        self.today = date.today()

    # ---- 設定 ----
    def set_stale(self, stale):
        filters = copy.deepcopy(_real_filters())
        filters.pop("house_towns", None)   # 本番の設定に左右されない（要る試験は set_filters で足す）
        filters.pop("stale_display_days", None)
        if stale is not None:
            filters["stale_display_days"] = stale
        (self.base / "urls.yaml").write_text(
            yaml.safe_dump({"filters": filters, "sites": self.sites}, allow_unicode=True,
                           sort_keys=False), encoding="utf-8")

    # ---- 通信とアダプタ ----
    def _get(self, url):
        parts = urllib.parse.urlsplit(url)
        if parts.path == "/robots.txt":
            lines = ["User-agent: *"]
            lines += [f"Disallow: {urllib.parse.urlsplit(s['url']).path}" for s in self.sites
                      if s["id"] in self.robots_denied
                      and urllib.parse.urlsplit(s["url"]).netloc == parts.netloc]
            if len(lines) == 1:
                lines.append("Disallow:")
            return _Response(200, "\n".join(lines) + "\n")
        sid = self.by_url.get(url)
        if sid is None:
            self.unexpected.append(url)
            raise requests.ConnectionError("未登録のURL")
        self.fetched.append(sid)
        queue = self.status_queue.get(sid)
        status = queue.pop(0) if queue else self.behaviors[sid]["status"]
        if status == 0:
            raise requests.ConnectionError("試験の接続エラー")
        return _Response(status, f"<html><body>test {sid}</body></html>")

    def _adapter(self, html, url, filter_kws, filters, session):
        sid = self.by_url[url]
        behavior = self.behaviors[sid]
        if behavior["raises"]:
            raise behavior["raises"]()
        cards = fetchstate.Cards(self._record(url, it, filters) for it in behavior["items"])
        cards.state, cards.ending = behavior["state"], behavior["ending"]
        cards.declared = cards.raw = len(cards)
        cards.excluded = cards.unreadable = 0
        cards.pages = 1
        return cards

    def _record(self, base_url, it, filters):
        url = base_url + it["slug"]
        text = f"売地 {it['slug']}"
        rec = watch._make_record(url, text, it["price"], it["area"], False, text, filters,
                                 location=it["loc"], **it["extra"])
        if it["key_suffix"]:
            rec["key"] = url + "|" + it["key_suffix"]
        return rec

    # ---- 実行 ----
    def run(self, behaviors=None, **overrides):
        """1回の巡回。behaviors を渡すと、その sid の振る舞いを差し替える（他は前回のまま）。"""
        self.behaviors.update(behaviors or {})
        self.behaviors.update(overrides)
        pacing._RESUME.clear()
        self._captured = None
        self.fetched.clear()
        self.runs += 1
        reports = self.base / f"reports{self.runs}"
        reports.mkdir()
        self.monkeypatch.setattr(watch, "REPORTS_DIR", reports)
        rc = watch.run()
        assert not self.unexpected, f"未登録のURLを取りに行った: {self.unexpected}"
        assert self._captured, "emit_reports が呼ばれていない"
        (self.base / "SOURCES.md").replace(reports / "SOURCES.md")
        return Result(reports, rc, *self._captured)

    # ---- 前回の保存を「n日前」にする ----
    def days_ago(self, n):
        return (self.today - timedelta(days=n)).isoformat()

    def age(self, sid, n, clock=None, first_seen_ago=None):
        """sid の保存（snapshot・archive）の日付を n 日前にする。検出日はさらに20日前。

        実コードが今日の日付で保存した文字列を、書式を保ったまま置き換える。
        """
        today, then = self.today.isoformat(), self.days_ago(n)

        def shift(v):
            if isinstance(v, dict):
                return {k: shift(x) for k, x in v.items()}
            if isinstance(v, list):
                return [shift(x) for x in v]
            if isinstance(v, str) and v.startswith(today):
                return then + v[len(today):]
            return v

        first = self.days_ago(n + 20 if first_seen_ago is None else first_seen_ago)
        for folder in (self.data, self.archive):
            path = folder / f"{sid}.json"
            if not path.exists():
                continue
            doc = shift(json.loads(path.read_text(encoding="utf-8")))
            if folder is self.data:
                for v in doc.get("keys", {}).values():
                    v["first_seen"] = first
                if clock and "fetched_at" in doc:
                    doc["fetched_at"] = f"{then}T{clock}"
            path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    def seed(self, ages, **behaviors):
        """全部成功する巡回を1回通し、ages の sid の保存を n 日前にする。その回の結果を返す。"""
        result = self.run(behaviors)
        for sid, n in ages.items():
            self.age(sid, n)
        return result

    def saved_bytes(self):
        return {str(p.relative_to(self.base)): p.read_bytes()
                for folder in (self.data, self.archive) for p in sorted(folder.glob("*.json"))}

    def saved_keys(self, sid):
        return json.loads((self.data / f"{sid}.json").read_text(encoding="utf-8"))["keys"]


def md_forms(iso):
    """「12/23」の形。1桁の月日の0埋めは契約で決まっていないので、両方を許す。"""
    d = date.fromisoformat(iso)
    return {f"{d.month}/{d.day}", f"{d.month:02d}/{d.day:02d}"}
