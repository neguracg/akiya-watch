# -*- coding: utf-8 -*-
"""通常巡回の robots 不可を、選んで取れた --publish が解くこと・解かないこと。AW-20261226-HO07

根拠は docs/tasks/20261226_ho06_contract.md の AA1〜AA6・AA9・AA10（節目RV01 18806630 の R1）。AA は T5・Z4 より優先し、
AA9 は AA5・T7 の「全部失敗なら本番のページを書かない」より優先する。
期待値は契約からだけ決めている。解除の持ち方（項目名・関数名）は見ず、入口（w.refresh・w.normal）と
書かれたページ・ファイルだけを見る。通信はしない。
"""
import json
import logging
import re

import pytest

import watch
from carryover_harness import failed, http, limited, partial, raises, zero
from refresh_harness import RefreshWorld, item, marked, ok, site, url_of

NAMES = {"s_a": "甲社", "s_b": "乙社", "s_c": "丙社"}
HIDDEN = "robots制限（前回の巡回）"
SKIPPED = "今回の対象外"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """甲社・乙社（印あり）と丙社。1件ずつ、2日前の成功。SOURCES.md と公開ページもある。"""
    w = RefreshWorld(tmp_path, monkeypatch, [marked("s_a", "甲社"), marked("s_b", "乙社"), site("s_c", "丙社")])
    w.seed({sid: 2 for sid in NAMES}, _all_ok())
    return w


# ---------------------------------------------------------------- 操作
def _ok(sid, slug=None):
    number = list(NAMES).index(sid) + 1
    return ok(item(slug or f"{sid}-1", f"静岡県三島市テスト町{number}-{9 if slug else 1}"))


def _all_ok():
    return {sid: _ok(sid) for sid in NAMES}


def _sources(w):
    return (w.base / "SOURCES.md").read_bytes()


def _refresh(w, spec, publish=True, deny=(), **behaviors):
    """選択更新1回。振る舞いと robots は毎回指定し直す。SOURCES.md は1バイトも変わらない（AA6）。"""
    before = _sources(w)
    w.fetched.clear()                                # この回に取りに行った分だけを残す
    w.robots_denied = set(deny)
    rc = w.refresh(spec, publish=publish, behaviors={**_all_ok(), **behaviors})
    w.robots_denied = set()
    assert _sources(w) == before, "AA6: 選択更新で SOURCES.md が変わった"
    return rc


def _none(w, publish=True):
    """--refresh=none を1回通し、書かれたページを返す。"""
    assert _refresh(w, "none", publish) == 0
    assert w.sent == []
    return w.page("index.html" if publish else "_preview.html")


def _crawl(w, *denied):
    """通常巡回。denied は robots.txt で不可。"""
    w.robots_denied = set(denied)
    rc = w.normal(_all_ok())
    w.robots_denied = set()
    assert rc == (1 if denied else 0)


def _hand(w, *denied):
    """テオの再現と同じく、SOURCES.md だけを手で不可にする。"""
    w.write_sources({sid: {"最終HTTP": "robots制限"} for sid in denied})


STARTS = {"手書き": _hand, "通常巡回": _crawl}


@pytest.fixture(params=list(STARTS))
def denied_a(world, request):
    """甲社が不可の状態（解除の前は隠れている事まで確かめる）。"""
    STARTS[request.param](world, "s_a")
    _assert_hidden(_none(world, publish=False))
    return world


def _release(w, spec="s_a", sid="s_a", **behaviors):
    """選んで取れた --publish。その回のページには取れた物が載る。"""
    assert _refresh(w, spec, **behaviors) == 0
    assert w.page().items(NAMES[sid]), "取れた回のページに載っていない"


# ---------------------------------------------------------------- 判定
def _urls(w, rows):
    return sorted(d["url"] for d in rows)


def _assert_hidden(page, sid="s_a", reason=HIDDEN):
    assert page.items(NAMES[sid]) == [] and page.gone(NAMES[sid]) == []
    assert page.summary[sid]["reason"] == reason


def _assert_shown(w, page, sid="s_a", slug=None):
    assert _urls(w, page.items(NAMES[sid])) == [url_of(w, sid, slug or f"{sid}-1")]
    assert page.summary[sid]["reason"] == SKIPPED


# ================================================================ AA1 解ける
@pytest.mark.parametrize("publish", [True, False], ids=["次は本番", "次は確認用"])
def test_aa1_released_site_is_shown_by_the_next_none(denied_a, publish):
    """AA1: 不可 → 選んで取れて公開 → 次の none は前回分を「今回の対象外」で出す（テオの再現列）。"""
    _release(denied_a)
    _assert_shown(denied_a, _none(denied_a, publish))


