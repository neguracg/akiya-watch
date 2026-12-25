# -*- coding: utf-8 -*-
"""契約M: 宣言件数に足りない終端では消滅を確定しない（AW-20261225-HO03）。

# @owns 「宣言件数に足りない一覧では消滅を確定しない」保証の独立試験（公開関数と run() の入口）

正本: docs/tasks/20261225_contract.md の B・C・K・M（対象は M）、外部RV
6999db5b:docs/review/20261225_akiya_coverage_milestone_RV02.md「宣言件数不足の終端: 案採用」。
状態・理由は試験側で組み立てず、毎回 run() と fetchstate に決めさせる。見るのは状態・理由・保存だけ。
ネットワーク・実時間は使わない。data・reports・urls.yaml は tmp_path に向ける。合成HTMLだけを使う。

カードは (番号, 種類) で指定する。"ok"＝物件、"bad"＝所在地を読めない、"out"＝明示的な対象外。
埋め草（番号101〜）は全部 "out"＝保存されるのは指定した物件だけで、対象外も数える事（M2）も通る。
N＝宣言件数、M＝数えたカード（M2）。頁は N = 埋め草の枚数 + 指定の枚数 + missing で作る。
"""
import json
from datetime import date

import pytest

import fetchstate as fs
import pacing
import synth_pages as sp
import test_kodate_result as kd
import watch

OK, BAD, OUT = "ok", "bad", "out"
K5 = "読めないカードがあるため消滅を確定しない"
CAP, DENIED = "上限頁で停止（続きあり）", "robots制限で続きを取らない"
OLD_SEEN = "2024-01-05"
LIST = "https://x.example/list/"


def short_reason(n, m):
    return f"宣言{n}件に対し取得{m}件のため消滅を確定しない"          # M4


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    pacing._RESUME.clear()
    monkeypatch.setattr(watch, "robots_allowed", lambda url, session: True)
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    yield
    pacing._RESUME.clear()


# ================================================================ 道具
def ok(*nums):
    return [(n, OK) for n in nums]


def out(*nums):
    return [(n, OUT) for n in nums]


def item_url(n):
    return f"https://p.example/{n}"


def prop(n):
    return watch._make_record(item_url(n), f"物件 {n}", 1000, 200.0, False, "土地", sp.FILTERS,
                              location="静岡県沼津市大岡")


def mkpage(cards, **kw):
    """合成の1頁。(番号, 種類) の並びを、絞り込み前の全カードを数えた Page にする。"""
    return fs.Page(props=[prop(n) for n, k in cards if k == OK], card_keys=[item_url(n) for n, _ in cards],
                   excluded=sum(k == OUT for _, k in cards), unreadable=sum(k == BAD for _, k in cards), **kw)


class Site:
    """1サイトぶんの一覧。world を書き換えてから run() する。fillers は1頁目の埋め草の枚数。"""

    def __init__(self, sid, base, url_of_item, install, fillers=0, keywords=()):
        self.sid, self.base, self.url, self.install = sid, base, url_of_item, install
        self.fillers, self.keywords = fillers, list(keywords)

    def setup(self, monkeypatch, tmp_path):
        kw = {"filter_keywords": self.keywords} if self.keywords else {}
        env = sp.setup_run(monkeypatch, tmp_path, [sp.site(self.sid, self.base, **kw)])
        env["site"], env["world"] = self, {"cards": ok(1, 2, 3), "missing": 0}
        self.install(monkeypatch, env["world"], self)
        return env


def declared_of(world, site):
    return site.fillers + len(world["cards"]) + world["missing"]


def page1_of(world, site):
    """2頁の一覧の1頁目。world["page1"] があれば差し替える（重複の試験）。"""
    return world.get("page1") or out(*range(101, 101 + site.fillers))


def run(env, cards, missing=0, **world):
    env["world"].update(cards=list(cards), missing=missing, **world)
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
    """件数どおりの初回（完了）。物件1・2・3が保存され、検出日を過去にしておく。"""
    row = run(env, ok(1, 2, 3))
    assert row["state"] == fs.DONE and set(records(env, "keys")) == urls(env, 1, 2, 3)
    age(env)


