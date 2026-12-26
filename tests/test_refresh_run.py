# -*- coding: utf-8 -*-
"""対象を選んだ更新の実行: 確認用と本番・送信先・対象外の扱い・終了値。AW-20261226-HO06

根拠は docs/tasks/20261226_ho06_contract.md の T1・T2・T5〜T7（受入 X1〜X5）。
期待値はこの契約からだけ決めている。通信はしない。
"""
from pathlib import Path

import pytest
import yaml

import fetchstate
import synth_pages as sp
import watch
from carryover_harness import failed, http, limited, md_forms, partial, raises, zero
from refresh_harness import (NEW_COLS, OLD_COLS, SHARED, Page, fresh, item, make, make_world, marked, ok,
                             robots_of, site, url_of)

# ---------------------------------------------------------------- T2・T6 確認用と本番・送信先
def test_preview_is_default_and_changes_only_the_preview_page(make):
    """T2: --refresh だけなら _preview.html だけ。選んだ物は取る。"""
    w = make_world(make)
    w.old_reports()
    before = w.tree()
    assert w.refresh("s_a", behaviors={"s_a": fresh(w)}) == 0
    assert w.changed(before) == {"reports/_preview.html"}
    assert set(w.sent) == {robots_of(SHARED), url_of(w, "s_a")}
    preview = w.page("_preview.html")
    assert url_of(w, "s_a", "s_a-new") in [d["url"] for d in preview.data]
    assert preview.items("乙社") and preview.items("丁社")


def test_publish_writes_chosen_records_and_public_pages_only(make):
    """T2・T6・X2: 選んだ記録と index・日付別html・csv。SOURCES.md と対象外の記録は不変。"""
    w = make_world(make)
    before = w.tree()
    assert w.refresh("s_a", publish=True, behaviors={"s_a": fresh(w)}) == 0
    changed = w.changed(before)
    data_changed = {n for n in changed if n.startswith("data/")}
    assert data_changed == {"data/snapshots/s_a.json", "data/archive/s_a.json"}
    assert "SOURCES.md" not in changed and "urls.yaml" not in changed
    keys = [v["url"] for v in w.saved_keys("s_a").values()]
    assert sorted(keys) == sorted([url_of(w, "s_a", "s_a-1"), url_of(w, "s_a", "s_a-new")])
    dated = [n for n in w.tree() if n.startswith("reports/2") and n.endswith((".html", ".csv"))]
    assert len(dated) == 2 and "reports/index.html" in changed
    index = (w.reports / "index.html").read_bytes()
    assert index == next(w.base / n for n in dated if n.endswith(".html")).read_bytes()
    assert url_of(w, "s_a", "s_a-new") in [d["url"] for d in w.page().data]
    assert url_of(w, "s_a", "s_a-new") in next(w.base / n for n in dated if n.endswith(".csv")).read_text(
        encoding="utf-8-sig")


@pytest.mark.parametrize("publish", [False, True], ids=["確認", "本番"])
def test_none_sends_nothing_and_shows_saved_records(make, publish):
    """T2・T3・X1: none は送信0・記録不変で、保存分を取得日つきで出す。"""
    w = make_world(make)
    before = w.tree()
    assert w.refresh("none", publish=publish) == 0
    assert w.sent == []
    changed = w.changed(before)
    assert not [n for n in changed if n.startswith("data/")] and "SOURCES.md" not in changed
    if not publish:
        assert changed == {"reports/_preview.html"}
    page = w.page("index.html" if publish else "_preview.html")
    assert {d["site"] for d in page.data} == {"甲社", "乙社", "丙社", "丁社"}
    assert {d["asof"] for d in page.items("甲社")} == {""}
    assert {d["asof"] for d in page.items("丙社")} <= md_forms(w.days_ago(3))


@pytest.mark.parametrize("spec, chosen", [("s_a", ["s_a"]), ("s_c", ["s_c"]),
                                          ("s_a,s_c", ["s_a", "s_c"]), ("ok", ["s_a", "s_c"])])
def test_only_chosen_urls_and_their_robots_are_requested(make, spec, chosen):
    """T5・T6・X2: 送信先は選んだサイトのURL・次頁と、同じドメインの robots.txt だけ。"""
    w = make_world(make)
    hosts = {"s_a": SHARED, "s_c": "s-c.example"}
    behaviors = {sid: {**fresh(w, sid), "next": [url_of(w, sid, "?page=2")]} for sid in chosen}
    before = w.tree()
    assert w.refresh(spec, publish=True, behaviors=behaviors) == 0
    wanted = {u for sid in chosen for u in (robots_of(hosts[sid]), url_of(w, sid), url_of(w, sid, "?page=2"))}
    assert set(w.sent) == wanted
    data_changed = {n for n in w.changed(before) if n.startswith("data/")}
    assert {Path(n).stem for n in data_changed} == set(chosen)


