# -*- coding: utf-8 -*-
"""契約B: 一覧を最後まで取れたかの判定（walk・single・Cards・saves/vanishes・exit_code）。

# @owns 「不完全な結果を一覧として返さない」保証の独立試験

正本: docs/tasks/20261225_contract.md の B・C7（設計の受入 B1〜B7・B10・B12）。
各試験のコメントの「手順n」は契約Bの「各頁の判定」の番号。ネットワーク・実時間は使わない。
"""
import pytest
from bs4 import BeautifulSoup

import fetchstate as fs
import pacing
import synth_pages as sp
import watch

BASE = "https://h.example/list/"


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    pacing._RESUME.clear()
    monkeypatch.setattr(watch.time, "sleep", lambda s: None)
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    yield
    pacing._RESUME.clear()


# ------------------------------------------------------------------ 道具
def u(n):
    return BASE if n == 1 else f"{BASE}?p={n}"


def pg(keys=(), *, nxt=None, props=None, src="", **kw):
    """1頁ぶんの Page。keys はカード識別子（重複も可）。props 省略時は全カードが物件。"""
    keys = list(keys)
    if props is None:
        props = keys
    return fs.Page(props=[{"key": k, "src": src} for k in props], card_keys=keys,
                   next_url=u(nxt) if isinstance(nxt, int) else nxt, **kw)


def ids(a, b):
    return [f"c{i}" for i in range(a, b + 1)]


class Run:
    """walk を偽の頁の上で動かす。pages は1頁目から順の Page。responses は頁番号→応答の並び。"""

    def __init__(self, pages, source=None, responses=None, time_left=lambda: True, **src):
        self.pages = {f"h{i}": p for i, p in enumerate(pages, 1)}
        self.source = source or fs.Source(tag="t", **{"cap": 20, **src})
        self.responses = {u(n): list(v) for n, v in (responses or {}).items()}
        self.n = len(pages)
        self.fetched, self.slept, self.time_left = [], [], time_left

    def _fetch(self, url, session):
        self.fetched.append(url)
        if url in self.responses:
            q = self.responses[url]
            r = q.pop(0) if len(q) > 1 else q[0]
            if isinstance(r, Exception):
                raise r
            return r
        for i in range(2, self.n + 1):
            if url == u(i):
                return 200, f"h{i}"
        raise AssertionError(f"根拠の無いURLを取りに行った: {url}")

    def __call__(self):
        return fs.walk("h1", BASE, object(), lambda html, url: self.pages[html], self.source,
                       fetch=self._fetch, sleep=self.slept.append, time_left=self.time_left)


def bad(run):
    with pytest.raises(fs.Incomplete) as e:
        run()
    return e.value


def keys_of(cards):
    return [p["key"] for p in cards]


def two_pages(page2=None, **src):
    """2頁の一覧（4件・宣言4）。"""
    return Run([pg(ids(1, 2), nxt=2, declared=4, pager=True, last_page=2),
                page2 or pg(ids(3, 4), declared=4, pager=True, last_page=2)], **src)


# ------------------------------------------------------------------ 状態の性質
# B: saves は DONE・OUT_OF_SCOPE・ZERO・LIMITED、vanishes は DONE・OUT_OF_SCOPE・ZERO だけ
@pytest.mark.parametrize("state,saves,vanishes", [
    (fs.DONE, True, True), (fs.OUT_OF_SCOPE, True, True), (fs.ZERO, True, True), (fs.LIMITED, True, False),
    (fs.PARTIAL, False, False), (fs.FAILED, False, False), (fs.NOT_RUN, False, False), (fs.WATCH, False, False)])
def test_saves_and_vanishes(state, saves, vanishes):
    assert (bool(fs.saves(state)), bool(fs.vanishes(state))) == (saves, vanishes)


# C7: exit_code は 0→0、1→10、2→20
def test_exit_code_mapping():
    assert [fs.exit_code(rc) for rc in (0, 1, 2)] == [0, 10, 20]


# ------------------------------------------------------------------ 正常な終わり
# B5・手順6: 次リンクなし＋宣言一致は完了。最終頁の次は要求しない
def test_two_pages_complete():
    r = two_pages()
    out = r()
    assert keys_of(out) == ids(1, 4) and out == list(out) and isinstance(out, list)
    assert (out.state, out.ending, out.pages, out.declared, out.raw) == (fs.DONE, "end", 2, 4, 4)
    assert r.fetched == [u(2)]


# B5・手順5: 最終頁の「次へ」が自分自身を指す形（アットハウス等）は完了し、取り直さない
def test_next_link_to_itself_is_the_end():
    r = two_pages(pg(ids(3, 4), nxt=2, declared=4, pager=True, last_page=2))
    assert (r().state, r.fetched) == (fs.DONE, [u(2)])