def assert_short(row, n, m):
    """M1・M4: 不足の終端は上限・範囲制限。行の reason と備考は N・M 入りの文で始まる。"""
    prefix = short_reason(n, m)
    assert row["state"] == fs.LIMITED
    assert row["reason"].startswith(prefix) and row["note"].startswith(prefix), (row["reason"], row["note"])
    assert "続きあり" not in row["reason"] + row["note"]
    assert row["declared"] == n                                                     # C6


def assert_held(env, kept, unseen):
    """M1・C3: 保存はするが消滅にしない。見えない物件は unseen、検出日は元のまま。"""
    assert records(env, "archive") == {} and env["gone"] == []
    assert set(records(env, "keys")) == urls(env, *kept)
    assert set(records(env, "unseen")) == urls(env, *unseen)
    assert {r["first_seen"] for name in ("keys", "unseen") for r in records(env, name).values()} == {OLD_SEEN}
    assert (env["row"]["added_cnt"], env["rc"]) == (0, 0)


def assert_vanished(env, kept, lost):
    """M6・C4: 件数どおり取れた回で初めて消滅。戻った物件は元の検出日で新着に数えない。"""
    gone = records(env, "archive")
    assert set(gone) == urls(env, *lost)
    assert {(r["first_seen"], r["removed_on"]) for r in gone.values()} == {(OLD_SEEN, date.today().isoformat())}
    assert {a["url"] for _, a, _, _ in env["gone"]} == urls(env, *lost)
    assert set(records(env, "keys")) == urls(env, *kept) and records(env, "unseen") == {}
    assert {r["first_seen"] for r in records(env, "keys").values()} <= {OLD_SEEN}
    assert (env["row"]["added_cnt"], env["rc"]) == (0, 0)


# ---------------------------------------------------------------- 合成の頁を公開関数へ渡すサイト
def single_site():
    """fs.single の1頁の一覧。頁送りがあり、不足が1頁分未満＝手順6の終端。"""
    def install(monkeypatch, world, site):
        def adapter(*a):
            if world.get("zero"):
                page = fs.Page(declared=0)
            else:
                page = mkpage(world["cards"], declared=declared_of(world, site), pager=True,
                              next_url=LIST + "?page=2" if world.get("stop") == "next" else None)
            return fs.single(page, fs.Source("t", page_size=30, has_declared=True))

        monkeypatch.setattr(watch, "get_adapter", lambda sid: adapter)
        monkeypatch.setattr(watch, "fetch", lambda url, s: (200, "1"))

    return Site("x_t", LIST, item_url, install)


def walk_site():
    """fs.walk の2頁の一覧。1頁目は埋め草10枚（1頁10件）、指定のカードは2頁目。"""
    def install(monkeypatch, world, site):
        def adapter(html, url, keywords, filters, session):
            def read(text, page_url):
                k = int(text)
                by_page = world.get("declared_by_page")
                return mkpage(page1_of(world, site) if k == 1 else world["cards"],
                              declared=by_page[k - 1] if by_page else declared_of(world, site),
                              pager=True, last_page=2, next_url=LIST + "?page=2" if k == 1 else None)

            cap = 1 if world.get("stop") == "cap" else 10
            return watch._walk(html, url, session, read, fs.Source("t", cap=cap, page_size=10, has_declared=True))

        def fetch(url, session):
            if world.get("stop") == "robots" and sp.page_no(url) == 2:
                raise fs.RobotsDenied(url)
            return 200, str(sp.page_no(url))

        monkeypatch.setattr(watch, "get_adapter", lambda sid: adapter)
        monkeypatch.setattr(watch, "fetch", fetch)

    return Site("x_t", LIST, item_url, install, fillers=10)


# ---------------------------------------------------------------- 実在アダプタ（合成HTML）
def _real_site(sid, base, url_of_item, page_html, fillers, keywords):
    """page_html(頁番号, world, site) で実在アダプタに読ませる（get_adapter は差し替えない）。"""
    def install(monkeypatch, world, site):
        if sid.startswith("lifull"):
            monkeypatch.setitem(pacing.POLICIES["homes.co.jp"], "max_pages", 10)

        def fetch(url, session):
            if sid.startswith("lifull"):
                pacing.POLICIES["homes.co.jp"]["max_pages"] = 1 if world.get("stop") == "cap" else 10
            return 200, page_html(sp.page_no(url), world, site)

        monkeypatch.setattr(watch, "fetch", fetch)
        monkeypatch.setattr(watch, "robots_allowed",
                            lambda url, s: not (world.get("stop") == "robots" and sp.page_no(url) == 2))

    return Site(sid, base, url_of_item, install, fillers, keywords)


