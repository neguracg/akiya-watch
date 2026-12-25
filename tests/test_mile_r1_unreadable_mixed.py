# -*- coding: utf-8 -*-
"""MILE-R1: 読めないカードと正常カードが混ざった一覧で、読めなかっただけの前回物件を消滅にしない（AKIYA-20261225-ERV02）。

# @owns 「読めないカードがある取得では消滅を確定しない」保証の独立試験（公開関数と run() の入口）

正本: docs/tasks/20261225_contract.md の B・C・K、外部RV e1c6055e:docs/review/20261225_akiya_coverage_milestone_RV01.md。
状態は試験側で組み立てず、毎回 fetchstate（single・single_list・walk・pacing.step/denied）に決めさせる。
ネットワーク・実時間は使わない。data・reports・urls.yaml は tmp_path に向ける。合成HTMLだけを使う。

物件の番号: 1=読み続けられる物件a / 2=途中で読めなくなる物件b / 3=一覧から本当に無くなる物件c。
"""
import json
from datetime import date

import pytest

import fetchstate as fs
import history
import pacing
import synth_pages as sp
import test_kodate_result as kd
import watch

REASON = "読めないカードがあるため消滅を確定しない"          # K5
CAP, DENIED = "上限頁で停止（続きあり）", "robots制限で続きを取らない"   # K2・K5: この2つの文は今のまま
OLD_SEEN = "2024-01-05"
LIST = "https://x.example/list/"
LIFULL = "https://www.homes.co.jp/kodate/chuko/shizuoka/numazu-city/list/"


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    pacing._RESUME.clear()
    monkeypatch.setattr(watch, "robots_allowed", lambda url, session: True)
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    yield
    pacing._RESUME.clear()


# ================================================================ 道具
def item_url(n):
    return f"https://p.example/{n}"


def prop(n):
    return watch._make_record(item_url(n), f"物件 {n}", 1000, 200.0, False, "土地", sp.FILTERS,
                              location="静岡県沼津市大岡")


def pg(ok=(), bad=(), **kw):
    """1頁ぶんの Page。ok は読めた物件、bad は所在地を読めないカード（識別子は読める＝RV01の形）。"""
    return fs.Page(props=[prop(n) for n in ok], card_keys=[item_url(n) for n in (*ok, *bad)],
                   unreadable=len(bad), **kw)


class Site:
    """1サイトぶんの一覧。world の ok（読める）・bad（読めない）を書き換えてから run() する。"""

    def __init__(self, sid, base, url_of_item, install, keywords=()):
        self.sid, self.base, self.url, self.install, self.keywords = sid, base, url_of_item, install, list(keywords)

    def setup(self, monkeypatch, tmp_path):
        kw = {"filter_keywords": self.keywords} if self.keywords else {}
        env = sp.setup_run(monkeypatch, tmp_path, [sp.site(self.sid, self.base, **kw)])
        env["world"], env["site"] = {"ok": [1, 2, 3], "bad": []}, self
        self.install(monkeypatch, env["world"])
        return env


def run(env, ok, bad=()):
    env["world"].update(ok=list(ok), bad=list(bad))
    pacing._RESUME.clear()
    env["rc"] = watch.run(dry_run=False, only="")
    (env["row"],) = env["rows"]
    return env["row"]


def _read(folder, env):
    path = env[folder] / f"{env['site'].sid}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def records(env, name):
    """保存された記録を url→記録 で返す。name は keys / unseen / archive。"""
    data = _read("arch", env) if name == "archive" else _read("snap", env).get(name, {})
    return {r["url"]: r for r in data.values()}


def urls(env, *nums):
    return {env["site"].url(n) for n in nums}


def age(env):
    """保存済みの検出日を過去にする（書き換わったら分かるように）。"""
    s = _read("snap", env)
    for r in s["keys"].values():
        r["first_seen"] = OLD_SEEN
    (env["snap"] / f"{env['site'].sid}.json").write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")


def files(env):
    return {f"{d}/{p.name}": p.read_bytes() for d in ("snap", "arch") for p in env[d].iterdir()}


