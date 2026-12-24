# -*- coding: utf-8 -*-
"""契約A: robots.txt で不可のURLへは1バイトも送らない（1頁目・次頁・詳細頁・再取得）。

# @owns 「送信の直前にrobotsを確認する」保証の反例試験

正本: docs/tasks/20261225_contract.md の A（設計の受入 B11）。偽sessionの get 呼び出し数＝送信本数。
ネットワークに出ない。
"""
import json

import pytest

import pacing
import synth_pages as sp
import watch
import fetchstate

DENY_PAGE2 = "User-agent: *\n" + "".join(
    f"Disallow: /*{p}\n" for p in ("pg=2", "page=2", "paged=2", "p=2", "/page:2", "/page/2", "/page2", "/p-2"))


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    pacing._RESUME.clear()
    monkeypatch.setattr(watch.time, "sleep", lambda s: None)
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    yield
    pacing._RESUME.clear()


# ------------------------------------------------------------------ fetch 単体
# A1: 不可なら送らずに RobotsDenied(url)
@pytest.mark.parametrize("rule,denied,allowed", [
    ("Disallow: /private/", "https://h.example/private/1", "https://h.example/public/1"),
    ("Disallow: /*page:", "https://h.example/select/mode:x/page:2", "https://h.example/select/mode:x"),
    ("Disallow: /*?pg=", "https://h.example/land/?pg=2", "https://h.example/land/"),
])
def test_fetch_sends_nothing_to_a_denied_url(rule, denied, allowed):
    s = sp.Session(f"User-agent: *\n{rule}\n", {1: (200, "BODY"), 2: (200, "BODY")})
    with pytest.raises(fetchstate.RobotsDenied) as e:
        watch.fetch(denied, s)
    assert denied in str(e.value)
    assert s.sent == []
    assert watch.fetch(allowed, s) == (200, "BODY")      # 正常な取得は落とさない
    assert s.sent == [allowed]


# A1: robots.txt 自体の取得は確認の対象にしない（全面禁止でも robots.txt は1回読む）
def test_robots_txt_itself_is_still_fetched_once():
    s = sp.Session("User-agent: *\nDisallow: /\n")
    for path in ("a", "b"):
        with pytest.raises(fetchstate.RobotsDenied):
            watch.fetch(f"https://h.example/{path}", s)
    assert s.calls == ["https://h.example/robots.txt"]


# A1: robots.txt を読めない時は許可のまま（変えない）
@pytest.mark.parametrize("kw", [{"robots_status": 403}, {"robots_status": 404}, {"robots_status": 500},
                                {"robots_raises": True}], ids=["403", "404", "500", "接続不可"])
def test_unreadable_robots_txt_stays_allowed(kw):
    s = sp.Session("User-agent: *\nDisallow: /\n", {1: (200, "BODY")}, **kw)
    assert watch.fetch("https://h.example/a", s) == (200, "BODY")


# A1: 別ホストの次頁は、そのホストの robots.txt で判定する
def test_each_host_is_judged_by_its_own_robots_txt():
    s = sp.Session("User-agent: *\nDisallow: /x\n")
    with pytest.raises(fetchstate.RobotsDenied):
        watch.fetch("https://other.example/x", s)
    assert s.calls == ["https://other.example/robots.txt"]


# ------------------------------------------------------------------ 各アダプタの次頁
def _call(key, session):
    cfg = sp.SITES[key]
    try:
        return getattr(watch, cfg["fn"])(sp.listing(key, 1), cfg["base"], [], sp.FILTERS, session)
    except fetchstate.Incomplete as e:      # 根拠未登録などの扱いは別の試験で見る
        return e


def _pages(key):
    return {2: (200, sp.listing(key, 2))}


# A1・B11: 次頁が不可なら、どのアダプタからも1本も出ない
@pytest.mark.parametrize("key", sorted(sp.SITES))
def test_adapter_next_page_is_not_sent_when_denied(key):
    s = sp.Session(DENY_PAGE2, _pages(key))
    _call(key, s)
    assert s.sent == []


# 上の試験が空振りでない事の対照: 許可なら2頁目を実際に取りに行く
@pytest.mark.parametrize("key", sorted(sp.SITES))
def test_adapter_next_page_is_sent_when_allowed(key):
    s = sp.Session("", _pages(key))
    _call(key, s)
    assert [sp.page_no(u) for u in s.sent][:1] == [2]


# B5（手順5）: 次頁が不可なら「上限・範囲制限（robots）」で、1頁目の物件は残る。日本マウントの形
def test_denied_next_page_ends_as_limited_robots():
    s = sp.Session(DENY_PAGE2, _pages("resort_estate"))
    out = _call("resort_estate", s)
    assert isinstance(out, fetchstate.Cards)
    assert (out.state, out.ending, len(out)) == (fetchstate.LIMITED, "robots", 2)


# ------------------------------------------------------------------ 詳細頁
_YAMA = sp.doc('<article class="list-article"><h2><a href="https://yamaichiba.com/detail-x/318/">'
               '山林物件318 静岡県周智郡森町</a></h2><p>公簿面積 6.51ha</p></article>')