def lifull_site():
    """実在の parse_lifull（pacing.step / pacing.denied）の2頁の一覧。1頁30件。"""
    base = "https://www.homes.co.jp/kodate/chuko/shizuoka/numazu-city/list/"

    def card(n, kind):
        name = {OK: f"沼津市大岡{n}", BAD: "", OUT: f"熱海市架空{n}"}[kind]
        return (f'<div class="mod-mergeBuilding--sale"><span class="bukkenName">{name}</span>'
                f'<a href="/kodate/b-{n}/">詳細</a><table><tr><th>価格</th><th>土地面積</th></tr>'
                f'<tr><td>1,000万円</td><td>100.00m2</td></tr></table></div>')

    def html(k, world, site):
        cards = "".join(card(*c) for c in (page1_of(world, site) if k == 1 else world["cards"]))
        head = f'<link rel="next" href="{base}?page=2">' if k == 1 else ""
        pager = ('<ul><li class="selected"><span>1</span></li><li><a data-page="2">2</a></li></ul>' if k == 1 else
                 '<ul><li><a data-page="1">1</a></li><li class="selected"><a data-page="2">2</a></li></ul>')
        return sp.doc(f'<p class="resultNum">{declared_of(world, site)}件</p>{cards}{pager}', head=head)

    return _real_site("lifull_chuko_t", base, lambda n: f"https://www.homes.co.jp/kodate/b-{n}/",
                      html, 30, ["沼津"])


def u2_site():
    """実在の parse_u2（walk）。1頁30件。"""
    base = sp.SITES["u2"]["base"]

    def card(n, kind):
        address = {OK: f"沼津市 大岡{n}", BAD: "", OUT: f"熱海市 架空{n}"}[kind]
        address = f'<p class="result-list__address">{address}</p>' if address else ""
        return (f'<li class="result-list__panel">{address}<p class="result-list__price">1,000 万円</p>'
                f'<a href="/bkndetail/{n}/room{n}/">詳細</a></li>')

    def html(k, world, site):
        if world.get("zero"):
            return sp.doc('<p class="result__cnt">0件</p><p>該当物件は0件でした</p>')
        cards = "".join(card(*c) for c in (page1_of(world, site) if k == 1 else world["cards"]))
        head = f'<link rel="next" href="{base}?pg=2">' if k == 1 else f'<link rel="prev" href="{base}">'
        return sp.doc(f'<p class="result__cnt">{declared_of(world, site)}件</p><ul>{cards}</ul><div class="md-pager">'
                      f'<ol class="md-pager__list"><li>1</li><li>2</li></ol></div>', head=head)

    return _real_site("u2_t", base, lambda n: f"https://www.u2japan-mishima-k.com/bkndetail/{n}/room{n}/",
                      html, 30, ["沼津"])


def kodate_site():
    """実在の parse_kodate_result（walk）。1頁30件。"""
    def card(n, kind):
        extra = {OK: {}, BAD: {"cell1": ""}, OUT: {"address": f"熱海市架空{n}"}}[kind]
        return kd.card(n, **extra)

    def html(k, world, site):
        cards = [card(*c) for c in (page1_of(world, site) if k == 1 else world["cards"])]
        return kd.html_page(cards, declared=declared_of(world, site), pager_html=kd.pager(k, 2))

    return _real_site("kodate_result_t", kd.BASE, lambda n: f"{kd.HOST}/kodate/detail-T{n:04d}/",
                      html, 30, ["伊豆の国"])


SITES = {"single": single_site, "walk": walk_site, "lifull": lifull_site,
         "実-u2": u2_site, "実-kodate_result": kodate_site}
PAGED = ["walk", "lifull", "実-u2", "実-kodate_result"]


# ================================================================ 1. 不足の終端: 保持して、次の件数どおりの回で確定
# M1・M6・C3・C4・RV02: 不足の回は何回続いても消滅にせず unseen。件数どおりの回で戻りは元の検出日、無い物は初めて消滅
@pytest.mark.parametrize("name", SITES)
def test_shortfall_keeps_then_settles_on_complete_run(monkeypatch, tmp_path, name):
    env = SITES[name]().setup(monkeypatch, tmp_path)
    first_run(env)
    m = env["site"].fillers + 1
    for missing in (1, 2, 1):
        row = run(env, ok(1), missing)
        assert_short(row, m + missing, m)
        assert "読めない" not in row["reason"] + row["note"]
        assert_held(env, kept=(1,), unseen=(2, 3))
    assert run(env, ok(1, 2))["state"] == fs.DONE
    assert_vanished(env, kept=(1, 2), lost=(3,))


