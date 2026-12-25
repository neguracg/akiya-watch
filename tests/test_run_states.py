# -*- coding: utf-8 -*-
"""契約C: run() が状態どおりに保存・消滅・unseen・行・終了値を扱う。daily.yml の終了値の通し方。

# @owns 「失敗した回で保存・検出日・消滅が変わらない」保証を run() の入口から確かめる独立試験

正本: docs/tasks/20261225_contract.md の C（設計の受入 B1・B6・B8・B9・B13）。
data・reports・urls.yaml は tmp_path に向ける。ネットワーク・実時間は使わない。
"""
import ast
import json
import logging
import os
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest
import yaml

import fetchstate as fs
import pacing
import synth_pages as sp
import watch

ROOT = Path(__file__).resolve().parent.parent
OLD_SEEN, OLD_FETCHED = "2024-01-05", "2024-03-07"
LIFULL = "https://www.homes.co.jp/kodate/chuko/shizuoka/numazu-city/list/"
LIFULL_PAGE1 = sp.doc('<div class="mod-mergeBuilding--sale"><span class="bukkenName">沼津市大岡1</span>'
                      '<a href="/kodate/b-1/">詳細</a></div>', head=f'<link rel="next" href="{LIFULL}?page=2">')


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    pacing._RESUME.clear()
    monkeypatch.setattr(watch, "robots_allowed", lambda url, session: "deny" not in url)
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    yield
    pacing._RESUME.clear()


# ------------------------------------------------------------------ 道具
def prop(name):
    return watch._make_record(f"https://p.example/{name}", f"物件 {name}", 1000, 200.0, False, "土地", sp.FILTERS,
                              location="静岡県沼津市大岡")


def record(p):
    return {"first_seen": OLD_SEEN, "last_seen": OLD_FETCHED, "location": p["location"],
            "price_man": p["price_man"], "area_sqm": p["area_sqm"], "url": p["url"], "text": p["text"],
            "verdict": p["verdict"]}


def cards(names=(), state=fs.DONE, declared=None, raw=None, unreadable=0, ending="end"):
    out = fs.Cards(prop(n) for n in names)
    out.state, out.declared, out.unreadable = state, declared, unreadable
    out.raw = len(out) if raw is None else raw
    out.ending, out.pages = ending, 1
    return out


def returns(value):
    def adapter(*a):
        if isinstance(value, BaseException):
            raise value
        return value
    return adapter


def url_of(sid):
    return f"https://{sid.replace('_', '-')}.example/list/"