def first_run(env):
    """全カードを読めた初回（完了）。3件が保存され、検出日を過去にしておく。"""
    row = run(env, [1, 2, 3])
    assert row["state"] == fs.DONE and urls(env, 1, 2, 3) <= set(records(env, "keys"))
    age(env)


# ---------------------------------------------------------------- 合成の頁を公開関数へ渡すサイト
def _adapter_site(install_adapter, fetch=None):
    def install(monkeypatch, world):
        adapter = install_adapter(world)
        monkeypatch.setattr(watch, "get_adapter", lambda sid: adapter)
        monkeypatch.setattr(watch, "fetch",
                            (fetch and fetch(world)) or (lambda url, s: (200, str(sp.page_no(url)))))
    return Site("x_t", LIST, item_url, install)


def single_site(*, declared=False, listed=False, more=""):
    """fs.single / fs.single_list を通る1頁の一覧。more は読めない回だけ「続きあり」にする方法。"""
    def make(world):
        def adapter(*a):
            ok, bad = world["ok"], world["bad"]
            count = len(ok) + len(bad) if declared else None
            if listed:
                p = pg([], bad, declared=count)
                p.card_keys = [item_url(n) for n in (*ok, *bad)]
                return fs.single_list("t", p, [prop(n) for n in ok], counted=declared,
                                      more=bool(bad) and more == "more")
            nxt = LIST + "?page=2" if bad and more == "next" else None
            return fs.single(pg(ok, bad, declared=count, next_url=nxt), fs.Source("t", has_declared=declared))
        return adapter
    return _adapter_site(make)


def walk_site(*, where=(1,), declared=True, lone=False, stop=""):
    """fs.walk を通る3頁の一覧。where は読めないカードを置く頁。lone はその頁に埋め草を置かない。
    stop は読めない回だけの終わり方（"cap"＝上限2頁、"robots"＝3頁目が不可）。"""
    def make(world):
        def adapter(html, url, keywords, filters, session):
            bad = world["bad"]

            def read(text, page_url):
                k = int(text)
                ok = list(world["ok"]) if k == 1 else []
                here = list(bad) if k == where[0] else []
                if bad and k in where[1:]:          # 2か所目からは別の番号の読めないカード
                    here = [90 + k]
                if not (lone and here):
                    ok.append(10 + k)               # 埋め草（毎回読める）
                total = 3 + len(world["ok"]) + len(bad) + (len(where) - 1 if bad else 0) - (1 if lone and bad else 0)
                return pg(ok, here, declared=total if declared else None, pager=True, last_page=3,
                          next_url=f"{LIST}?page={k + 1}" if k < 3 else None)

            cap = 2 if bad and stop == "cap" else 10
            return watch._walk(html, url, session, read, fs.Source("t", cap=cap, has_declared=declared))
        return adapter

    def fetch(world):
        def get(url, session):
            if stop == "robots" and world["bad"] and sp.page_no(url) == 3:
                raise fs.RobotsDenied(url)
            return 200, str(sp.page_no(url))
        return get
    return _adapter_site(make, fetch)


# ---------------------------------------------------------------- 実在アダプタ（合成HTML）
def _real_site(sid, base, url_of_item, page_html, keywords):
    """page_html(頁番号, world) で実在アダプタに読ませる（get_adapter は差し替えない）。"""
    def install(monkeypatch, world):
        monkeypatch.setattr(watch, "fetch", lambda url, s: (200, page_html(sp.page_no(url), world)))
    return Site(sid, base, url_of_item, install, keywords)


def _paged(k, world, card, filler=11):
    """2頁の一覧の k 頁目の（カード列, 総数）。物件と読めないカードは1頁目、2頁目は埋め草1枚。"""
    ok, bad = world["ok"], world["bad"]
    cards = [card(n, False) for n in ok] + [card(n, True) for n in bad] if k == 1 else [card(filler, False)]
    return "".join(cards), len(ok) + len(bad) + 1