def test_aa1_release_lasts_over_repeats_and_updates_of_other_ids(denied_a):
    """AA1: none の反復・確認用・別の id の更新を何回挟んでも解けたまま。"""
    w = denied_a
    _release(w)
    for _ in range(3):
        _assert_shown(w, _none(w))
    _assert_shown(w, _none(w, publish=False))
    assert _refresh(w, "s_b") == 0
    _assert_shown(w, w.page())
    assert _refresh(w, "s_b", publish=False) == 0
    _assert_shown(w, w.page("_preview.html"))
    _assert_shown(w, _none(w))


def test_aa1_disappeared_list_of_the_released_site_comes_back(denied_a):
    """AA1: 解けた後は消滅の欄も普通の対象外として出る。"""
    w = denied_a
    _release(w, s_a=_ok("s_a", "s_a-new"))           # s_a-1 が消えて s_a-new が出る
    page = _none(w)
    _assert_shown(w, page, slug="s_a-new")
    assert _urls(w, page.gone("甲社")) == [url_of(w, "s_a", "s_a-1")]


@pytest.mark.parametrize("kind", ["上限・範囲制限", "正常0"])
def test_aa1_every_saving_state_releases(denied_a, kind):
    """AA1: 「取れた」は保存する状態（fetchstate.saves）。上限どまり・正常な0件でも解ける。"""
    w = denied_a
    behavior = limited(item("s_a-1", "静岡県三島市テスト町1-1")) if kind == "上限・範囲制限" else zero()
    assert _refresh(w, "s_a", s_a=behavior) == 0
    page = _none(w)
    assert page.summary["s_a"]["reason"] == SKIPPED
    if kind == "正常0":
        assert page.items("甲社") == []
        assert _urls(w, page.gone("甲社")) == [url_of(w, "s_a", "s_a-1")]
    else:
        _assert_shown(w, page)


def test_aa1_released_even_when_another_chosen_site_failed(denied_a):
    """AA1: 一部失敗（10）で本番を書いた回でも、取れたサイトは解ける。"""
    w = denied_a
    assert _refresh(w, "s_a,s_b", s_b=http(500)) == 10
    _assert_shown(w, _none(w))


def test_aa1_released_site_follows_the_ordinary_age_limit(denied_a):
    """AA1: 解けた後は「普通の対象外」。7日を超えた前回分は載せず、理由は今回の対象外。"""
    w = denied_a
    _release(w)
    w.age("s_a", 8)
    page = _none(w)
    assert page.items("甲社") == []
    assert page.summary["s_a"]["reason"] == SKIPPED


@pytest.mark.parametrize("how", ["1回で両方", "1つずつ"])
@pytest.mark.parametrize("start", list(STARTS))
def test_aa1_two_sites_stay_released(world, start, how):
    """AA1: 2サイトが不可でも、解けた分は後の別サイトの更新で失われない。"""
    STARTS[start](world, "s_a", "s_b")
    page = _none(world, publish=False)
    _assert_hidden(page, "s_a")
    _assert_hidden(page, "s_b")
    if how == "1回で両方":
        assert _refresh(world, "s_a,s_b") == 0
    else:
        _release(world, "s_a", "s_a")
        _release(world, "s_b", "s_b")
    page = _none(world)
    _assert_shown(world, page, "s_a")
    _assert_shown(world, page, "s_b")


# ================================================================ AA2 解けるのは、その時の SOURCES.md だけ
@pytest.mark.parametrize("publish", [True, False], ids=["本番", "確認用"])
def test_aa2_new_crawl_denial_after_release_hides(denied_a, publish):
    """AA2: 解除の後の通常巡回の新しい不可は効く。"""
    w = denied_a
    _release(w)
    _crawl(w, "s_a")
    _assert_hidden(_none(w, publish))


def _new_crawl_sources_only(w):
    """通常巡回の不可のうち SOURCES.md だけを残し、data と reports は巡回の前へ戻す。"""
    before = w.tree()
    old = _sources(w)
    _crawl(w, "s_a")
    new = _sources(w)
    w.restore({**before, "SOURCES.md": new})
    assert new.replace(b"\r\n", b"\n") != old.replace(b"\r\n", b"\n"), "前提: SOURCES.md の中身が変わっていない"


@pytest.mark.parametrize("publish", [True, False], ids=["本番", "確認用"])
def test_aa2_new_sources_md_alone_hides(denied_a, publish):
    """AA2: 公開ページが解除した時のままでも、SOURCES.md が新しい不可に変われば効く。"""
    w = denied_a
    _release(w)
    _new_crawl_sources_only(w)
    _assert_hidden(_none(w, publish))