# 手順6: 宣言件数は全頁のどれかで読めればよい
def test_declared_read_on_first_page_only():
    out = two_pages(pg(ids(3, 4), pager=True, last_page=2), has_declared=True)()
    assert (out.state, out.declared, len(out)) == (fs.DONE, 4, 4)


# B5: 「宣言件数なし」と登録したサイトは、頁送りの無い1頁で完了
def test_single_page_without_pager_is_complete_when_no_declared_is_expected():
    out = Run([pg(ids(1, 3))])()
    assert (out.state, out.pages, out.declared) == (fs.DONE, 1, None)


# 手順6: 「宣言件数なし」で頁送りがある時は、今の頁が最大なら完了
def test_no_declared_last_page_of_pager_is_complete():
    r = Run([pg(ids(1, 2), nxt=2, pager=True, last_page=2), pg(ids(3, 4), pager=True, last_page=2)])
    assert r().state == fs.DONE


# 手順6: 「宣言件数なし」で、2頁目に頁送りが無い／最大頁が分からない時は終端の根拠が無い
def test_no_declared_page_without_end_evidence_is_abnormal():
    e = bad(Run([pg(ids(1, 2), nxt=2, pager=True, last_page=2), pg(ids(3, 4))]))
    assert (e.state, e.page) == (fs.PARTIAL, 2)
    assert bad(Run([pg(ids(1, 2), pager=True)])).state == fs.FAILED


# B5・手順6: CHINTAIの形（宣言26・25枚＋1枚）は2頁とも取って完了。2頁目が取れなければ部分
def test_chintai_shape_25_plus_1():
    pages = [pg(ids(1, 25), nxt=2, declared=26, pager=True, last_page=2),
             pg(ids(26, 26), declared=26, pager=True, last_page=2)]
    for size in (25, None):
        out = Run(pages, page_size=size, has_declared=True)()
        assert (out.state, len(out), out.pages) == (fs.DONE, 26, 2)
    e = bad(Run(pages, page_size=25, has_declared=True, responses={2: [(404, "")]}))
    assert (e.state, e.page, e.http) == (fs.PARTIAL, 2, 404)


# 手順6: 宣言より少なくても、頁送りがあり 宣言÷1頁の件数 の頁数を取っていれば終端（差は残す）
@pytest.mark.parametrize("declared,ok", [(40, True), (41, False)])
def test_shortfall_below_one_page_with_pager(declared, ok):
    r = Run([pg(ids(1, 20), nxt=2, declared=declared, pager=True, last_page=2),
             pg(ids(21, 39), declared=declared, pager=True, last_page=2)], page_size=20, has_declared=True)
    if ok:
        out = r()
        assert (out.state, out.declared, out.raw) == (fs.LIMITED, 40, 39)   # 契約M1
    else:
        assert bad(r).state == fs.PARTIAL


# B4: 宣言29・1頁20枚で頁送りが「最終」と表示していても、1頁分以上足りなければ失敗
@pytest.mark.parametrize("size", [20, None])
def test_declared_29_with_20_cards_and_pager_claiming_last(size):
    r = Run([pg(ids(1, 20), declared=29, pager=True, last_page=1)], page_size=size, has_declared=True)
    e = bad(r)
    assert (e.state, e.page) == (fs.FAILED, 1) and r.fetched == []


# B4: 頁送りが消えた形（宣言137・20件／宣言29・20件）。宣言が必須でない登録でも通さない
@pytest.mark.parametrize("declared,has", [(137, True), (29, True), (29, False)])
def test_declared_short_without_pager_fails(declared, has):
    assert bad(Run([pg(ids(1, 20), declared=declared)], page_size=20, has_declared=has)).state == fs.FAILED


# 手順6: 不足が1頁分未満でも、頁送りの部品が無ければ終端にしない
def test_shortfall_without_pager_is_abnormal():
    assert bad(Run([pg(ids(1, 19), declared=20)], page_size=20, has_declared=True)).state == fs.FAILED


# 手順6: 宣言件数が必ず出るサイトで読めない時は、頁送りが最終でも異常
def test_missing_declared_is_abnormal_when_required():
    assert bad(Run([pg(ids(1, 20), pager=True, last_page=1)], has_declared=True)).state == fs.FAILED
    e = bad(Run([pg(ids(1, 2), nxt=2, pager=True, last_page=2), pg(ids(3, 4), pager=True, last_page=2)],
                has_declared=True))
    assert (e.state, e.page) == (fs.PARTIAL, 2)


