"""同じ大字に同じ地番が離れて2つ以上ある割合と、当てた点の周りの番号の並びを調べる（F4）。

使い方: python -X utf8 -I duplicate.py <作業フォルダ>
地番マスターには小字の列が無く、字ごとに番号を振り直す大字では、同じ地番の別の筆を取り違えるおそれがある。
"""
import collections
import json
import pickle
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from match import dist, spread                                                # noqa: E402

work = Path(sys.argv[1])
hit = [r for r in json.loads((work / "match.json").read_text(encoding="utf-8")) if r["class"] == "座標が1つ"]
total = collections.Counter()
worst, near = [], []
for p in sorted((work / "prep").glob("*.pkl")):
    d = pickle.loads(p.read_bytes())
    by = collections.defaultdict(lambda: [0, 0])                                # 町字ごとの 座標のある地番, 200m超離れた重複
    main = collections.defaultdict(list)
    for (m, pid), ps in d["pos"].items():
        u = sorted({x[:2] for x in ps})
        far = len(u) > 1 and spread(u[:50]) > 200
        by[m][0] += 1; by[m][1] += far
        total["地番"] += 1; total["点が2つ以上"] += len(u) > 1; total["200m超離れる"] += far
        main[(m, int(pid[:5]))].append(u[0])
    back = {m: k for k, v in d["names"].items() for m, _, _ in v}
    worst += [(f"{d['place']}{back[m][0]}{back[m][1] or ''}", b, a) for m, (a, b) in by.items() if b]
    for r in hit:
        if r["machi"] != d["place"]:
            continue
        m = [x for x, _, _ in d["names"][(r["oaza"], r["chome"])]][0]
        a = r["lot"][0]
        side = [q for k in range(a - 5, a + 6) if k != a for q in main.get((m, k), [])]
        r["side"] = min((dist(r["pts"][0], q) for q in side), default=None)
        near.append((r["side"], r["machi"] + r["oaza"] + str(r["chome"] or "") + " " + "-".join(str(x) for x in r["lot"] if x), len(side), by[m][1]))
print(dict(total), f"離れた重複の割合 {total['200m超離れる'] / total['地番']:.2%}")
print("重複の多い町字（件数 / 座標のある地番）", [f"{n} {b}/{a}" for n, b, a in sorted(worst, key=lambda x: -x[1])[:12]], "重複のある町字の数", len(worst))
print("当てた", len(near), "行: 前後5番の別の地番が100m以内", sum(n is not None and n <= 100 for n, *_ in near), "200m以内", sum(n is not None and n <= 200 for n, *_ in near), "比べる物が無い", sum(n is None for n, *_ in near))
print("  200mを超える", [(round(n), s) for n, s, *_ in near if n is not None and n > 200])
print("  重複のある町字に当たった行", [(s, b) for _, s, _, b in near if b])
(work / "side.json").write_text(json.dumps([(s, n) for n, s, *_ in near], ensure_ascii=False), encoding="utf-8")