def _edit_row(text, name, column, value):
    lines = text.split("\n")
    head = next(line for line in lines if line.startswith("|")).split("|")
    at = next(i for i, cell in enumerate(head) if cell.strip() == column)
    for n, line in enumerate(lines):
        cells = line.split("|")
        if len(cells) == len(head) and name in [c.strip() for c in cells]:
            assert cells[at].strip() != value, "前提: 値が変わらない"
            cells[at] = f" {value} "
            lines[n] = "|".join(cells)
            return "\n".join(lines)
    raise AssertionError(f"SOURCES.md に {name} の行が無い")


CHANGES = {
    "更新時刻の行だけ": lambda text: re.sub(r"(?m)^最終更新: .*$", "最終更新: 2000-01-01 00:00（試験）", text),
    "甲社の理由だけ": lambda text: _edit_row(text, "甲社", "理由", "robots制限（次の回の理由）"),
    "別のサイトの件数だけ": lambda text: _edit_row(text, "丙社", "件数", "999"),
}


@pytest.mark.parametrize("change", list(CHANGES))
def test_aa2_any_content_change_of_sources_md_voids_the_release(world, change):
    """AA2: 「中身が変われば」解除は無効。甲社の不可が残る新しい SOURCES.md なら隠れる。"""
    _crawl(world, "s_a")
    _release(world)
    path = world.base / "SOURCES.md"
    text = path.read_text(encoding="utf-8")
    changed = CHANGES[change](text)
    assert changed != text, "前提: SOURCES.md の中身が変わっていない"
    path.write_text(changed, encoding="utf-8")
    _assert_hidden(_none(world))


@pytest.mark.parametrize("change", ["SOURCESだけ", "通常巡回"])
def test_aa2_a_site_denied_again_can_be_released_again(denied_a, change):
    """AA2・AA1: 新しい不可も、また選んで取れて公開すれば解ける。"""
    w = denied_a
    _release(w)
    if change == "SOURCESだけ":
        _new_crawl_sources_only(w)
    else:
        _crawl(w, "s_a")
    _assert_hidden(_none(w, publish=False))
    _release(w)
    _assert_shown(w, _none(w))


NEWLINES = {"CRLFからLF": (b"\r\n", b"\n"), "LFからCRLF": (b"\n", b"\r\n")}


@pytest.mark.parametrize("direction", list(NEWLINES))
def test_aa2_newline_difference_alone_keeps_the_release(denied_a, direction):
    """AA2: 改行の CRLF/LF の違いだけは「変わった」としない。"""
    w = denied_a
    first, then = NEWLINES[direction]
    path = w.base / "SOURCES.md"
    lf = _sources(w).replace(b"\r\n", b"\n")
    path.write_bytes(lf.replace(b"\n", first))
    _release(w)
    path.write_bytes(lf.replace(b"\n", then))
    assert lf.replace(b"\n", first) != lf.replace(b"\n", then)
    _assert_shown(w, _none(w, publish=False))
    _assert_shown(w, _none(w))


# ================================================================ AA3 解除の後の再拒否
def _release_then_denied_by_publish(w):
    _release(w)
    assert _refresh(w, "s_a,s_b", deny={"s_a"}) == 10
    assert w.page().items("甲社") == [] and w.page().gone("甲社") == []


def test_aa3_redenial_by_publish_hides_again(denied_a):
    """AA3: 解除の後に --publish で robots 不可と分かれば隠し、次の更新でも隠す（Z4）。"""
    w = denied_a
    _release_then_denied_by_publish(w)
    _assert_hidden(_none(w, publish=False))
    for _ in range(2):
        _assert_hidden(_none(w))
    assert _refresh(w, "s_b") == 0
    _assert_hidden(w.page())


@pytest.mark.parametrize("failure", [lambda: http(500), lambda: http(0)], ids=["HTTP500", "接続エラー"])
def test_aa3_failure_after_redenial_stays_hidden(denied_a, failure):
    """AA3・Z9: 再拒否の後、選び直して取れなければ隠したまま。"""
    w = denied_a
    _release_then_denied_by_publish(w)
    assert _refresh(w, "s_a,s_b", s_a=failure()) == 10
    page = w.page()
    assert page.items("甲社") == [] and page.gone("甲社") == []
    assert page.summary["s_a"]["reason"].startswith(HIDDEN)
    _assert_hidden(_none(w))


