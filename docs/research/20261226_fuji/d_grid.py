"""D. 町丁の範囲を 200/100/50m（入れ子の格子）で評価した差と時間。50m の全点の点数を保存する（F・G でも使う）。"""
import sys
import time
from multiprocessing import Pool

import numpy as np

import engine as E
import towns
from fujilib import *

_g = {}
MID = ((2000, 10), (10000, 20), (200000, 30)); FINE = ((200000, 10),)


def init():
    _g["d"] = load()


def work(a):
    la, lo, sched = a
    r, c = ll2px(la, lo)
    s = E.score(_g["d"], la, lo, sched=sched, top_min=3000.0)[0]
    s[(r < 0) | (c < 0) | (r >= _g["d"].shape[0]) | (c >= _g["d"].shape[1])] = np.nan   # 標高の範囲の外
    return s


def go(pool, la, lo, sched=E.COARSE, size=500):
    D, _ = E.dist_bearing(la, lo); o = np.argsort(D); js = [o[i:i + size] for i in range(0, len(o), size)]
    v = np.empty(len(la)); t = time.time()
    for j, x in zip(js, pool.imap(work, [(la[j], lo[j], sched) for j in js], chunksize=8)): v[j] = x
    return v, time.time() - t


def points(recs, step):
    LA, LO, ID = [], [], []
    for i, r in enumerate(recs):
        a, b = towns.inside(r["geom"], step); LA.append(a); LO.append(b); ID.append(np.full(len(a), i))
    return np.concatenate(LA), np.concatenate(LO), np.concatenate(ID)


if __name__ == "__main__":
    recs = towns.areas(towns.camp_towns()); t = time.time()
    la, lo, ID = points(recs, 50)
    print("小地域", len(recs), "50m格子の点", len(la), f"点を作る {time.time() - t:.0f}秒", flush=True)
    with Pool(7, init) as pool:
        v, sec = go(pool, la, lo); print(f"50m 全点 {sec:.0f}秒(7並列)", "範囲外", np.isnan(v).sum(), flush=True)
        np.savez(WORK / "grid50.npz", la=la, lo=lo, id=ID, v=v)
        rng = np.random.default_rng(7); s = rng.choice(len(la), 6000, replace=False)
        f, tf = go(pool, la[s], lo[s], FINE, 100)
        for n, sc in (("粗い刻み(10/20/50)", E.COARSE), ("中(10/20/30)", MID)):
            x, tx = go(pool, la[s], lo[s], sc); d = abs(x - f)
            print(f"刻みの誤差 {n}: 平均{d.mean():.2f} 95%{np.nanpercentile(d, 95):.1f} 99%{np.nanpercentile(d, 99):.1f} 最大{np.nanmax(d):.0f} 0/正の食い違い{((x >= .5) != (f >= .5)).sum()}/6000 時間 {tx:.0f}秒 (全部10m {tf:.0f}秒)", flush=True)
        # 50m より細かくすると最大がどれだけ増えるか（無作為の120小地域を 10m 格子で）
        pick = rng.choice([i for i, r in enumerate(recs) if r["geom"].area * 1.01e10 < 6e6], 120, replace=False)
        la2, lo2, id2 = points([recs[i] for i in pick], 12.5); w, sec = go(pool, la2, lo2)
        up = []
        for k, i in enumerate(pick):
            a = v[ID == i]; b = w[id2 == k]
            if len(a) and len(b): up.append((np.nanmax(b) - np.nanmax(a), np.nanmax(a), np.nanmax(b)))
        up = np.array(up); print(f"50m→12.5m（{len(up)}小地域 {len(la2)}点 {sec:.0f}秒）最大の増え: 中央{np.median(up[:, 0]):.1f} 95%{np.percentile(up[:, 0], 95):.1f} 最大{up[:, 0].max():.0f} 50mで60未満→12.5mで60以上 {((up[:, 1] < 60) & (up[:, 2] >= 60)).sum()} 0→10以上 {((up[:, 1] < .5) & (up[:, 2] >= 10)).sum()}")