# 手順6: 1頁の件数が不明なら、1頁目の「重複を除いた」カード数を使う
def test_page_size_from_first_page_counts_unique_cards():
    r = Run([pg(ids(1, 10) * 2, nxt=2, declared=32, pager=True, last_page=2),
             pg(ids(11, 15), declared=32, pager=True, last_page=2)], has_declared=True)
    assert bad(r).state == fs.PARTIAL         # 32÷10＝4頁必要。重複込みの20で割ると2頁で足りてしまう


# 手順6: 累計は重複を除いて数える（水増しで宣言に届かせない）
def test_duplicate_cards_do_not_inflate_the_total():
    r = Run([pg(["a", "b", "a"], nxt=2, declared=6), pg(["b", "c", "c"], declared=6)],
            page_size=2, has_declared=True)
    e = bad(r)
    assert (e.state, e.page) == (fs.PARTIAL, 2)


# F1: 手順4で中身が同じだった頁は、取得頁数に数えない（数えると2頁分を取った事になり完了してしまう）
def test_repeated_page_is_not_counted_as_fetched_page():
    one = pg(["a", "b"], nxt=2, declared=4, pager=True, last_page=2)
    r = Run([one, pg(["a", "b"], declared=4, pager=True, last_page=2)], page_size=2, has_declared=True)
    assert bad(r).state == fs.PARTIAL


# F7: 頁ごとに宣言件数が違う時は、読めた中の最大を採る
@pytest.mark.parametrize("first,second", [(4, 6), (6, 4)])
def test_largest_declared_wins(first, second):
    r = Run([pg(["a", "b"], nxt=2, declared=first, pager=True, last_page=2),
             pg(["c", "d"], declared=second, pager=True, last_page=2)], page_size=2, has_declared=True)
    assert bad(r).state == fs.PARTIAL


def test_cards_declared_is_the_largest_read():
    r = Run([pg(["a", "b"], nxt=2, declared=4), pg(["c", "d"], declared=3)], has_declared=True)
    assert r().declared == 4


# F2: verified が偽なら、終端・ZERO・LIMITED（上限・robots）のどれでも失敗
def test_unverified_source_fails_for_zero_and_limited_too():
    runs = [Run([pg(zero_text=True)], verified=False), two_pages(verified=False, cap=1),
            two_pages(verified=False, responses={2: [fs.RobotsDenied(u(2))]})]
    for run in runs:
        e = bad(run)
        assert e.state == fs.FAILED and "根拠未登録" in e.reason
    for page in (pg(zero_text=True), pg(ids(1, 2), nxt=BASE + "?p=2")):
        with pytest.raises(fs.Incomplete) as e:
            fs.single(page, fs.Source(tag="s", verified=False))
        assert e.value.state == fs.FAILED and "根拠未登録" in e.value.reason


# F3: single も error を見る
@pytest.mark.parametrize("page", [pg(ids(1, 2), error="エラーページ"), pg(zero_text=True, error="エラーページ")],
                         ids=["カードあり", "0件の文あり"])
def test_single_error_page_is_failed(page):
    with pytest.raises(fs.Incomplete) as e:
        fs.single(page, fs.Source(tag="s"))
    assert e.value.state == fs.FAILED


# 「verified が偽なら、終端でも FAILED『根拠未登録』」
def test_unverified_source_fails_even_at_the_end():
    for run in (Run([pg(ids(1, 3))], verified=False), two_pages(verified=False)):
        e = bad(run)
        assert e.state == fs.FAILED and "根拠未登録" in e.reason


# ------------------------------------------------------------------ 手順1: 非200
# B1・B6: 5xx と接続エラーは10秒空けて1回だけ取り直し、駄目なら部分
@pytest.mark.parametrize("status", [500, 502, 503, 0])
def test_server_error_is_retried_once_then_partial(status):
    r = two_pages(responses={2: [(status, ""), (status, ""), (200, "h2")]})
    e = bad(r)
    assert (e.state, e.page, e.http) == (fs.PARTIAL, 2, status)
    assert r.fetched == [u(2), u(2)] and r.slept.count(10) == 1


# B2: 500 の後に 200 なら完了
@pytest.mark.parametrize("status", [500, 0])
def test_server_error_then_ok_is_complete(status):
    r = two_pages(responses={2: [(status, ""), (200, "h2")]})
    assert (r().state, r.fetched, r.slept.count(10)) == (fs.DONE, [u(2), u(2)], 1)


# 手順1: 403・429・202・404 は取り直さない
@pytest.mark.parametrize("status", [403, 429, 202, 404])
def test_refusals_are_not_retried(status):
    r = two_pages(responses={2: [(status, ""), (200, "h2")]})
    e = bad(r)
    assert (e.state, e.http, r.fetched) == (fs.PARTIAL, status, [u(2)])
    assert 10 not in r.slept


