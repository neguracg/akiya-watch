# -*- coding: utf-8 -*-
"""契約O: 同じ掲載だと確かめられた時だけ、検出日と旧い key（aliases）を引き継ぐ。

# @owns 掲載の引き継ぎ（検出日・aliases・新着・消滅・unseen）を run() の入口から確かめる独立試験

正本: docs/tasks/20261225_r13_contract.md の O、設計の Q1・QA1・QA2。
「前回の保存」は同じ入口の run() で作り、検出日だけを過去にする。合成ページ。通信しない。
詳細IDの関数を merge へ渡す引数は契約が名前を決めていないので、run() の外から見える結果で確かめる。
"""
import json
from datetime import date

import pytest

import carryover
import fetchstate as fs
import history
import pacing
import synth_pages as sp
import watch

TOCHI = "https://suumo.jp/tochi/shizuoka/sc_numazu/"
CHUKO = "https://suumo.jp/chukoikkodate/shizuoka/sc_numazu/"
RENT = "https://suumo.jp/chintai/shizuoka/sc_numazu/"
SEST = "https://buy.s-est.co.jp/area/numazushi/land/"
OLD, OLDER = "2024-01-05", "2023-11-20"


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    pacing._RESUME.clear()
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    monkeypatch.setattr(watch, "_MACHI_NAMES", watch._MACHI_NAMES)
    monkeypatch.setattr(watch, "robots_allowed", lambda url, session: True)
    yield
    pacing._RESUME.clear()


# ------------------------------------------------------------------ 合成ページ
def ad(title, href="/tochi/shizuoka/nc_1/", loc="静岡県沼津市大岡1", land="200m2", price="1000万円"):
    return {"title": title, "href": href, "loc": loc, "land": land, "price": price}


def _dl(label, value):
    return f"<dl><dt>{label}</dt><dd>{value}</dd></dl>" if value else ""


def suumo_page(ads, more=False):
    cards = "".join(
        f'<div class="property_unit"><h2 class="property_unit-title"><a href="{a["href"]}">{a["title"]}</a></h2>'
        f'<div class="dottable-line">{_dl("販売価格", a["price"])}{_dl("土地面積", a["land"])}'
        f'{_dl("所在地", a["loc"])}</div></div>' for a in ads)
    total = len({a["href"] for a in ads}) + (1 if more else 0)
    nxt = '<div class="pagination_set-nav"><a href="?page=2">次へ</a></div>' if more else ""
    return sp.doc(f'<div class="pagination_set-hit">{total}<span>件</span></div>{cards}{nxt}')


def rent_page(ads):
    cards = "".join(
        f'<div class="cassetteitem"><div class="cassetteitem_content-title">{a["title"]}</div>'
        f'<div class="cassetteitem_detail-col1">{a["loc"]}</div><table class="cassetteitem_other"><tbody><tr><td>'
        f'<span class="cassetteitem_price--rent">8万円</span><span class="cassetteitem_menseki">50m2</span>'
        f'<a class="cassetteitem_other-linktext" href="{a["href"]}">詳細を見る</a></td></tr></tbody></table></div>'
        for a in ads)
    return sp.doc(cards)


def sest_page(ads):
    pair = lambda t, v: f'<div class="details__item"><div class="title">{t}</div><div class="text">{v}</div></div>'
    cards = "".join(
        f'<article class="buy-results__item"><h2><a href="{a["href"]}">{a["title"]}</a></h2>{pair("価格", a["price"])}'
        f'{pair("所在地", a["loc"])}{pair("土地面積", a["land"])}</article>' for a in ads)
    return sp.doc(f'<div class="buy-results__pager"><p>{len(ads)}件</p></div>{cards}')