def test_aa3_time_limit_after_redenial_stays_hidden(world):
    """AA3・Z9: 再拒否の後、実行の時間上限で順番が来なくても隠したまま（先の甲社は取れて本番は書かれる）。"""
    _crawl(world, "s_b")
    _release(world, "s_b", "s_b")
    assert _refresh(world, "s_a,s_b", deny={"s_b"}) == 10
    slow = {**_ok("s_a"), "during": lambda: watch.time.sleep(watch.RUN_WALLCLOCK_LIMIT + 1)}
    assert _refresh(world, "s_a,s_b", s_a=slow) == 10
    assert "s_b" not in world.fetched, "前提: 乙社は順番が来ない"
    page = world.page()
    assert page.items("乙社") == [] and page.gone("乙社") == []
    assert page.summary["s_b"]["reason"].startswith(HIDDEN)
    _assert_hidden(_none(world), "s_b")


def test_aa3_success_after_redenial_releases_again(denied_a):
    """AA3: 再拒否の後、取れればまた解ける。"""
    w = denied_a
    _release_then_denied_by_publish(w)
    assert _refresh(w, "s_a,s_b", s_a=failed()) == 10
    _release(w)
    _assert_shown(w, _none(w))


# ================================================================ AA4 robots 以外の失敗では解除が残る
OTHER_FAILURES = {
    "HTTP500": lambda: http(500), "接続エラー": lambda: http(0), "失敗": failed, "部分": partial,
    "例外": lambda: raises(lambda: ValueError("試験")),
    "bot対策": lambda: raises(lambda: watch.BotBlocked("試験")),
}


def _assert_release_survives(w, sid):
    """失敗を書いた回のページと、その後の更新の両方で隠さない。"""
    page = w.page()
    assert _urls(w, page.items(NAMES[sid])) == [url_of(w, sid, f"{sid}-1")]
    assert not page.summary[sid]["reason"].startswith("robots制限")
    for publish in (True, True, False):
        _assert_shown(w, _none(w, publish), sid)


@pytest.mark.parametrize("kind", list(OTHER_FAILURES))
def test_aa4_other_failure_does_not_hide_the_released_site(denied_a, kind):
    """AA4: 解除の後の robots 以外の失敗では隠れない（乙社が取れて本番は書かれる）。"""
    w = denied_a
    _release(w)
    assert _refresh(w, "s_a,s_b", s_a=OTHER_FAILURES[kind]()) == 10
    assert "s_a" in w.fetched, "前提: 甲社を取りに行っていない"
    _assert_release_survives(w, "s_a")


@pytest.mark.parametrize("start", list(STARTS))
def test_aa4_time_limit_does_not_hide_the_released_site(world, start):
    """AA4: 解除の後、実行の時間上限で順番が来なくても隠れない（先の甲社は取れて本番は書かれる）。"""
    STARTS[start](world, "s_b")
    _release(world, "s_b", "s_b")
    slow = {**_ok("s_a"), "during": lambda: watch.time.sleep(watch.RUN_WALLCLOCK_LIMIT + 1)}
    assert _refresh(world, "s_a,s_b", s_a=slow) == 10
    assert "s_b" not in world.fetched, "前提: 乙社は順番が来ない"
    _assert_release_survives(world, "s_b")


# ================================================================ AA5 解けない物
def test_aa5_preview_success_does_not_release(denied_a):
    """AA5: 確認用（--publish なし）で取れただけでは解けない。"""
    w = denied_a
    assert _refresh(w, "s_a", publish=False) == 0
    assert w.page("_preview.html").items("甲社")
    assert _refresh(w, "s_a,s_b", publish=False) == 0
    _assert_hidden(_none(w, publish=False))
    _assert_hidden(_none(w))


@pytest.mark.parametrize("failure", [lambda: http(500), lambda: http(0), failed],
                         ids=["HTTP500", "接続エラー", "失敗"])
def test_aa5_all_failed_run_does_not_release(denied_a, failure):
    """AA5: 全部失敗で本番を書かなかった回では解けない。"""
    w = denied_a
    page = (w.reports / "index.html").read_bytes()
    assert _refresh(w, "s_a,s_b", s_a=failure(), s_b=failure()) == 20
    assert (w.reports / "index.html").read_bytes() == page
    _assert_hidden(_none(w))


def test_aa5_run_stopped_by_the_guard_does_not_release(denied_a):
    """AA5: 甲社が取れても、書く直前の守り（T9-2）で止まった回は解けない。"""
    w = denied_a
    other = w.data / "s_c.json"
    saved, page = other.read_bytes(), (w.reports / "index.html").read_bytes()
    tamper = {**_ok("s_a"), "during": lambda: other.write_bytes(saved + b"\n")}
    assert _refresh(w, "s_a", s_a=tamper) == 2
    assert "s_a" in w.fetched
    assert (w.reports / "index.html").read_bytes() == page
    other.write_bytes(saved)
    _assert_hidden(_none(w, publish=False))
    _assert_hidden(_none(w))