# ------------------------------------------------------------------ 手順2・3: 頁の中身
# 手順2: エラーページは1頁目なら失敗、2頁目以降なら部分（カードや次リンクがあっても）
def test_error_page_first_is_failed_later_is_partial():
    assert bad(Run([pg(ids(1, 2), error="エラーページ", nxt=2), pg(ids(3, 4))])).state == fs.FAILED
    e = bad(two_pages(pg(ids(3, 4), error="エラーページ", declared=4, pager=True, last_page=2)))
    assert (e.state, e.page) == (fs.PARTIAL, 2)


# B7・手順3: 0件は今回のページの根拠がある時だけ「正常0」
@pytest.mark.parametrize("kw", [{"declared": 0}, {"zero_text": True}, {"declared": 0, "zero_text": True}])
def test_zero_with_evidence(kw):
    out = Run([pg(**kw)], has_declared="declared" in kw)()
    assert (list(out), out.state, out.ending, out.raw) == ([], fs.ZERO, "zero", 0)


@pytest.mark.parametrize("kw", [{}, {"declared": 26}, {"declared": 26, "zero_text": True}, {"pager": True}])
def test_zero_without_evidence_is_failed(kw):
    assert bad(Run([pg(**kw)])).state == fs.FAILED


# 手順3: 2頁目以降のカード0枚は、0件の文があっても部分
@pytest.mark.parametrize("kw", [{}, {"zero_text": True}, {"declared": 0}])
def test_empty_later_page_is_partial(kw):
    e = bad(two_pages(pg(**kw)))
    assert (e.state, e.page) == (fs.PARTIAL, 2)


# ------------------------------------------------------------------ 手順4: ループ
# B5: 終端の根拠があるループは完了。同じ集合の頁の物件は足さない
def test_loop_with_end_evidence_is_complete():
    r = Run([pg(["a", "b"], nxt=2, declared=2), pg(["b", "a"], nxt=3, declared=2, props=["x"])])
    out = r()
    assert (out.state, keys_of(out), r.fetched) == (fs.DONE, ["a", "b"], [u(2)])


# B4: 終端の根拠が無いループは部分
def test_loop_without_end_evidence_is_partial():
    first = pg(ids(1, 20), nxt=2, declared=100, pager=True, last_page=5)
    r = Run([first, pg(ids(1, 20), nxt=3, declared=100, pager=True, last_page=5), pg(ids(21, 40))],
            page_size=20, has_declared=True)
    assert (bad(r).state, r.fetched) == (fs.PARTIAL, [u(2)])


# B4: 別の頁へ戻るループ（3頁目が1頁目の中身）は部分
def test_loop_back_to_an_earlier_page_is_partial():
    one = pg(ids(1, 2), nxt=2, pager=True, last_page=5)
    r = Run([one, pg(ids(3, 4), nxt=3, pager=True, last_page=5),
             pg(ids(1, 2), nxt=4, pager=True, last_page=5), pg(ids(5, 6))])
    assert (bad(r).state, r.fetched) == (fs.PARTIAL, [u(2), u(3)])


# 手順5: 次頁のURLが取得済みなら取り直さず手順6へ。根拠が無ければ部分、あれば完了
def test_next_url_already_fetched():
    r = Run([pg(ids(1, 2), nxt=2), pg(ids(3, 4), nxt=BASE, pager=True, last_page=5)])
    assert (bad(r).state, r.fetched) == (fs.PARTIAL, [u(2)])
    r = Run([pg(ids(1, 2), nxt=2, declared=4), pg(ids(3, 4), nxt=BASE, declared=4)])
    assert (r().state, r.fetched) == (fs.DONE, [u(2)])


# ------------------------------------------------------------------ 手順5: 続きがある
# 手順5: 頁番号の表示だけあって次リンクが無い時は、URLを作らず部分
def test_last_page_without_next_link_is_partial():
    r = Run([pg(ids(1, 20), declared=20, pager=True, last_page=3)])
    assert (bad(r).state, r.fetched) == (fs.PARTIAL, [])


# B3: 時間切れは部分（次を取らない）。上限より時間切れが先
@pytest.mark.parametrize("cap", [20, 1])
def test_time_over_with_next_page_is_partial(cap):
    r = two_pages(time_left=lambda: False, cap=cap)
    assert (bad(r).state, r.fetched) == (fs.PARTIAL, [])


def test_time_over_on_the_last_page_is_complete():
    assert Run([pg(ids(1, 2))], time_left=lambda: False)().state == fs.DONE


