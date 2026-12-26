"""近傍の地形と目の高さへの敏感さ（無作為3万点）と、左右の線を足した時の最大への効き目。

# @owns 富士山可視度の検証の感度（使い捨ての調査。製品コードではない）
"""
from multiprocessing import Pool

import numpy as np

import engine as E
from fujilib import *

_g = {}


def init():
    _g["d"] = load()


def work(a):
    kw, la, lo = a
    if "side" in kw:      # 剣ヶ峰の左右 s m（視線に直角）を目標にした線で、見える最高標高
        _, az = E.dist_bearing(la, lo)
        t = E.place(az + np.pi / 2, np.full(len(la), float(kw["side"])))
        d, D, z, _ = E.profiles(_g["d"], la, lo, dest=t)
        o = E.sample(_g["d"], *ll2px(la, lo))[0] + 2
        live = d <= D[:, None] + 1e-6
        g = np.where(live, (z - curv(d) - o[:, None]) / d, -np.inf)
        return np.where((g >= np.maximum.accumulate(g, 1)) & live & (d >= D[:, None] - 5000), z, 0).max(1)
    return E.score(_g["d"], la, lo, top_min=3000.0, **kw)[0]


def go(p, la, lo, **kw):
    D, _ = E.dist_bearing(la, lo)
    o = np.argsort(D)
    js = [o[i:i + 500] for i in range(0, len(o), 500)]
    v = np.empty(len(la))
    for j, x in zip(js, p.imap(work, [(kw, la[j], lo[j]) for j in js], chunksize=4)):
        v[j] = x
    return v


CASES = (("最初の30mを見ない", {"near": 30.}), ("最初の50mを見ない", {"near": 50.}), ("最初の100mを見ない", {"near": 100.}),
         ("目の高さ1.6m", {"obs_h": 1.6}), ("目の高さ5m", {"obs_h": 5.}), ("屈折なし", {"refr": 0.}))

if __name__ == "__main__":
    g = np.load(WORK / "grid50.npz")
    la, lo, v, ID = g["la"], g["lo"], g["v"], g["id"]
    s = np.random.default_rng(3).choice(np.flatnonzero(~np.isnan(v)), 30000, replace=False)
    with Pool(7, init) as p:
        b = v[s]
        for n, kw in CASES:
            x = go(p, la[s], lo[s], **kw)
            d = x - b
            print(f"{n}: 平均{d.mean():+.1f} 5点以上{(abs(d) >= 5).mean():.1%} 正→0 {((b >= .5) & (x < .5)).sum()}"
                  f" 0→正 {((b < .5) & (x >= .5)).sum()} /30000", flush=True)
        # 小地域の最大が0の所の全点を、左右±500mの線でも見る
        mx = np.zeros(ID.max() + 1)
        np.fmax.at(mx, ID, v)
        z = np.flatnonzero((mx[ID] < .5) & ~np.isnan(v))
        hit = np.maximum(go(p, la[z], lo[z], side=-500), go(p, la[z], lo[z], side=500)) > 3000
        print("最大0の小地域", len(np.unique(ID[z])), "点", len(z), "左右±500mの線なら山頂部(3000m超)が見える点", hit.sum(),
              "その小地域", len(np.unique(ID[z][hit])))
        np.save(WORK / "side_ids.npy", np.unique(ID[z][hit]))