def seed(env, sid, keys=(), unseen=()):
    """前回の成功分を置く。"""
    data = {"keys": {prop(n)["key"]: record(prop(n)) for n in keys}, "hash": "x",
            "fetched_at": f"{OLD_FETCHED}T07:00:00"}
    if unseen:
        data["unseen"] = {prop(n)["key"]: record(prop(n)) for n in unseen}
    (env["snap"] / f"{sid}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def snap(env, sid):
    return json.loads((env["snap"] / f"{sid}.json").read_text(encoding="utf-8"))


def arch(env, sid):
    path = env["arch"] / f"{sid}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def files(env):
    return {f"{d}/{p.name}": p.read_bytes() for d in ("snap", "arch") for p in env[d].iterdir()}


def k(*names):
    return {prop(n)["key"] for n in names}


def setup(monkeypatch, tmp_path, adapters, fetch=lambda url, s: (200, sp.doc("<p>list</p>"))):
    """adapters: site id -> アダプタ（None は監視のみ）。"""
    env = sp.setup_run(monkeypatch, tmp_path, [sp.site(sid, url_of(sid)) for sid in adapters])
    monkeypatch.setattr(watch, "get_adapter", lambda sid: adapters[sid])
    monkeypatch.setattr(watch, "fetch", fetch)
    return env


def run(env):
    env["rc"] = watch.run(dry_run=False, only="")
    env["by_id"] = {r["id"]: r for r in env["rows"]}
    return env


def gone_urls(env):
    return {a["url"] for _, a, _, _ in env["gone"]}


def reports_text(env):
    return "".join(p.read_text(encoding="utf-8-sig") for p in env["rep"].iterdir())


# ------------------------------------------------------------------ C1・C2 保存しない状態
# C1・C2・B1: 失敗・部分の回は保存関数を呼ばず、snapshot・archive・unseen が1バイトも変わらない
@pytest.mark.parametrize("outcome,state,reason", [
    ([], fs.FAILED, "根拠なし"),
    (None, fs.FAILED, "根拠なし"),
    (fs.Incomplete(fs.PARTIAL, "R-partial", 2, 500), fs.PARTIAL, "R-partial"),
    (fs.Incomplete(fs.FAILED, "R-failed", 1, 200), fs.FAILED, "R-failed"),
    (ValueError("boom"), fs.FAILED, "ValueError"),
], ids=["素の一覧", "None", "部分", "失敗", "例外"])
def test_unsuccessful_run_changes_nothing(monkeypatch, tmp_path, outcome, state, reason):
    env = setup(monkeypatch, tmp_path, {"a": returns(outcome)})
    seed(env, "a", keys=["p1", "p2"], unseen=["p3"])
    before, saved = files(env), []
    for name in ("save_snapshot", "save_archive"):
        monkeypatch.setattr(watch, name, lambda sid, data: saved.append(sid))
    run(env)
    row = env["by_id"]["a"]
    assert (row["state"], saved, files(env), env["rc"]) == (state, [], before, 2)
    assert reason in row["reason"] and row["props"] == [] and env["gone"] == []
    assert row["last_success"] == OLD_FETCHED


# C1・F4: 遮断・robots拒否がアダプタから出たら失敗。理由を書き、前回分は1バイトも変えない
@pytest.mark.parametrize("exc,word", [(watch.BotBlocked("blocked"), "遮断"),
                                      (fs.RobotsDenied("https://a.example/list/"), "robots制限")],
                         ids=["BotBlocked", "RobotsDenied"])
def test_blocked_or_denied_adapter_loses_nothing(monkeypatch, tmp_path, exc, word):
    env = setup(monkeypatch, tmp_path, {"a": returns(exc)})
    seed(env, "a", keys=["p1", "p2"])
    before = files(env)
    run(env)
    row = env["by_id"]["a"]
    assert (row["state"], files(env), env["gone"], env["rc"]) == (fs.FAILED, before, [], 2)
    assert word in row["reason"]


# C1: 1頁目が非200・接続エラーなら失敗。http と「要確認」等の既存の行は保つ
@pytest.mark.parametrize("status", [500, 404, 403, 0])
def test_first_page_http_failure(monkeypatch, tmp_path, status):
    env = setup(monkeypatch, tmp_path, {"a": returns(cards(["p1"]))}, fetch=lambda url, s: (status, "x"))
    seed(env, "a", keys=["p1", "p2"])
    before = files(env)
    row = run(env)["by_id"]["a"]
    assert (row["state"], files(env), env["rc"]) == (fs.FAILED, before, 2)
    assert row["http"] == (status or "ERROR") and row["phase2"] is True and row["last_success"] == OLD_FETCHED


# C1: アダプタの例外はそのサイトだけ失敗にし、全文をログに出して次へ進む
def test_adapter_exception_is_isolated_and_logged(monkeypatch, tmp_path, caplog):
    env = setup(monkeypatch, tmp_path, {"a": returns(KeyError("boom-xyz")), "b": returns(cards(["p1"]))})
    with caplog.at_level(logging.INFO):
        run(env)
    row = env["by_id"]["a"]
    assert row["state"] == fs.FAILED and "例外" in row["reason"] and "KeyError" in row["reason"]
    assert "boom-xyz" in caplog.text and "Traceback" in caplog.text
    assert set(snap(env, "b")["keys"]) == k("p1") and env["rc"] == 1


# ------------------------------------------------------------------ 保存して消滅にする状態
# C2・B8: 完了・対象0件・正常0は保存し、無くなった物件は消滅にする
@pytest.mark.parametrize("result,left", [
    (cards(["p1"]), ["p1"]),
    (cards([], fs.OUT_OF_SCOPE, raw=5), []),
    (cards([], fs.ZERO, raw=0, ending="zero"), []),
], ids=["完了", "対象0件", "正常0"])
def test_complete_states_save_and_vanish(monkeypatch, tmp_path, result, left):
    env = setup(monkeypatch, tmp_path, {"a": returns(result)})
    seed(env, "a", keys=["p1", "p2"], unseen=["p3"])
    run(env)
    lost = [n for n in ("p1", "p2", "p3") if n not in left]       # C4: unseen もここで初めて消滅
    assert set(snap(env, "a")["keys"]) == k(*left)
    assert not snap(env, "a").get("unseen")
    assert set(arch(env, "a")) == k(*lost)
    assert {r["removed_on"] for r in arch(env, "a").values()} == {date.today().isoformat()}
    assert gone_urls(env) == {prop(n)["url"] for n in lost}
    assert env["by_id"]["a"]["state"] == result.state and env["rc"] == 0


# ------------------------------------------------------------------ C3・C4 上限・範囲制限と unseen
# C3・B9: 見えなくなった物件は消滅にせず unseen へ。画面・件数に出さず、自動で削除もしない
def test_limited_moves_missing_items_to_unseen(monkeypatch, tmp_path):
    env = setup(monkeypatch, tmp_path, {"a": returns(cards(["p1"], fs.LIMITED, ending="cap"))})
    seed(env, "a", keys=["p1", "UNSEEN-MARK"], unseen=["VERY-OLD"])
    for _ in range(2):                                             # 繰り返しても残る
        run(env)
        s = snap(env, "a")
        assert set(s["keys"]) == k("p1") and set(s["unseen"]) == k("UNSEEN-MARK", "VERY-OLD")
        for name in ("UNSEEN-MARK", "VERY-OLD"):
            kept = s["unseen"][prop(name)["key"]]
            assert (kept["first_seen"], kept["url"], kept["price_man"]) == (OLD_SEEN, prop(name)["url"], 1000)
        assert arch(env, "a") == {} and env["gone"] == []
    row = env["by_id"]["a"]
    assert (row["state"], row["raw"], len(row["props"]), env["rc"]) == (fs.LIMITED, 1, 1, 0)
    assert "UNSEEN-MARK" not in reports_text(env) and "VERY-OLD" not in reports_text(env)


# C4・B9: 戻った物件は元の検出日で新着に数えず、unseen から外す
@pytest.mark.parametrize("state", [fs.DONE, fs.LIMITED])
def test_item_back_from_unseen_keeps_first_seen(monkeypatch, tmp_path, state):
    env = setup(monkeypatch, tmp_path, {"a": returns(cards(["p1", "back", "fresh"], state))})
    seed(env, "a", keys=["p1"], unseen=["back"])
    run(env)
    row = env["by_id"]["a"]
    assert {p["url"]: p["first_seen"] for p in row["props"]}[prop("back")["url"]] == OLD_SEEN
    assert [p["url"] for p in row["added_items"]] == [prop("fresh")["url"]] and row["added_cnt"] == 1
    s = snap(env, "a")
    assert s["keys"][prop("back")["key"]]["first_seen"] == OLD_SEEN and not s.get("unseen")
    assert arch(env, "a") == {}


# ------------------------------------------------------------------ C5 監視のみ
# C5: アダプタの無いサイトは監視のみ。200 は今と同じハッシュ保存で、失敗に数えない
def test_watch_only_site(monkeypatch, tmp_path):
    html = sp.doc("<p>hello</p>")
    env = setup(monkeypatch, tmp_path, {"a": None}, fetch=lambda url, s: (200, html))
    run(env)
    assert (env["by_id"]["a"]["state"], env["rc"]) == (fs.WATCH, 0)
    assert snap(env, "a")["hash"] == watch.page_hash(html) and snap(env, "a")["keys"] == {}


def test_watch_only_site_non_200_saves_nothing(monkeypatch, tmp_path):
    env = setup(monkeypatch, tmp_path, {"a": None}, fetch=lambda url, s: (500, "x"))
    run(env)
    assert files(env) == {} and env["rc"] == 2


# ------------------------------------------------------------------ C6 行と表示
ROW_KEYS = {"id", "name", "url", "yaml_status", "tab", "http", "raw", "price_cnt", "area_cnt", "fit_cnt", "ng_cnt",
            "added_cnt", "note", "phase2", "props", "fits", "ng_items", "added_items", "promote", "mode",
            "state", "reason", "declared", "fetched", "last_success"}


# C6: 行は state・reason・declared・fetched(=U)・last_success を持ち、既存のキーを保つ
def test_row_fields(monkeypatch, tmp_path):
    env = setup(monkeypatch, tmp_path, {"a": returns(cards(["p1"], declared=9, raw=7)),
                                        "b": returns(fs.Incomplete(fs.PARTIAL, "R", 2, 500)),
                                        "deny": returns(cards(["p1"]))})
    run(env)
    for row in env["rows"]:
        assert ROW_KEYS <= set(row), row["id"]
    a, b, d = (env["by_id"][s] for s in ("a", "b", "deny"))
    assert (a["declared"], a["fetched"], a["last_success"]) == (9, 7, date.today().isoformat())
    assert b["last_success"] == "" and b["http"] == 200
    assert (d["http"], d["state"]) == ("robots制限", fs.FAILED) and "robots" in d["note"]


# B・C6: 所在地を読めないカードがあっても完了で、件数を備考に出す
def test_unreadable_count_is_noted(monkeypatch, tmp_path):
    env = setup(monkeypatch, tmp_path, {"a": returns(cards(["p1"], raw=4322, unreadable=4321))})
    row = run(env)["by_id"]["a"]
    assert row["state"] == fs.DONE and "4321" in row["note"] + row["reason"]


# C6: 状態・宣言・取得・最終成功日・理由が SOURCES.md と画面に出る
def test_sources_md_and_page_show_state(monkeypatch, tmp_path):
    env = setup(monkeypatch, tmp_path, {
        "a": returns(cards(["p1"], declared=7777, raw=6666)),
        "b": returns(fs.Incomplete(fs.PARTIAL, "ZZREASON-1", 2, 500))})
    seed(env, "b", keys=["p2"])
    run(env)
    md = (env["base"] / "SOURCES.md").read_text(encoding="utf-8")
    lines = {sid: next(ln for ln in md.splitlines() if url_of(sid) in ln) for sid in ("a", "b")}
    for text in (fs.DONE, "7777", "6666", date.today().isoformat()):
        assert text in lines["a"], text
    for text in (fs.PARTIAL, "ZZREASON-1", OLD_FETCHED):
        assert text in lines["b"], text
    assert "ZZREASON-1" in (env["rep"] / "index.html").read_text(encoding="utf-8")


# C6: 時間切れで順番が来なかったサイトにも「未実行」の行を作る。前回分は変えない
def test_sites_not_reached_get_a_not_run_row(monkeypatch, tmp_path):
    env = None

    def slow(*a):
        env["offset"][0] += watch.RUN_WALLCLOCK_LIMIT + 1
        return cards(["p1"])

    env = setup(monkeypatch, tmp_path, {"a": slow, "b": returns(cards(["p9"]))})
    seed(env, "b", keys=["p2"])
    before = (env["snap"] / "b.json").read_bytes()
    run(env)
    row = env["by_id"]["b"]
    assert (row["state"], row["http"], row["last_success"], row["props"]) == (fs.NOT_RUN, None, OLD_FETCHED, [])
    assert ROW_KEYS <= set(row) and (env["snap"] / "b.json").read_bytes() == before
    assert env["rc"] == 1
    assert fs.NOT_RUN in next(ln for ln in (env["base"] / "SOURCES.md").read_text(encoding="utf-8").splitlines()
                              if url_of("b") in ln)


# C6: 回数制限の冷却が実行上限を超えて打ち切られたサイトにも行を作る
def test_rate_limit_give_up_at_deadline_still_has_rows(monkeypatch, tmp_path):
    sites = [sp.site(f"lifull_chuko_{n}", f"https://www.homes.co.jp/{n}/") for n in ("a", "b")]
    env = sp.setup_run(monkeypatch, tmp_path, sites)
    monkeypatch.setattr(watch, "fetch", lambda url, s: (202, ""))
    monkeypatch.setattr(watch, "RUN_WALLCLOCK_LIMIT", 100)
    run(env)
    assert set(env["by_id"]) == {"lifull_chuko_a", "lifull_chuko_b"}
    a, b = (env["by_id"][f"lifull_chuko_{n}"] for n in ("a", "b"))
    assert (a["state"], a["http"]) == (fs.FAILED, 202)
    assert (b["state"], b["http"]) == (fs.NOT_RUN, None) and env["rc"] == 2


# F9: LIFULLの1頁目が202のまま諦めたら失敗（http=202）
def test_lifull_first_page_202_exhausted_is_failed(monkeypatch, tmp_path):
    env = sp.setup_run(monkeypatch, tmp_path, [sp.site("lifull_chuko_t", LIFULL)])
    monkeypatch.setattr(watch, "fetch", lambda url, s: (202, ""))
    run(env)
    row = env["by_id"]["lifull_chuko_t"]
    assert (row["state"], row["http"], env["rc"]) == (fs.FAILED, 202, 2)


# F9: 途中の頁が202のまま諦めた・時間切れになった時は部分。前回分は変えない
@pytest.mark.parametrize("how", ["202を使い切る", "202で実行上限", "1頁目の後に時間切れ"])
def test_lifull_later_page_given_up_is_partial(monkeypatch, tmp_path, how):
    env = sp.setup_run(monkeypatch, tmp_path, [sp.site("lifull_chuko_t", LIFULL)])
    if how == "202で実行上限":
        monkeypatch.setattr(watch, "RUN_WALLCLOCK_LIMIT", 100)

    def fetch(url, session):
        if "page=2" in url:
            return 202, ""
        if how == "1頁目の後に時間切れ":
            env["offset"][0] += watch.RUN_WALLCLOCK_LIMIT + 1
        return 200, LIFULL_PAGE1

    monkeypatch.setattr(watch, "fetch", fetch)
    seed(env, "lifull_chuko_t", keys=["p1"])
    before = files(env)
    run(env)
    assert (env["by_id"]["lifull_chuko_t"]["state"], files(env), env["gone"]) == (fs.PARTIAL, before, [])


# ------------------------------------------------------------------ C7 戻り値と終了コード
def outcome(kind):
    return {"done": returns(cards(["p1"])), "zero": returns(cards([], fs.ZERO)),
            "out": returns(cards([], fs.OUT_OF_SCOPE, raw=1)), "limited": returns(cards(["p1"], fs.LIMITED)),
            "watch": None, "partial": returns(fs.Incomplete(fs.PARTIAL, "R", 2, 500)),
            "failed": returns(fs.Incomplete(fs.FAILED, "R", 1, 200)), "deny": returns(cards(["p1"]))}[kind]


@pytest.mark.parametrize("kinds,rc", [
    (["done", "zero", "out", "limited", "watch"], 0), (["watch"], 0),
    (["partial", "done"], 1), (["partial", "zero"], 1), (["failed", "limited"], 1), (["deny", "out"], 1),
    (["failed", "watch"], 1),
    (["partial"], 2), (["failed"], 2), (["deny"], 2), (["partial", "failed", "deny"], 2),
], ids=lambda v: "+".join(v) if isinstance(v, list) else str(v))
def test_return_code(monkeypatch, tmp_path, kinds, rc):
    env = setup(monkeypatch, tmp_path, {kind: outcome(kind) for kind in kinds})
    assert run(env)["rc"] == rc


# C7・HO06 T1: main は run の結果を exit_code で読み替えて返し、起動部はその値で終了する
def test_main_block_uses_exit_code(monkeypatch, tmp_path):
    for kinds, code in ((["done"], 0), (["done", "failed"], 10), (["failed"], 20)):
        folder = tmp_path / str(code)
        folder.mkdir()
        with monkeypatch.context() as patch:
            setup(patch, folder, {kind: outcome(kind) for kind in kinds})
            assert watch.main([]) == code, kinds

    def bypass(*a, **k):
        raise AssertionError("起動部が main を通らずに実行した")

    tree = ast.parse((ROOT / "watch.py").read_text(encoding="utf-8"))
    block = next(n for n in tree.body if isinstance(n, ast.If) and "__main__" in ast.dump(n.test))
    names = {**vars(watch), "__name__": "__main__", "main": lambda *a, **k: 37, "run": bypass, "rebuild": bypass}
    with pytest.raises(SystemExit) as stopped:     # 起動部の本体だけを、main を差し替えて実行する
        exec(compile(ast.Module(body=block.body, type_ignores=[]), "watch.py", "exec"), names)
    assert stopped.value.code == 37


# ------------------------------------------------------------------ C8 保存の失敗・壊れた記録
# C8・F8: 壊れた data/archive も握りつぶさず、上書きしない
def test_broken_archive_escapes_run(monkeypatch, tmp_path):
    env = setup(monkeypatch, tmp_path, {"a": returns(cards(["p1"]))})
    seed(env, "a", keys=["p1", "p2"])
    (env["arch"] / "a.json").write_text('{"x": ', encoding="utf-8")
    before = files(env)
    with pytest.raises(ValueError):
        watch.run(dry_run=False, only="")
    assert files(env) == before


# C8・F11: 中身を書き出せなくても、元を壊さず一時ファイルを残さない
@pytest.mark.parametrize("fn,folder", [("save_snapshot", "snap"), ("save_archive", "arch")])
def test_unwritable_data_leaves_no_temporary_file(monkeypatch, tmp_path, fn, folder):
    env = setup(monkeypatch, tmp_path, {})
    (env[folder] / "a.json").write_text('{"old": 1}', encoding="utf-8")
    before = files(env)
    with pytest.raises(TypeError):
        getattr(watch, fn)("a", {"new": object()})
    assert files(env) == before


# C8: 壊れたスナップショットは握りつぶさず run() の外へ出し、上書きしない
@pytest.mark.parametrize("result", [cards(["p1"]), fs.Incomplete(fs.PARTIAL, "R", 2, 500)], ids=["完了", "部分"])
def test_broken_snapshot_escapes_run(monkeypatch, tmp_path, result):
    env = setup(monkeypatch, tmp_path, {"a": returns(result)})
    (env["snap"] / "a.json").write_text('{"keys": {', encoding="utf-8")
    with pytest.raises(ValueError):
        watch.run(dry_run=False, only="")
    assert (env["snap"] / "a.json").read_text(encoding="utf-8") == '{"keys": {'


def _break_replace(monkeypatch, *dirs):
    """一時ファイルからの置き換えを失敗させる（直接上書きする実装は例外にならず試験が落ちる）。"""
    for name in ("replace", "rename"):
        real = getattr(os, name)

        def boom(src, dst, *a, _real=real, **kw):
            if any(str(d) in str(dst) for d in dirs):
                raise OSError("disk full")
            return _real(src, dst, *a, **kw)

        monkeypatch.setattr(os, name, boom)


# C8・F11: 書き込みは一時ファイルから置き換え、途中で失敗しても元を壊さず一時ファイルを残さない
@pytest.mark.parametrize("fn,folder", [("save_snapshot", "snap"), ("save_archive", "arch")])
def test_save_is_atomic(monkeypatch, tmp_path, fn, folder):
    env = setup(monkeypatch, tmp_path, {})
    path = env[folder] / "a.json"
    path.write_text('{"old": 1}', encoding="utf-8")
    _break_replace(monkeypatch, env[folder])
    with pytest.raises(OSError):
        getattr(watch, fn)("a", {"new": 2})
    assert path.read_text(encoding="utf-8") == '{"old": 1}'
    assert [p.name for p in env[folder].iterdir()] == ["a.json"]


# C8: 保存の失敗は「そのサイトの例外」に丸めず run() の外へ出す
def test_save_failure_escapes_run(monkeypatch, tmp_path):
    env = setup(monkeypatch, tmp_path, {"a": returns(cards(["p1"]))})
    seed(env, "a", keys=["p2"])
    before = files(env)
    _break_replace(monkeypatch, env["snap"], env["arch"])
    with pytest.raises(OSError):
        watch.run(dry_run=False, only="")
    assert files(env) == before


# ------------------------------------------------------------------ 実アダプタを通す一貫試験
def real_site(monkeypatch, tmp_path, key, sid):
    env = sp.setup_run(monkeypatch, tmp_path, [sp.site(sid, sp.SITES[key]["base"])])
    env["second"] = (200, sp.listing(key, 2))

    def fetch(url, session):
        if sp.page_no(url) == 1:
            return 200, sp.listing(key, 1)
        if isinstance(env["second"], BaseException):
            raise env["second"]
        return env["second"]

    monkeypatch.setattr(watch, "fetch", fetch)
    return env


def age(env, sid):
    """保存済みの検出日を過去にする（書き換わったら分かるように）。"""
    s = snap(env, sid)
    for r in s["keys"].values():
        r["first_seen"] = OLD_SEEN
    (env["snap"] / f"{sid}.json").write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")


# B1・B6（12/19・12/22・12/23の形）: 2頁目の失敗で保存・検出日・消滅が変わらず、理由がログに出る
@pytest.mark.parametrize("key,sid", [("resort_bukken", "resortbukken_t"), ("resort_estate", "resort_estate_t"),
                                     ("sest", "sest_t")])
@pytest.mark.parametrize("status", [500, 0])
def test_end_to_end_second_page_failure(monkeypatch, tmp_path, caplog, key, sid, status):
    env = real_site(monkeypatch, tmp_path, key, sid)
    run(env)
    assert (env["by_id"][sid]["state"], len(snap(env, sid)["keys"])) == (fs.DONE, 4)
    age(env, sid)
    before = files(env)
    env["second"] = (status, "")
    with caplog.at_level(logging.WARNING):
        run(env)
    assert (env["by_id"][sid]["state"], files(env), env["gone"], env["rc"]) == (fs.PARTIAL, before, [], 2)
    assert any(sid in r.getMessage() and str(status) in r.getMessage() for r in caplog.records
               if r.levelno >= logging.WARNING)
    env["second"] = (200, sp.listing(key, 2))                     # 正常な再実行は落とさない
    run(env)
    row = env["by_id"][sid]
    assert (row["state"], row["added_cnt"], env["gone"]) == (fs.DONE, 0, [])
    assert {r["first_seen"] for r in snap(env, sid)["keys"].values()} == {OLD_SEEN}


# B9: robots拒否で見えなくなった2頁目は unseen へ移り、戻ると元の検出日になる
def test_end_to_end_limited_round_trip(monkeypatch, tmp_path):
    sid = "resort_estate_t"
    env = real_site(monkeypatch, tmp_path, "resort_estate", sid)
    run(env)
    age(env, sid)
    env["second"] = fs.RobotsDenied("https://resort-estate.com/select/mode:shizuoka/page:2")
    run(env)
    s = snap(env, sid)
    assert (env["by_id"][sid]["state"], len(s["keys"]), len(s["unseen"])) == (fs.LIMITED, 2, 2)
    assert arch(env, sid) == {} and env["gone"] == [] and env["rc"] == 0
    env["second"] = (200, sp.listing("resort_estate", 2))
    run(env)
    s = snap(env, sid)
    assert env["by_id"][sid]["added_cnt"] == 0 and not s.get("unseen")
    assert [r["first_seen"] for r in s["keys"].values()] == [OLD_SEEN] * 4


# B6・F5: LIFULL（pacing の継続頁）の200・202以外は取り直さず部分
@pytest.mark.parametrize("status", [404, 500, 403, 0])
def test_end_to_end_lifull_second_page_failure(monkeypatch, tmp_path, status):
    env = sp.setup_run(monkeypatch, tmp_path, [sp.site("lifull_chuko_t", LIFULL)])
    asked = []

    def fetch(url, session):
        asked.append(url)
        return (status, "") if "page=2" in url else (200, LIFULL_PAGE1)

    monkeypatch.setattr(watch, "fetch", fetch)
    seed(env, "lifull_chuko_t", keys=["p1"])
    before = files(env)
    run(env)
    assert (env["by_id"]["lifull_chuko_t"]["state"], files(env), env["gone"]) == (fs.PARTIAL, before, [])
    assert asked == [LIFULL, LIFULL + "?page=2"]


# ------------------------------------------------------------------ C9 daily.yml
def _bash():
    if os.name != "nt":
        return shutil.which("bash")
    git = shutil.which("git")            # System32 の bash（WSL）は使わない
    for up in Path(git).parents if git else ():
        if (up / "bin" / "bash.exe").exists():
            return str(up / "bin" / "bash.exe")
    return None


def _steps():
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "daily.yml").read_text(encoding="utf-8"))
    return wf["jobs"]["crawl"]["steps"]