# M3: 宣言件数ちょうど、及び宣言より多く取れた回は、今までどおり完了で消滅にする
@pytest.mark.parametrize("missing", [0, -1], ids=["一致", "宣言より多い"])
@pytest.mark.parametrize("name", SITES)
def test_count_reached_is_done_and_vanishes(monkeypatch, tmp_path, name, missing):
    env = SITES[name]().setup(monkeypatch, tmp_path)
    first_run(env)
    assert run(env, ok(1), missing)["state"] == fs.DONE
    assert_vanished(env, kept=(1,), lost=(2, 3))


# ================================================================ 2. 読めないカードとの理由の区別
# M4・RV02: 不足と読めないカードの両方がある時は、件数の理由で始め、読めないカードの事も残す
@pytest.mark.parametrize("name", SITES)
def test_shortfall_with_unreadable_names_both(monkeypatch, tmp_path, name):
    env = SITES[name]().setup(monkeypatch, tmp_path)
    first_run(env)
    m = env["site"].fillers + 2
    row = run(env, ok(1) + [(2, BAD)], 1)
    assert_short(row, m + 1, m)                                     # M2: 読めないカードも数える
    prefix = short_reason(m + 1, m)
    assert "読めない" in row["reason"][len(prefix):] and "読めないカード1件" in row["note"][len(prefix):]
    assert_held(env, kept=(1,), unseen=(2, 3))
    assert run(env, ok(1, 2))["state"] == fs.DONE
    assert_vanished(env, kept=(1, 2), lost=(3,))


# M3・M4・K5: 件数は合っていて読めないカードだけの時の文は今のまま（件数の文にしない）
@pytest.mark.parametrize("name", SITES)
def test_unreadable_only_keeps_its_reason(monkeypatch, tmp_path, name):
    env = SITES[name]().setup(monkeypatch, tmp_path)
    first_run(env)
    row = run(env, ok(1) + [(2, BAD)])
    assert row["state"] == fs.LIMITED
    assert row["reason"].startswith(K5) and row["note"].startswith(K5) and "読めないカード1件" in row["note"]
    assert "宣言" not in row["reason"] + row["note"]
    assert_held(env, kept=(1,), unseen=(2, 3))


# ================================================================ 3. 対象外だけ・正常0
# M1: 全カードが対象外でも、宣言件数に足りなければ対象0件にせず、前回分を消滅にしない。件数どおりの回で確定
@pytest.mark.parametrize("name", SITES)
def test_out_of_scope_shortfall_is_limited_until_complete(monkeypatch, tmp_path, name):
    env = SITES[name]().setup(monkeypatch, tmp_path)
    first_run(env)
    m = env["site"].fillers + 3
    row = run(env, out(1, 2, 3), 1)
    assert_short(row, m + 1, m)
    assert_held(env, kept=(), unseen=(1, 2, 3))
    assert run(env, out(1, 2, 3))["state"] == fs.OUT_OF_SCOPE
    assert_vanished(env, kept=(), lost=(1, 2, 3))


# M3: 全カードが対象外で件数どおりなら、今までどおり対象0件で消滅にする
@pytest.mark.parametrize("name", SITES)
def test_out_of_scope_with_full_count_still_vanishes(monkeypatch, tmp_path, name):
    env = SITES[name]().setup(monkeypatch, tmp_path)
    first_run(env)
    assert run(env, out(1, 2, 3))["state"] == fs.OUT_OF_SCOPE
    assert_vanished(env, kept=(), lost=(1, 2, 3))


# M3: 正常0は今のまま
@pytest.mark.parametrize("name", ["single", "実-u2"])
def test_zero_is_unchanged(monkeypatch, tmp_path, name):
    env = SITES[name]().setup(monkeypatch, tmp_path)
    first_run(env)
    assert run(env, [], zero=True)["state"] == fs.ZERO
    assert_vanished(env, kept=(), lost=(1, 2, 3))