def test_run_accepts_chosen_and_publish(make):
    """T1: watch.run(chosen=…, publish=…)。chosen=None は通常実行。"""
    w = make_world(make)
    before = w.tree()
    w._start(None)
    assert watch.run(chosen="s_a") == 0
    assert w.changed(before) == {"reports/_preview.html"}
    w._start(None)
    assert watch.run(chosen="none", publish=True) == 0
    assert w.sent == [] and "reports/index.html" in w.changed(before)
    w._start({"s_a": ok(item("s_a-1"))})     # 件数を変えて SOURCES.md が必ず変わるようにする
    assert watch.run(chosen=None) == 0
    assert "SOURCES.md" in w.changed(before)


# ---------------------------------------------------------------- T5 対象外
def test_rows_of_unchosen_sites(make, monkeypatch):
    """T5: 対象外の行は未実行・今回の対象外・skipped。選んだ行と通常実行の行に skipped は無い。"""
    built, real = [], watch.build_html_report

    def capture(results, *args, **kwargs):     # ページに渡る行（skipped は書かれた物からは読めない）
        built.append([dict(r) for r in results])
        return real(results, *args, **kwargs)

    monkeypatch.setattr(watch, "build_html_report", capture)
    w = make_world(make)
    assert built and all("skipped" not in r for r in built[-1])      # 種まきは通常実行
    built.clear()
    assert w.refresh("s_a", publish=True) == 0
    assert built, "ページを作る build_html_report を通っていない"
    rows = {r["id"]: r for r in built[-1]}
    assert sorted(rows) == ["s_a", "s_b", "s_c", "s_d"]
    for sid in ("s_b", "s_c", "s_d"):
        assert (rows[sid]["state"], rows[sid]["reason"], rows[sid]["skipped"]) == ("未実行", "今回の対象外", True)
    assert not rows["s_a"].get("skipped")
    summary = w.page().summary
    assert summary["s_b"]["state"] == "未実行" and summary["s_b"]["reason"] == "今回の対象外"
    assert summary["s_a"]["state"] == fetchstate.DONE


def test_age_limit_and_hold_for_unchosen_sites(make):
    """T5・X5: 7日ちょうどは出し、8日は出さない。当日は日付なし。記録なし・hold は出さない。"""
    sites = [site("s_7", "七社"), site("s_8", "八社"), site("s_0", "当日社"),
             site("s_new", "無し社"), site("s_h", "保留社", republish="hold"), marked("s_a", "甲社")]
    w = make(sites)
    w.seed({"s_7": 7, "s_8": 8, "s_h": 2},
           {**{s["id"]: ok(item(s["id"] + "-1")) for s in sites}, "s_new": failed()})
    before = w.tree()
    assert w.refresh("none", publish=True) == 0
    page = w.page()
    assert {d["site"] for d in page.data} == {"七社", "当日社", "甲社"}
    assert page.items("七社")[0]["asof"] in md_forms(w.days_ago(7))
    assert page.items("当日社")[0]["asof"] == ""
    for sid in ("s_8", "s_new", "s_h"):
        assert page.summary[sid]["carried"] == 0
        assert page.summary[sid]["reason"] == "今回の対象外"
    assert not [n for n in w.changed(before) if n.startswith("data/")]


def test_robots_denied_in_the_previous_normal_run_is_not_shown(make):
    """T5・X5: 直前の通常実行が robots 不可なら出さない（通常実行が実際に書いた SOURCES.md で見る）。"""
    sites = [site("s_r", "不可社"), site("s_k", "可社")]
    w = make(sites)
    w.seed({"s_r": 2, "s_k": 2}, {s["id"]: ok(item(s["id"] + "-1"), item(s["id"] + "-2")) for s in sites})
    w.robots_denied = {"s_r"}
    w.normal()
    before = w.tree()
    assert w.refresh("none", publish=True) == 0
    assert w.sent == []
    page = w.page()
    assert page.items("不可社") == [] and page.gone("不可社") == []
    assert page.summary["s_r"]["reason"] == "robots制限（前回の巡回）"
    assert page.summary["s_r"]["state"] == "未実行"
    assert page.items("可社")
    assert "SOURCES.md" not in w.changed(before)


