"""契約T4(表の行の集計)。X4・X5 の集計の段。"""
import json
import random
import subprocess
import sys

from fuji_table.rows import TownPoints, table_rows
from fuji_table.tests import bcheck

FIELDS = {"kind", "city", "name", "n", "na", "min", "med", "max", "n60", "nt", "g", "parts"}


def town(name, scores=(), oaza=None, city="甲市", unknown=0, g=50, tops=None):
    scores = list(scores)
    return TownPoints(city, name, name if oaza is None else oaza, g, scores,
                      [s > 0 for s in scores] if tops is None else list(tops), unknown)


def by_key(rows):
    out = {(r["kind"], r["city"], r["name"]): r for r in rows}
    assert len(out) == len(rows), "同じ行が2つある"
    return out


def stats(row):
    return tuple(row[k] for k in ("n", "na", "min", "med", "max", "n60", "nt", "g", "parts"))


# T4: 項目は12個だけ。町丁の行は name が oaza と違う時だけ。大字は(city, oaza)、市町は city ごと
def test_row_kinds_and_fields():
    rows = table_rows([
        town("本町1丁目", [10, 20], oaza="本町"),
        town("本町2丁目", [30], oaza="本町"),
        town("丹那", [40]),
        town("本町1丁目", [50], oaza="本町", city="乙市"),
    ])
    assert all(set(r) == FIELDS for r in rows)
    assert set(by_key(rows)) == {
        ("町丁", "甲市", "本町1丁目"), ("町丁", "甲市", "本町2丁目"), ("町丁", "乙市", "本町1丁目"),
        ("大字", "甲市", "本町"), ("大字", "甲市", "丹那"), ("大字", "乙市", "本町"),
        ("市町", "甲市", ""), ("市町", "乙市", "")}
    got = by_key(rows)
    assert stats(got[("大字", "甲市", "本町")]) == (3, 0, 10, 20, 30, 0, 3, 50, 2)
    assert stats(got[("市町", "甲市", "")]) == (4, 0, 10, 20, 40, 0, 4, 50, 3)


# T4: med は点が偶数個なら小さい方の実在の値。n60 は60点以上、nt は山頂部が見える点
def test_median_n60_nt():
    got = by_key(table_rows([town("甲", [80, 0, 59, 60], tops=[True, False, True, True])]))
    assert stats(got[("大字", "甲市", "甲")]) == (4, 0, 0, 59, 80, 2, 3, 50, 1)


# T4・X4: まとめた行の min・med・max は全部の点から(小地域の中央値の中央値にしない)。g は一番粗い値
def test_combined_rows_use_every_point():
    got = by_key(table_rows([town("甲1丁目", [0, 0, 0], oaza="甲"),
                             town("甲2丁目", [90], oaza="甲", g=12.5),
                             town("甲3丁目", [70, 80, 90], oaza="甲")]))
    assert stats(got[("大字", "甲市", "甲")]) == (7, 0, 0, 70, 90, 4, 4, 50, 3)
    assert got[("町丁", "甲市", "甲2丁目")]["g"] == 12.5


# T4・X5・要件03: 範囲の中の1点だけが高くても、max に出る
def test_a_single_high_point_shows_in_max():
    got = by_key(table_rows([town("甲", [0] * 99 + [95])]))
    assert stats(got[("大字", "甲市", "甲")]) == (100, 0, 0, 0, 95, 1, 1, 50, 1)
    assert stats(got[("市町", "甲市", "")])[4] == 95


# T4・X4・要件02: 点の無い小地域は n=0・na=1・min/med/max は null。まとめた行にも未評価が残る
def test_town_without_points_stays_unevaluated():
    got = by_key(table_rows([town("甲1丁目", [], oaza="甲"), town("甲2丁目", [70, 70], oaza="甲"), town("乙", [])]))
    assert stats(got[("町丁", "甲市", "甲1丁目")]) == (0, 1, None, None, None, 0, 0, 50, 1)
    assert stats(got[("大字", "甲市", "甲")]) == (2, 1, 70, 70, 70, 2, 2, 50, 2)
    assert stats(got[("大字", "甲市", "乙")]) == (0, 1, None, None, None, 0, 0, 50, 1)
    assert stats(got[("市町", "甲市", "")]) == (2, 2, 70, 70, 70, 2, 2, 50, 3)


