# -*- coding: utf-8 -*-
"""対象を選んだ更新の独立試験の部品。期待値の根拠は docs/tasks/20261226_ho06_contract.md の T。

carryover_harness.World（書き込み先・通信・時計・アダプタの差し替え）を土台に、
reports/ を固定し、送った全URL（robots.txt を含む）を記録し、ファイルの全バイトを写し・戻せるようにする。
見るのは入口（watch.main・watch.run）と、書かれたファイル・送信先・ログだけ。
"""
import json
import re
from datetime import date, timedelta

import pytest
import yaml

import pacing
import watch
from carryover_harness import World, _Response, item, ok, site

SHARED = "shared.example"   # 選ぶ物と対象外が同居するホスト

_WATCHED = ("data/", "reports/", "SOURCES.md", "urls.yaml")
OLD_COLS = ["区分", "ソース名", "対象市町・種別", "URL", "状態", "最終HTTP", "件数"]   # 2026-12-25 の版の SOURCES.md
NEW_COLS = OLD_COLS + ["取得状態", "宣言", "取得", "最終成功日", "理由"]


def marked(sid, name, **extra):
    """`refresh: ok` の印があるサイト。"""
    return site(sid, name, refresh="ok", **extra)


class Page:
    """書かれたページ。埋め込みの DATA・SUMMARY・DISAPPEARED を読む。"""

    def __init__(self, path):
        self.html = path.read_text(encoding="utf-8")

    def _json(self, name):
        found = re.search(rf"const {name}=(.*?);\n", self.html)
        assert found, f"ページに const {name}= が無い"
        return json.loads(found.group(1))

    @property
    def data(self):
        return self._json("DATA")

    @property
    def summary(self):
        return {row["id"]: row for row in self._json("SUMMARY")}

    @property
    def disappeared(self):
        return self._json("DISAPPEARED")

    def items(self, name):
        return [d for d in self.data if d["site"] == name]

    def gone(self, name):
        return [d for d in self.disappeared if d["site"] == name]


