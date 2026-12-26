# -*- coding: utf-8 -*-
"""通常巡回の robots 不可を、選んで取れた --publish が解くこと・解かないこと。AW-20261226-HO07

根拠は docs/tasks/20261226_ho06_contract.md の AA1〜AA6（節目RV01 18806630 の R1）。AA は T5・Z4 より優先。
期待値は契約からだけ決めている。解除の持ち方（項目名・関数名）は見ず、入口（w.refresh・w.normal）と
書かれたページ・ファイルだけを見る。通信はしない。
"""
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