@pytest.mark.parametrize("denied", [("s_a", "s_b"), ("s_b",)], ids=["別の不可サイトを解く回", "不可でないサイトの回"])
@pytest.mark.parametrize("start", list(STARTS))
def test_aa5_unchosen_denied_site_stays_hidden(world, start, denied):
    """AA5: 選んでいない不可サイトは解けない。"""
    STARTS[start](world, *denied)
    assert _refresh(world, "s_a") == 0
    _assert_hidden(world.page(), "s_b")
    _assert_hidden(_none(world), "s_b")


CANNOT_GET = {"HTTP500": {"s_b": lambda: http(500)}, "接続エラー": {"s_b": lambda: http(0)},
              "部分": {"s_b": partial}, "robots再拒否": {}}


@pytest.mark.parametrize("kind", list(CANNOT_GET))
@pytest.mark.parametrize("start", list(STARTS))
def test_aa5_chosen_denied_site_that_fails_stays_hidden(world, start, kind):
    """AA5・Z9: 選んだが取れなかった不可サイトは、ほかが取れて本番を書いた回でも解けない。"""
    STARTS[start](world, "s_a", "s_b")
    behaviors = {sid: make() for sid, make in CANNOT_GET[kind].items()}
    deny = {"s_b"} if kind == "robots再拒否" else set()
    assert _refresh(world, "s_a,s_b", deny=deny, **behaviors) == 10
    page = world.page()
    assert page.items("甲社")
    assert page.items("乙社") == [] and page.gone("乙社") == []
    assert page.summary["s_b"]["reason"].startswith("robots制限")
    _assert_hidden(_none(world), "s_b")


# ================================================================ AA6 不変（SOURCES.md は _refresh が毎回見る）
@pytest.mark.parametrize("publish", [True, False], ids=["本番", "確認用"])
def test_aa6_without_a_public_page_only_sources_md_decides(denied_a, publish):
    """AA6: 解除の後でも、公開ページが無ければ SOURCES.md だけで見る。"""
    w = denied_a
    _release(w)
    (w.reports / "index.html").unlink()
    _assert_hidden(_none(w, publish))


def _break_summary(w, replacement):
    path = w.reports / "index.html"
    text = path.read_text(encoding="utf-8")
    broken, count = re.subn(r"const SUMMARY=.*?;\n", lambda found: replacement, text)
    assert count == 1
    path.write_text(broken, encoding="utf-8")


@pytest.mark.parametrize("replacement", ["", "const SUMMARY=[{;\n"], ids=["無い", "壊れている"])
def test_aa6_unreadable_summary_after_release(denied_a, replacement):
    """AA6・Z4・Z8: SUMMARY が読めなければ --publish は送る前に止まる。確認用は解除を知れず SOURCES.md どおり。"""
    w = denied_a
    _release(w)
    _break_summary(w, replacement)
    before = w.tree()
    assert _refresh(w, "s_b") == 2
    assert w.sent == [] and w.changed(before) == set()
    _assert_hidden(_none(w, publish=False))


def _files(w):
    """作業フォルダの全ファイル（data・reports の外も）。"""
    return {p.relative_to(w.base).as_posix() for p in w.base.rglob("*") if p.is_file()}


def test_aa6_release_writes_no_other_file(denied_a):
    """T2・AA7: 解除のための別の保存ファイルを作らない。"""
    w = denied_a
    files, before = _files(w), w.tree()
    _release(w)
    ymd = w.days_ago(0).replace("-", "")
    assert _files(w) - files <= {f"reports/{ymd}.html", f"reports/{ymd}.csv"}
    assert w.changed(before) <= {"data/snapshots/s_a.json", "data/archive/s_a.json", "reports/index.html",
                                 f"reports/{ymd}.html", f"reports/{ymd}.csv"}


def _shape(page):
    """ページの SUMMARY と DATA の、行が持つ項目の組。"""
    return ({sid: sorted(row) for sid, row in page.summary.items()},
            sorted({tuple(sorted(row)) for row in page.data}))


MODES = {"通常": [], "only": ["--only=s_"], "dry-run": ["--dry-run"], "rebuild": ["--rebuild"]}


@pytest.mark.parametrize("mode", list(MODES))
def test_aa6_other_modes_write_pages_as_before_after_a_release(world, mode):
    """AA6: 解除のある公開ページの後でも、通常・only・dry-run・rebuild のページに項目が増えない。"""
    expected = _shape(world.page())                 # 種まきの通常実行が書いた物
    _crawl(world, "s_a")
    _release(world)
    assert world.cli(*MODES[mode], behaviors=_all_ok()) == 0
    page = world.page("index.html" if mode == "通常" else "_preview.html")
    assert _shape(page) == expected