def lifull_site(*, where=1, stop="", lone=False):
    """実在の parse_lifull（pacing.step / pacing.denied）を通る3頁の一覧。
    stop は読めない回だけの終わり方（"cap"＝上限2頁、"robots"＝3頁目が不可）。"""
    def url_of_item(n):
        return f"https://www.homes.co.jp/kodate/b-{n}/"

    def card(n, unreadable):
        name = "" if unreadable else f"沼津市大岡{n}"
        return (f'<div class="mod-mergeBuilding--sale"><span class="bukkenName">{name}</span>'
                f'<a href="/kodate/b-{n}/">詳細</a><table><tr><th>価格</th><th>土地面積</th></tr>'
                f'<tr><td>1,000万円</td><td>100.00m2</td></tr></table></div>')

    def install(monkeypatch, world):
        monkeypatch.setitem(pacing.POLICIES["homes.co.jp"], "max_pages", 10)

        def fetch(url, session):
            k, ok, bad = sp.page_no(url), world["ok"], world["bad"]
            pacing.POLICIES["homes.co.jp"]["max_pages"] = 2 if bad and stop == "cap" else 10
            cards = [card(n, False) for n in ok] if k == 1 else []
            if k == where:
                cards += [card(n, True) for n in bad]
            if not (lone and bad and k == where):
                cards.append(card(10 + k, False))
            total = len(ok) + len(bad) + 3 - (1 if lone and bad else 0)
            head = f'<link rel="next" href="{LIFULL}?page={k + 1}">' if k < 3 else ""
            return 200, sp.doc(f'<p class="resultNum">{total}件</p>{"".join(cards)}', head=head)

        monkeypatch.setattr(watch, "fetch", fetch)
        monkeypatch.setattr(watch, "robots_allowed",
                            lambda url, s: not (stop == "robots" and world["bad"] and "page=3" in url))
    return Site("lifull_chuko_t", LIFULL, url_of_item, install, ["沼津"])


def lifull_rent_site():
    """実在の parse_lifull_rent（pacing.step の賃貸経路＝件数を使わず頁送りで終わりを見る）。"""
    base = "https://www.homes.co.jp/chintai/shizuoka/numazu-city/list/"

    def card(n, unreadable):
        address = "" if unreadable else f"<tr><th>所在地</th><td>静岡県沼津市大岡{n}</td></tr>"
        return ('<div class="mod-mergeBuilding--rent"><div class="moduleInner prg-building">'
                f'<span class="bukkenName">建物{n}</span><table>{address}</table></div><table>'
                f'<tr class="prg-room" data-href="/chintai/room/b-{n}/"><td class="price">5万円</td>'
                '<td class="layout">4LDK 80m²</td></tr></table></div>')

    def html(k, world):
        cards, _ = _paged(k, world, card)
        pager = ('<ul><li class="selected"><span>1</span></li><li><a data-page="2">2</a></li></ul>' if k == 1 else
                 '<ul><li><a data-page="1">1</a></li><li class="selected"><a data-page="2">2</a></li></ul>')
        head = f'<link rel="next" href="{base}?page=2">' if k == 1 else ""
        return sp.doc(cards + pager, head=head)

    return _real_site("lifull_rent_t", base, lambda n: f"https://www.homes.co.jp/chintai/room/b-{n}/",
                      html, ["沼津"])


def mano_site(*, nolink=False):
    """parse_mano。読めないカード＝宣伝文の見出しで所在地の欄が無い（nolink は詳細URLが無い）。"""
    base = "https://manokaihatsu.com/estate/"

    def card(n, unreadable):
        title, loc = "中古住宅", f"<tr><th>所在地</th><td>沼津市大岡{n}</td></tr>"
        link = f'<a href="/estate/post-{n}/">詳細</a>'
        if unreadable and nolink:
            link = ""
        elif unreadable:
            title, loc = "海の見える町の中古住宅", ""
        return (f'<li class="estate-item"><h3 class="item-title">{title}</h3><p class="item-price">500 万円</p>'
                f'{link}<table class="item-table">{loc}<tr><th>土地面積</th><td>400㎡</td></tr></table></li>')

    def html(k, world):
        cards = [card(n, False) for n in world["ok"]] + [card(n, True) for n in world["bad"]]
        return sp.doc(f"<ul>{''.join(cards)}</ul>")

    return _real_site("mano_t", base, lambda n: f"{base}post-{n}/", html, ["沼津"])