class RefreshWorld(World):
    def __init__(self, tmp_path, monkeypatch, sites, stale=7):
        super().__init__(tmp_path, monkeypatch, sites, stale)
        self.reports = tmp_path / "reports"
        self.reports.mkdir()
        monkeypatch.setattr(watch, "REPORTS_DIR", self.reports)
        self.sent = []                # 送った全URL（robots.txt も）
        self._next_pages = set()

    # ---- 通信とアダプタ ----
    def _get(self, url):
        self.sent.append(url)
        if url in self._next_pages:
            return _Response(200, "<html><body>next</body></html>")
        return super()._get(url)

    def _adapter(self, html, url, filter_kws, filters, session):
        """振る舞いの追加: during＝取得の最中に呼ぶ関数、next＝続けて取る次頁のURL。"""
        behavior = self.behaviors[self.by_url[url]]
        if behavior.get("during"):
            behavior["during"]()
        for nxt in behavior.get("next", ()):
            self._next_pages.add(nxt)
            watch.fetch(nxt, session)
        return super()._adapter(html, url, filter_kws, filters, session)

    # ---- 入口 ----
    def _start(self, behaviors):
        self.behaviors.update(behaviors or {})
        pacing._RESUME.clear()
        self.sent.clear()
        self._captured = None

    def normal(self, behaviors=None):
        """引数なしの通常実行（今ある入口）。戻り値は run() の 0・1・2。"""
        self._start(behaviors)
        return watch.run()

    def cli(self, *argv, behaviors=None):
        self._start(behaviors)
        return watch.main(list(argv))

    def refresh(self, spec, publish=False, behaviors=None):
        """--refresh の実行。戻り値は終了値 0・10・20・2。"""
        args = [f"--refresh={spec}"] + (["--publish"] if publish else [])
        return self.cli(*args, behaviors=behaviors)

    def seed(self, ages=None, behaviors=None):
        """通常実行を1回通し（reports/index.html と SOURCES.md もできる）、ages の保存を n 日前にする。"""
        self.normal(behaviors)
        for sid, n in (ages or {}).items():
            self.age(sid, n)

    # ---- ファイル ----
    def tree(self):
        """data・reports・SOURCES.md・urls.yaml の全ファイルの中身。"""
        out = {}
        for path in sorted(self.base.rglob("*")):
            name = path.relative_to(self.base).as_posix()
            if path.is_file() and name.startswith(_WATCHED):
                out[name] = path.read_bytes()
        return out

    def restore(self, tree):
        for name in set(self.tree()) - set(tree):
            (self.base / name).unlink()
        for name, body in tree.items():
            (self.base / name).write_bytes(body)

    def changed(self, before):
        """before から増えた・減った・中身が変わったファイル名。"""
        after = self.tree()
        return {n for n in set(before) | set(after) if before.get(n) != after.get(n)}

    def page(self, name="index.html"):
        return Page(self.reports / name)

    def record(self, sid):
        """保存記録（snapshot と archive）。fetched_at は日付だけにする。"""
        out = {}
        for kind, folder in (("snapshot", self.data), ("archive", self.archive)):
            path = folder / f"{sid}.json"
            doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
            if doc and "fetched_at" in doc:
                doc["fetched_at"] = doc["fetched_at"][:10]
            out[kind] = doc
        return out

    def old_reports(self):
        """14日より前の日付別ファイル（通常の書き出しなら消される物）。"""
        then = (date.today() - timedelta(days=40)).strftime("%Y%m%d")
        for suffix in ("html", "csv"):
            (self.reports / f"{then}.{suffix}").write_text("old", encoding="utf-8")

    # ---- 設定と前回の記録 ----
    def set_filter(self, name, value):
        path = self.base / "urls.yaml"
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
        config["filters"][name] = value
        path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")

    def write_sources(self, cells=None, cols=NEW_COLS, urls=None):
        """SOURCES.md を手で書く。cells は sid -> {列の見出し: 値}。urls は sid -> 表に書くURL（None は行を省く）。"""
        lines = ["# akiya-watch 監視ソース一覧（SOURCES.md）", "", "| " + " | ".join(cols) + " |",
                 "|" + "---|" * len(cols)]
        for s in self.sites:
            url = (urls or {}).get(s["id"], s["url"])
            if url is None:
                continue
            values = {"区分": "1", "ソース名": s["name"], "対象市町・種別": "試験", "URL": url,
                      "状態": "稼働(adapter)", "最終HTTP": "200", "件数": "1", "取得状態": "完了",
                      "宣言": "1", "取得": "1", "最終成功日": date.today().isoformat(), "理由": "—",
                      **(cells or {}).get(s["id"], {})}
            lines.append("| " + " | ".join(values[c] for c in cols) + " |")
        (self.base / "SOURCES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture
def make(tmp_path, monkeypatch):
    def _make(sites, stale=7):
        return RefreshWorld(tmp_path, monkeypatch, sites, stale)
    return _make


def make_world(make, extra=()):
    """a・c は印あり。a と b は同じホスト。b は2日前、c は3日前、d は2日前の成功。"""
    sites = [marked("s_a", "甲社", host=SHARED), site("s_b", "乙社", host=SHARED),
             marked("s_c", "丙社"), site("s_d", "丁社"), *extra]
    w = make(sites)
    w.seed({"s_b": 2, "s_c": 3, "s_d": 2},
           {s["id"]: ok(item(s["id"] + "-1"), item(s["id"] + "-2", price=600)) for s in sites})
    return w


def url_of(w, sid, tail=""):
    return next(s["url"] for s in w.sites if s["id"] == sid) + tail


def robots_of(host):
    return f"https://{host}/robots.txt"


def fresh(w, sid="s_a"):
    """1件は残り、1件は消え、1件は新着。"""
    return ok(item(sid + "-1"), item(sid + "-new", price=700))