# ================================================================ AA9 解除が残るサイトの再拒否は、全部失敗でも書く
@pytest.fixture
def released_a(denied_a):
    """甲社が通常巡回などで不可 → 選んで取れて公開した後。"""
    _release(denied_a)
    return denied_a


def _dated(w):
    ymd = w.days_ago(0).replace("-", "")
    return f"reports/{ymd}.html", f"reports/{ymd}.csv"


def _publish_all_failed_and_written(w, spec, deny, **behaviors):
    """終了値20で本番の index・日付別html・csv を書く。保存記録は変えない（SOURCES.md は _refresh が見る）。"""
    html, csv_name = _dated(w)
    for name in (html, csv_name):
        (w.base / name).unlink(missing_ok=True)
    before = w.tree()
    assert _refresh(w, spec, deny=deny, **behaviors) == 20
    assert w.changed(before) == {"reports/index.html", html, csv_name}
    assert (w.base / html).read_bytes() == (w.reports / "index.html").read_bytes()
    text = (w.base / csv_name).read_text(encoding="utf-8-sig")
    page = w.page()
    assert all(d["url"] in text for d in page.data)
    for sid in deny:
        assert url_of(w, sid, f"{sid}-1") not in text
        _assert_hidden_in_this_run(page, sid)


def _assert_hidden_in_this_run(page, sid, prefix="robots制限"):
    """不可と分かった回・取れなかった回のページ。理由の後ろは回ごとに違う。"""
    assert page.items(NAMES[sid]) == [] and page.gone(NAMES[sid]) == []
    assert page.summary[sid]["reason"].startswith(prefix)


def _assert_writes_nothing(w, spec, **kwargs):
    before = w.tree()
    assert _refresh(w, spec, **kwargs) == 20
    assert w.changed(before) == set()


def test_aa9_single_denial_after_release_hides_and_persists(released_a):
    """AA9: 解除 → そのサイトだけを不可（20）→ その回の本番で隠れ、none・別id・反復・確認用でも隠れる → 取れれば解ける。"""
    w = released_a
    _publish_all_failed_and_written(w, "s_a", {"s_a"})
    for _ in range(3):
        _assert_hidden(_none(w))
    _assert_hidden(_none(w, publish=False))
    assert _refresh(w, "s_b", publish=False) == 0
    _assert_hidden(w.page("_preview.html"))
    assert _refresh(w, "s_b") == 0
    _assert_hidden(w.page())
    _release(w)
    _assert_shown(w, _none(w))


@pytest.mark.parametrize("start", list(STARTS))
def test_aa9_chain_time_up_after_single_denial_stays_hidden(world, start):
    """AA9・AA3・Z9: 単独の不可の後は、時間切れでも隠れたまま。解除は消えたので再び単独で不可でも何も書かない。"""
    w = world
    STARTS[start](w, "s_b")
    _assert_hidden(_none(w, publish=False), "s_b")
    _release(w, "s_b", "s_b")
    _publish_all_failed_and_written(w, "s_b", {"s_b"})
    _assert_hidden(_none(w), "s_b")
    _assert_writes_nothing(w, "s_b", deny={"s_b"})

    _assert_writes_nothing(w, "s_b", s_b=http(0))                    # 時間切れ（単独）
    _assert_hidden(_none(w), "s_b")
    assert _refresh(w, "s_a,s_b", s_b=http(0)) == 10                 # 時間切れ（ほかは取れる）
    _assert_hidden_in_this_run(w.page(), "s_b", HIDDEN)
    _assert_hidden(_none(w), "s_b")
    slow = {**_ok("s_a"), "during": lambda: watch.time.sleep(watch.RUN_WALLCLOCK_LIMIT + 1)}
    assert _refresh(w, "s_a,s_b", s_a=slow) == 10                    # 実行の時間上限で順番が来ない
    assert "s_b" not in w.fetched, "前提: 乙社は順番が来ない"
    _assert_hidden_in_this_run(w.page(), "s_b", HIDDEN)
    _assert_hidden(_none(w), "s_b")

    _release(w, "s_b", "s_b")
    _assert_shown(w, _none(w), "s_b")
    _assert_shown(w, _none(w, publish=False), "s_b")