# B9・手順5: 上限に達したら「上限・範囲制限」。上限の次は取らない
@pytest.mark.parametrize("cap", [1, 2])
def test_cap_is_limited(cap):
    r = Run([pg(ids(1, 2), nxt=2, declared=6), pg(ids(3, 4), nxt=3, declared=6), pg(ids(5, 6), declared=6)],
            cap=cap)
    out = r()
    assert (out.state, out.ending, keys_of(out)) == (fs.LIMITED, "cap", ids(1, 2 * cap))
    assert r.fetched == [u(2)][: cap - 1]


def test_exactly_cap_pages_is_complete():
    out = two_pages(cap=2)()
    assert (out.state, out.ending) == (fs.DONE, "end")


# 手順5: 次頁が robots で不可なら「上限・範囲制限」（それまでの物件を持つ）
def test_robots_denied_next_page_is_limited():
    out = two_pages(responses={2: [fs.RobotsDenied(u(2))]})()
    assert (out.state, out.ending, keys_of(out)) == (fs.LIMITED, "robots", ids(1, 2))


# ------------------------------------------------------------------ Cards
# Cards: 頁をまたぐ同じ key は先に出た方を残す
def test_props_are_deduped_keeping_the_first():
    r = Run([pg(["a", "b"], nxt=2, declared=3, src="p1"), pg(["b", "c"], declared=3, src="p2")])
    out = r()
    assert [(p["key"], p["src"]) for p in out] == [("a", "p1"), ("b", "p1"), ("c", "p2")] and out.raw == 3


# B8: 物件0件・全カードが対象外なら「対象0件」
def test_all_excluded_is_out_of_scope():
    r = Run([pg(ids(1, 2), nxt=2, props=[], excluded=2),
             pg(ids(3, 3), props=[], excluded=1, pager=True, last_page=2)])
    out = r()
    assert (out.state, list(out), out.excluded, out.unreadable, out.raw) == (fs.OUT_OF_SCOPE, [], 3, 0, 3)


# Cards: 1枚でも所在地を読めなければ、または対象外が全カードを占めなければ失敗
@pytest.mark.parametrize("excluded,unreadable", [(2, 1), (0, 3), (2, 0), (0, 0)])
def test_zero_props_without_full_exclusion_is_failed(excluded, unreadable):
    r = Run([pg(ids(1, 3), props=[], excluded=excluded, unreadable=unreadable)])
    assert bad(r).state == fs.FAILED


# Cards・K1: 物件があっても unreadable があれば上限・範囲制限。件数は頁をまたいで合算する
def test_unreadable_with_props_is_limited_and_counted():
    r = Run([pg(ids(1, 3), nxt=2, props=["c1"], excluded=1, unreadable=1, declared=6),
             pg(ids(4, 6), props=["c4"], excluded=1, unreadable=1, declared=6)])
    out = r()
    assert (out.state, out.excluded, out.unreadable, out.raw) == (fs.LIMITED, 2, 2, 6)


# ------------------------------------------------------------------ single
SRC = fs.Source(tag="s", cap=1)


@pytest.mark.parametrize("kw", [{"nxt": BASE + "?p=2"}, {"pager": True, "last_page": 2}], ids=["次リンク", "頁番号"])
def test_single_with_more_pages_is_limited(kw):
    out = fs.single(pg(ids(1, 2), **kw), SRC)
    assert (out.state, out.ending, keys_of(out)) == (fs.LIMITED, "cap", ids(1, 2))


def test_single_normal_results():
    out = fs.single(pg(["a", "a", "b"]), SRC)
    assert (out.state, out.ending, out.pages, out.raw, keys_of(out)) == (fs.DONE, "end", 1, 2, ["a", "b"])
    assert fs.single(pg(zero_text=True), SRC).state == fs.ZERO
    assert fs.single(pg(["a"], props=[], excluded=1), SRC).state == fs.OUT_OF_SCOPE


@pytest.mark.parametrize("page,src", [
    (pg(), SRC),
    (pg(declared=3), SRC),
    (pg(ids(1, 20), declared=29, pager=True, last_page=1), fs.Source(tag="s", page_size=20, has_declared=True)),
    (pg(ids(1, 2)), fs.Source(tag="s", has_declared=True)),
    (pg(ids(1, 2), props=[], unreadable=2), SRC),
    (pg(ids(1, 2)), fs.Source(tag="s", verified=False)),
], ids=["根拠なし0件", "宣言ありの0件", "宣言に不足", "宣言が読めない", "所在地が読めない", "根拠未登録"])
def test_single_abnormal_is_failed(page, src):
    with pytest.raises(fs.Incomplete) as e:
        fs.single(page, src)
    assert e.value.state == fs.FAILED