_YAMA_URL = "https://yamaichiba.com/category/sanrin-shizuoka/"


# A1・B11: 山いちばの詳細頁が不可なら送らない。一覧の物件は価格不明のまま残す（設計2-4）
def test_detail_page_is_not_sent_when_denied():
    s = sp.Session("User-agent: *\nDisallow: /detail-x/\n", {1: (200, sp.doc("<p>価格 100万円</p>"))})
    out = watch.parse_yamaichiba(_YAMA, _YAMA_URL, [], sp.FILTERS, s)
    assert s.sent == []
    assert [p["price_man"] for p in out] == [None]


def test_detail_page_is_sent_when_allowed():
    s = sp.Session("", {1: (200, sp.doc('<div class="entry-content">価格 100万円</div>'))})
    out = watch.parse_yamaichiba(_YAMA, _YAMA_URL, [], sp.FILTERS, s)
    assert s.sent == ["https://yamaichiba.com/detail-x/318/"]
    assert [p["price_man"] for p in out] == [100]


# ------------------------------------------------------------------ 再取得
_BLOCKED = "<html><body>please wait</body></html>"


def _refetch(key, session):
    cfg = sp.SITES[key]
    try:
        getattr(watch, cfg["fn"])(_BLOCKED, cfg["base"], [], sp.FILTERS, session)
    except (watch.BotBlocked, fetchstate.RobotsDenied, fetchstate.Incomplete):
        pass


# A1: bot対策の再取得（SUUMO売買・賃貸）も同じ確認を通る
@pytest.mark.parametrize("key", ["suumo", "suumo_rent"])
def test_refetch_is_not_sent_when_denied(key):
    base_path = "/" + sp.SITES[key]["base"].split("/", 3)[3]
    s = sp.Session(f"User-agent: *\nDisallow: {base_path}\n", {1: (200, _BLOCKED)})
    _refetch(key, s)
    assert s.sent == []
    ok = sp.Session("", {1: (200, _BLOCKED)})          # 対照: 許可なら再取得は出る
    _refetch(key, ok)
    assert ok.sent and set(ok.sent) == {sp.SITES[key]["base"]}


# ------------------------------------------------------------------ run() を通す
_LIFULL = "https://www.homes.co.jp/kodate/chuko/shizuoka/numazu-city/list/"


def _lifull_page1():
    card = ('<div class="mod-mergeBuilding--sale"><span class="bukkenName">沼津市大岡1</span>'
            '<a href="/kodate/b-1/">詳細</a></div>')
    return sp.doc(card, head=f'<link rel="next" href="{_LIFULL}?page=2">')


def _run(monkeypatch, tmp_path, sites, session):
    env = sp.setup_run(monkeypatch, tmp_path, sites)
    monkeypatch.setattr(watch.requests, "Session", lambda: session)
    env["rc"] = watch.run(dry_run=False, only="")
    return env


# A2: 1頁目が不可のサイトは今と同じ「robots制限」の行。何も送らず何も保存しない
def test_run_denied_first_page_keeps_the_robots_row(monkeypatch, tmp_path):
    s = sp.Session("User-agent: *\nDisallow: /\n")
    env = _run(monkeypatch, tmp_path, [sp.site("u2_t", "https://h.example/land/")], s)
    (row,) = env["rows"]
    assert row["http"] == "robots制限" and "robots" in row["note"]
    assert row["state"] == fetchstate.FAILED                                      # F4
    assert s.sent == [] and list(env["snap"].iterdir()) == [] and env["rc"] == 2


# A1・B11・F5: LIFULLの継続頁（run が取る2頁目）も不可なら送らず「上限・範囲制限」。巡回は最後まで進む
def test_run_denied_continuation_page_is_not_sent(monkeypatch, tmp_path):
    s = sp.Session("User-agent: *\nDisallow: /*page=2\n", {1: (200, _lifull_page1())})
    sites = [sp.site("lifull_chuko_t", _LIFULL), sp.site("plain_hash", "https://h.example/list/")]
    (tmp_path / "snapshots").mkdir()
    old = {"first_seen": "2024-01-05", "url": "https://old.example/1", "location": "", "price_man": 1,
           "area_sqm": 1.0, "text": "old"}
    (tmp_path / "snapshots" / "lifull_chuko_t.json").write_text(json.dumps({"keys": {"old": old}}), encoding="utf-8")
    env = _run(monkeypatch, tmp_path, sites, s)
    saved = json.loads((env["snap"] / "lifull_chuko_t.json").read_text(encoding="utf-8"))
    assert {r["id"]: r["state"] for r in env["rows"]}["lifull_chuko_t"] == fetchstate.LIMITED
    assert [r["url"] for r in saved["keys"].values()] == ["https://www.homes.co.jp/kodate/b-1/"]
    assert set(saved["unseen"]) == {"old"} and env["gone"] == [] and env["rc"] == 0
    assert _LIFULL + "?page=2" not in s.calls
    assert sorted(r["id"] for r in env["rows"]) == ["lifull_chuko_t", "plain_hash"]
    assert "https://h.example/list/" in s.sent