# T4・X4: 未評価の点がある小地域は、点が無い扱いの1を足さない。全部未評価でも 0点にしない
def test_unknown_points_are_counted_not_zeroed():
    got = by_key(table_rows([town("甲", [], unknown=5), town("乙", [0, 0], unknown=3)]))
    assert stats(got[("大字", "甲市", "甲")]) == (0, 5, None, None, None, 0, 0, 50, 1)
    assert stats(got[("大字", "甲市", "乙")]) == (2, 3, 0, 0, 0, 0, 0, 50, 1)
    assert stats(got[("市町", "甲市", "")]) == (2, 8, 0, 0, 0, 0, 0, 50, 2)


# T4: 同じ市町の同じ name の小地域は、町丁の行を1つにまとめる
def test_same_name_is_merged_into_one_town_row():
    got = by_key(table_rows([town("本町1丁目", [10], oaza="本町"), town("本町1丁目", [], oaza="本町"),
                             town("丹那", [20]), town("丹那", [30])]))
    assert stats(got[("町丁", "甲市", "本町1丁目")]) == (1, 1, 10, 10, 10, 0, 1, 50, 2)
    assert stats(got[("大字", "甲市", "丹那")]) == (2, 0, 20, 20, 30, 0, 2, 50, 2)
    assert ("町丁", "甲市", "丹那") not in got


# T3・T4: name・oaza が空の小地域は市町の行にだけ入る
def test_nameless_town_only_in_city_row():
    got = by_key(table_rows([town("", [90]), town("甲", [10])]))
    assert set(got) == {("大字", "甲市", "甲"), ("市町", "甲市", "")}
    assert stats(got[("市町", "甲市", "")]) == (2, 0, 10, 10, 90, 1, 2, 50, 2)


def random_towns(seed=20261226):
    rng = random.Random(seed)
    towns = []
    for i in range(300):
        oaza = f"字{rng.randrange(40)}"
        name = oaza if rng.random() < 0.4 else f"{oaza}{rng.randrange(1, 4)}丁目"
        scores = [rng.randrange(0, 101) for _ in range(rng.choice([0, 0, 1, 2, 7]))]
        towns.append(town(name, scores, oaza=oaza, city=rng.choice(["甲市", "乙市"]),
                          unknown=rng.choice([0, 0, 0, 2])))
    return towns


# X4: 大字・市町の max は含む小地域の max の最大、n・na・n60・nt は合計と一致する
def test_upper_rows_are_consistent_with_their_parts():
    towns = random_towns()
    got = by_key(table_rows(towns))
    groups = {}
    for t in towns:
        na = t.unknown if (t.scores or t.unknown) else 1
        for key in (("大字", t.city, t.oaza), ("市町", t.city, "")):
            groups.setdefault(key, []).append((t, na))
    for key, members in groups.items():
        row = got[key]
        values = [s for t, _ in members for s in t.scores]
        assert row["n"] == len(values) and row["na"] == sum(na for _, na in members), key
        assert row["max"] == (max(values) if values else None), key
        assert row["min"] == (min(values) if values else None), key
        assert row["n60"] == sum(s >= 60 for s in values), key
        assert row["nt"] == sum(sum(t.tops) for t, _ in members), key
        assert row["parts"] == len(members), key


# T4: 同じ入力なら同じ出力。JSON にそのまま書ける
def test_output_is_deterministic_and_json_ready():
    first, second = table_rows(random_towns()), table_rows(random_towns())
    assert first == second
    assert json.loads(json.dumps(first, ensure_ascii=False)) == first


# T4「numpy を使わない純粋な関数」(巡回の側から import できる形)
def test_rows_needs_no_numpy():
    code = ("import sys\nfrom fuji_table.rows import table_rows\nassert table_rows([]) == []\n"
            "bad=[m for m in ('numpy','shapely','shapefile') if m in sys.modules]\nassert not bad, bad\n")
    done = subprocess.run([sys.executable, "-c", code], cwd=bcheck.REPO, capture_output=True, text=True, errors="replace")
    assert done.returncode == 0, done.stderr