def fudosoken_site():
    """parse_fudosoken（宣言件数のある1頁）。読めないカード＝所在地の欄が路線名だけ。"""
    base = "https://fudosan.example.test/sp-allbukken/"

    def card(n, unreadable):
        address = "" if unreadable else f"沼津市大岡{n}"
        return ('<div class="article-object">'
                f'<div class="cell1"><span class="bold">架空線</span><br/>{address}</div>'
                '<div class="cell3"><span class="price num">500</span></div>'
                '<div class="cell5">-<br/>-<br/>400.00㎡</div><div class="cell6">売地</div>'
                f'<a href="/sp-allbukken/detail-{n}/">詳細</a></div>')

    def html(k, world):
        cards = [card(n, False) for n in world["ok"]] + [card(n, True) for n in world["bad"]]
        return sp.doc(f'<p>{len(cards)}件中 1〜{len(cards)}件を表示</p>{"".join(cards)}')

    return _real_site("fudosoken_t", base, lambda n: f"{base}detail-{n}/", html, ["沼津"])


def u2_site():
    """parse_u2（walk）。読めないカード＝所在地が空で会員限定の表示も無い。"""
    base = sp.SITES["u2"]["base"]

    def card(n, unreadable):
        address = "" if unreadable else f'<p class="result-list__address">沼津市 大岡{n}</p>'
        return (f'<li class="result-list__panel">{address}<p class="result-list__price">1,000 万円</p>'
                f'<a href="/bkndetail/{n}/room{n}/">詳細</a></li>')

    def html(k, world):
        cards, total = _paged(k, world, card)
        head = f'<link rel="next" href="{base}?pg=2">' if k == 1 else f'<link rel="prev" href="{base}">'
        return sp.doc(f'<p class="result__cnt">{total}件</p><ul>{cards}</ul><div class="md-pager">'
                      f'<ol class="md-pager__list"><li>1</li><li>2</li></ol></div>', head=head)

    return _real_site("u2_t", base, lambda n: f"https://www.u2japan-mishima-k.com/bkndetail/{n}/room{n}/",
                      html, ["沼津"])


def kodate_site():
    """parse_kodate_result（walk）。読めないカード＝所在地の欄が空。"""
    def card(n, unreadable):
        return kd.card(n, cell1="") if unreadable else kd.card(n)

    def html(k, world):
        cards, total = _paged(k, world, card)
        return kd.html_page([cards], declared=total, pager_html=kd.pager(k, 2))

    return _real_site("kodate_result_t", kd.BASE, lambda n: f"{kd.HOST}/kodate/detail-T{n:04d}/",
                      html, ["伊豆の国"])


# 終端に達した（ending="end"）のに読めないカードがある経路。K4 の全経路
END_SITES = {
    "single": lambda: single_site(),
    "single-宣言あり": lambda: single_site(declared=True),
    "single_list": lambda: single_site(listed=True),
    "single_list-counted": lambda: single_site(listed=True, declared=True),
    "walk-1頁目だけ": lambda: walk_site(where=(1,)),
    "walk-途中だけ": lambda: walk_site(where=(2,)),
    "walk-最終頁だけ": lambda: walk_site(where=(3,)),
    "walk-件数なし": lambda: walk_site(where=(2,), declared=False),
    "walk-読めないだけの頁": lambda: walk_site(where=(2,), lone=True),
    "lifull-1頁目だけ": lambda: lifull_site(where=1),
    "lifull-途中だけ": lambda: lifull_site(where=2),
    "lifull-最終頁だけ": lambda: lifull_site(where=3),
    "lifull-読めないだけの頁": lambda: lifull_site(where=2, lone=True),
    "実-lifull賃貸": lifull_rent_site,
    "実-mano": mano_site,
    "実-mano-URLなし": lambda: mano_site(nolink=True),
    "実-fudosoken": fudosoken_site,
    "実-u2": u2_site,
    "実-kodate_result": kodate_site,
}
def _stopped(make, how):
    """実在アダプタの合成HTMLを、読めない回だけ K2 の終わり方にする（"robots"＝2頁目が不可、"pager"＝次頁の根拠あり）。"""
    site = make()
    inner = site.install

    def install(monkeypatch, world):
        inner(monkeypatch, world)
        get = watch.fetch

        def fetch(url, session):
            if world["bad"] and how == "robots" and sp.page_no(url) == 2:
                raise fs.RobotsDenied(url)
            status, html = get(url, session)
            if world["bad"] and how == "pager":
                html = html.replace("</body>", '<ul class="article-pager"><li>1</li><li>2</li></ul></body>')
            return status, html

        monkeypatch.setattr(watch, "fetch", fetch)

    site.install = install
    return site