# ------------------------------------------------------------------ 実際のアダプタ（合成HTML）
# 番号を試していた5アダプタ＋SUUMO・しずなび。B12: 不完全な結果が戻り値として出ない
ADAPTERS = ["u2", "resort_bukken", "tokaiyajima", "chintai_net", "resort_estate", "suumo", "sest"]


def adapter(monkeypatch, key, web, first=None):
    cfg = sp.SITES[key]
    monkeypatch.setattr(watch, "fetch", web.fetch)
    return getattr(watch, cfg["fn"])(first or sp.listing(key, 1), cfg["base"], [], sp.FILTERS, object())


def abnormal_second(monkeypatch, key, response):
    web = sp.Web({2: response})
    with pytest.raises(fs.Incomplete) as e:
        adapter(monkeypatch, key, web)
    assert (e.value.state, e.value.page) == (fs.PARTIAL, 2)
    assert set(web.asked) == {2}
    return web


# B6（12/19・12/22・12/23の形）: 1頁目に2頁目のリンクがあり、2頁目が非200・接続エラー・空
@pytest.mark.parametrize("key", ADAPTERS)
@pytest.mark.parametrize("response,tries", [
    ((500, ""), 2), ((0, "total-timeout"), 2), ((404, "not found"), 1), ((200, sp.BLANK_200), 1),
], ids=["500", "接続エラー", "404", "200で0枚"])
def test_adapter_second_page_failure_is_partial(monkeypatch, key, response, tries):
    web = abnormal_second(monkeypatch, key, response)
    assert web.asked == [2] * tries


# B4: HTTP 200のエラーページ（東海ヤジマの12・13頁目の形。article.hentry が1つある）
@pytest.mark.parametrize("key", ADAPTERS)
def test_adapter_second_page_error_page_with_200_is_partial(monkeypatch, key):
    abnormal_second(monkeypatch, key, (200, sp.ERROR_HENTRY))


# B4: 2頁目が1頁目と同じ中身を返し、宣言件数に大きく足りない
@pytest.mark.parametrize("key", ADAPTERS)
def test_adapter_loop_to_first_page_is_partial(monkeypatch, key):
    one = sp.listing(key, 1, total=5, declared=1000)     # 1頁の件数の登録値に関係なく不足になる宣言
    with pytest.raises(fs.Incomplete) as e:
        adapter(monkeypatch, key, sp.Web({2: (200, one)}), first=one)
    assert (e.value.state, e.value.page) == (fs.PARTIAL, 2)


# B5: 最終頁の次はリクエスト自体を出さない（番号を試さない）
@pytest.mark.parametrize("key", ADAPTERS)
def test_adapter_requests_nothing_beyond_the_last_page(monkeypatch, key):
    web = sp.Web({2: (200, sp.listing(key, 2))})
    try:
        adapter(monkeypatch, key, web)
    except fs.Incomplete:
        pass                                  # 完了できるかは次の試験
    assert web.asked == [2]


# B5・G: 正常な2頁は完了。宣言件数は総数を読む（日本マウントは件数表示なし）
@pytest.mark.parametrize("key", ADAPTERS)
def test_adapter_normal_two_pages_is_done(monkeypatch, key):
    out = adapter(monkeypatch, key, sp.Web({2: (200, sp.listing(key, 2))}))
    assert isinstance(out, fs.Cards)
    assert (out.state, out.pages, len(out), out.raw) == (fs.DONE, 2, 4, 4)
    assert out.declared == (None if key == "resort_estate" else 4)


# B5: 最終頁の「次へ」が自分を指すアットハウスの形は、2頁で完了し取り直さない
def test_athouse_self_link_on_last_page_is_done(monkeypatch):
    web = sp.Web({2: (200, sp.listing("athouse", 2))})
    out = adapter(monkeypatch, "athouse", web)
    assert (out.state, len(out), out.declared, web.asked) == (fs.DONE, 4, 4, [2])


# G: 登録URLに ?page=1 が無くても、1頁だけの一覧の「次へ ?page=1」は今の頁。取り直さない
def test_athouse_single_page_self_link_is_done(monkeypatch):
    web = sp.Web({})
    out = adapter(monkeypatch, "athouse", web, first=sp.listing("athouse", 1, total=1, declared=5, per_page=5))
    assert (out.state, len(out), out.declared, web.urls) == (fs.DONE, 5, 5, [])


# G: 紛らわしい件数（表示中の件数・会員物件数）を総数と取り違えない。総数に足りなければ失敗
@pytest.mark.parametrize("key,shown,total", [("resort_bukken", 24, 40), ("u2", 30, 101), ("sest", 20, 29),
                                             ("athouse", 20, 29)])
