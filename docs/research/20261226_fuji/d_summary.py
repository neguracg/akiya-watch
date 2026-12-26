"""D の集計（grid50.npz）。町丁＝旧と同じ (市町, 正規化した大字) の単位と、e-Stat の小地域の単位の両方。"""
import collections

import numpy as np

import towns
from fujilib import *

g = np.load(WORK / "grid50.npz"); la, lo, ID, v = g["la"], g["lo"], g["id"], g["v"]
recs = towns.areas(towns.camp_towns())
dla = 50 / 111320; dlo = 50 / (111320 * np.cos(np.radians(35.085))); i = np.rint(la / dla).astype(int); j = np.rint(lo / dlo).astype(int)
sub = {200: (i % 4 == 0) & (j % 4 == 0), 100: (i % 2 == 0) & (j % 2 == 0), 50: np.ones(len(la), bool)}
key = {}; oz = np.array([key.setdefault((r["city"], r["oaza"]), len(key)) for r in recs])[ID]
for title, u in (("大字（旧の表の単位）", oz), ("小地域（e-Statの1件）", ID)):
    o = np.argsort(u, kind="stable"); ed = np.flatnonzero(np.diff(u[o])) + 1; st = {}
    n_all = len(key) if u is oz else len(recs)
    for s, m in sub.items():
        st[s] = {}
        for idx in np.split(o, ed):
            x = v[idx][m[idx]]; x = x[~np.isnan(x)]
            if len(x): st[s][u[idx[0]]] = (x.min(), np.median(x), x.max(), len(x))
    print(f"\n{title}: 全{n_all}", {s: f"点が入る{len(st[s])}" for s in st})
    com = sorted(set(st[200]) & set(st[50])); a = {s: np.array([st[s][k] for k in com]) for s in st}
    for s in (200, 100):
        d = a[50] - a[s]
        for c, n in ((0, "最小"), (1, "中央"), (2, "最大")):
            print(f"  {s}m→50m {n}: 平均{d[:, c].mean():+.1f} 絶対95%{np.percentile(abs(d[:, c]), 95):.0f} 絶対最大{abs(d[:, c]).max():.0f} 5点以上{(abs(d[:, c]) >= 5).sum()}")
        for lowt, hi in ((30, 60), (60, 60), (.5, 30)):
            print(f"  {s}mの最大<{lowt} かつ 50mの最大>={hi}: {((a[s][:, 2] < lowt) & (a[50][:, 2] >= hi)).sum()}")
    print("  200mで点が無く50mで点がある", len(set(st[50]) - set(st[200])), " 50mでも点が無い", n_all - len(st[50]), " 最大0", sum(x[2] < .5 for x in st[50].values()), " 最大60以上", sum(x[2] >= 60 for x in st[50].values()))
    r = np.array([x[2] - x[0] for x in st[50].values()]); print("  最小〜最大の幅 中央", np.median(r).round(), "幅50以上の割合", f"{(r >= 50).mean():.0%}")