# もともと上限・範囲制限になる終わり方（K2: 状態も理由の文も今のまま）
LIMIT_SITES = {
    "walk-cap": (lambda: walk_site(stop="cap"), CAP),
    "walk-robots": (lambda: walk_site(stop="robots"), DENIED),
    "single-次頁あり": (lambda: single_site(more="next"), CAP),
    "single_list-more": (lambda: single_site(listed=True, more="more"), CAP),
    "lifull-cap": (lambda: lifull_site(stop="cap"), CAP),
    "lifull-denied": (lambda: lifull_site(stop="robots"), DENIED),
    "walk-途中-robots": (lambda: walk_site(where=(2,), stop="robots"), DENIED),
    "lifull-途中-denied": (lambda: lifull_site(where=2, stop="robots"), DENIED),
    "実-lifull賃貸-denied": (lambda: _stopped(lifull_rent_site, "robots"), DENIED),
    "実-u2-robots": (lambda: _stopped(u2_site, "robots"), DENIED),
    "実-kodate_result-robots": (lambda: _stopped(kodate_site, "robots"), DENIED),
    "実-fudosoken-次頁あり": (lambda: _stopped(fudosoken_site, "pager"), CAP),
}


def keeps_then_settles(env, *, check_unreadable_row, returns):
    """正常→読めない回を3回→全部読めた回。returns は読めなかった物件bが戻るか。"""
    first_run(env)
    for _ in range(3):
        row = run(env, [1], [2])
        assert "読めないカード1件" in row["note"]                      # 入力どおり読めないカードが1枚
        check_unreadable_row(row)
        kept, unseen = records(env, "keys"), records(env, "unseen")
        assert records(env, "archive") == {} and env["gone"] == []     # K1: 消滅にしない
        assert urls(env, 1) <= set(kept) and not urls(env, 2, 3) & set(kept)
        assert urls(env, 2, 3) <= set(unseen)                          # C3: unseen に残る
        assert {r["first_seen"] for r in [*kept.values(), *unseen.values()]} == {OLD_SEEN}
        assert (row["added_cnt"], env["rc"]) == (0, 0)

    back, lost = ([1, 2], [3]) if returns else ([1], [2, 3])
    row = run(env, back)                                              # K6: 全カードを読めた完了の回
    assert (row["state"], row["added_cnt"], env["rc"]) == (fs.DONE, 0, 0)
    gone = records(env, "archive")
    assert set(gone) == urls(env, *lost)
    assert {(r["first_seen"], r["removed_on"]) for r in gone.values()} == {(OLD_SEEN, date.today().isoformat())}
    assert {a["url"] for _, a, _, _ in env["gone"]} == urls(env, *lost)
    kept = records(env, "keys")
    assert urls(env, *back) <= set(kept) and records(env, "unseen") == {}
    assert {r["first_seen"] for r in kept.values()} == {OLD_SEEN}


# ================================================================ 1. RV01 の再現
SRC_RV = fs.Source("theo", has_declared=True, verified=True)


# K1・RV01: 正常a＋読めないb・declared=2 は完了にせず、history.merge で b が archive に入らず unseen に残る
def test_rv01_single_then_merge():
    previous, _, _ = history.merge({}, {}, [prop(1), prop(2)], OLD_SEEN, "s", True)
    out = fs.single(pg([1], [2], declared=2), SRC_RV)
    archive = {}
    keys, unseen, added = history.merge({"keys": previous}, archive, list(out), "2026-12-25", "s",
                                        fs.vanishes(out.state))
    assert (len(out), out.unreadable, out.raw, out.ending, added) == (1, 1, 2, "end", [])
    assert (out.state, fs.saves(out.state), fs.vanishes(out.state)) == (fs.LIMITED, True, False)
    assert archive == {}
    assert {r["url"] for r in keys.values()} == {item_url(1)}
    assert {r["url"]: r["first_seen"] for r in unseen.values()} == {item_url(2): OLD_SEEN}