def test_adapter_reads_the_total_not_the_shown_count(monkeypatch, key, shown, total):
    html = sp.listing(key, 1, total=1, declared=total, per_page=shown)
    if key == "athouse":        # 最終頁と表示されたまま総数に足りない形
        assert f"{total} 件中 1〜{shown}件を表示" in html
    with pytest.raises(fs.Incomplete) as e:
        adapter(monkeypatch, key, sp.Web({}), first=html)
    assert e.value.state == fs.FAILED


# G: CHINTAIは宣言26件を2頁（25＋1）で取り、家賃・管理費・間取り・面積がカードごとに正しい
def test_chintai_26_items_over_two_pages(monkeypatch):
    second = sp.listing("chintai_net", 2, declared=26, per_page=25, ids=[26])
    web = sp.Web({2: (200, second)})
    out = adapter(monkeypatch, "chintai_net", web,
                  first=sp.listing("chintai_net", 1, declared=26, per_page=25))
    assert web.urls == ["https://www.chintai.net/list/area/shizuoka/22225/?p=2"]
    assert (out.state, out.declared, out.raw, len(out), out.pages) == (fs.DONE, 26, 26, 26, 2)
    got = {p["url"]: (p["price_man"], p["kanrihi"], p["madori"], p["area_sqm"]) for p in out}
    want = {}
    for i in range(1, 27):
        rent, madori, area = sp.chintai_values(i)
        want[f"https://www.chintai.net/detail/bk/{i:08d}/"] = (rent, 1000, madori, area)
    assert got == want


# G・B4: 東海ヤジマの「見つかりません」の200は、物件らしい部品があっても異常（累計が足りても完了にしない）
def test_tokaiyajima_not_found_page_with_a_card_is_abnormal(monkeypatch):
    missing = sp.doc(sp.SITES["tokaiyajima"]["card"](9), title="ページが見つかりません")
    one = sp.listing("tokaiyajima", 1, declared=3)
    with pytest.raises(fs.Incomplete) as e:
        adapter(monkeypatch, "tokaiyajima", sp.Web({2: (200, missing)}), first=one)
    assert (e.value.state, e.value.page) == (fs.PARTIAL, 2)
    with pytest.raises(fs.Incomplete) as e:
        adapter(monkeypatch, "tokaiyajima", sp.Web({}), first=missing)
    assert e.value.state == fs.FAILED


# G: U2の0件の文は「正常0」
def test_u2_zero_text_is_zero(monkeypatch):
    out = adapter(monkeypatch, "u2", sp.Web({}), first=sp.doc("<p>該当物件は0件でした</p>"))
    assert (list(out), out.state) == ([], fs.ZERO)


# F10: 山いちばの【済】は明示的な対象外。全部が対象外なら「対象0件」
def test_yamaichiba_all_sold_is_out_of_scope(monkeypatch):
    card = ('<article class="list-article"><h2><a href="https://yamaichiba.com/x/{0}/">'
            '【済】山林物件{0} 静岡県周智郡森町</a></h2></article>')
    web = sp.Web({})
    monkeypatch.setattr(watch, "fetch", web.fetch)
    out = watch.parse_yamaichiba(sp.doc(card.format(1) + card.format(2)), BASE, [], sp.FILTERS, object())
    assert (list(out), out.state, out.excluded, web.urls) == ([], fs.OUT_OF_SCOPE, 2, [])


# F2: 根拠未登録のサイトは、範囲制限で止まっても失敗
@pytest.mark.parametrize("key", ["eheya", "housedo", "jmty", "takken", "sumaimy_rent", "sumaimy_land"])
def test_unregistered_sites_fail_even_when_limited(monkeypatch, key):
    web = sp.Web({})

    def deny(url, session):
        raise fs.RobotsDenied(url)
    web.fetch = deny
    with pytest.raises(fs.Incomplete) as e:
        adapter(monkeypatch, key, web)
    assert e.value.state == fs.FAILED and "根拠未登録" in e.value.reason


# B9・手順5: 日本マウントの2頁目が robots で不可なら範囲制限
def test_resort_estate_second_page_denied_is_limited(monkeypatch):
    def deny(url, session):
        raise fs.RobotsDenied(url)
    monkeypatch.setattr(watch, "fetch", deny)
    cfg = sp.SITES["resort_estate"]
    out = watch.parse_resort_estate(sp.listing("resort_estate", 1), cfg["base"], [], sp.FILTERS, object())
    assert (out.state, out.ending, len(out)) == (fs.LIMITED, "robots", 2)


