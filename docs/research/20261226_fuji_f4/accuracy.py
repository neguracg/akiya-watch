"""街区レベル（本番の代表点）が、筆の代表点からどれだけ離れるかを、両方がある筆で測る（F4）。

使い方: python -X utf8 -I accuracy.py <作業フォルダ>
地番マスターの座標（筆ごと）を基準にし、同じ大字・同じ本番の街区レベルの点と比べる。市町ごとに最大4,000筆を選ぶ。
"""
import pickle
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from match import dist, spread                                                # noqa: E402

work = Path(sys.argv[1])
random.seed(7)
T = []
print("| 市町 | 比べた筆 | 本番の点がある | 最も近い点まで 中央 / 95% | 最も遠い点まで 中央 / 95% / 最大 | 100m以内（最も遠い点でも） |")
print("|---|---|---|---|---|---|")
for p in sorted((work / "prep").glob("*.pkl")):
    d = pickle.loads(p.read_bytes())
    back = {m: k for k, v in d["names"].items() for m, _, _ in v}
    flag = {m: f for v in d["names"].values() for m, f, _ in v}
    keys = [k for k in d["pos"] if not flag[k[0]] and len(d["pos"][k]) == 1]                # 住居表示の町は番号の意味が違うので除く
    if not keys or not d["isj"]:
        continue
    keys = random.sample(sorted(keys), min(4000, len(keys)))
    near, far, wide = [], [], []
    for m, pid in keys:
        q = [x for x in d["isj"].get((*back[m], str(int(pid[:5]))), []) if not x[2]]
        if q:
            s = [dist(d["pos"][(m, pid)][0], x) for x in q]
            near.append(min(s)); far.append(max(s)); wide.append(spread(q) if len(q) < 60 else np.nan)
    if not near:
        continue
    near, far = np.array(near), np.array(far)
    T.append((near, far, np.array(wide)))
    print(f"| {d['place']} | {len(keys):,} | {len(near) / len(keys):.0%} | {np.median(near):.0f}m / {np.percentile(near, 95):.0f}m | {np.median(far):.0f}m / {np.percentile(far, 95):.0f}m / {far.max():.0f}m | {(far <= 100).mean():.0%} |")
near, far, wide = (np.concatenate([t[i] for t in T]) for i in range(3))
print("全体", len(near), "最も近い 中央/95%", np.median(near).round(), np.percentile(near, 95).round(), "最も遠い 中央/95%", np.median(far).round(), np.percentile(far, 95).round(), "100m以内", (far <= 100).mean().round(3))
one = wide == 0
print("本番の点が1つだけの筆", one.sum(), "距離 中央/90%/95%/99%/最大", [round(float(np.percentile(near[one], q))) for q in (50, 90, 95, 99, 100)], "100m以内", (near[one] <= 100).mean().round(3), "200m以内", (near[one] <= 200).mean().round(3))