# K1・RV01: 同じ入力を run() の入口から。検出日は不変で、消滅にも新着にもならない
def test_rv01_through_run(monkeypatch, tmp_path):
    env = single_site(declared=True).setup(monkeypatch, tmp_path)
    row = run(env, [1, 2])
    assert row["state"] == fs.DONE
    age(env)
    row = run(env, [1], [2])
    assert "読めないカード1件" in row["note"]
    assert (row["state"], row["added_cnt"], env["gone"], env["rc"]) == (fs.LIMITED, 0, [], 0)
    assert records(env, "archive") == {}
    assert set(records(env, "keys")) == {item_url(1)}
    assert {u: r["first_seen"] for u, r in records(env, "unseen").items()} == {item_url(2): OLD_SEEN}


# ================================================================ 2・3. 全経路: 保持して、次の完了で確定
def _expect_end(row):
    assert row["state"] == fs.LIMITED                                  # K1
    assert row["reason"].startswith(REASON) and row["note"].startswith(REASON)   # K5
    assert "続きあり" not in row["reason"] + row["note"]


# K1・K4・K6・C3・C4: 読めなかった物件は何回続いても失われず、戻れば元の検出日・新着0、本当に無い物は初めて消滅
@pytest.mark.parametrize("name", END_SITES)
def test_end_of_list_with_unreadable_keeps_then_settles(monkeypatch, tmp_path, name):
    env = END_SITES[name]().setup(monkeypatch, tmp_path)
    keeps_then_settles(env, check_unreadable_row=_expect_end, returns=True)


# K6: 読めなかった物件が次の完了の回にも無ければ、その回で初めて消滅（検出日は元のまま）
@pytest.mark.parametrize("name", ["single", "single_list-counted", "walk-最終頁だけ", "lifull-途中だけ", "実-mano"])
def test_unreadable_item_that_never_returns_is_archived_on_complete_run(monkeypatch, tmp_path, name):
    env = END_SITES[name]().setup(monkeypatch, tmp_path)
    keeps_then_settles(env, check_unreadable_row=_expect_end, returns=False)


# K2・K5: cap・robots の終わり方は状態も理由の文も今のまま（備考の件数も残る）。保持と確定も同じ
@pytest.mark.parametrize("name", LIMIT_SITES)
def test_cap_and_robots_keep_their_state_and_reason(monkeypatch, tmp_path, name):
    make, reason = LIMIT_SITES[name]

    def check(row):
        assert (row["state"], row["reason"]) == (fs.LIMITED, reason)
        assert reason in row["note"] and REASON not in row["reason"] + row["note"]

    keeps_then_settles(make().setup(monkeypatch, tmp_path), check_unreadable_row=check, returns=True)


# K2: ending は終わり方のまま（cap は cap、end は end）
@pytest.mark.parametrize("page,ending", [
    (dict(), "end"),
    (dict(next_url=LIST + "?page=2"), "cap"),
    (dict(pager=True, last_page=2), "cap"),
], ids=["終端", "次リンク", "頁番号"])
def test_single_ending_is_unchanged(page, ending):
    out = fs.single(pg([1], [2], **page), fs.Source("t"))
    assert (out.ending, out.unreadable, len(out)) == (ending, 1, 1)
    assert out.state == fs.LIMITED


# K1: unreadable は全頁の合計。件数は備考に残る
def test_unreadable_count_is_summed_over_pages(monkeypatch, tmp_path):
    env = walk_site(where=(1, 3)).setup(monkeypatch, tmp_path)
    first_run(env)
    row = run(env, [1], [2])
    assert "読めないカード2件" in row["note"]
    _expect_end(row)
    assert records(env, "archive") == {} and urls(env, 2, 3) <= set(records(env, "unseen"))