# C9・B13: 終了値 0・10・20 の時だけコミットへ進み、それ以外はジョブを失敗させる
@pytest.mark.parametrize("rc,passes", [(0, True), (10, True), (20, True), (1, False), (2, False), (137, False)])
def test_daily_workflow_passes_only_known_exit_codes(tmp_path, rc, passes):
    bash = _bash()
    assert bash, "bash が見つからない"
    (step,) = [s for s in _steps() if "watch.py" in s.get("run", "")]
    script = "python() { return $FAKE_RC; }\npython3() { return $FAKE_RC; }\n" + step["run"]
    env = {**os.environ, "FAKE_RC": str(rc), "GITHUB_OUTPUT": "gh_output", "GITHUB_ENV": "gh_env"}
    flags = ["-e", "-o", "pipefail"] if step.get("shell") == "bash" else ["-e"]     # GitHubの既定の呼び方
    done = subprocess.run([bash, "--noprofile", "--norc", *flags], input=script.encode("utf-8"),
                          env=env, cwd=tmp_path, capture_output=True, timeout=30)
    assert (done.returncode == 0) is passes, done.stderr.decode("utf-8", "replace")


# C9: 失敗を無視してコミットする抜け道が無い
def test_daily_workflow_has_no_bypass_to_commit():
    steps = _steps()
    assert not any(s.get("continue-on-error") for s in steps)
    commit = next(s for s in steps if "git commit" in s.get("run", ""))
    assert "always()" not in str(commit.get("if", "")) and "failure()" not in str(commit.get("if", ""))