@pytest.mark.parametrize("failure", [lambda: http(500), lambda: http(0)], ids=["HTTP500", "接続エラー"])
@pytest.mark.parametrize("other", ["解除済み", "不可なし", "SOURCESだけ不可"])
@pytest.mark.parametrize("start", list(STARTS))
def test_aa9_multiple_all_failed_with_one_released_denial(world, start, other, failure):
    """AA9・AA4: 解除済みの甲社が不可、乙社は500等で全部失敗 → 書く。乙社の扱いは変わらない（解除も残る）。"""
    w = world
    STARTS[start](w, *(["s_a"] if other == "不可なし" else ["s_a", "s_b"]))
    _release(w)
    if other == "解除済み":
        _release(w, "s_b", "s_b")
    _publish_all_failed_and_written(w, "s_a,s_b", {"s_a"}, s_b=failure())
    written, later = w.page(), _none(w)
    _assert_hidden(later)
    if other == "SOURCESだけ不可":
        _assert_hidden_in_this_run(written, "s_b", HIDDEN)
        _assert_hidden(later, "s_b")
    else:
        assert _urls(w, written.items("乙社")) == [url_of(w, "s_b", "s_b-1")]
        assert not written.summary["s_b"]["reason"].startswith("robots制限")
        _assert_shown(w, later, "s_b")


@pytest.mark.parametrize("start", list(STARTS))
def test_aa9_two_released_sites_both_denied(world, start):
    """AA9: 解除済みの2サイトが両方不可で全部失敗 → 両方隠し、次の更新でも隠す。"""
    w = world
    STARTS[start](w, "s_a", "s_b")
    _release(w)
    _release(w, "s_b", "s_b")
    _publish_all_failed_and_written(w, "s_a,s_b", {"s_a", "s_b"})
    page = _none(w)
    _assert_hidden(page, "s_a")
    _assert_hidden(page, "s_b")


def _others(page, sid):
    """sid 以外の、ページに出ている物。"""
    name = NAMES[sid]
    return ([d for d in page.data if d["site"] != name], [d for d in page.disappeared if d["site"] != name],
            {k: v for k, v in page.summary.items() if k != sid})


@pytest.mark.parametrize("start", list(STARTS))
def test_aa9_written_page_keeps_the_other_sites(world, start):
    """AA9: 書いた回でも、ほかのサイトの掲載・消滅の欄・行と、ほかのサイトの解除は変わらない。"""
    w = world
    w.normal({**_all_ok(), "s_c": ok(item("s_c-old", "静岡県三島市テスト町3-5"))})     # 丙社に消滅の欄を作る
    STARTS[start](w, "s_a", "s_b")
    _release(w)
    _release(w, "s_b", "s_b")
    before = _others(_none(w), "s_a")
    assert w.page().gone("丙社"), "前提: 消滅の欄が無い"
    _publish_all_failed_and_written(w, "s_a", {"s_a"})
    assert _others(w.page(), "s_a") == before
    _assert_shown(w, _none(w), "s_b")


@pytest.mark.parametrize("kind", list(OTHER_FAILURES))
def test_aa9_released_site_failing_without_robots_writes_nothing(released_a, kind):
    """AA9・AA4: 解除済みサイトの robots 以外の失敗だけの全部失敗は、何も書かず解除が残る。"""
    w = released_a
    _assert_writes_nothing(w, "s_a", s_a=OTHER_FAILURES[kind]())
    _assert_shown(w, _none(w))


def _never_denied_published(w):
    _release(w)


def _voided_by_new_crawl(w):
    _crawl(w, "s_a")
    _release(w)
    _new_crawl_sources_only(w)


def _removed_by_partial_run(w):
    _crawl(w, "s_a")
    _release(w)
    assert _refresh(w, "s_a,s_b", deny={"s_a"}) == 10


UNRELEASED = {   # 名前: (準備, その後の none で甲社が隠れるか)
    "SOURCESで不可（手書き）": (lambda w: _hand(w, "s_a"), True),
    "SOURCESで不可（通常巡回）": (lambda w: _crawl(w, "s_a"), True),
    "不可でない": (lambda w: None, False),
    "不可でないサイトを本番で取った後": (_never_denied_published, False),
    "通常巡回の新しい不可で解除が無効": (_voided_by_new_crawl, True),
    "一部成功の回の再拒否で解除が消えた": (_removed_by_partial_run, True),
}


@pytest.mark.parametrize("case", list(UNRELEASED))
def test_aa9_all_failed_without_a_release_writes_nothing(world, case):
    """AA9・Z5: 解除の残らないサイトだけの全部失敗は、今までどおり何も書かない。"""
    w = world
    prepare, hidden = UNRELEASED[case]
    prepare(w)
    _assert_writes_nothing(w, "s_a", deny={"s_a"})
    if hidden:
        _assert_hidden(_none(w))
    else:
        _assert_shown(w, _none(w))


