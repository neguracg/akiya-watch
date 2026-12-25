"""独立試験の追補 AW-20261225-HO02 / 契約 M-c 裁定2〜8（以下「裁定N」）。合成データ。通信しない。

原文: docs/tasks/20261225_r13_contract.md M-c。基準 `bfe11409` の2ファイルは変えず、部品を借りる。
裁定1は基準の試験が既に覆う。
"""
import csv
import itertools
import shutil
import subprocess
import sys

import pytest
import yaml

from test_check_ledger import ROOT, biz, check, ledger, page, read_csv, url
from test_net_gain import (LIKELY, NEW, NEW_PART, NOCMP, PRICE, REVIEW_KEYS, SAME, bundled_others,
                           by_id, cat, count, field, item, match, ng, oaza_table, picked, record,
                           run, snap, summary)

__all__ = ["oaza_table"]


# ---- 裁定2: 束の照合は「どれか」、区分は組の中で一番小さい ------------------

def chain(prefix, lands, source):
    return [item(f"{prefix}{i}", source=source, land=land) for i, land in enumerate(lands, 1)]


# 守る: 裁定2。代表(100㎡)は届かず、束の別の1件(102㎡)だけが 102.5㎡ と合う。
def test_match_through_non_representative_existing():
    existing = chain("e", [100.0, 101.0, 102.0], "B")
    for order in itertools.permutations(existing):
        rep = run([item("c1", land=102.5)], list(order))
        assert cat(rep, "c1") == SAME
        assert match(rep, "c1") in {"e1", "e2", "e3"}
        assert field(by_id(rep)["c1"], "match_count") == 1


# 守る: 裁定2（候補の側の束も同じ）。
def test_match_through_non_representative_candidate():
    for order in itertools.permutations(chain("c", [100.0, 101.0, 102.0], "A")):
        rep = run(list(order), [item("e1", source="B", land=103.0)])
        assert list(by_id(rep)) == ["c1"]
        assert cat(rep, "c1") == SAME


# 守る: 裁定2。両側とも代表どうしは合わず、代表でない組だけが合う。
def test_match_between_non_representatives_of_both_sides():
    existing = [item("e1", source="B", land=103.0), item("e2", source="B", land=102.0)]
    rep = run(chain("c", [100.0, 101.0], "A"), existing)
    assert cat(rep, "c1") == SAME
    assert count(rep, NEW) == 0


THIN = {"price": None, "bld": None, "built": None}


# 守る: 裁定2「区分は、組の中で一番小さい区分」。代表は区分4、束の別の1件が区分2か3。
@pytest.mark.parametrize("side", ["existing", "candidate"])
@pytest.mark.parametrize("price, expected", [(1000, SAME), (900, PRICE)])
def test_smallest_category_within_bundle(side, price, expected):
    if side == "existing":
        rep = run([item("c1")], [item("e1", source="B", **THIN),
                                 item("e2", source="C", price=price)])
    else:
        rep = run([item("c1", **THIN), item("c2", source="B")],
                  [item("e1", source="C", price=price)])
    assert list(by_id(rep)) == ["c1"]
    assert cat(rep, "c1") == expected


# 守る: 裁定2。相手の束が2つある時も、束の中の一番小さい区分どうしで比べる。
# x の代表は届かず、y は (source,id) が先で区分3。x の2件目が区分2。
def test_best_bundle_is_chosen_by_its_best_pair():
    existing = [item("x1", source="B", land=199.0, **THIN), item("x2", source="C", land=200.0),
                item("y1", source="A", land=201.5, price=900)]
    for order in itertools.permutations(existing):
        rep = run([item("c1", land=200.5)], list(order))
        assert cat(rep, "c1") == SAME
        assert match(rep, "c1") in {"x1", "x2"}
        assert field(by_id(rep)["c1"], "match_count") == 2


# 守る: 裁定2を足しても、入力の順で結果は変わらない（契約 M-a）。
def test_bundle_matching_does_not_depend_on_order():
    cands = chain("c", [100.0, 101.0], "A") + [item("c9", land=300.0)]
    existing = [item("e1", source="B", land=103.0), item("e2", source="B", land=102.0),
                item("e3", source="C", land=299.0, **THIN)]
    want = summary(run(cands, existing))
    for c in itertools.permutations(cands):
        for e in itertools.permutations(existing):
            assert summary(run(list(c), list(e))) == want


# ---- 裁定3: 建物面積は一致、価格が違う時の築年月 -----------------------------