# K1: 明示的な対象外が混ざっていても、読めないカードが1枚あれば消滅を確定しない。0枚なら完了
@pytest.mark.parametrize("unreadable,state", [(1, fs.LIMITED), (0, fs.DONE)])
def test_excluded_cards_alone_do_not_block_completion(unreadable, state):
    page = pg([1], [])
    page.card_keys += ["x"] + ["u"] * unreadable
    page.excluded, page.unreadable = 1, unreadable
    out = fs.single(page, fs.Source("t"))
    assert (out.state, out.ending, out.excluded, out.unreadable) == (state, "end", 1, unreadable)


# K1: 件数に足りなくても頁送りで終端と言える一覧（手順6）も、読めないカードがあれば消滅を確定しない
def test_pager_based_end_with_unreadable_is_limited():
    out = fs.single(pg([1], [2], declared=5, pager=True, last_page=1),
                    fs.Source("t", page_size=30, has_declared=True))
    assert (out.ending, out.raw, out.declared) == ("end", 2, 5)
    assert out.state == fs.LIMITED


# K5: 理由は SOURCES.md と画面にも出て、「上限頁で停止」と書かない
@pytest.mark.parametrize("name", ["single", "lifull-途中だけ"])
def test_reason_is_shown_in_sources_and_page(monkeypatch, tmp_path, name):
    env = END_SITES[name]().setup(monkeypatch, tmp_path)
    first_run(env)
    run(env, [1], [2])
    md = (env["base"] / "SOURCES.md").read_text(encoding="utf-8")
    line = next(ln for ln in md.splitlines() if env["site"].base in ln)
    assert REASON in line and "続きあり" not in line and fs.LIMITED in line
    assert REASON in (env["rep"] / "index.html").read_text(encoding="utf-8")


# ================================================================ 4. 変わらない物
# K3: unreadable=0 の完了は今までどおり消滅にする（全経路）
@pytest.mark.parametrize("name", END_SITES)
def test_complete_run_without_unreadable_still_vanishes(monkeypatch, tmp_path, name):
    env = END_SITES[name]().setup(monkeypatch, tmp_path)
    first_run(env)
    row = run(env, [1])
    assert (row["state"], env["rc"]) == (fs.DONE, 0)
    assert set(records(env, "archive")) == urls(env, 2, 3) and records(env, "unseen") == {}


def _outcome_env(monkeypatch, tmp_path, outcome, status=200):
    """前回 1・2 を保存済みのサイト。outcome() がアダプタの中身（公開関数を呼ぶ）。"""
    env = single_site().setup(monkeypatch, tmp_path)
    run(env, [1, 2])
    age(env)
    monkeypatch.setattr(watch, "get_adapter", lambda sid: lambda *a: outcome(*a))
    return env


def _rerun(env):
    env["rc"] = watch.run(dry_run=False, only="")
    (env["row"],) = env["rows"]
    return env["row"]


# K3: 全カードが明示的な対象外の「対象0件」と「正常0」は、今までどおり保存して消滅にする
@pytest.mark.parametrize("page,state", [
    (lambda: fs.Page(card_keys=["x", "y"], excluded=2), fs.OUT_OF_SCOPE),
    (lambda: fs.Page(declared=0), fs.ZERO),
], ids=["対象0件", "正常0"])
def test_out_of_scope_and_zero_still_vanish(monkeypatch, tmp_path, page, state):
    env = _outcome_env(monkeypatch, tmp_path, lambda *a: fs.single(page(), fs.Source("t")))
    row = _rerun(env)
    assert (row["state"], env["rc"]) == (state, 0)
    assert set(records(env, "archive")) == urls(env, 1, 2) and records(env, "keys") == {}


def _walk_no_props(html, url, keywords, filters, session):
    def read(text, page_url):
        k = int(text)
        return fs.Page(card_keys=[f"k{k}"], unreadable=int(k == 2), excluded=int(k != 2),
                       pager=True, last_page=3, next_url=f"{LIST}?page={k + 1}" if k < 3 else None)

    return watch._walk(html, url, session, read, fs.Source("t", cap=10))


