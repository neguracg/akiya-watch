"""A. 論点1〜7を1つずつ直した時の点数の変化（旧実装の200m格子のうち、キャンプ場土地の45市町の陸の点）。"""
import sys
import time
from multiprocessing import Pool

import numpy as np
import shapely

import engine as E
from fujilib import *

LA0, LA1, LO0, LO1 = 34.55, 35.62, 138.15, 139.35
MY = 111320.0; MX = MY * math.cos(math.radians((LA0 + LA1) / 2))
CASES = {   # 名前: 直す論点
    "旧": (), "1曲率": (1,), "2近傍": (2,), "3山体": (3,), "5刻み": (5,), "7麓": (7,), "3+7": (3, 7), "1+2+3+5+7": (1, 2, 3, 5, 7)}
_g = {}


def init():
    _g["full"] = load()
    f = _g["full"][::2, ::2]
    _g["half"] = np.where(f >= OUTSIDE, 0, f / 10.0 - 100).astype(np.float32)


def old_sample(row, col):
    """旧 sample_elevation と同じ（間引いた画素・画素の中心をずらさない線形補間）。"""
    m = _g["half"]; h, w = m.shape
    c = np.clip(col / 2, 0, w - 1.001); r = np.clip(row / 2, 0, h - 1.001)
    c0 = np.floor(c).astype(int); r0 = np.floor(r).astype(int); fc = c - c0; fr = r - r0
    return ((m[r0, c0] * (1 - fc) + m[r0, c0 + 1] * fc) * (1 - fr) + (m[r0 + 1, c0] * (1 - fc) + m[r0 + 1, c0 + 1] * fc) * fr)


def pole(la, lo, fix):
    """旧の式（剣ヶ峰に立てた柱）。fix の論点だけ直す。"""
    dy = (KLAT - la) * MY; dx = (KLON - lo) * MX; D = np.hypot(dx, dy)
    get = (lambda r, c: E.sample(_g["full"], r, c)[0]) if 5 in fix else old_sample
    far = np.arange(1, int(D.max() // 100) + 2) * 100.0
    if 5 in fix:
        far = np.arange(1, int(D.max() // 10) + 2) * 10.0
    d = far
    if 2 in fix and 5 not in fix:
        d = np.unique(np.concatenate([np.arange(1, 21) * 10.0, far]))
    obs = get(*ll2px(la, lo)) + 2.0
    f = d[None, :] / D[:, None]
    z = get(*ll2px(la[:, None] + (KLAT - la)[:, None] * np.minimum(f, 1), lo[:, None] + (KLON - lo)[:, None] * np.minimum(f, 1)))
    ok = d[None, :] < D[:, None]
    if 2 not in fix:
        ok = ok & (d[None, :] > 200)
    if 3 in fix or 7 in fix:
        start, foot, out = E.body_start(d, D, np.where(d[None, :] <= D[:, None], z, 3774.0), 50.0)
    if 3 in fix:
        ok = ok & (np.arange(len(d))[None, :] < start[:, None])
    else:
        ok = ok & (d[None, :] < D[:, None] - 15000)
    h = obs[:, None] + (z - curv(d)[None, :] - obs[:, None]) * D[:, None] / d[None, :]
    if 1 in fix:
        h = h + curv(D)[:, None]
    h = np.where(ok, h, -np.inf).max(1)
    base = foot if 7 in fix else 200.0
    return np.clip((3776 - np.maximum(h, base)) / (3776 - base), 0, 1) * 100


def lateral(la, lo):
    """論点6: 剣ヶ峰の左右（視線に直角に s m）の断面でも見る。見える最も高い所の標高を返す。"""
    D, az = E.dist_bearing(la, lo); out = {}
    for s in (0, -500, 500, -1000, 1000, -2000, 2000):
        t = E.place(az + np.pi / 2, np.full(len(la), float(s)))
        d, DD, z, _ = E.profiles(_g["full"], la, lo, dest=t)
        obs = E.sample(_g["full"], *ll2px(la, lo))[0] + 2
        live = d[None, :] <= DD[:, None] + 1e-6
        a = np.where(live, (z - curv(d)[None, :] - obs[:, None]) / d[None, :], -np.inf)
        seen = live & (a >= np.maximum.accumulate(a, 1)) & (d[None, :] >= DD[:, None] - 5000)
        out[s] = np.where(seen, z, 0).max(1)     # 剣ヶ峰から約5km以内で見える最高標高（0=見えない）
    return np.stack([out[s] for s in (0, -500, 500, -1000, 1000, -2000, 2000)], 1)


def work(a):
    k, la, lo = a
    if k == "new":
        return np.stack(E.score(_g["full"], la, lo), 1)
    if k == "detail":
        r = E.score(_g["full"], la, lo, detail=True)
        return np.stack([r["D"], r["outside"], r["body_r"], r["block_d"], r["block_z"], r["foot"], r["ground"], r["void"], r["summit_seen"]], 1).astype(float)
    if k.startswith("rise"):
        return np.stack(E.score(_g["full"], la, lo, rise=float(k[4:])), 1)
    if k == "near200":
        return np.stack(E.score(_g["full"], la, lo, near=200.0), 1)
    if k == "side":
        return lateral(la, lo)
    return pole(la, lo, CASES[k])


def mesh_points():
    import towns
    la = np.linspace(LA0, LA1, 597); lo = np.linspace(LO0, LO1, 548)
    LO, LA = np.meshgrid(lo, la); idx = np.arange(LA.size); hit = np.full(LA.size, -1); names = towns.camp_towns()
    by = {}
    for a in towns.areas(names):
        by.setdefault(a["city"], []).append(a["geom"])
    for i, n in enumerate(names):
        g = shapely.union_all(by[n]); shapely.prepare(g)
        hit[shapely.contains_xy(g, LO.ravel(), LA.ravel())] = i
        # 旧の格子(=標高の範囲)から外れる面積
        cov = g.intersection(shapely.box(LO0, LA0, LO1, LA1)).area / g.area
        if cov < .9999: print("  格子の範囲の外にはみ出す市町", n, f"範囲内 {cov:.1%}")
    k = hit >= 0
    return idx[k], LA.ravel()[k], LO.ravel()[k], hit[k], names


if __name__ == "__main__":
    idx, la, lo, town, names = mesh_points()
    D, _ = E.dist_bearing(la, lo); o = np.argsort(D); res = {}
    print("点の数", len(la), flush=True)
    with Pool(7, init) as pool:
        for k in [*CASES, "new", "near200", "detail", "side", "rise30", "rise100", "rise200"]:
            t = time.time(); size = 150 if 5 in CASES.get(k, ()) else 500
            js = [o[i:i + size] for i in range(0, len(o), size)]
            out = pool.map(work, [(k, la[j], lo[j]) for j in js], chunksize=4)
            v = np.empty((len(la),) + out[0].shape[1:])
            for j, x in zip(js, out): v[j] = x
            res[k] = v; print(k, f"{time.time() - t:.0f}秒", flush=True)
    np.savez(WORK / "a.npz", idx=idx, la=la, lo=lo, town=town, names=names, D=D, **res)