# 守る: 裁定3「価格と築年月の両方が食い違えば区分4。築年月が不明なら区分3」。
@pytest.mark.parametrize("mine, theirs, expected", [
    pytest.param("2000-04", "1980-01", 4, id="both-differ"),
    pytest.param("2000", "2001-01", 4, id="year-differs"),
    pytest.param("2000", "2000-05", 3, id="year-matches"),
    pytest.param("2000-04", None, 3, id="existing-built-unknown"),
    pytest.param(None, None, 3, id="both-built-unknown"),
])
def test_price_differs_with_same_building(mine, theirs, expected):
    a, b = item("c1", built=mine), item("e1", source="B", built=theirs, price=900)
    assert ng().classify(a, b) == expected
    assert cat(run([a], [b]), "c1") == {3: PRICE, 4: LIKELY}[expected]


# ---- 裁定4: 不完全な市町の確認と標本、候補の id の重複 -----------------------

HALF = {"函南町": {"done": 1, "total": 1}, "三島市": {"done": 0, "total": 1}}


def mishima(id, **over):
    return item(id, town="三島市", oaza="谷田", **over)


# 守る: 裁定4「confirmed は 純増候補（既存側不完全） も受ける」。
def test_confirmed_accepts_incomplete_side():
    rep = run([item("n1"), mishima("p1", land=300.0), mishima("p2", land=400.0)], [], HALF)
    assert (cat(rep, "p1"), cat(rep, "p2")) == (NEW_PART, NEW_PART)
    got = ng().confirmed(rep, {"n1": "新規", "p1": "新規", "p2": "既存と同じ"})
    assert tuple(got[k] for k in REVIEW_KEYS) == (3, 2, 1, 0)


# 守る: 裁定4「sample は 純増候補（既存側不完全） も受ける」。
def test_sample_includes_incomplete_side():
    cands = [item(f"n{i}", land=100.0 + 5 * i) for i in range(3)]
    cands += [mishima(f"p{i}", land=100.0 + 5 * i) for i in range(3)]
    assert sorted(picked(run(cands, [], HALF), "A")) == ["n0", "n1", "n2", "p0", "p1", "p2"]


# 守る: 裁定4「候補の中で id が重複したら ValueError」。どの関数で出すかは未定なので一連で見る。
@pytest.mark.parametrize("first, second", [
    pytest.param({}, {"source": "B", "land": 500.0}, id="across-sources"),
    pytest.param({}, {}, id="same-record-twice"),
    pytest.param({}, {"source": "B"}, id="would-be-bundled"),
    pytest.param({"oaza": None}, {"oaza": None, "source": "B"}, id="not-comparable"),
])
def test_duplicate_candidate_id_is_rejected(first, second):
    mod = ng()
    cands = [item("dup", **first), item("dup", **second)]
    with pytest.raises(ValueError):
        report = run(cands, [])
        mod.confirmed(report, {})
        mod.sample(report, "A")


# 守る: 裁定4の範囲は候補の中だけ。既存の側と同じ id は重複でない。
def test_same_id_on_existing_side_is_allowed():
    rep = run([item("k1")], [item("k1", source="B")])
    assert cat(rep, "k1") == SAME
    assert match(rep, "k1") == "k1"


# ---- 裁定5: from_snapshot の賃貸の除外と築年月 -------------------------------

# 守る: 裁定5「tab が rent、種別が「賃貸」で始まる・駐車場 を除く」。条件は1つずつでも除く。
def test_from_snapshot_excludes_rent_and_parking(oaza_table):
    dropped = [dict(tab="rent"), dict(tab="rent", shubetsu=None),
               dict(shubetsu="賃貸アパート"), dict(shubetsu="賃貸マンション"),
               dict(shubetsu="賃貸戸建"), dict(shubetsu="賃貸その他"), dict(shubetsu="駐車場")]
    kept = [dict(shubetsu="中古戸建"), dict(shubetsu="更地", tab="camp"),
            dict(shubetsu="古家付き土地"), dict(shubetsu="空き家"),
            dict(shubetsu=None, tab=None)]
    records = [record(price_man=10 + i, url=url(f"drop{i}"), **over)
               for i, over in enumerate(dropped)]
    records += [record(price_man=100 + i, url=url(f"keep{i}"), **over)
                for i, over in enumerate(kept)]
    got = ng().from_snapshot(snap(*records), "S1", "2026-12-24")
    assert sorted(x["price_man"] for x in got) == [100, 101, 102, 103, 104]
    assert ng().from_snapshot(snap(*records[:len(dropped)]), "S1", "2026-12-24") == []


def built_of(chikunen):
    return ng().from_snapshot(snap(record(chikunen=chikunen)), "S1", "2026-12-24")[0]["built"]


# 守る: 裁定5「「1990年10月」「1990年」と和暦（昭和・平成・令和）を直す」。形は契約 YYYY-MM か YYYY。
@pytest.mark.parametrize("chikunen, built", [
    ("1990年10月", "1990-10"), ("1975年2月", "1975-02"), ("1990年", "1990"),
    ("昭和55年", "1980"), ("昭和55年3月", "1980-03"), ("昭和64年", "1989"),
    ("平成元年", "1989"), ("平成2年10月", "1990-10"),
    ("令和元年5月", "2019-05"), ("令和3年", "2021")])
