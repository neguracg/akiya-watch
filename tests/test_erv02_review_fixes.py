# -*- coding: utf-8 -*-
"""単位2の独立判定の差し戻し（A-1・A-2・B-1・B-2・B-3）の再現試験。実装担当が書いた（固定の独立試験ではない）。

合成HTMLと偽の通信だけ。ネットワークに出ない。
"""
import pytest
import requests
from requests.adapters import BaseAdapter
from requests.models import Response

import fetchstate as fs
import pacing
import synth_pages as sp
import watch


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    pacing._RESUME.clear()
    monkeypatch.setattr(watch.time, "sleep", lambda s: None)
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    yield
    pacing._RESUME.clear()


# ---------------------------------------------------------------- B-1 転送先の robots
class _Wire(BaseAdapter):
    """requests の実際の転送処理を通すための偽の配線。送った URL を全部記録する。"""

    def __init__(self, moves, robots="User-agent: *\nDisallow: /ng/\n"):
        super().__init__()
        self.moves, self.robots, self.sent = moves, robots, []

    def send(self, req, **kwargs):
        self.sent.append(req.url)
        r = Response()
        r.request, r.url, r.encoding, r._content_consumed = req, req.url, "utf-8", True
        path = req.url.split("h.example", 1)[1]
        if path == "/robots.txt":
            r.status_code, r._content = 200, self.robots.encode()
        elif path in self.moves:
            r.status_code, r._content = 302, b""
            r.headers["Location"] = self.moves[path]
        else:
            r.status_code, r._content = 200, b"<html>body</html>"
        return r

    def close(self):
        pass


_Session = requests.Session   # 差し替え前の本物（run の試験が requests.Session を差し替える）


def _session(wire):
    s = _Session()
    s.trust_env = False
    s.mount("https://", wire)
    return s


@pytest.mark.parametrize("moves", [{"/ok": "/ng/page"}, {"/ok": "/mid", "/mid": "https://h.example/ng/page"}],
                         ids=["1回で不可", "2回目で不可"])
def test_redirect_to_a_denied_url_is_not_sent(moves):
    wire = _Wire(moves)
    with pytest.raises(fs.RobotsDenied) as e:
        watch.fetch("https://h.example/ok", _session(wire))
    assert "/ng/page" in str(e.value)
    assert not [u for u in wire.sent if "/ng/" in u]


def test_redirect_to_an_allowed_url_is_followed():
    wire = _Wire({"/ok": "/next"})
    assert watch.fetch("https://h.example/ok", _session(wire)) == (200, "<html>body</html>")
    assert wire.sent[-1] == "https://h.example/next"


def test_redirect_loop_is_bounded():
    wire = _Wire({"/a": "/b", "/b": "/a"})
    status, _ = watch.fetch("https://h.example/a", _session(wire))
    assert status == 302
    assert len([u for u in wire.sent if not u.endswith("/robots.txt")]) == 6    # 最初の1回＋上限5回


def test_run_treats_a_denied_redirect_as_robots(monkeypatch, tmp_path):
    """1頁目の転送先が不可でも、行は1頁目が不可の時と同じ（前回分を出さない条件に当たる）。"""
    env = sp.setup_run(monkeypatch, tmp_path, [sp.site("u2_t", "https://h.example/ok")])
    wire = _Wire({"/ok": "/ng/page"})
    monkeypatch.setattr(watch.requests, "Session", lambda: _session(wire))
    watch.run()
    (row,) = env["rows"]
    assert (row["http"], row["state"], row["reason"]) == ("robots制限", fs.FAILED, "robots制限")


# ---------------------------------------------------------------- A-2 同じ中身の2頁目
def _rent_page1():
    cards = "".join(sp.SITES["suumo_rent"]["card"](i) for i in (1, 2))
    nav = ('<div class="pagination_set-nav"><ol><li>1</li><li><a href="/list/?page=2">2</a></li></ol>'
           '<p><a href="/list/?page=2">次へ</a></p></div>')
    return sp.doc(cards + nav)


def test_suumo_rent_repeated_second_page_is_partial(monkeypatch):
    first = _rent_page1()
    monkeypatch.setattr(watch, "fetch", lambda url, session: (200, first))
    with pytest.raises(fs.Incomplete) as e:
        watch.parse_suumo_rent(first, "https://suumo.jp/list/", [], sp.FILTERS, object())
    assert e.value.state == fs.PARTIAL


def test_suumo_rent_two_different_pages_is_done(monkeypatch):
    second = sp.doc(sp.SITES["suumo_rent"]["card"](3) + '<div class="pagination_set-nav"><ol>'
                    '<li><a href="/list/">1</a></li><li>2</li></ol></div>')
    monkeypatch.setattr(watch, "fetch", lambda url, session: (200, second))
    out = watch.parse_suumo_rent(_rent_page1(), "https://suumo.jp/list/", [], sp.FILTERS, object())
    assert (out.state, len(out)) == (fs.DONE, 3)


def _page(keys, **kw):
    return fs.Page(card_keys=list(keys), props=[{"key": k} for k in keys], **kw)


def test_repeated_page_does_not_count_toward_last_page():
    tally = fs.Tally(fs.Source("s", cap=5))
    assert tally.advance(_page("ab", pager=True, last_page=2, next_url="u2"), "u1", {"u1"}) == "u2"
    with pytest.raises(fs.Incomplete) as e:
        tally.advance(_page("ab", pager=True, last_page=2), "u2", {"u1", "u2"})
    assert e.value.state == fs.PARTIAL


# ---------------------------------------------------------------- B-3 最後以外の頁の枚数
SIZED = fs.Source("s", cap=5, page_size=20, has_declared=True)


def _ids(a, b):
    return [str(i) for i in range(a, b)]


@pytest.mark.parametrize("first", [True, False], ids=["1頁目", "途中の頁"])
def test_short_page_before_the_last_is_partial(first):
    tally = fs.Tally(SIZED)
    if not first:
        assert tally.advance(_page(_ids(0, 20), declared=60, next_url="u2", last_page=3), "u1", {"u1"}) == "u2"
    with pytest.raises(fs.Incomplete) as e:
        tally.advance(_page(_ids(20, 23), declared=60, next_url="u3", last_page=3), "u2", {"u1", "u2"})
    assert e.value.state == fs.PARTIAL


def test_full_pages_with_a_short_last_page_are_done():
    tally = fs.Tally(SIZED)
    pager = dict(declared=25, pager=True)
    assert tally.advance(_page(_ids(0, 20), next_url="u2", last_page=2, **pager), "u1", {"u1"}) == "u2"
    assert tally.advance(_page(_ids(20, 24), last_page=2, **pager), "u2", {"u1", "u2"}) is None
    out = tally.result()
    assert (out.state, out.raw, out.declared) == (fs.DONE, 24, 25)


def test_duplicate_cards_on_a_full_page_count_as_shown():
    tally = fs.Tally(SIZED)
    keys = _ids(0, 19) + ["0"]
    assert tally.advance(_page(keys, declared=60, next_url="u2", last_page=3), "u1", {"u1"}) == "u2"
