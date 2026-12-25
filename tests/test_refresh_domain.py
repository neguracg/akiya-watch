# -*- coding: utf-8 -*-
"""対象を選んだ更新の、送ってよい相手（転送・次頁で別の相手へ出ない）。AW-20261226-HO06

根拠は docs/tasks/20261226_ho06_contract.md の Z1〜Z3。
差し替えるのは通信の一番下（requests の HTTPAdapter.send）だけで、requests.Session・fetch・robots の判定・
アダプタ（kodate_result）は実物。記録する物は、実際に送る直前の全URL（robots.txt を含む）。
ホストはすべて架空（example.test など）で、通信しない。
"""
import io
import socket
from urllib.parse import urlsplit

import pytest
import requests

import watch
from refresh_harness import RefreshWorld
from test_kodate_result import TOWNS, cards, html_page, pager

PATH = "/kodate/shizuoka/result/"
ORIGIN = "https://a.example.test"
A = ORIGIN + PATH + "izunokuni.html"                      # 選ぶサイト
B = ORIGIN + PATH + "mishima.html"                        # 同じホストの対象外サイト
C = "https://c.example.test" + PATH + "numazu.html"       # 別ホストの対象外サイト
D = "https://d.example.test" + PATH + "susono.html"       # もう1つの選ぶサイト（いつも成功）
CHOSEN = "kodate_result_a,kodate_result_d"
ROBOTS_OK = "User-agent: *\nDisallow:\n"

ROUTES = ["1頁目の転送", "次頁の転送", "次頁リンク", "robots.txtの転送"]
EXPECTED_STATE = {"1頁目の転送": "失敗", "次頁の転送": "部分", "次頁リンク": "部分", "robots.txtの転送": "失敗"}
# 送ってはいけない相手。値は移った先の一覧のURL（対象外サイトの設定URLそのものは B）
FORBIDDEN = {"判断待ち": "https://www.homes.co.jp" + PATH + "moved.html",
             "対象外サイトのホスト": "https://c.example.test" + PATH + "moved.html",
             "第三者": "https://third.example.net" + PATH + "moved.html",
             "対象外サイトのURL": B}
# 同じホストとみなす違い（www の有無・http/https・ポート・大文字小文字）
SAME_HOST = {"www": "https://www.a.example.test", "http": "http://a.example.test"}


def _prepared(url):
    """requests が実際に送る形（ホストは小文字になる）。"""
    return requests.Request("GET", url).prepare().url


def _host(url):
    name = urlsplit(url).hostname.lower()
    return name[4:] if name.startswith("www.") else name


def _listing(first, last, *, total=None, page=1, of=1, root=A, next_url=None):
    body = cards(first, last)
    links = pager(page, of, root=root) if of > 1 else ""
    if next_url:
        links = ('<ul class="article-pager"><li><span>1</span></li><li><a href="#">2</a></li>'
                 f'<li class="pager-next"><a href="{next_url}">次へ</a></li></ul>')
    return html_page(body, declared=total or len(body), pager_html=links)


