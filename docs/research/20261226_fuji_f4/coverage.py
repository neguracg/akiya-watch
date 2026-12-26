"""市町ごとに、地番マスターの筆数と、座標が付く筆数（位置参照拡張）を数える。

使い方: python -I coverage.py <置き場（collect.py の出力）>
"""
import collections
import csv
import io
import re
import sys
import zipfile
from pathlib import Path

src = Path(sys.argv[1])


def rows(path):
    with zipfile.ZipFile(path) as z:
        yield from csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8-sig", newline=""))


attrs = collections.Counter()
print("| 市町 | 地番マスターの筆 | 座標の行 | 座標が付く筆（一意の地番） | 割合 | マスターに無い座標 |")
print("|---|---|---|---|---|---|")
for p in sorted(src.glob("mt_parcel_city*.csv.zip")):
    code = re.search(r"city(\d+)", p.name)[1]
    q = src / f"mt_parcel_pos_city{code}.csv.zip"
    ids, name = set(), ""
    for r in rows(p):
        ids.add((r["machiaza_id"], r["prc_id"]))
        name = r["city"] + r["ward"]
    n, pos = 0, set()
    for r in rows(q) if q.exists() else ():
        n += 1
        pos.add((r["machiaza_id"], r["prc_id"]))
        for k in ("rep_srid", "rep_scale", "rep_src_code", "plygn_fname", "plygn_kcode", "plygn_fmt", "plygn_srid", "plygn_scale", "plygn_src_code"):
            attrs[(k, r[k] or "(空)")] += 1
        attrs[("座標", "空" if not r["rep_lon"] or not r["rep_lat"] else "あり")] += 1
    note = "" if q.exists() else "（位置のファイルが無い）"
    print(f"| {name}{note} | {len(ids):,} | {n:,} | {len(pos & ids):,} | {len(pos & ids) / len(ids):.1%} | {len(pos - ids):,} |")
print(sorted(attrs.items()))
