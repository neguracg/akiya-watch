"""市町別の表（README の表）を作る。使い方: python -X utf8 -I bytown.py <作業フォルダ> <coverage.py の出力>（最後に動かす）"""
import collections
import json
import sys
from pathlib import Path

B = Path(sys.argv[1])
J = lambda n: json.loads((B / n).read_text(encoding="utf-8"))
R, H, side, G = J("match.json"), J("locate.json"), dict(J("side.json")), set(J("jusho.json"))
key = lambda r: r["machi"] + r["oaza"] + str(r["chome"] or "") + " " + "-".join(str(x) for x in r["lot"] if x)
cov = {}
for line in Path(sys.argv[2]).read_text(encoding="utf-8").splitlines():
    a = [x.strip() for x in line.split("|")]
    if len(a) > 6 and a[1] not in ("市町", "---"):
        cov[a[1].split("（")[0]] = a[5]
T = collections.defaultdict(collections.Counter)
for i, r in enumerate(R):
    T[r["machi"]]["住居番号" if i in G else r["class"]] += 1
for r in H:
    ok = r["inside"] and r["scale"] and (side[key(r)] or 999) <= 100
    one = not r["more"] and r["sA"] and r["sA"][2] - r["sA"][1] <= 5
    T[r["machi"]]["点" if ok and one else "範囲" if ok else "不確か"] += 1
C = ["点", "範囲", "住居番号", "不確か", "地番はあるが座標が無い", "地番マスターに無い", "住居表示の番号か地番か見分けられない",
     "丁目まで（番地が無い）", "丁目か地番か決まらない", "丁目が合わない"]
tot = collections.Counter()
for t, k in collections.Counter(r["machi"] for r in R).most_common():
    row = [k] + [T[t][c] for c in C]
    assert sum(row[1:]) == k, (t, row)
    tot.update(dict(enumerate(row)))
    print(f"| {t} | {cov[t]} | " + " | ".join(str(x or "") for x in row) + " |")
print("| **計** | | " + " | ".join(f"**{tot[i]}**" for i in range(len(C) + 1)) + " |")