class Net(RefreshWorld):
    """RefreshWorld の偽セッション・偽アダプタを外し、実物の下に偽の送信だけを置く。"""

    def __init__(self, tmp_path, monkeypatch):
        real = (requests.sessions.Session, requests.sessions.Session.request, watch.get_adapter)
        sites = [{"id": f"kodate_result_{key}", "name": f"{key}社", "url": url, "tab": "home", "status": "ok",
                  "kind": "試験", "filter_keywords": TOWNS, **({"refresh": "ok"} if key in "ad" else {})}
                 for key, url in (("a", A), ("b", B), ("c", C), ("d", D))]
        super().__init__(tmp_path, monkeypatch, sites)
        monkeypatch.setattr(watch.requests, "Session", real[0])
        monkeypatch.setattr(requests.sessions.Session, "request", real[1])
        monkeypatch.setattr(watch, "get_adapter", real[2])
        self.routes = {}

        def send(adapter, request, **kwargs):
            return self._reply(request)

        def refuse(*a, **k):
            raise AssertionError("試験がネットワークに出ようとした")

        monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", send)
        monkeypatch.setattr(socket.socket, "connect", refuse)

    def _reply(self, request):
        self.sent.append(request.url)
        default = (200, {}, ROBOTS_OK) if urlsplit(request.url).path == "/robots.txt" else (404, {}, "not found")
        status, headers, body = self.routes.get(request.url, default)
        response = requests.Response()
        response.status_code, response.url, response.request = status, request.url, request
        response.headers.update(headers)
        response.encoding = "utf-8"
        response._content, response._content_consumed = body.encode("utf-8"), True
        response.raw = io.BytesIO()
        return response

    def serve(self, url, body):
        self.routes[_prepared(url)] = (200, {}, body)

    def move(self, url, to):
        self.routes[_prepared(url)] = (301, {"location": to}, "")

    def plain(self):
        """種まきの形。a は2頁4件、ほかは1頁。"""
        self.routes = {}
        self.serve(A, _listing(1, 2, total=4, of=2))
        self.serve(A + "?page=2", _listing(3, 4, total=4, page=2, of=2))
        for url, first in ((B, 11), (C, 21), (D, 31)):
            self.serve(url, _listing(first, first + 1))

    def arrange(self, route, target):
        """plain() の後で、a の取得の途中に target へ向かう道を1つ作る。

        移った先の一覧にだけ T0041〜T0044 の物件がある。転送で届いた一覧は元のURLの頁として読まれる。
        """
        if route == "1頁目の転送":
            self.move(A, target)
            if target != B:
                self.serve(target, _listing(41, 42))
        elif route == "次頁の転送":
            self.move(A + "?page=2", target)
            if target != B:
                self.serve(target, _listing(43, 44, total=4, page=2, of=2))
        elif route == "次頁リンク":
            link = target if target == B else target + "?page=2"
            self.serve(A, _listing(1, 2, total=4, next_url=link))
            if target != B:
                self.serve(link, _listing(43, 44, total=4, page=2, of=2, root=target))
        else:
            to = target if target == B else f"{urlsplit(target).scheme}://{urlsplit(target).netloc}/robots.txt"
            self.move(ORIGIN + "/robots.txt", to)


@pytest.fixture
def net(tmp_path, monkeypatch):
    w = Net(tmp_path, monkeypatch)
    w.plain()
    w.seed({"kodate_result_a": 2})
    assert len(w.saved_keys("kodate_result_a")) == 4, "種まきが4件になっていない"
    return w


# ---------------------------------------------------------------- Z1・Z2 送ってはいけない相手
def _assert_not_sent_outside(w, target):
    before = w.tree()
    record = w.record("kodate_result_a")
    for publish, name in ((False, "_preview.html"), (True, "index.html")):
        w.restore(before)
        assert w.refresh(CHOSEN, publish=publish) == 10
        assert {_host(u) for u in w.sent} <= {"a.example.test", "d.example.test"}, w.sent
        assert B not in w.sent and C not in w.sent, w.sent
        assert _prepared(target) not in w.sent, w.sent
        assert w.record("kodate_result_a") == record
        page = w.page(name)
        items = page.items("a社")
        assert len(items) == 4 and all(d["url"].startswith(ORIGIN + "/") and d["asof"] for d in items)
        assert page.gone("a社") == []
        shown = [d["url"] for d in page.data + page.disappeared]
        assert not [u for u in shown if _host(u) not in ("a.example.test", "c.example.test", "d.example.test")]
        assert not [u for u in shown if "detail-T004" in u], "移った先の物件が出ている"
        yield page.summary["kodate_result_a"]