@pytest.mark.parametrize("other_denied", [False, True], ids=["乙社は不可でない", "乙社はSOURCESで不可"])
@pytest.mark.parametrize("start", list(STARTS))
def test_aa9_only_the_released_sites_own_denial_forces_the_write(world, start, other_denied):
    """AA9: 書くのは解除の残るサイト自身が不可の時だけ。乙社の不可や、甲社の500では書かない。"""
    w = world
    STARTS[start](w, *(["s_a", "s_b"] if other_denied else ["s_a"]))
    _release(w)
    _assert_writes_nothing(w, "s_b", deny={"s_b"})                              # 解除済みは選んでいない
    _assert_writes_nothing(w, "s_a,s_b", deny={"s_b"}, s_a=http(500))           # 解除済みは robots 以外の失敗
    page = _none(w)
    _assert_shown(w, page)
    if other_denied:
        _assert_hidden(page, "s_b")
    else:
        _assert_shown(w, page, "s_b")


@pytest.mark.parametrize("spec, behaviors", [("s_a", {}), ("s_a,s_b", {"s_b": http(500)})], ids=["単独", "複数"])
def test_aa9_preview_changes_neither_the_public_page_nor_the_release(released_a, spec, behaviors):
    """AA9: 確認用で不可と分かっただけでは、本番も解除も変わらない。"""
    w = released_a
    before = w.tree()
    assert _refresh(w, spec, publish=False, deny={"s_a"}, **behaviors) == 20
    assert w.changed(before) == {"reports/_preview.html"}
    _assert_hidden_in_this_run(w.page("_preview.html"), "s_a")
    _assert_shown(w, _none(w, publish=False))
    _assert_shown(w, _none(w))


@pytest.mark.parametrize("how", ["単独", "複数"])
def test_aa9_guard_still_stops_the_write(released_a, monkeypatch, how):
    """AA9・T9: 全部失敗で書く回でも、書く直前の守りで止まれば何も書かない（終了値2）。"""
    w = released_a
    other = w.data / "s_c.json"
    saved = other.read_bytes()

    def tamper():
        other.write_bytes(saved + b"\n")

    behaviors = {}
    if how == "単独":
        real = w._get

        def get(url):
            tamper()
            return real(url)

        monkeypatch.setattr(w, "_get", get)
        spec = "s_a"
    else:
        spec, behaviors = "s_a,s_b", {"s_b": {**failed(), "during": tamper}}
    before = w.tree()
    assert _refresh(w, spec, deny={"s_a"}, **behaviors) == 2
    assert other.read_bytes() != saved, "前提: 対象外の記録を変えていない"
    other.write_bytes(saved)
    assert w.changed(before) == set()


# ================================================================ AA10 SUMMARY の id が文字列でない
MISSING = object()
BAD_IDS = {"list": ["s_a"], "dict": {"s": "a"}, "数": 1, "null": None, "無し": MISSING}


def _set_summary_id(w, sid, value):
    def change(found):
        rows = json.loads(found.group(1))
        row = next(r for r in rows if r["id"] == sid)
        if value is MISSING:
            del row["id"]
        else:
            row["id"] = value
        return "const SUMMARY=" + json.dumps(rows, ensure_ascii=False) + ";\n"

    path = w.reports / "index.html"
    text, count = re.subn(r"const SUMMARY=(.*?);\n", change, path.read_text(encoding="utf-8"))
    assert count == 1
    path.write_text(text, encoding="utf-8")


def _warnings(caplog):
    return len([r for r in caplog.records if r.levelno >= logging.WARNING])


@pytest.mark.parametrize("value", list(BAD_IDS))
@pytest.mark.parametrize("row", ["s_a", "s_c"], ids=["甲社の行", "丙社の行"])
@pytest.mark.parametrize("state", ["解除の後", "不可なし"])
def test_aa10_non_string_id_is_an_unreadable_summary(world, caplog, state, row, value):
    """AA10・Z4・Z8: id が文字列でなければ「読めない」。--publish は送る前に止め、確認用は警告だけ。"""
    w = world
    if state == "解除の後":
        _crawl(w, "s_a")
        _release(w)
    caplog.set_level(logging.WARNING)
    caplog.clear()
    assert _refresh(w, "s_b", publish=False) == 0
    clean = _warnings(caplog)
    _set_summary_id(w, row, BAD_IDS[value])

    before = w.tree()
    assert _refresh(w, "s_b") == 2
    assert w.sent == [] and w.changed(before) == set()

    caplog.clear()
    assert _refresh(w, "s_b", publish=False) == 0
    assert _warnings(caplog) > clean
    assert w.changed(before) <= {"reports/_preview.html"}
    if state == "解除の後":                          # 読めないので解除を知れず、SOURCES.md どおり
        _assert_hidden(w.page("_preview.html"))