# 「CHINTAIの0件保存」: 宣言26件でカードを1枚も認識できない頁は失敗（0件として返さない）
def test_chintai_declared_but_no_recognised_card_is_failed(monkeypatch):
    html = sp.doc('<p class="p-property-list__count">26件見つかりました！</p><section class="renamed-card">物件</section>')
    with pytest.raises(fs.Incomplete) as e:
        adapter(monkeypatch, "chintai_net", sp.Web({}), first=html)
    assert e.value.state == fs.FAILED


# B10: SUUMOの1頁目がbot対策ページで、再取得が500・202なら結果を返さない
@pytest.mark.parametrize("status", [500, 202])
@pytest.mark.parametrize("key", ["suumo", "suumo_rent"])
def test_suumo_refetch_failure_returns_nothing(monkeypatch, key, status):
    with pytest.raises((watch.BotBlocked, fs.Incomplete)):
        adapter(monkeypatch, key, sp.Web({1: (status, "")}), first="<html><body>please wait</body></html>")


# 根拠を実物で登録するまで保存しないサイト（設計2-4。403が続くサイト）は、200でも保存できる一覧を返さない
@pytest.mark.parametrize("key", ["eheya", "housedo", "jmty", "takken", "sumaimy_rent", "sumaimy_land"])
def test_unregistered_sites_do_not_return_a_list(monkeypatch, key):
    with pytest.raises(fs.Incomplete) as e:
        adapter(monkeypatch, key, sp.Web({2: (200, sp.listing(key, 2))}))
    assert e.value.state in (fs.FAILED, fs.PARTIAL)


# B12・設計2-4: 全アダプタ（単一ページを含む）で、根拠の無い0件は一覧として返らない
ALL_ADAPTERS = sorted({fn.__name__ for _, fn in watch.SITE_ADAPTERS})


@pytest.mark.parametrize("fn", ALL_ADAPTERS)
def test_no_adapter_returns_an_unexplained_empty_list(monkeypatch, fn):
    monkeypatch.setattr(watch, "fetch", lambda url, session: (200, sp.BLANK_200))
    with pytest.raises((fs.Incomplete, watch.BotBlocked)):
        getattr(watch, fn)(sp.BLANK_200, BASE, [], sp.FILTERS, object())


# ------------------------------------------------------------------ LIFULL（pacing.step）
LBASE = "https://www.homes.co.jp/kodate/chuko/shizuoka/numazu-city/list/"


def lifull_html(ids_, nxt=None, declared=None):
    cards = "".join(
        f'<div class="mod-mergeBuilding--sale"><span class="bukkenName">沼津市大岡{i}</span>'
        f'<a href="/kodate/b-{i}/">詳細</a></div>' for i in ids_)
    head = f'<link rel="next" href="{LBASE}?page={nxt}">' if nxt else ""
    count = "" if declared is None else f'<p class="resultNum"><span class="textNum">{declared}</span>件</p>'
    return sp.doc(count + cards, head=head)


def lifull(html, keywords=()):
    return watch.parse_lifull(html, LBASE, list(keywords), sp.FILTERS, object())


# B: pacing.step は戻り値の形を保ったまま、最後の頁で同じ判定を通す
def test_lifull_two_pages_return_cards():
    with pytest.raises(pacing.Continue):
        lifull(lifull_html([1, 2], nxt=2, declared=3))
    out = lifull(lifull_html([3], declared=3))
    assert isinstance(out, fs.Cards)
    assert (out.state, len(out), out.raw) == (fs.DONE, 3, 3)


# B9: LIFULLの上限頁で止めた時は「上限・範囲制限」（消滅にしない状態）
def test_lifull_cap_is_limited(monkeypatch):
    monkeypatch.setitem(pacing.POLICIES["homes.co.jp"], "max_pages", 1)
    out = lifull(lifull_html([1, 2], nxt=2, declared=40))
    assert (out.state, out.ending, len(out)) == (fs.LIMITED, "cap", 2)


# 設計2-4: LIFULLの「200で0枚・次リンクなし」を完了にしない
def test_lifull_empty_first_page_is_failed():
    with pytest.raises(fs.Incomplete) as e:
        lifull(lifull_html([]))
    assert e.value.state == fs.FAILED


def test_lifull_empty_later_page_is_partial():
    with pytest.raises(pacing.Continue):
        lifull(lifull_html([1, 2], nxt=2, declared=40))
    with pytest.raises(fs.Incomplete) as e:
        lifull(lifull_html([]))
    assert e.value.state == fs.PARTIAL


# B8: LIFULLで全カードが対象外の町なら「対象0件」（失敗にしない）
def test_lifull_all_filtered_out_is_out_of_scope():
    out = lifull(lifull_html([1, 2], declared=2), keywords=["函南町"])
    assert (list(out), out.state) == ([], fs.OUT_OF_SCOPE)