REORDERED = ["理由", "取得状態", "最終HTTP", "URL", "ソース名", "区分"]
DENIED_ROWS = {
    "古い版の最終HTTP": (OLD_COLS, {"最終HTTP": "robots制限"}),
    "新しい版の最終HTTP": (NEW_COLS, {"最終HTTP": "robots制限", "取得状態": "失敗", "理由": "robots制限"}),
    "部分の理由": (NEW_COLS, {"取得状態": "部分", "理由": "robots制限（次の頁）"}),
    "失敗の理由": (NEW_COLS, {"取得状態": "失敗", "理由": "robots制限（転送先）"}),
    "未実行の理由": (NEW_COLS, {"取得状態": "未実行", "理由": "robots制限（前回の巡回）"}),
    "列の順が違う_最終HTTP": (REORDERED, {"最終HTTP": "robots制限", "取得状態": "失敗", "理由": "robots制限"}),
    "列の順が違う_理由": (REORDERED, {"取得状態": "失敗", "理由": "robots制限（x）"}),
}
ALLOWED_ROWS = {
    "古い版の200": (OLD_COLS, {"最終HTTP": "200"}),
    "HTTP500の失敗": (NEW_COLS, {"最終HTTP": "500", "取得状態": "失敗", "理由": "HTTP 500"}),
    "上限_範囲制限": (NEW_COLS, {"取得状態": "上限・範囲制限", "理由": "robots制限で続きを取らない"}),
    "理由の途中": (NEW_COLS, {"取得状態": "失敗", "理由": "例外（robots制限ではない）"}),
}


@pytest.mark.parametrize("case", list(DENIED_ROWS) + list(ALLOWED_ROWS) + ["表に無い", "前方一致の別URL"])
def test_previous_robots_is_judged_from_sources_md(make, case):
    """T5: 同じURLの行を、列の見出しの名前で読んで決める。表に無いURLは該当なし。"""
    sites = [site("s_r", "対象社"), site("s_k", "比較社")]
    w = make(sites)
    w.seed({"s_r": 2, "s_k": 2}, {s["id"]: ok(item(s["id"] + "-1")) for s in sites})
    if case == "表に無い":
        w.write_sources(urls={"s_r": None})
    elif case == "前方一致の別URL":
        w.write_sources({"s_r": {"最終HTTP": "robots制限"}}, urls={"s_r": sites[0]["url"] + "other/"})
    else:
        cols, cells = {**DENIED_ROWS, **ALLOWED_ROWS}[case]
        w.write_sources({"s_r": cells}, cols=cols)
    assert w.refresh("none", publish=True) == 0
    page = w.page()
    assert page.items("比較社")
    if case in DENIED_ROWS:
        assert page.items("対象社") == []
        assert page.summary["s_r"]["reason"] == "robots制限（前回の巡回）"
    else:
        assert page.items("対象社")
        assert page.summary["s_r"]["reason"] == "今回の対象外"


def test_previous_robots_does_not_stop_a_chosen_site(make):
    """T5・T6: 前回 robots 不可でも、選んだサイトは通常実行と同じく取りに行く。"""
    w = make_world(make)
    w.write_sources({"s_a": {"最終HTTP": "robots制限"}})
    assert w.refresh("s_a", publish=True, behaviors={"s_a": fresh(w)}) == 0
    assert url_of(w, "s_a") in w.sent
    assert url_of(w, "s_a", "s_a-new") in [d["url"] for d in w.page().data]


# ---------------------------------------------------------------- T7 終了値
FAILURES = {"失敗": failed, "部分": partial, "HTTP500": lambda: http(500), "接続エラー": lambda: http(0),
            "例外": lambda: raises(lambda: ValueError("試験")),
            "bot対策": lambda: raises(lambda: watch.BotBlocked("試験"))}
SUCCESSES = {"完了": lambda: ok(item("x")), "上限": lambda: limited(item("x")), "正常0": zero}


@pytest.mark.parametrize("kind", list(SUCCESSES))
def test_all_chosen_succeeded_is_zero(make, kind):
    """T7: 対象外は失敗に数えない。"""
    w = make_world(make)
    assert w.refresh("s_a", publish=True, behaviors={"s_a": SUCCESSES[kind]()}) == 0


@pytest.mark.parametrize("publish", [False, True], ids=["確認", "本番"])
@pytest.mark.parametrize("kind", list(FAILURES) + ["robots"])
def test_all_chosen_failed_is_20_and_public_pages_stay(make, kind, publish):
    """T7・X4: 選んだ物が全部失敗なら20。本番のページ・記録・SOURCES.md は不変。"""
    w = make_world(make)
    w.old_reports()
    behaviors = {}
    if kind == "robots":
        w.robots_denied = {"s_a", "s_c"}
    else:
        behaviors = {"s_a": FAILURES[kind](), "s_c": FAILURES[kind]()}
    before = w.tree()
    assert w.refresh("s_a,s_c", publish=publish, behaviors=behaviors) == 20
    assert w.changed(before) - {"reports/_preview.html"} == set()


