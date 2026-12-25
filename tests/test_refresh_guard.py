# -*- coding: utf-8 -*-
"""対象を選んだ更新の、本番を書く直前の守り。AW-20261226-HO06

根拠は docs/tasks/20261226_ho06_contract.md の T9（受入 X6）。
守りごとに「壊すと reports/ が1バイトも変わらず終了値2」と「壊さなければ通る」を対にする。
行・前回分を壊す時だけ、今ある carryover.finish の戻り値を加工する（「前回分は carryover のまま」T5）。
"""
import json
import logging
import re

import pytest

import carryover
from refresh_harness import RefreshWorld, item, marked, ok, site

LOC = "静岡県三島市テスト町{}-1"


def _ok(sid, *numbers):
    return ok(*[item(f"{sid}-{n}", LOC.format(n), price=500 + n) for n in numbers])


@pytest.fixture
def make(tmp_path, monkeypatch):
    def _make(lifull_host="www.homes.co.jp", **held):
        sites = [marked("s_a", "甲社"), site("s_b", "乙社"), site("s_c", "丙社"), site("s_old", "古社"),
                 site("s_u", "戊社", host=lifull_host, **held)]
        w = RefreshWorld(tmp_path, monkeypatch, sites)
        w.seed(behaviors={"s_a": _ok("a", 1, 2), "s_b": _ok("b", 3, 4, 5), "s_c": _ok("c", 6, 7),
                          "s_old": _ok("old", 8), "s_u": _ok("u", 9, 10)})
        w.normal({"s_b": _ok("b", 3, 4)})          # 乙社の消滅の記録を作る
        for sid, n in {"s_b": 7, "s_old": 8, "s_u": 2}.items():
            w.age(sid, n)
        w.old_reports()
        return w
    return _make


def _assert_stops(w, before, rc):
    """T9: 終了値2。reports/ は増減も中身の変化も無い。SOURCES.md も不変。"""
    assert rc == 2
    changed = w.changed(before)
    assert not [n for n in changed if n.startswith("reports/")], changed
    assert "SOURCES.md" not in changed


def _publish(w, hook=None):
    behavior = _ok("a", 1, 2)
    if hook:
        behavior["during"] = hook
    before = w.tree()
    return before, w.refresh("s_a", publish=True, behaviors={"s_a": behavior})


def test_clean_publish_passes(make):
    """対照: 壊さなければ通る。"""
    w = make()
    before, rc = _publish(w)
    assert rc == 0
    assert "reports/index.html" in w.changed(before)


# ---------------------------------------------------------------- 守り2: 対象外の記録
def _append(path):
    path.write_bytes(path.read_bytes() + b"\n")


TAMPER = {
    "対象外のsnapshotが1バイト増える": lambda w: _append(w.data / "s_b.json"),
    "対象外のarchiveが1バイト増える": lambda w: _append(w.archive / "s_b.json"),
    "対象外のarchiveが消える": lambda w: (w.archive / "s_b.json").unlink(),
    "対象外のsnapshotが消える": lambda w: (w.data / "s_c.json").unlink(),
    "snapshotが増える": lambda w: (w.data / "s_zzz.json").write_text('{"keys": {}}', encoding="utf-8"),
    "archiveが増える": lambda w: (w.archive / "s_zzz.json").write_text("{}", encoding="utf-8"),
    "判断待ちの記録が変わる": lambda w: _append(w.data / "s_u.json"),
}


@pytest.mark.parametrize("name", list(TAMPER))
def test_unchosen_record_changed_during_the_run(make, name):
    """T9-2: 対象外の記録が始めと違う・増減がある → 書かない。"""
    w = make()
    before, rc = _publish(w, lambda: TAMPER[name](w))
    _assert_stops(w, before, rc)


def test_chosen_record_may_change(make):
    """T9-2 の対照: 選んだ物の記録は変わってよい。"""
    w = make()
    before, rc = _publish(w, lambda: _append(w.data / "s_a.json"))
    assert rc == 0


# ---------------------------------------------------------------- 守り1・3: 行と前回分
def _tamper_finish(monkeypatch, change):
    real, called = carryover.finish, []

    def finish(*args, **kwargs):
        rows, disappeared = real(*args, **kwargs)
        called.append(True)
        return change(list(rows)), disappeared

    monkeypatch.setattr(carryover, "finish", finish)
    return called


def _without(sid):
    return lambda rows: [r for r in rows if r["id"] != sid]


def _twice(sid):
    return lambda rows: rows + [r for r in rows if r["id"] == sid]


def _drop_props(sid, keep):
    def change(rows):
        for r in rows:
            if r["id"] == sid:
                assert len(r["props"]) > keep, "壊す前提の前回分が無い"
                r["props"] = r["props"][:keep]
                r["carried"] = keep
        return rows
    return change


BROKEN_ROWS = {
    "守り1_載らない対象外の行が無い": _without("s_old"),
    "守り1_前回分のある行が無い": _without("s_b"),
    "守り1_選んだ行が無い": _without("s_a"),
    "守り1_行が2つある": _twice("s_old"),
    "守り3_7日ちょうどの前回分が1件少ない": _drop_props("s_b", 1),
    "守り3_当日成功の前回分が全部無い": _drop_props("s_c", 0),
    "守り3_判断待ちの前回分が1件少ない": _drop_props("s_u", 1),
}


@pytest.mark.parametrize("name", list(BROKEN_ROWS))
def test_broken_rows_or_fewer_carried_listings(make, monkeypatch, name):
    """T9-1・T9-3: 行が全サイト1つずつでない・保存した件数が載らない → 書かない。"""
    w = make()
    called = _tamper_finish(monkeypatch, BROKEN_ROWS[name])
    before, rc = _publish(w)
    assert called, "前回分の表示 carryover.finish を通っていない"
    _assert_stops(w, before, rc)


