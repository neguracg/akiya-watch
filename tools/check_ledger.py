"""業者の台帳（名簿）と掲載ページの台帳の食い違いを調べる。台帳は直さない（正本はテオの調査）。

# @owns 業者・掲載ページの台帳の整合の検査

契約: docs/tasks/20261225_r13_contract.md M-b・M-c 8。語は docs/tasks/20261225_coverage_expansion_design.md §1。
使い方: python tools/check_ledger.py （問題があれば1件1行で出し、終了値1）。
"""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROSTER_PATH = ROOT / "docs" / "research" / "20261225_roster_coverage_audit.csv"
PAGES_PATH = ROOT / "docs" / "research" / "listing_pages.csv"
URLS_PATH = ROOT / "urls.yaml"

_STATUSES = {"未調査", "売買ページあり", "売買の公開なし", "対象市町・種別なし", "サイトなし"}
_STATUS_WITH_NOTE = re.compile(r"(取得不能|重複)（.+）")
_STAGES = {"候補", "実測済", "技術可", "承認済", "稼働", "保留・不可"}
_REGISTRABLE = {"承認済", "稼働"}


def _cell(row: dict, column: str) -> str:
    return (row.get(column) or "").strip()


def _url(text: str) -> str:
    return (text or "").strip().rstrip("/")


def check(roster_rows, page_rows, site_urls, *, added_ids=()) -> list:
    """問題の文の一覧。無ければ空。行番号は見出しを1行目とした CSV の行。"""
    problems = []
    sites = {_url(u) for u in site_urls}

    pages = {}
    for line, row in enumerate(page_rows, start=2):
        pid, stage = _cell(row, "ページID"), _cell(row, "段階")
        where = f"ページ台帳 {line}行目 {pid or '(ID無し)'}"
        if not pid:
            problems.append(f"{where}: ページIDが無い")
        elif pid in pages:
            problems.append(f"{where}: ページIDが重複している")
        pages.setdefault(pid, []).append(row)
        if stage not in _STAGES:
            problems.append(f"{where}: 段階が決めた語でない「{stage}」")
        if stage == "稼働" and _url(_cell(row, "URL")) not in sites:
            problems.append(f"{where}: 稼働なのに urls.yaml にURLが無い")

    for line, row in enumerate(roster_rows, start=2):
        status = _cell(row, "調査状態")
        where = f"名簿 {line}行目 {_cell(row, '商号')}"
        if status not in _STATUSES and not _STATUS_WITH_NOTE.fullmatch(status):
            problems.append(f"{where}: 調査状態が決めた語でない「{status}」")
        ids = [x.strip() for x in _cell(row, "ページID").split("|") if x.strip()]
        if status == "売買ページあり" and not ids:
            problems.append(f"{where}: 売買ページありなのにページIDが無い")
        for pid in ids:
            if pid not in pages:
                problems.append(f"{where}: ページID {pid} がページ台帳に無い")
        if status and status != "未調査":
            if not _cell(row, "確認日"):
                problems.append(f"{where}: 確認日が無い")
            if status != "サイトなし" and not _cell(row, "根拠URL"):
                problems.append(f"{where}: 根拠URLが無い")

    for pid in added_ids:
        if pid not in pages:
            problems.append(f"追加ページ {pid}: ページ台帳に無い")
        for row in pages.get(pid, []):
            if _cell(row, "段階") not in _REGISTRABLE and _url(_cell(row, "URL")) in sites:
                problems.append(f"追加ページ {pid}: 段階「{_cell(row, '段階')}」のURLが urls.yaml にある")
    return problems


def _read_csv(path: Path) -> list:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def main() -> int:
    import yaml

    sys.stdout.reconfigure(encoding="utf-8")
    config = yaml.safe_load(URLS_PATH.read_text(encoding="utf-8"))
    roster, pages = _read_csv(ROSTER_PATH), _read_csv(PAGES_PATH)
    problems = check(roster, pages, {s["url"] for s in config["sites"]})
    for problem in problems:
        print(problem)
    print(f"名簿 {len(roster)}行・ページ台帳 {len(pages)}行・問題 {len(problems)}件", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