# ================================================================ 4. 数え方（M2）
# M2: 同じ頁の重複は枚数どおり。物件でも対象外でも、枚数が宣言に届けば完了、届かなければ M は枚数
@pytest.mark.parametrize("cards", [ok(1, 1, 2), ok(1) + out(2, 2)], ids=["物件の重複", "対象外の重複"])
@pytest.mark.parametrize("name", SITES)
def test_duplicates_on_one_page_count_as_shown(monkeypatch, tmp_path, name, cards):
    env = SITES[name]().setup(monkeypatch, tmp_path)
    first_run(env)
    m = env["site"].fillers + 3
    row = run(env, cards, 1)
    assert_short(row, m + 1, m)
    assert records(env, "archive") == {}
    row = run(env, cards)
    assert (row["state"], env["rc"]) == (fs.DONE, 0)
    assert urls(env, 3) <= set(records(env, "archive")) and records(env, "unseen") == {}


# M2: 頁をまたいだ重複は1枚。1頁目に同じ頁の重複も置き、「重複を全部除く」「全部数える」の両方と区別する
@pytest.mark.parametrize("missing", [0, -1], ids=["またぎ重複ぶん不足", "またぎ重複を除いて一致"])
@pytest.mark.parametrize("name", PAGED)
def test_duplicates_across_pages_count_once(monkeypatch, tmp_path, name, missing):
    env = SITES[name]().setup(monkeypatch, tmp_path)
    first_run(env)
    size = env["site"].fillers
    page1 = out(*range(101, 100 + size), 99 + size)                  # size 枚。最後の1枚は同じ頁の重複
    cards = ok(1) + out(101)                                          # 101 は1頁目にもある
    m = size + 1                                                      # 1頁目 size 枚 + 物件1
    row = run(env, cards, missing, page1=page1)
    if missing == 0:
        assert_short(row, m + 1, m)
        assert_held(env, kept=(1,), unseen=(2, 3))
    else:
        assert row["state"] == fs.DONE
        assert_vanished(env, kept=(1,), lost=(2, 3))


# M2: 宣言件数は頁の中で一番大きい値で比べる
@pytest.mark.parametrize("by_page", [(14, 13), (13, 14)], ids=["1頁目が大きい", "2頁目が大きい"])
def test_largest_declared_is_compared(monkeypatch, tmp_path, by_page):
    env = walk_site().setup(monkeypatch, tmp_path)
    first_run(env)
    row = run(env, ok(1, 2, 4), declared_by_page=by_page)            # M = 10 + 3
    assert_short(row, 14, 13)
    assert records(env, "archive") == {} and set(records(env, "unseen")) == urls(env, 3)


# M5: 実在の頁送りアダプタ全部で、1件の不足は上限・範囲制限、件数どおりは完了
ADAPTERS = [("suumo", 20), ("u2", 30), ("resort_bukken", 24), ("tokaiyajima", 10), ("sest", 20),
            ("chintai_net", 25), ("athouse", 5)]


@pytest.mark.parametrize("missing,state", [(1, fs.LIMITED), (0, fs.DONE)], ids=["不足", "一致"])
@pytest.mark.parametrize("key,size", ADAPTERS, ids=[k for k, _ in ADAPTERS])
def test_real_walk_adapters(monkeypatch, key, size, missing, state):
    declared = size + 2 + missing
    one = sp.listing(key, 1, total=2, declared=declared, per_page=size)
    two = sp.listing(key, 2, total=2, declared=declared, per_page=size, ids=[size + 1, size + 2])
    monkeypatch.setattr(watch, "fetch", sp.Web({2: (200, two)}).fetch)
    cfg = sp.SITES[key]
    got = getattr(watch, cfg["fn"])(one, cfg["base"], [], sp.FILTERS, object())
    assert (got.state, got.declared, len(got)) == (state, declared, size + 2)
    assert (fs.saves(got.state), fs.vanishes(got.state)) == (True, state == fs.DONE)


