"""独立試験 AW-20261225-HO02 / M-b `tools/check_ledger.py`。

原文: docs/tasks/20261225_r13_contract.md M-b（以下「契約」の規則1〜6）、
docs/tasks/20261225_coverage_expansion_design.md §1・§8 G1・G6（以下「設計」）、SPEC §13 AKIYA-R13-02。
問題の文面は契約が決めていないので、有無だけを見る。
最後の1本だけが実際の台帳を読む。それ以外は合成データで、通信しない。
"""
import copy
import csv
import importlib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent


def check(roster, pages, site_urls, **kwargs):
    mod = importlib.import_module("tools.check_ledger")
    return mod.check(roster, pages, site_urls, **kwargs)


def url(n):
    return f"https://example.invalid/{n}"


def biz(status, *, date="2026-12-25", source=url("basis"), ids=""):
    return {"商号": "合成", "調査状態": status, "確認日": date, "根拠URL": source, "ページID": ids}


def page(pid, stage, address=None):
    return {"ページID": pid, "段階": stage, "URL": address or url(pid)}


def ledger():
    """問題の無い台帳。各負例はここを1か所だけ崩す。"""
    roster = [
        biz("未調査", date="", source=""),
        biz("売買ページあり", ids="H01|H02"),
        biz("売買の公開なし"),
        biz("対象市町・種別なし"),
        biz("サイトなし", source=""),
        biz("取得不能（403）"),
        biz("重複（三島市の同一商号）"),
        biz("取得不能"),
        biz("重複"),
        biz("売買ページあり", ids="H03"),
    ]
    pages = [page("H01", "稼働"), page("H02", "承認済"), page("H03", "候補"),
             page("H04", "実測済"), page("H05", "技術可"), page("H06", "保留・不可"),
             page("H07", "承認済")]
    # 台帳に無い既存の登録サイトも混ぜる。
    sites = {url("H01"), url("H07"), url("registered-before")}
    return roster, pages, sites


# 守る: 契約「問題の文。無ければ空」。全ての状態語・段階語の正しい書き方と、同じ台帳の再実行。
def test_clean_ledger_has_no_problem_and_is_not_modified():
    roster, pages, sites = ledger()
    before = copy.deepcopy((roster, pages, sites))
    assert check(roster, pages, sites) == []
    assert check(roster, pages, sites) == []
    assert (roster, pages, sites) == before


def assert_problem(roster, pages, sites, **kwargs):
    got = check(roster, pages, sites, **kwargs)
    assert got and all(isinstance(x, str) and x for x in got)


# 守る: 規則1／設計§8 G1「状態の抜け0」。語は設計§1だけ。括弧は取得不能と重複だけ。
@pytest.mark.parametrize("status", [
    "", "調査中", "不明", "なし", "重複確認中", "サイトなし（閉鎖）", "未調査（保留）"])
def test_rule1_status_vocabulary(status):
    roster, pages, sites = ledger()
    roster[-2]["調査状態"] = status
    assert_problem(roster, pages, sites)


# 守る: 規則1「名簿の全行に調査状態がある」（列そのものが欠けた行）。
def test_rule1_missing_status_column():
    roster, pages, sites = ledger()
    del roster[-1]["調査状態"]
    assert_problem(roster, pages, sites)


# 守る: 規則2／設計§1「売買ページありには必ずページID」。区切りは | で、全てページ台帳にある。
@pytest.mark.parametrize("ids", ["", "H99", "H01|H99", "H99|H01"])
def test_rule2_sale_page_ids(ids):
    roster, pages, sites = ledger()
    roster[1]["ページID"] = ids
    assert_problem(roster, pages, sites)


# 守る: 規則3「ページIDに重複が無い」。
def test_rule3_duplicate_page_id():
    roster, pages, sites = ledger()
    pages.append(page("H03", "候補", url("another")))
    assert_problem(roster, pages, sites)


# 守る: 規則3「段階は設計§1の語」。保留・不可は1語。
@pytest.mark.parametrize("stage", ["", "保留", "不可", "承認", "稼働中", "調査中", "未調査"])
def test_rule3_stage_vocabulary(stage):
    roster, pages, sites = ledger()
    pages[2]["段階"] = stage
    assert_problem(roster, pages, sites)


# 守る: 規則4・5／設計§8 G6「足すURLは承認済でない限り urls.yaml に無い」と
# §1「稼働のページは urls.yaml にある」。段階6語 x 登録の有無 x 今回足した物か、の全組合せ。
@pytest.mark.parametrize("stage, listed, added, problem", [
    ("候補", False, False, False), ("候補", False, True, False),
    ("候補", True, False, False), ("候補", True, True, True),
    ("実測済", False, False, False), ("実測済", False, True, False),
    ("実測済", True, False, False), ("実測済", True, True, True),
    ("技術可", False, False, False), ("技術可", False, True, False),
    ("技術可", True, False, False), ("技術可", True, True, True),
    ("承認済", False, False, False), ("承認済", False, True, False),
    ("承認済", True, False, False), ("承認済", True, True, False),
    ("稼働", False, False, True), ("稼働", False, True, True),
    ("稼働", True, False, False), ("稼働", True, True, False),
    ("保留・不可", False, False, False), ("保留・不可", False, True, False),
    ("保留・不可", True, False, False), ("保留・不可", True, True, True),
])
def test_rule4_and_5_registration(stage, listed, added, problem):
    roster = [biz("未調査", date="", source="")]
    pages = [page("H10", stage)]
    sites = {url("registered-before")} | ({url("H10")} if listed else set())
    got = check(roster, pages, sites, added_ids=("H10",) if added else ())
    assert bool(got) is problem


# 守る: 規則5。今回足した物が複数あり、後ろの1件だけが未承認。
def test_rule5_checks_every_added_id():
    roster, pages, sites = ledger()
    sites |= {url("H02"), url("H03")}
    assert_problem(roster, pages, sites, added_ids=("H02", "H03"))
    assert check(roster, pages, sites, added_ids=("H02",)) == []


# 守る: 規則6「未調査以外の行に確認日と根拠URL」。
@pytest.mark.parametrize("row, column", [
    (r, c) for r in (1, 2, 3, 5, 6, 7, 8) for c in ("確認日", "根拠URL")] + [(4, "確認日")])
def test_rule6_date_and_source(row, column):
    roster, pages, sites = ledger()
    roster[row][column] = ""
    assert_problem(roster, pages, sites)


# 守る: 契約「問題の文」の一覧。別々の規則の問題は、最初の1件で打ち切らず両方出る。
def test_reports_more_than_the_first_problem():
    roster, pages, sites = ledger()
    roster[-1]["調査状態"] = "不明"
    pages[3]["段階"] = "調査中"
    assert len(check(roster, pages, sites)) >= 2


def read_csv(name):
    with open(ROOT / "docs" / "research" / name, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


# 守る: 設計§8 G1「603行の状態の抜け0・表どうしの食い違い0」／SPEC R13-02「603行は削除しない」。
def test_real_ledger_passes():
    roster = read_csv("20261225_roster_coverage_audit.csv")
    pages = read_csv("listing_pages.csv")
    config = yaml.safe_load((ROOT / "urls.yaml").read_text(encoding="utf-8"))
    assert len(roster) >= 603, "台帳の問題: 名簿の行が減っている"
    problems = check(roster, pages, {s["url"] for s in config["sites"]})
    assert problems == [], (
        f"台帳の問題の可能性（{len(problems)}件）。台帳の正本はテオの調査で、"
        "台帳も試験も直さず件数と行を統括へ返す:\n" + "\n".join(problems[:30]))