# K3: 物件0件で読めないカードが1枚でもあれば失敗のまま（保存しない・前回分を1バイトも変えない）
@pytest.mark.parametrize("outcome", [
    lambda *a: fs.single(pg([], [2]), fs.Source("t")),
    lambda *a: fs.single(fs.Page(card_keys=["x", "u"], excluded=1, unreadable=1), fs.Source("t")),
    lambda *a: fs.single_list("t", fs.Page(card_keys=["u"], unreadable=1), []),
    _walk_no_props,
], ids=["single", "対象外と混在", "single_list", "walk"])
def test_no_props_with_unreadable_is_failed_and_saves_nothing(monkeypatch, tmp_path, outcome):
    env = _outcome_env(monkeypatch, tmp_path, outcome)
    before = files(env)
    row = _rerun(env)
    assert (row["state"], files(env), env["gone"], env["rc"]) == (fs.FAILED, before, [], 2)


# K3: LIFULL でも物件0件＋読めないは失敗で保存しない
def test_lifull_no_props_with_unreadable_is_failed(monkeypatch, tmp_path):
    env = lifull_site().setup(monkeypatch, tmp_path)
    first_run(env)
    before = files(env)
    monkeypatch.setattr(watch, "fetch", lambda url, s: (200, sp.doc(
        '<p class="resultNum">1件</p><div class="mod-mergeBuilding--sale"><a href="/kodate/b-2/">詳細</a></div>')))
    row = _rerun(env)
    assert (row["state"], files(env), env["gone"], env["rc"]) == (fs.FAILED, before, [], 2)


# K3: PARTIAL・FAILED の条件は変わらない（読めないカードがあっても上限・範囲制限に格上げしない）
def _failing(kind):
    def outcome(html, url, keywords, filters, session):
        if kind == "件数不足":
            return fs.single(pg([1], [2], declared=9), fs.Source("t", has_declared=True))
        if kind == "根拠未登録":
            return fs.single(pg([1], [2]), fs.Source("t", verified=False))

        def read(text, page_url):
            return pg([1], [2], pager=True, last_page=2, next_url=LIST + "?page=2")

        time_left = (lambda: False) if kind == "時間切れ" else (lambda: True)

        def fetch(nxt, s):
            return 500, ""

        return fs.walk(html, url, session, read, fs.Source("t", cap=10), fetch=fetch,
                       sleep=lambda s: None, time_left=time_left)
    return outcome


@pytest.mark.parametrize("kind,state", [("件数不足", fs.FAILED), ("根拠未登録", fs.FAILED),
                                        ("2頁目が500", fs.PARTIAL), ("時間切れ", fs.PARTIAL)])
def test_abnormal_lists_stay_abnormal(monkeypatch, tmp_path, kind, state):
    env = _outcome_env(monkeypatch, tmp_path, _failing(kind))
    before = files(env)
    row = _rerun(env)
    assert (row["state"], files(env), env["gone"], env["rc"]) == (state, before, [], 2)


# K3・C7: 終了値。読めないカードの回は失敗に数えない（他に失敗があれば 1、成功が無ければ 2）
@pytest.mark.parametrize("others,rc", [
    ([], 0), (["失敗"], 1), (["部分"], 1),
], ids=["読めないだけ", "失敗と併走", "部分と併走"])
def test_return_code_with_unreadable(monkeypatch, tmp_path, others, rc):
    adapters = {"a": lambda *a: fs.single(pg([1], [2]), fs.Source("t"))}
    for name, state in (("失敗", fs.FAILED), ("部分", fs.PARTIAL)):
        if name in others:
            def broken(*a, _state=state):
                raise fs.Incomplete(_state, "R")
            adapters["b"] = broken
    env = sp.setup_run(monkeypatch, tmp_path, [sp.site(s, f"https://{s}.example/list/") for s in adapters])
    monkeypatch.setattr(watch, "get_adapter", lambda sid: adapters[sid])
    monkeypatch.setattr(watch, "fetch", lambda url, s: (200, "1"))
    assert watch.run(dry_run=False, only="") == rc