# ================================================================ 5. 表示と終了値
# M4・C6: 件数の理由は SOURCES.md と画面にも出る
@pytest.mark.parametrize("name", ["single", "lifull"])
def test_shortfall_reason_is_shown_in_sources_and_page(monkeypatch, tmp_path, name):
    env = SITES[name]().setup(monkeypatch, tmp_path)
    first_run(env)
    run(env, ok(1), 1)
    m = env["site"].fillers + 1
    md = (env["base"] / "SOURCES.md").read_text(encoding="utf-8")
    line = next(ln for ln in md.splitlines() if env["site"].base in ln)
    assert short_reason(m + 1, m) in line and fs.LIMITED in line and "続きあり" not in line
    assert short_reason(m + 1, m) in (env["rep"] / "index.html").read_text(encoding="utf-8")


# M3・C7: 終了値は変わらない。不足の回は失敗に数えない（他に失敗があれば 1）
@pytest.mark.parametrize("other,rc", [(None, 0), (fs.FAILED, 1), (fs.PARTIAL, 1)],
                         ids=["不足だけ", "失敗と併走", "部分と併走"])
def test_return_code_with_shortfall(monkeypatch, tmp_path, other, rc):
    def short(*a):
        return fs.single(mkpage(ok(1), declared=2, pager=True), fs.Source("t", page_size=30, has_declared=True))

    def broken(*a):
        raise fs.Incomplete(other, "R")

    adapters = {"a": short, **({"b": broken} if other else {})}
    env = sp.setup_run(monkeypatch, tmp_path, [sp.site(s, f"https://{s}.example/list/") for s in adapters])
    monkeypatch.setattr(watch, "get_adapter", lambda sid: adapters[sid])
    monkeypatch.setattr(watch, "fetch", lambda url, s: (200, "1"))
    assert watch.run(dry_run=False, only="") == rc
    assert {r["id"]: r["state"] for r in env["rows"]}["a"] == fs.LIMITED


# ================================================================ 6. 変わらない物
# M3: もともと上限・範囲制限になる終わり方は、不足していても状態も理由の文も今のまま
STOPPED = {
    "walk-cap": ("walk", "cap", CAP), "walk-robots": ("walk", "robots", DENIED),
    "lifull-cap": ("lifull", "cap", CAP), "lifull-denied": ("lifull", "robots", DENIED),
    "single-次頁あり": ("single", "next", CAP),
}


@pytest.mark.parametrize("case", STOPPED)
def test_cap_and_robots_are_unchanged(monkeypatch, tmp_path, case):
    name, stop, reason = STOPPED[case]
    env = SITES[name]().setup(monkeypatch, tmp_path)
    first_run(env)
    row = run(env, ok(1), 1, stop=stop)
    assert (row["state"], row["reason"]) == (fs.LIMITED, reason)
    assert row["note"].startswith(reason) and "宣言" not in row["note"]
    assert records(env, "archive") == {} and env["gone"] == [] and env["rc"] == 0


def _outcome_env(monkeypatch, tmp_path, outcome):
    """件数どおりの前回（物件1・2・3）を保存してから、アダプタを outcome（公開関数を呼ぶ）に差し替える。"""
    env = single_site().setup(monkeypatch, tmp_path)
    first_run(env)
    monkeypatch.setattr(watch, "get_adapter", lambda sid: outcome)
    return env


def _unchanged(env, state):
    before = files(env)
    env["rc"] = watch.run(dry_run=False, only="")
    (row,) = env["rows"]
    assert (row["state"], files(env), env["gone"], env["rc"]) == (state, before, [], 2), row["reason"]


def _gap(html, url, keywords, filters, session):
    """3頁の一覧で2頁目が欠けている（宣言30・10枚＋3枚＋10枚）。"""
    def read(text, page_url):
        k = int(text)
        start, size = {1: (101, 10), 2: (111, 3), 3: (121, 10)}[k]
        return mkpage(ok(*range(start, start + size)), declared=30, pager=True, last_page=3,
                      next_url=f"{LIST}?page={k + 1}" if k < 3 else None)

    return fs.walk(html, url, session, read, fs.Source("t", cap=10, page_size=10, has_declared=True),
                   fetch=lambda nxt, s: (200, str(sp.page_no(nxt))), sleep=lambda s: None, time_left=lambda: True)


# M3: 途中の頁の欠けは部分のまま（上限・範囲制限にしない＝保存しない）
def test_gap_in_the_middle_stays_partial(monkeypatch, tmp_path):
    _unchanged(_outcome_env(monkeypatch, tmp_path, _gap), fs.PARTIAL)


