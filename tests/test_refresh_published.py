# -*- coding: utf-8 -*-
"""判断待ちのドメインの掲載が、今の公開ページで公開済みかの守り。AW-20261226-HO06

根拠は docs/tasks/20261226_ho06_contract.md の W1・W2（T9-4 の裁定）。
前回分の一覧と消滅の欄の両方を、今の公開ページの DATA と消滅の欄の url と比べる。
"""
import json
import re

import pytest

from carryover_harness import zero
from refresh_harness import RefreshWorld, item, marked, ok, site

LOC = "静岡県三島市テスト町{}-1"


def _ok(*numbers):
    return ok(*[item(f"u-{n}", LOC.format(n), price=500 + n) for n in numbers])


@pytest.fixture
def make(tmp_path, monkeypatch):
    """甲社=選ぶ物。戊社=判断待ち。u-10 は直近の通常実行で消滅し、今の公開ページの消滅の欄にある。"""
    def _make(host="www.homes.co.jp", latest=None, **held):
        sites = [marked("s_a", "甲社"), site("s_u", "戊社", host=host, **held)]
        w = RefreshWorld(tmp_path, monkeypatch, sites)
        w.seed(behaviors={"s_a": ok(item("a-1", LOC.format(1))), "s_u": _ok(9, 10)})
        w.normal({"s_u": latest or _ok(9)})
        w.age("s_u", 2)
        return w
    return _make


def _url(w, n):
    return f"{next(s['url'] for s in w.sites if s['id'] == 's_u')}u-{n}"


def _edit(w, name, change):
    """今の公開ページの DATA か DISAPPEARED を書き換える。"""
    path = w.reports / "index.html"
    html = path.read_text(encoding="utf-8")
    found = re.search(rf"const {name}=(.*?);\n", html)
    rows = change(json.loads(found.group(1)))
    path.write_text(html[:found.start(1)] + json.dumps(rows, ensure_ascii=False) + html[found.end(1):],
                    encoding="utf-8")


def _remove(w, name, n):
    _edit(w, name, lambda rows: [r for r in rows if r["url"] != _url(w, n)])


def _change_saved(path, change):
    doc = json.loads(path.read_text(encoding="utf-8"))
    change(doc)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")


def _add_listing(w):
    def add(doc):
        old = next(iter(doc["keys"].values()))
        doc["keys"][_url(w, 99) + "|x"] = {**old, "url": _url(w, 99)}
    _change_saved(w.data / "s_u.json", add)


def _assert_stops_before_sending(w):
    before = w.tree()
    assert w.refresh("s_a", publish=True) == 2
    assert w.sent == []
    assert w.changed(before) == set()


def _assert_publishes(w):
    before = w.tree()
    assert w.refresh("s_a", publish=True) == 0
    assert "reports/index.html" in w.changed(before)


@pytest.mark.parametrize("host", ["www.homes.co.jp", "resort-estate.com", "sub.resort-estate.com"])
def test_w1_unpublished_listing_stops_before_any_request(make, host):
    """W1: 一覧の未公開分は、1本も送る前に止める。記録も公開ページも不変。"""
    w = make(host)
    _add_listing(w)
    _assert_stops_before_sending(w)


@pytest.mark.parametrize("host", ["www.homes.co.jp", "resort-estate.com"])
def test_w2_unpublished_disappeared_entry_stops_before_any_request(make, host):
    """W1・W2: 消滅の欄に載せる掲載が、公開ページのどちらにも無ければ止める。"""
    w = make(host)
    _remove(w, "DISAPPEARED", 10)
    _assert_stops_before_sending(w)


@pytest.mark.parametrize("latest", [None, zero()], ids=["一覧と消滅", "消滅だけ"])
def test_w2_missing_public_page_stops_when_something_would_be_shown(make, latest):
    """W1・W2: 載せる物（消滅の欄だけでも）があるのに公開ページが無ければ、送る前に止める。"""
    w = make(latest=latest)
    (w.reports / "index.html").unlink()
    _assert_stops_before_sending(w)


@pytest.mark.parametrize("latest", [None, zero()], ids=["一覧と消滅", "消滅だけ"])
def test_w2_entry_published_in_the_disappeared_section_passes(make, latest):
    """W2: 公開ページの消滅の欄に同じ url があれば公開済み。新しいページの消滅の欄にも載る。"""
    w = make(latest=latest)
    _assert_publishes(w)
    assert _url(w, 10) in [d["url"] for d in w.page().gone("戊社")]


def test_w2_disappeared_entry_published_as_a_listing_passes(make):
    """W2: 消滅の欄に載せる掲載が、公開ページでは物件の側にある → 公開済み。"""
    w = make()
    listed = w.page().items("戊社")[0]
    _remove(w, "DISAPPEARED", 10)
    _edit(w, "DATA", lambda rows: rows + [{**listed, "url": _url(w, 10)}])
    _assert_publishes(w)


def test_w2_listing_published_in_the_disappeared_section_passes(make):
    """W2: 一覧に載せる掲載が、公開ページでは消滅の欄にある → 公開済み。"""
    w = make()
    gone = w.page().gone("戊社")[0]
    _remove(w, "DATA", 9)
    _edit(w, "DISAPPEARED", lambda rows: rows + [{**gone, "url": _url(w, 9)}])
    _assert_publishes(w)


def test_w2_entry_outside_the_disappeared_window_is_not_counted(make):
    """W2: 8日前の消滅は消滅の欄に載らないので、公開ページに無くても止めない。"""
    w = make()

    def age_out(doc):
        for entry in doc.values():
            entry["removed_on"] = w.days_ago(8)
    _change_saved(w.archive / "s_u.json", age_out)
    _remove(w, "DISAPPEARED", 10)
    _assert_publishes(w)
    assert w.page().gone("戊社") == []


@pytest.mark.parametrize("why", ["8日前の保存", "hold", "前回robots不可"])
def test_w2_no_public_page_is_fine_when_nothing_would_be_shown(make, why):
    """W2: 判断待ちのドメインの載せる物が1件も無ければ、公開ページが無くても止めない。"""
    w = make(republish="hold") if why == "hold" else make()
    if why == "8日前の保存":
        _change_saved(w.data / "s_u.json", lambda doc: doc.update(fetched_at=f"{w.days_ago(8)}T07:00:00"))
    elif why == "前回robots不可":
        w.write_sources({"s_u": {"最終HTTP": "robots制限"}})
    (w.reports / "index.html").unlink()
    _assert_publishes(w)
    assert w.page().items("戊社") == [] and w.page().gone("戊社") == []


def test_w2_no_public_page_is_fine_without_any_undecided_site(tmp_path, monkeypatch):
    """W2: 判断待ちのサイトが無ければ、公開ページが無くても T9-4 では止めない。"""
    w = RefreshWorld(tmp_path, monkeypatch, [marked("s_a", "甲社"), site("s_b", "乙社")])
    w.seed(behaviors={"s_a": ok(item("a-1", LOC.format(1))), "s_b": ok(item("b-1", LOC.format(2)))})
    (w.reports / "index.html").unlink()
    _assert_publishes(w)