def test_from_snapshot_built_converted(oaza_table, chikunen, built):
    assert built_of(chikunen) == built


# 守る: 裁定5「「築30年」など直せない物は None」。表記は保存の実物の型。
@pytest.mark.parametrize("chikunen", [
    "築30年", "築30年 / 2階建", "43年 / 2階建", "新築 / 2階建", "1973～1976年",
    "築1年未満 / 3階建", ""])
def test_from_snapshot_built_unconvertible_is_none(oaza_table, chikunen):
    assert built_of(chikunen) is None


# ---- 裁定6: 束の数 -----------------------------------------------------------

# 守る: 裁定6「束の数は2件以上の束だけ。区分4だけでつながった束は 同じらしいだけの束の数」。
# 区分4だけの束・区分2の束・区分3の束・単独・比較不可を1つずつ混ぜる。
def test_bundle_counts():
    cands = [item("a1", land=100.0, **THIN), item("a2", source="B", land=100.0, **THIN),
             item("b1", land=300.0), item("b2", source="B", land=300.0),
             item("d1", land=500.0), item("d2", source="B", land=500.0, price=900),
             item("s1", land=700.0), item("x1", oaza=None)]
    rep = run(cands, [])
    assert count(rep, "束の数") == 3
    assert count(rep, "同じらしいだけの束の数") == 1
    assert (count(rep, "候補の総数"), count(rep, NEW), count(rep, NOCMP)) == (8, 4, 1)


# 守る: 裁定6。束が無ければ、単独を何件並べても0。
def test_no_bundle_counts_zero():
    rep = run([item("s1", land=100.0), item("s2", land=300.0), item("x1", oaza=None)], [])
    assert count(rep, "束の数") == 0
    assert count(rep, "同じらしいだけの束の数") == 0
    assert all(bundled_others(r) == [] for r in rep.rows)


# ---- 裁定7: 小数の誤差 -------------------------------------------------------

# 守る: 裁定7「63.4と64.4は一致」。そのまま引くと1.0をわずかに超える組。
@pytest.mark.parametrize("small, large", [(63.4, 64.4), (127.3, 128.3), (255.1, 256.1)])
def test_float_noise_still_matches(small, large):
    mod = ng()
    for x, y in ((small, large), (large, small)):
        assert mod.classify(item("c1", land=x), item("e1", land=y)) == 2
        a, b = item("c1", built=None, bld=x), item("e1", built=None, bld=y)
        assert mod.classify(a, b) == 2
    assert cat(run([item("c1", land=large)], [item("e1", source="B", land=small)]), "c1") == SAME
    rep = run([item("c1", land=small), item("c2", source="B", land=large)], [])
    assert list(by_id(rep)) == ["c1"]


# 守る: 裁定7は誤差を丸めるだけ。1.01㎡の差は一致でない。
def test_rounding_does_not_widen_the_limit():
    mod = ng()
    assert mod.classify(item("c1", land=63.4), item("e1", land=64.41)) is None
    assert mod.classify(item("c1", land=64.41), item("e1", land=63.4)) is None
    a, b = item("c1", built=None, bld=63.4), item("e1", built=None, bld=64.41)
    assert mod.classify(a, b) == 4


# ---- 裁定8: 台帳 -------------------------------------------------------------

# 守る: 裁定8「括弧なしの 取得不能・重複 は不可」。
@pytest.mark.parametrize("status", ["取得不能", "重複"])
def test_bare_status_is_a_problem(status):
    roster, pages, sites = ledger()
    roster[2]["調査状態"] = status
    assert check(roster, pages, sites)


H10 = url("H10")


# 守る: 裁定8「URLは末尾の / と前後の空白の違いだけを無視」。規則4と規則5の両方で同じ見方。
@pytest.mark.parametrize("in_ledger, in_sites, same", [
    pytest.param(H10, H10 + "/", True, id="slash-in-sites"),
    pytest.param(H10 + "/", H10, True, id="slash-in-ledger"),
    pytest.param(f"  {H10} ", H10, True, id="space-in-ledger"),
    pytest.param(H10, f" {H10}\n", True, id="space-in-sites"),
    pytest.param(f"{H10}/ ", H10, True, id="slash-and-space"),
    pytest.param(H10, H10 + "?p=1", False, id="query"),
    pytest.param(H10, H10.replace("https:", "http:"), False, id="scheme"),
    pytest.param(H10, H10.replace("H10", "h10"), False, id="case"),
    pytest.param(H10, H10 + "/index.html", False, id="deeper-path"),
])
def test_url_comparison(in_ledger, in_sites, same):
    roster = [biz("未調査", date="", source="")]
    running = check(roster, [page("H10", "稼働", in_ledger)], {in_sites})
    assert bool(running) is (not same)
    early = check(roster, [page("H10", "候補", in_ledger)], {in_sites}, added_ids=("H10",))
    assert bool(early) is same


