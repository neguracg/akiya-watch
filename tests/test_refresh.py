# -*- coding: utf-8 -*-
"""対象を選んだ更新の、対象の選び方と拒否。AW-20261226-HO06

根拠は docs/tasks/20261226_ho06_contract.md の T1・T3・T4・T8（受入 X3）。
期待値はこの契約からだけ決めている。通信はしない。
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import refresh
from refresh_harness import NEW_COLS, OLD_COLS, make, make_world, marked
from test_kodate_result import APPROVED

ROOT = Path(__file__).resolve().parent.parent
MISSING = object()


# ---------------------------------------------------------------- T3・T8 choose
def _sites(*specs):
    return [{"id": sid, "url": f"https://{host}/list/{sid}/", **({} if mark is None else {"refresh": mark})}
            for sid, host, mark in specs]


PLAIN = _sites(("a", "a.example", "ok"), ("b", "b.example", None), ("c", "c.example", "ok"),
               ("d", "d.example", "ok"))


@pytest.mark.parametrize("spec, expected", [
    ("none", []), ("ok", ["a", "c", "d"]), ("a", ["a"]), ("d,a", ["a", "d"]), ("d,a,d", ["a", "d"])])
def test_choose_returns_ids_in_yaml_order_without_duplicates(spec, expected):
    """T3: none＝空、ok＝印の全部。urls.yaml の順・重複なし。"""
    assert refresh.choose(spec, PLAIN) == expected


@pytest.mark.parametrize("spec", [
    "", ",", "a,", ",a", "a,,c",                        # 空文字・空の要素
    "zzz", "a,zzz",                                     # 知らない id
    "b", "a,b",                                         # 印の無い id
    "none,a", "a,none", "ok,a", "a,ok"])                # none・ok と id の混在
def test_choose_refuses(spec):
    """T3: 拒否。"""
    with pytest.raises(refresh.Refused):
        refresh.choose(spec, PLAIN)


def test_choose_ok_without_any_mark_is_refused_but_none_is_not():
    """T3: ok で印が0件は拒否。none は印に関係なく空。"""
    sites = _sites(("a", "a.example", None), ("b", "b.example", None))
    assert refresh.choose("none", sites) == []
    with pytest.raises(refresh.Refused):
        refresh.choose("ok", sites)


@pytest.mark.parametrize("mark", ["no", True, "", None])
def test_only_refresh_ok_is_a_mark(mark):
    """T3・T4: 印は `refresh: ok` だけ。ほかの値は印の無い物と同じ。"""
    sites = _sites(("a", "a.example", "ok")) + [{"id": "b", "url": "https://b.example/", "refresh": mark}]
    assert refresh.choose("ok", sites) == ["a"]
    with pytest.raises(refresh.Refused):
        refresh.choose("b", sites)


UNDECIDED_HOSTS = ["homes.co.jp", "www.homes.co.jp", "a.b.homes.co.jp", "WWW.HOMES.CO.JP",
                   "www.homes.co.jp:443", "resort-estate.com", "www.resort-estate.com"]


@pytest.mark.parametrize("host", UNDECIDED_HOSTS)
@pytest.mark.parametrize("spec", ["u", "a,u", "ok"])
def test_undecided_domains_are_refused_even_with_a_mark(host, spec):
    """T8・T3: 判断待ちのドメインと下位ドメインは、印があっても拒否（ok も印の全部なので同じ）。"""
    sites = _sites(("a", "a.example", "ok"), ("u", host, "ok"))
    with pytest.raises(refresh.Refused):
        refresh.choose(spec, sites)


@pytest.mark.parametrize("host", ["nothomes.co.jp", "homes.co.jp.example", "myresort-estate.com"])
def test_lookalike_domains_are_not_undecided(host):
    """T8: 下位ドメインでない似た名前は対象外にしない。"""
    assert refresh.choose("u", _sites(("u", host, "ok"))) == ["u"]


def test_undecided_list_is_the_two_contracted_domains():
    """T8: 止め具に載るのは2つだけ（載せる・外すは決めない）。"""
    assert set(refresh.UNDECIDED) == {"homes.co.jp", "resort-estate.com"}


# ---------------------------------------------------------------- T4 本番の urls.yaml
@pytest.fixture(scope="module")
def real_config():
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    return yaml.load((ROOT / "urls.yaml").read_text(encoding="utf-8"), Loader=loader)


# BB1（T4 の10件＋第2・3便の3件）の承認の表から写した。APPROVED が増えても、ここを再確定しないと通らない
MARKED = {
    "kodate_result_ozaki_atami": "https://www.ozakiland.co.jp/sp-kodate/shizuoka/result/atami-city.html",
    "kodate_result_room_izunokuni": "https://www.room-assist.co.jp/kodate/shizuoka/result/izunokuni-city.html",
    "kodate_result_room_mishima": "https://www.room-assist.co.jp/kodate/shizuoka/result/mishima-city.html",
    "kodate_result_room_shimizu": "https://www.room-assist.co.jp/kodate/shizuoka/result/sunto_shimizu-city.html",
    "kodate_result_nirafu_izunokuni": "https://www.nirafu.co.jp/kodate/shizuoka/result/izunokuni-city.html",
    "kodate_result_coconest_susono": "https://www.suruga-coconest.jp/kodate/shizuoka/result/susono-city.html?page=1",
    "kodate_result_very_susono": "https://www.very-e.jp/kodate/shizuoka/result/susono-city.html",
    "kodate_result_kubota_susono": "https://www.office-kubota.jp/kodate/shizuoka/result/susono-city.html",
    "kodate_result_fstyle_mishima": "https://www.fudousanstyle.jp/kodate/shizuoka/result/mishima-city.html?page=1",
    "kodate_result_homepartners_shimizu": "https://www.homepartners-shizuoka.co.jp/kodate/shizuoka/result/sunto_shimizu-city.html",
    "kodate_result_sanyo_shizuoka": "https://www.sanyo-34.co.jp/kodate/shizuoka/result/",
    "kodate_result_asunarokan_mishima": "https://www.asunarokan.com/kodate/shizuoka/result/mishima-city.html",
    "kodate_result_turukame_shizuoka": "https://www.turukame-fudosan.com/kodate/shizuoka/result/",
}


def test_real_marks_are_exactly_the_thirteen_approved_sites(real_config):
    """T4・BB1・X3: 印は承認済み13件だけ。URLは承認した物のまま（APPROVED と一字一句同じ）。"""
    marks = {s["id"]: (s["url"], s["refresh"]) for s in real_config["sites"] if "refresh" in s}
    assert marks == {sid: (url, "ok") for sid, url in MARKED.items()}
    assert {sid: APPROVED.get(sid) for sid in MARKED} == MARKED
    assert not [e for e in real_config.get("sources_extra", []) if "refresh" in e]


def test_real_ok_selects_the_thirteen_in_yaml_order(real_config):
    """T3・BB1: 本番の設定の ok は13件。"""
    expected = [s["id"] for s in real_config["sites"] if s["id"] in MARKED]
    assert len(MARKED) == 13
    assert len(expected) == 13
    assert refresh.choose("ok", real_config["sites"]) == expected


def test_real_undecided_sites_cannot_be_selected(real_config):
    """T4・T8: 本番の LIFULL・日本マウントは id を指定しても選べない。"""
    held = [s for s in real_config["sites"]
            if s["url"].split("/")[2].endswith(("homes.co.jp", "resort-estate.com"))]
    assert held
    for s in held:
        assert "refresh" not in s
        with pytest.raises(refresh.Refused):
            refresh.choose(s["id"], real_config["sites"])


# ---------------------------------------------------------------- T3 main からの拒否
def _assert_refused(w, argv):
    before = w.tree()
    rc = w.cli(*argv)
    assert rc == 2
    assert w.sent == []
    assert w.changed(before) == set()


BAD_ARGS = [
    ["--refresh="], ["--refresh=,"], ["--refresh=s_a,"], ["--refresh=,s_a"], ["--refresh=s_a,,s_c"],
    ["--refresh=s_zzz"], ["--refresh=s_a,s_zzz"], ["--refresh=s_b"], ["--refresh=s_a,s_b"],
    ["--refresh=none,s_a"], ["--refresh=s_a,none"], ["--refresh=ok,s_a"], ["--refresh=s_a,ok"],
    ["--refresh=s_a", "--only=s_a"], ["--refresh=none", "--only=s_a"],
    ["--refresh=s_a", "--dry-run"], ["--refresh=s_a", "--rebuild"],
    ["--publish"], ["--publish", "--only=s_a"], ["--publish", "--dry-run"], ["--publish", "--rebuild"],
]


# --refresh があって --publish の無い組は、--publish を足した形も拒否する
REFUSED_ARGS = BAD_ARGS + [a + ["--publish"] for a in BAD_ARGS
                           if "--publish" not in a and any(x.startswith("--refresh") for x in a)]


@pytest.mark.parametrize("argv", REFUSED_ARGS, ids=[" ".join(a) for a in REFUSED_ARGS])
def test_refusal_sends_nothing_and_writes_nothing(make, argv):
    """T3・X3: 送信0・data/reports/SOURCES.md の全バイトが不変・終了値2。"""
    w = make_world(make)
    w.old_reports()
    _assert_refused(w, argv)


@pytest.mark.parametrize("argv", [["--refresh=none"], ["--refresh=s_a"], ["--refresh=ok"],
                                  ["--refresh=s_c,s_a", "--publish"]])
def test_accepted_counterparts_of_refusals(make, argv):
    """T3 の対照: 同じ世界で、条件を満たす指定は通る。"""
    w = make_world(make)
    assert w.cli(*argv) == 0


@pytest.mark.parametrize("value", [MISSING, None, -1, "7", 7.5, True],
                         ids=["無し", "null", "負", "文字", "小数", "真偽値"])
@pytest.mark.parametrize("argv", [["--refresh=s_a"], ["--refresh=none", "--publish"]], ids=["確認", "本番"])
def test_bad_stale_setting_is_refused(make, value, argv):
    """T3: stale_display_days が0以上の整数でなければ拒否（対象外が全部消えるため）。"""
    w = make_world(make)
    if value is MISSING:
        w.set_stale(None)     # 設定そのものが無い
    else:
        w.set_filter("stale_display_days", value)
    _assert_refused(w, argv)


@pytest.mark.parametrize("days, shown", [(0, False), (30, True)])
def test_non_negative_integer_stale_is_accepted(make, days, shown):
    """T3・T5 の対照: 0以上の整数なら通り、その日数を上限にする。"""
    w = make_world(make)
    w.set_stale(days)
    assert w.refresh("none", publish=True) == 0
    assert bool(w.page().items("丁社")) is shown      # 丁社の成功は2日前
    assert w.page().items("甲社")                     # 当日の成功は0日でも出る


def _break_sources(w, kind):
    path = w.base / "SOURCES.md"
    if kind == "無い":
        path.unlink()
    elif kind == "空":
        path.write_text("", encoding="utf-8")
    elif kind == "表が無い":
        path.write_text("# 監視ソース一覧\n\n最終更新: 2026-01-01\n", encoding="utf-8")
    elif kind == "読めない文字":
        path.write_bytes(b"\xff\xfe\x00\x81\x82|||")
    elif kind == "URL列が無い":
        w.write_sources(cols=[c for c in NEW_COLS if c != "URL"])
    elif kind == "最終HTTP列が無い":
        w.write_sources(cols=[c for c in NEW_COLS if c != "最終HTTP"])


@pytest.mark.parametrize("kind", ["無い", "空", "表が無い", "読めない文字", "URL列が無い", "最終HTTP列が無い"])
@pytest.mark.parametrize("argv", [["--refresh=s_a"], ["--refresh=none", "--publish"]], ids=["確認", "本番"])
def test_unreadable_sources_md_is_refused(make, kind, argv):
    """T3・T5: 前回の robots 不可を見られないので拒否。"""
    w = make_world(make)
    _break_sources(w, kind)
    _assert_refused(w, argv)


@pytest.mark.parametrize("cols", [OLD_COLS, NEW_COLS], ids=["古い版", "新しい版"])
def test_readable_sources_md_is_accepted(make, cols):
    """T5: 「取得状態」「理由」の列が無い版も読める。"""
    w = make_world(make)
    w.write_sources(cols=cols)
    assert w.refresh("none", publish=True) == 0


@pytest.mark.parametrize("host", ["www.homes.co.jp", "resort-estate.com", "sub.resort-estate.com"])
@pytest.mark.parametrize("spec", ["s_u", "s_a,s_u", "ok"])
def test_undecided_site_with_mark_is_refused_from_main(make, host, spec):
    """T8・X3: 印があっても入口で拒否し、1本も送らない。"""
    w = make_world(make, extra=[marked("s_u", "戊社", host=host)])
    _assert_refused(w, [f"--refresh={spec}", "--publish"])
    assert w.refresh("s_a", publish=True) == 0      # 対照: 選ばなければ通る
    assert not [u for u in w.sent if host in u]


def test_process_exit_code_and_script_entry(tmp_path):
    """T1・T3: `py watch.py` の終了値まで通る（送信の要らない指定だけ。別の写しで実行）。"""
    for source in ROOT.glob("*.py"):
        shutil.copy(source, tmp_path / source.name)
    (tmp_path / "urls.yaml").write_text(yaml.safe_dump({
        "filters": yaml.safe_load((ROOT / "urls.yaml").read_text(encoding="utf-8"))["filters"],
        "sites": [{"id": "s_a", "name": "甲社", "url": "https://a.invalid/list/", "channel": 1,
                   "kind": "試験", "status": "ok", "refresh": "ok"}]},
        allow_unicode=True, sort_keys=False), encoding="utf-8")
    (tmp_path / "SOURCES.md").write_text(
        "| " + " | ".join(OLD_COLS) + " |\n|" + "---|" * len(OLD_COLS) + "\n", encoding="utf-8")

    def run(*args):
        return subprocess.run([sys.executable, "watch.py", *args], cwd=tmp_path, capture_output=True,
                              timeout=40).returncode

    assert run("--refresh=none") == 0
    assert (tmp_path / "reports" / "_preview.html").exists()
    assert not (tmp_path / "reports" / "index.html").exists()
    assert run("--refresh=zzz") == 2
    assert run("--publish") == 2


# ---------------------------------------------------------------- W4 裁定
@pytest.mark.parametrize("spec", [" a", "a ", "a, c", "ok,ok", "none,ok"])
def test_w4_choose_refuses_spaces_and_repeated_keywords(spec):
    """W4: id の前後の空白・ok,ok・none,ok は拒否。"""
    with pytest.raises(refresh.Refused):
        refresh.choose(spec, PLAIN)


@pytest.mark.parametrize("spec", ["a", "none"])
def test_w4_choose_refuses_duplicate_ids_in_config(spec):
    """W4: urls.yaml の id の重複は拒否（選ばない id の重複でも）。"""
    with pytest.raises(refresh.Refused):
        refresh.choose(spec, PLAIN + _sites(("b", "b2.example", None)))


@pytest.mark.parametrize("case", ["idの重複", "okの重ね書き"])
def test_w4_refusal_from_main_sends_and_writes_nothing(make, case):
    """W4・T3: 入口でも送信0・書き込み0・終了値2。"""
    w = make_world(make)
    spec = "ok,ok"
    if case == "idの重複":
        spec = "s_a"
        path = w.base / "urls.yaml"
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
        config["sites"].append({**config["sites"][1], "url": "https://dup.example/list/"})
        path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
    _assert_refused(w, [f"--refresh={spec}", "--publish"])


def test_w4_empty_only_is_the_same_as_not_given(make):
    """W4: 空の --only= は指定なしと同じ。"""
    w = make_world(make)
    before = w.tree()
    assert w.cli("--refresh=s_a", "--only=", "--publish") == 0
    assert "reports/index.html" in w.changed(before)
    assert {d["site"] for d in w.page().data} == {"甲社", "乙社", "丙社", "丁社"}