@pytest.mark.parametrize("kind", list(FAILURES))
def test_some_chosen_failed_is_10_and_pages_are_written(make, kind):
    """T7: 一部失敗は10。本番は書く。"""
    w = make_world(make)
    before = w.tree()
    assert w.refresh("s_a,s_c", publish=True, behaviors={"s_a": FAILURES[kind]()}) == 10
    assert "reports/index.html" in w.changed(before)


# ---------------------------------------------------------------- 実アダプタを通す一貫試験
class _UrlSession:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get(self, url, *args, **kwargs):
        self.calls.append(url)
        if url.endswith("/robots.txt"):
            return sp.Resp(200, "User-agent: *\nDisallow:\n")
        return sp.Resp(200, self.pages[url]) if url in self.pages else sp.Resp(404, "not found")


def test_end_to_end_with_real_adapters(monkeypatch, tmp_path):
    """T2・T5・T6: 実アダプタ・実 robots 判定で、選んだ1サイトだけを2頁取り、残りは保存分で出す。"""
    bases = {k: sp.SITES[k]["base"] for k in ("suumo", "sest", "athouse")}
    sites = [sp.site("suumo_t", bases["suumo"], refresh="ok"), sp.site("sest_t", bases["sest"]),
             sp.site("athouse_t", bases["athouse"])]
    env = sp.setup_run(monkeypatch, tmp_path, sites)
    monkeypatch.setattr(watch.handler, "emit", lambda record: None)
    (tmp_path / "urls.yaml").write_text(yaml.safe_dump(
        {"sites": sites, "filters": {**sp.FILTERS, "stale_display_days": 7}, "sources_extra": []},
        allow_unicode=True), encoding="utf-8")
    page2 = sp.SITES["suumo"]["url"](bases["suumo"], 2)
    first = {bases["suumo"]: sp.listing("suumo", 1), page2: sp.listing("suumo", 2),
             bases["sest"]: sp.listing("sest", 1, total=1), bases["athouse"]: sp.listing("athouse", 1, total=1)}
    sessions = []

    def use(pages):
        sessions.append(_UrlSession(pages))
        monkeypatch.setattr(watch.requests, "Session", lambda: sessions[-1])

    use(first)
    assert watch.run() == 0, "種まきの通常実行が全部完了していない"
    others = {p.name: p.read_bytes() for p in env["snap"].glob("*.json") if p.stem != "suumo_t"}
    sources = (tmp_path / "SOURCES.md").read_bytes()

    use({**first, page2: sp.listing("suumo", 2, ids=(3, 5))})     # 4 が消えて 5 が増える
    assert watch.main(["--refresh=ok", "--publish"]) == 0
    assert set(sessions[-1].calls) == {"https://suumo.jp/robots.txt", bases["suumo"], page2}
    page = Page(env["rep"] / "index.html")
    assert sorted(d["url"] for d in page.items("名前-suumo_t")) == [
        f"https://suumo.jp/tochi/shizuoka/nc_{i}/" for i in (1, 2, 3, 5)]
    assert [d["url"] for d in page.gone("名前-suumo_t")] == ["https://suumo.jp/tochi/shizuoka/nc_4/"]
    assert len(page.items("名前-sest_t")) == 2 and len(page.items("名前-athouse_t")) == 2
    assert page.summary["suumo_t"]["state"] == fetchstate.DONE
    assert page.summary["sest_t"]["reason"] == "今回の対象外"
    assert {p.name: p.read_bytes() for p in env["snap"].glob("*.json") if p.stem != "suumo_t"} == others
    assert (tmp_path / "SOURCES.md").read_bytes() == sources


# ---------------------------------------------------------------- W6 裁定
@pytest.mark.parametrize("kind", ["失敗", "robots"])
def test_w6_preview_is_written_even_when_all_chosen_failed(make, kind):
    """W6: 確認用は全部失敗でも _preview.html を書く（終了値は20）。"""
    w = make_world(make)
    behaviors = {}
    if kind == "robots":
        w.robots_denied = {"s_a"}
    else:
        behaviors = {"s_a": failed()}
    before = w.tree()
    assert not (w.reports / "_preview.html").exists()
    assert w.refresh("s_a", behaviors=behaviors) == 20
    assert w.changed(before) == {"reports/_preview.html"}


def test_w6_publish_prunes_old_dated_files_like_a_normal_run(make):
    """W6: --publish の古い日付別ファイルの整理は通常実行と同じ（14日は残し、15日からは消す）。"""
    w = make_world(make)
    names = {}
    for days in (14, 15, 40):
        ymd = w.days_ago(days).replace("-", "")
        names[days] = {f"reports/{ymd}.html", f"reports/{ymd}.csv"}
        for name in names[days]:
            (w.base / name).write_text("old", encoding="utf-8")
    assert w.refresh("s_a", publish=True) == 0
    left = set(w.tree())
    assert names[14] <= left
    assert not (names[15] | names[40]) & left