# ------------------------------------------------------------------ run() を続けて回す
class Site:
    def __init__(self, monkeypatch, tmp_path, sid="suumo_t", url=TOCHI, render=suumo_page):
        self.mp, self.sid, self.url, self.render = monkeypatch, sid, url, render
        self.env = sp.setup_run(monkeypatch, tmp_path, [sp.site(sid, url)])
        self.path = self.env["snap"] / f"{sid}.json"

    def _run(self, fetch):
        self.mp.setattr(watch, "fetch", fetch)
        watch.run(dry_run=False, only="")
        self.row = self.env["rows"][0]
        return self.row

    def done(self, *ads):
        row = self._run(lambda url, s: (200, self.render(list(ads))))
        assert row["state"] == fs.DONE, row["reason"]
        return row

    def _two_pages(self, ads, second, state):
        def fetch(url, session):
            if "page=2" not in url:
                return 200, suumo_page(list(ads), more=True)
            if isinstance(second, BaseException):
                raise second
            return second

        row = self._run(fetch)
        assert row["state"] == state, row["reason"]
        return row

    def limited(self, *ads):
        return self._two_pages(ads, fs.RobotsDenied(self.url + "?page=2"), fs.LIMITED)

    def partial(self, *ads):
        return self._two_pages(ads, (500, ""), fs.PARTIAL)

    def failed(self):
        row = self._run(lambda url, s: (500, "x"))
        assert row["state"] == fs.FAILED, row["reason"]
        return row

    def key(self, a):
        return watch.normalize_url(a["href"], self.url) + "|" + a["title"]

    def snap(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def saved(self, a):
        return self.snap()["keys"][self.key(a)]

    def archive(self):
        path = self.env["arch"] / f"{self.sid}.json"
        return set(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else set()

    def age(self, a, day=OLD):
        data = self.snap()
        data["keys"][self.key(a)]["first_seen"] = day
        self.path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def seeded(self, *ads, day=OLD):
        self.done(*ads)
        for a in ads:
            self.age(a, day)
        return self

    def prop(self, a):
        return next(p for p in self.row["props"] if p["key"] == self.key(a))

    def carried(self, a, old, first=OLD):
        """a が old（古い順）の続きとして扱われた。"""
        rec, p, keys = self.saved(a), self.prop(a), [self.key(o) for o in old]
        assert (rec["first_seen"], p["first_seen"]) == (first, first)
        assert (rec.get("aliases"), p.get("aliases")) == (keys, keys)
        assert not set(keys) & (set(self.snap()["keys"]) | set(self.snap().get("unseen", {})) | self.archive())

    def brand_new(self, a):
        rec, p = self.saved(a), self.prop(a)
        today = date.today().isoformat()
        assert (rec["first_seen"], p["first_seen"]) == (today, today)
        assert not rec.get("aliases") and not p.get("aliases")


def urls(row):
    return sorted(p["url"] for p in row["added_items"])


A, B, C = ad("陽当たりの良い土地"), ad("値下げしました"), ad("駅に近い区画")
X = ad("別の土地", href="/tochi/shizuoka/nc_9/", loc="静岡県沼津市西浦", land="300m2")


# ------------------------------------------------------------------ O1〜O3 引き継ぐ
# O2・O3・QA1: 同じ詳細ID・市町・所在地・面積・土地か家かなら、見出し・価格・空白が変わっても引き継ぐ
@pytest.mark.parametrize("url,before,after", [
    (TOCHI, {}, {}),
    (TOCHI, {}, {"price": "800万円"}),
    (TOCHI, {}, {"loc": "静岡県 沼津市　大岡1"}),
    (CHUKO, {}, {"title": "空き家バンク掲載の家"}),
], ids=["見出しだけ", "価格も変わる", "所在地の空白差", "中古戸建から空き家"])
def test_same_listing_keeps_first_seen_and_old_key(monkeypatch, tmp_path, url, before, after):
    site = Site(monkeypatch, tmp_path, url=url)
    old, new = {**A, **before}, {**B, **after}
    row = site.seeded(old).done(new)
    assert (row["added_cnt"], row["added_items"], site.env["gone"]) == (0, [], [])
    assert list(site.snap()["keys"]) == [site.key(new)]
    site.carried(new, [old])


# O2(a): 見出しが同時に変わっても、順番でなく詳細IDどうしで引き継ぐ
def test_two_listings_each_follow_their_own_id(monkeypatch, tmp_path):
    a1, a2 = ad("一号地", href="/tochi/shizuoka/nc_1/"), ad("二号地", href="/tochi/shizuoka/nc_2/")
    b1, b2 = {**a1, "title": "一号地 値下げ"}, {**a2, "title": "二号地 値下げ"}
    site = Site(monkeypatch, tmp_path)
    site.done(a1, a2)
    site.age(a1, OLD)
    site.age(a2, OLDER)
    assert site.done(b2, b1)["added_cnt"] == 0
    site.carried(b1, [a1], OLD)
    site.carried(b2, [a2], OLDER)


# O3・O4: A→B→C と変われば aliases は [A, B]。見出しが変わらない回も持ち続ける
def test_aliases_accumulate_oldest_first(monkeypatch, tmp_path):
    site = Site(monkeypatch, tmp_path).seeded(A)
    site.done(B)
    site.carried(B, [A])
    assert site.done(C)["added_cnt"] == 0
    site.carried(C, [A, B])
    assert site.done(C)["added_cnt"] == 0
    site.carried(C, [A, B])
    assert site.env["gone"] == []


# O3・O4: B→A と戻れば、Aの aliases は [B]（自分の key は入れない・重複させない）
def test_going_back_does_not_list_own_key(monkeypatch, tmp_path):
    site = Site(monkeypatch, tmp_path).seeded(A)
    site.done(B)
    assert site.done(A)["added_cnt"] == 0
    site.carried(A, [B])
    site.done(B)
    site.carried(B, [A])


# O4: 引き継いだ後に unseen へ移り、戻った掲載も aliases を持ち続ける
def test_aliases_survive_unseen_round_trip(monkeypatch, tmp_path):
    site = Site(monkeypatch, tmp_path).seeded(A, X)
    site.done(B, X)
    site.limited(X)
    assert site.key(B) in site.snap()["unseen"]
    assert site.done(B, X)["added_cnt"] == 0
    site.carried(B, [A])


# O6: 上限・範囲制限の回も同じ規則で引き継ぎ、旧い key を unseen に残さない
def test_limited_run_also_carries_over(monkeypatch, tmp_path):
    site = Site(monkeypatch, tmp_path).seeded(A)
    assert site.limited(B)["added_cnt"] == 0
    site.carried(B, [A])
    assert not site.snap().get("unseen")


# O6・QA2: 失敗・部分の回は保存を変えず、次に保存する回が最後に保存した記録と比べる
def test_compares_with_last_saved_record_across_failures(monkeypatch, tmp_path):
    site = Site(monkeypatch, tmp_path).seeded(A)
    before = site.path.read_bytes()
    site.failed()
    site.partial(B)
    assert site.path.read_bytes() == before
    assert site.done(B)["added_cnt"] == 0 and site.env["gone"] == []
    site.carried(B, [A])


# ------------------------------------------------------------------ O2 引き継がない反例（QA2）
COMMON = "/tochi/shizuoka/sc_numazu/"
NUMAZU = {"title": "沼津市の区画"}       # 所在地が無くても市町だけは読める見出し
GIFU = {"loc": "静岡県掛川市大岡1"}      # 対象の市町に無い＝市町が欠ける


@pytest.mark.parametrize("url,previous,current", [
    (TOCHI, [A], [{**B, "href": "/tochi/shizuoka/nc_2/"}]),
    (TOCHI, [{**A, "href": COMMON}], [{**B, "href": COMMON}]),
    (TOCHI, [A], [B, C]),
    (TOCHI, [A, C], [B]),
    (TOCHI, [A], [{**B, "land": "155.2m2"}]),
    (TOCHI, [A], [{**B, "loc": "静岡県沼津市大岡2"}]),
    (TOCHI, [A], [{**B, "loc": "静岡県裾野市大岡1"}]),
    (TOCHI, [{**A, "land": ""}], [{**B, "land": ""}]),
    (TOCHI, [A], [{**B, "land": ""}]),
    (TOCHI, [{**A, **NUMAZU, "loc": ""}], [{**B, "title": "沼津市の売地", "loc": ""}]),
    (TOCHI, [{**A, **GIFU}], [{**B, **GIFU}]),
    (TOCHI, [A], [{**B, "title": "古家付きの土地"}]),
], ids=["詳細IDが違う", "一覧の共通URL", "今回の一覧に同じIDが2件", "前回の保存に同じIDが2件", "面積が違う", "所在地が違う",
        "市町が違う", "面積が両方欠け", "面積が今回欠け", "所在地が両方欠け", "市町が両方欠け", "土地から家"])
def test_not_the_same_listing(monkeypatch, tmp_path, url, previous, current):
    site = Site(monkeypatch, tmp_path, url=url).seeded(*previous)
    row = site.done(*current)
    assert row["added_cnt"] == len(current)
    for a in current:
        site.brand_new(a)
    assert site.archive() == {site.key(a) for a in previous}


# O1・QA2: 賃貸のURL（/jnc_…）と、登録の無い収集先（URLの形が同じでも）は引き継がない
@pytest.mark.parametrize("sid,url,render,href", [
    ("suumo_rent_t", RENT, rent_page, "/chintai/jnc_1/"),
    ("sest_t", SEST, sest_page, "/buy/nc_1/"),
], ids=["SUUMO賃貸", "登録の無い収集先"])
def test_unregistered_sources_do_not_carry(monkeypatch, tmp_path, sid, url, render, href):
    a, b = {**A, "href": href}, {**B, "href": href}
    site = Site(monkeypatch, tmp_path, sid=sid, url=url, render=render).seeded(a)
    assert site.done(b)["added_cnt"] == 1
    site.brand_new(b)
    assert site.archive() == {site.key(a)}


# O2: unseen にある記録は相手にしない（前回の keys に無い）
def test_unseen_record_is_not_matched(monkeypatch, tmp_path):
    site = Site(monkeypatch, tmp_path).seeded(A, X)
    site.limited(X)
    assert urls(site.done(B, X)) == [site.prop(B)["url"]]
    site.brand_new(B)
    assert site.archive() == {site.key(A)}


# O5: 消滅した記録とは突き合わせない。消えて戻った掲載は今と同じ（新着）
@pytest.mark.parametrize("back", [B, A], ids=["見出しを変えて戻る", "同じ見出しで戻る"])
def test_archived_record_is_not_matched(monkeypatch, tmp_path, back):
    site = Site(monkeypatch, tmp_path).seeded(A, X)
    site.done(X)
    assert site.archive() == {site.key(A)}
    assert site.done(back, X)["added_cnt"] == 1
    site.brand_new(back)


# ------------------------------------------------------------------ O1 history.merge（関数を渡さない）
# O1: 詳細IDの関数を渡さない merge は今と同じ動き（同じURLでも引き継がない）
def test_merge_without_detail_id_is_unchanged():
    url = "https://suumo.jp/tochi/shizuoka/nc_1/"
    record = {"first_seen": OLD, "last_seen": OLD, "location": "静岡県沼津市大岡1", "machi": "沼津市", "area_sqm": 200.0,
              "shubetsu": "更地", "price_man": 1000, "url": url, "text": "旧"}
    new = watch._make_record(url, "新", 1000, 200.0, False, "土地", sp.FILTERS, location="静岡県沼津市大岡1")
    archive = {}
    keys, unseen, added = history.merge({"keys": {url + "|旧": record}}, archive, [new], "2026-01-02", "名前", True)
    assert (list(keys), added, unseen) == ([url + "|新"], [new], {})
    assert new["first_seen"] == "2026-01-02" and set(archive) == {url + "|旧"} and not new.get("aliases")


# ------------------------------------------------------------------ O7 保存からの復元
# O7・O5: --rebuild（carryover.restore）でも aliases が物件に付く。無い古い保存は空。保存は書き直さない
def test_rebuild_restores_aliases_without_rewriting(monkeypatch, tmp_path):
    env = sp.setup_run(monkeypatch, tmp_path, [sp.site("suumo_t", TOCHI)])
    record = {"first_seen": OLD, "last_seen": OLD, "location": "静岡県沼津市大岡1", "price_man": 1000,
              "area_sqm": 200.0, "url": "https://suumo.jp/tochi/shizuoka/nc_1/", "text": "新", "verdict": "適合"}
    path = env["snap"] / "suumo_t.json"
    path.write_text(json.dumps({"keys": {"new": {**record, "aliases": ["a", "b"]}, "plain": record}},
                               ensure_ascii=False), encoding="utf-8")
    before = path.read_bytes()
    watch.rebuild()
    aliases = {p["key"]: p.get("aliases") or [] for p in env["rows"][0]["props"]}
    assert aliases == {"new": ["a", "b"], "plain": []} and path.read_bytes() == before
    assert carryover.restore(json.loads(before), {"id": "suumo_t"}, sp.FILTERS)[0]["aliases"] == ["a", "b"]