def test_untouched_rows_pass_through_the_same_wrapper(make, monkeypatch):
    """T9-1・T9-3 の対照。"""
    w = make()
    called = _tamper_finish(monkeypatch, lambda rows: rows)
    before, rc = _publish(w)
    assert called and rc == 0


# ---------------------------------------------------------------- 守り4: 判断待ちのドメイン
HOSTS = ["www.homes.co.jp", "resort-estate.com", "sub.resort-estate.com"]


def _add_record(w, sid):
    """保存分に、今の公開ページに無い物件を1件足す。"""
    path = w.data / f"{sid}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    old = next(iter(doc["keys"].values()))
    url = old["url"] + "-unpublished"
    doc["keys"][url + "|x"] = {**old, "url": url}
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return url


def _saved_days_ago(w, sid, n):
    """すでに日付をずらした保存の、最終成功日を n 日前にする。"""
    path = w.data / f"{sid}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["fetched_at"] = f"{w.days_ago(n)}T07:00:00"
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")


def _edit_public(w, change):
    path = w.reports / "index.html"
    html = path.read_text(encoding="utf-8")
    found = re.search(r"const DATA=(.*?);\n", html)
    data = change(json.loads(found.group(1)))
    path.write_text(html[:found.start(1)] + json.dumps(data, ensure_ascii=False) + html[found.end(1):],
                    encoding="utf-8")


@pytest.mark.parametrize("host", HOSTS)
def test_undecided_listing_not_on_the_public_page(make, host):
    """T9-4: 判断待ちドメインの前回分に、今の公開ページに無い物件がある → 書かない（行も外さない）。"""
    w = make(host)
    _add_record(w, "s_u")
    before, rc = _publish(w)
    _assert_stops(w, before, rc)


@pytest.mark.parametrize("host", HOSTS)
def test_undecided_listings_all_on_the_public_page_pass(make, host):
    """T9-4 の対照: 全部ある時は止まらず、前回分も載る。"""
    w = make(host)
    before, rc = _publish(w)
    assert rc == 0
    assert len(w.page().items("戊社")) == 2


def _drop_one_url(w):
    urls = [d["url"] for d in w.page().items("戊社")]
    _edit_public(w, lambda data: [d for d in data if d["url"] != urls[0]])


PUBLIC_PAGE = {
    "公開ページから1件欠ける": _drop_one_url,
    "公開ページが無い": lambda w: (w.reports / "index.html").unlink(),
    "DATAが無い": lambda w: (w.reports / "index.html").write_text("<html></html>\n", encoding="utf-8"),
    "DATAが壊れている": lambda w: (w.reports / "index.html").write_text("const DATA=[{;\n", encoding="utf-8"),
    "文字が読めない": lambda w: (w.reports / "index.html").write_bytes(b"\xff\xfe\x81const DATA="),
}


@pytest.mark.parametrize("name", list(PUBLIC_PAGE))
def test_public_page_missing_unreadable_or_lacking_a_listing(make, name):
    """T9-4: 公開ページが無い・読めない・1件欠ける → 書かない。"""
    w = make()
    PUBLIC_PAGE[name](w)
    before, rc = _publish(w)
    _assert_stops(w, before, rc)


@pytest.mark.parametrize("case", ["判断待ちでないサイトの新しい物件", "判断待ちがhold", "判断待ちが8日前",
                                  "判断待ちが前回robots不可"])
def test_guard4_only_concerns_undecided_listings_that_would_be_shown(make, case):
    """T9-4 の範囲: ほかのドメインの新しい物件や、載らない判断待ちの記録では止めない。"""
    w = make(republish="hold") if case == "判断待ちがhold" else make()
    if case == "判断待ちでないサイトの新しい物件":
        _add_record(w, "s_c")
    else:
        _add_record(w, "s_u")
        if case == "判断待ちが8日前":
            _saved_days_ago(w, "s_u", 8)
        elif case == "判断待ちが前回robots不可":
            w.write_sources({"s_u": {"最終HTTP": "robots制限"}})
    before, rc = _publish(w)
    assert rc == 0
    assert not [d for d in w.page().items("戊社") if d["url"].endswith("-unpublished")]


# ---------------------------------------------------------------- 確認用は止めずに警告
def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


@pytest.mark.parametrize("guard", [1, 2, 3, 4, "4_公開ページが無い"])
def test_preview_does_not_stop_but_warns(make, monkeypatch, caplog, guard):
    """T9: 確認用の時は止めずに、本番なら止まる理由を警告ログに出す。"""
    w = make()
    caplog.set_level(logging.WARNING)
    caplog.clear()     # 準備の巡回の警告は比べる対象に入れない
    assert w.refresh("s_a", behaviors={"s_a": _ok("a", 1, 2)}) == 0
    clean = _warnings(caplog)
    caplog.clear()

    behavior = _ok("a", 1, 2)
    if guard == 1:
        _tamper_finish(monkeypatch, _without("s_old"))
    elif guard == 2:
        behavior["during"] = lambda: _append(w.data / "s_b.json")
    elif guard == 3:
        _tamper_finish(monkeypatch, _drop_props("s_b", 1))
    elif guard == 4:
        _add_record(w, "s_u")
    else:
        (w.reports / "index.html").unlink()
    before = w.tree()
    assert w.refresh("s_a", behaviors={"s_a": behavior}) == 0
    assert len(_warnings(caplog)) > len(clean), "本番なら止まる理由の警告が無い"
    assert {n for n in w.changed(before) if n.startswith("reports/")} <= {"reports/_preview.html"}
    assert (w.reports / "_preview.html").exists()