def _single(cards, source=None, **kw):
    src = source or fs.Source("t", page_size=30, has_declared=True)
    return lambda *a: fs.single(mkpage(cards, **kw), src)


def _listed(cards, declared):
    return lambda *a: fs.single_list("t", mkpage(cards, declared=declared),
                                     [prop(n) for n, k in cards if k == OK], counted=True)


def _fudosoken(*a):
    """実在の parse_fudosoken（1頁・件数表示あり・頁送りなし）。2件中1枚だけ載っている。"""
    card = ('<div class="article-object"><div class="cell1">沼津市大岡1</div>'
            '<div class="cell3"><span class="price num">500</span></div>'
            '<div class="cell5">-<br/>-<br/>400.00㎡</div><div class="cell6">売地</div>'
            '<a href="/sp-allbukken/detail-1/">詳細</a></div>')
    return watch.parse_fudosoken(sp.doc(f"<p>2件中 1〜1件を表示</p>{card}"),
                                 "https://fudosan.example.test/sp-allbukken/", ["沼津"], sp.FILTERS, object())


# M3・B6: 終端の根拠が無い不足・件数が読めない・物件0件で読めないカードは、失敗のまま（保存しない）
FAILING = {
    "頁送りなし": _single(ok(1), declared=2),
    "不足が1頁分以上": _single(ok(1), declared=31, pager=True),
    "件数が読めない": _single(ok(1), pager=True),
    "根拠未登録の不足": _single(ok(1), fs.Source("t", page_size=30, has_declared=True, verified=False),
                        declared=2, pager=True),
    "single_list-不足": _listed(ok(1), 2),
    "single_list-重複で枚数だけ一致": _listed(ok(1, 1), 2),
    "実-fudosoken-不足": _fudosoken,
    "物件0件で読めない": _single([(2, BAD)], declared=2, pager=True),
}


@pytest.mark.parametrize("case", FAILING)
def test_failures_stay_failures(monkeypatch, tmp_path, case):
    _unchanged(_outcome_env(monkeypatch, tmp_path, FAILING[case]), fs.FAILED)


# ================================================================ 7. 件数の単位が違うサイト（賃貸）
def lifull_rent_site():
    """実在の parse_lifull_rent。件数表示は部屋の数と単位が違う値を載せる。"""
    base = "https://www.homes.co.jp/chintai/shizuoka/numazu-city/list/"

    def card(n, kind):
        return ('<div class="mod-mergeBuilding--rent"><div class="moduleInner prg-building">'
                f'<span class="bukkenName">建物{n}</span><table><tr><th>所在地</th><td>静岡県沼津市大岡{n}</td></tr>'
                f'</table></div><table><tr class="prg-room" data-href="/chintai/room/b-{n}/">'
                '<td class="price">5万円</td><td class="layout">4LDK 80m²</td></tr></table></div>')

    def html(k, world, site):
        cards = "".join(card(*c) for c in world["cards"])
        return sp.doc(f'<p class="resultNum">99件</p>{cards}<ul><li class="selected"><span>1</span></li>'
                      '<li><a data-page="1">1</a></li></ul>')

    return _real_site("lifull_rent_t", base, lambda n: f"https://www.homes.co.jp/chintai/room/b-{n}/",
                      html, 0, ["沼津"])


def suumo_rent_site():
    """実在の parse_suumo_rent。件数表示はまとめる前の総数（F13）。"""
    cfg = sp.SITES["suumo_rent"]

    def html(k, world, site):
        cards = "".join(cfg["card"](n) for n, _ in world["cards"])
        return sp.doc(f'<div class="pagination_set-hit">99<span>件</span></div>{cards}')

    return _real_site("suumo_rent_t", cfg["base"], lambda n: f"https://suumo.jp/chintai/jnc_{n}/",
                      html, 0, ["沼津"])


# M3・RV02: 件数の単位が違うサイトは比べない。件数表示が大きくても完了で消滅にする
@pytest.mark.parametrize("make", [lifull_rent_site, suumo_rent_site], ids=["lifull賃貸", "suumo賃貸"])
def test_rent_sites_do_not_compare_the_count(monkeypatch, tmp_path, make):
    env = make().setup(monkeypatch, tmp_path)
    first_run(env)
    row = run(env, ok(1))
    assert (row["state"], env["rc"]) == (fs.DONE, 0)
    assert_vanished(env, kept=(1,), lost=(2, 3))