# 守る: 裁定8「ページIDの実在は全行で見る」。売買ページあり以外の行も対象。
@pytest.mark.parametrize("row", [0, 2, 3, 4, 5, 6])
@pytest.mark.parametrize("ids", ["H99", "H01|H99"])
def test_unknown_page_id_on_any_row(row, ids):
    roster, pages, sites = ledger()
    roster[row]["ページID"] = ids
    assert check(roster, pages, sites)


# 守る: 裁定8の正例。実在するIDは、どの状態の行にあっても問題でない。
def test_known_page_id_on_other_rows_is_fine():
    roster, pages, sites = ledger()
    roster[0]["ページID"] = "H04"
    roster[5]["ページID"] = "H05|H06"
    assert check(roster, pages, sites) == []


# 守る: 裁定8「added_ids に台帳に無いIDがあれば問題に数える」。
@pytest.mark.parametrize("added", [("H99",), ("H02", "H99")])
def test_unknown_added_id(added):
    roster, pages, sites = ledger()
    assert check(roster, pages, sites, added_ids=added)


# ---- 裁定8: コマンド ---------------------------------------------------------

def lay_out(root, roster, pages, sites):
    """道具を合成の台帳の隣へ写す。引数なしのコマンドがそこの台帳と urls.yaml を読む。"""
    shutil.copytree(ROOT / "tools", root / "tools",
                    ignore=shutil.ignore_patterns("__pycache__"))
    for module in ROOT.glob("*.py"):
        shutil.copy(module, root)
    research = root / "docs" / "research"
    research.mkdir(parents=True)
    for name, rows in (("20261225_roster_coverage_audit.csv", roster),
                       ("listing_pages.csv", pages)):
        with open(research / name, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    config = {"filters": {}, "sites": [{"id": f"s{i}", "name": "合成", "url": u}
                                       for i, u in enumerate(sorted(sites))]}
    (root / "urls.yaml").write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")


def command(root):
    done = subprocess.run([sys.executable, str(root / "tools" / "check_ledger.py")], cwd=root,
                          capture_output=True, timeout=60)
    assert b"Traceback" not in done.stderr, done.stderr.decode("utf-8", "replace")
    lines = [x for x in (done.stdout + done.stderr).splitlines() if x.strip()]
    return done.returncode, lines


def files(root):
    return {p.name: p.read_bytes() for p in [*root.glob("docs/research/*"), root / "urls.yaml"]}


# 守る: 裁定8「コマンドは引数なしで今の台帳と urls.yaml を見る」。問題が無ければ終了値0。
def test_command_clean_ledger(tmp_path):
    lay_out(tmp_path, *ledger())
    before = files(tmp_path)
    assert command(tmp_path)[0] == 0
    assert files(tmp_path) == before


# 守る: 裁定8「問題があれば終了値1」。urls.yaml の側だけを崩しても見つける。
def test_command_reads_urls_yaml(tmp_path):
    roster, pages, sites = ledger()
    lay_out(tmp_path, roster, pages, sites - {url("H01")})
    code, lines = command(tmp_path)
    assert code == 1 and lines


# 守る: 裁定8「問題があれば1件1行で出し終了値1」。見出し等があっても良いよう、件数の差と行数の差を比べる。
def test_command_prints_one_line_per_problem(tmp_path):
    results = []
    for name, broken in (("one", 1), ("three", 3)):
        roster, pages, sites = ledger()
        roster[2]["調査状態"] = "不明"
        if broken == 3:
            pages[3]["段階"] = "調査中"
            roster[0]["ページID"] = "H99"
        lay_out(tmp_path / name, roster, pages, sites)
        before = files(tmp_path / name)
        code, lines = command(tmp_path / name)
        assert code == 1
        assert files(tmp_path / name) == before
        results.append((len(check(roster, pages, sites)), len(lines)))
    (few, few_lines), (many_, many_lines) = results
    assert many_ > few
    assert many_lines - few_lines == many_ - few


# 守る: 裁定8「今の台帳と urls.yaml を見る」。実物を読んで落ちず、終了値が check と合う（台帳の良否は問わない）。
def test_command_on_the_real_ledger():
    config = yaml.safe_load((ROOT / "urls.yaml").read_text(encoding="utf-8"))
    problems = check(read_csv("20261225_roster_coverage_audit.csv"), read_csv("listing_pages.csv"),
                     {s["url"] for s in config["sites"]})
    assert command(ROOT)[0] == (1 if problems else 0)