@pytest.mark.parametrize("where", list(FORBIDDEN))
@pytest.mark.parametrize("route", ROUTES)
def test_z1_nothing_is_sent_outside_the_chosen_host(net, route, where):
    """Z1・Z2: 別の相手へは1本も送らず、取れなかった物にする（記録不変・消滅なし・前回分）。"""
    target = FORBIDDEN[where]
    net.arrange(route, target)
    for row in _assert_not_sent_outside(net, target):
        assert row["state"] == EXPECTED_STATE[route]
        assert "対象外のドメインへの移動" in row["reason"] and urlsplit(target).hostname in row["reason"]
    if route == "robots.txtの転送":
        assert A not in net.sent, "robots.txt を確かめられないのに一覧を取った"


@pytest.mark.parametrize("route, host", [("1頁目の転送", "https://sub.a.example.test"),
                                         ("次頁リンク", "https://resort-estate.com")],
                         ids=["下位ドメイン", "日本マウント"])
def test_z1_subdomains_and_the_other_undecided_domain_are_outside(net, route, host):
    """Z1: www 以外の下位ドメインは別のホスト。日本マウントも同じ。"""
    target = host + PATH + "moved.html"
    net.arrange(route, target)
    for row in _assert_not_sent_outside(net, target):
        assert row["state"] == EXPECTED_STATE[route]
        assert "対象外のドメインへの移動" in row["reason"] and urlsplit(target).hostname in row["reason"]


# ---------------------------------------------------------------- Z1 同じホストとみなす違い
@pytest.mark.parametrize("variant", list(SAME_HOST))
@pytest.mark.parametrize("route", ROUTES)
def test_z1_same_host_variants_are_followed(net, route, variant):
    """Z1の対照: www の有無・http/https の違いは追って、取り切る。"""
    target = SAME_HOST[variant] + PATH + "moved.html"
    net.arrange(route, target)
    moved = target.replace("moved.html", "")
    if route == "robots.txtの転送":
        moved = SAME_HOST[variant] + "/robots.txt"
    before = net.tree()
    for publish, name in ((False, "_preview.html"), (True, "index.html")):
        net.restore(before)
        assert net.refresh(CHOSEN, publish=publish) == 0
        assert [u for u in net.sent if u.startswith(moved)], net.sent
        assert net.page(name).summary["kodate_result_a"]["state"] == "完了"


def test_z1_port_and_letter_case_are_the_same_host(net):
    """Z1の対照: ポートの明記と大文字の違いも同じホスト。"""
    net.move(A, "https://A.Example.Test:443" + PATH + "moved.html")
    net.serve("https://A.Example.Test:443" + PATH + "moved.html", _listing(1, 2))
    assert net.refresh("kodate_result_a", publish=True) == 0
    assert net.page().summary["kodate_result_a"]["state"] == "完了"


# ---------------------------------------------------------------- Z3 通常実行の追い方は変えない
def _third(route):
    return "https://third.example.net" + PATH + "moved.html"


@pytest.mark.parametrize("route, mode", [(r, "引数なし") for r in ROUTES]
                         + [("次頁リンク", "only"), ("次頁リンク", "dry-run")])
def test_z3_normal_runs_follow_as_before(net, route, mode):
    """Z3・T11: 引数なし・--only・--dry-run は、別の相手への転送・次頁を今と同じに追う。"""
    target = _third(route)
    net.arrange(route, target)
    record = net.record("kodate_result_a")
    net._start(None)
    watch.run(**{"引数なし": {}, "only": {"only": "kodate_result_a"}, "dry-run": {"dry_run": True}}[mode])
    assert [u for u in net.sent if _host(u) == "third.example.net"], net.sent
    page = net.page("index.html" if mode == "引数なし" else "_preview.html")
    assert page.summary["kodate_result_a"]["state"] == "完了"
    expected = {"1頁目の転送": "T0041", "次頁の転送": "T0043", "次頁リンク": "T0043", "robots.txtの転送": "T0001"}[route]
    assert [d for d in page.items("a社") if expected in d["url"]], "移った先の一覧を読んでいない"
    assert (net.record("kodate_result_a") == record) is (mode == "dry-run")
