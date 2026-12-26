"""I. 海岸の標高の無い画素。「町丁の境界の中か」だけで陸の欠損と決めた時の未評価の増え方と、海とのつながり（約2分）。

使い方: d_grid.py の grid50.npz と fujilib.py の dem.npy を読む。引数1: 作業フォルダ（中間の1枚を書く）。製品コードではない。
"""
import collections
import json
import re
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw

import engine as E
import towns
from fujilib import *

MID = ((2000, 10), (10000, 20), (200000, 30))
AROUND = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]


def init():
    global MASK
    MASK = np.load(sys.argv[1] + "/invoid.npy", mmap_mode="r")


def touches(a):
    d, D, _, void = E.profiles(MASK, *a, sched=MID)
    return (void & (d[None, :] <= D[:, None] + 1e-6)).any(1)


def land_mask(shape):
    im = Image.new("1", (shape[1], shape[0]), 0); dr = ImageDraw.Draw(im)
    for x in towns.areas(None):
        for p in getattr(x["geom"], "geoms", [x["geom"]]):
            if p.geom_type == "Polygon":
                xy = np.asarray(p.exterior.coords); r, c = ll2px(xy[:, 1], xy[:, 0])
                dr.polygon(list(zip((c - .5).tolist(), (r - .5).tolist())), fill=1)
    return np.asarray(im)


if __name__ == "__main__":
    dem = load(); H, W = dem.shape
    void = np.asarray(dem) >= NODATA_404; land = land_mask(dem.shape); inn = land & void; sea = void & ~land
    ys, xs = np.nonzero(inn); left = set((ys * W + xs).tolist())
    q = [y * W + x for y, x in zip(ys.tolist(), xs.tolist())
         if any(0 <= y + a < H and 0 <= x + b < W and sea[y + a, x + b] for a, b in AROUND)]
    left -= set(q)
    while q:
        k = q.pop()
        for a, b in AROUND:
            j = k + a * W + b
            if j in left: left.discard(j); q.append(j)
    print(f"無効値の画素 {void.sum()}、うち境界の中 {inn.sum()}、海とつながらない（陸の穴） {len(left)}")
    m = np.full((H, W), 1000, np.uint16); m[inn] = NODATA_E; np.save(sys.argv[1] + "/invoid.npy", m)
    g = np.load(WORK / "grid50.npz"); la, lo, ID = g["la"], g["lo"], g["id"]; recs = towns.areas(towns.camp_towns()); n = len(recs)
    r, c = ll2px(la, lo); ok = (r >= 1) & (c >= 1) & (r < H - 1) & (c < W - 1)
    v = np.full(len(la), OUTSIDE, np.uint16); v[ok] = dem[r[ok].astype(int), c[ok].astype(int)]
    s = np.bincount(ID[v >= NODATA_404], minlength=n); tot = np.bincount(ID, minlength=n)
    coast = {(recs[i]["city"], recs[i]["oaza"]) for i in np.flatnonzero(s)}
    print(f"自分の画素が無効な観測点 {(v >= NODATA_404).sum()}、持つ小地域 {(s > 0).sum()}・大字 {len(coast)}・市町 {len({a for a, _ in coast})}、全点がそうの小地域 {((tot > 0) & (s == tot)).sum()}")
    k = np.random.default_rng(3).choice(len(la), 60000, replace=False); k = k[np.argsort(E.dist_bearing(la[k], lo[k])[0])]
    with Pool(10, init) as p: t = np.concatenate(p.map(touches, [(la[k[i:i + 400]], lo[k[i:i + 400]]) for i in range(0, len(k), 400)]))
    a = collections.Counter(recs[i]["city"] for i in ID[k]); b = collections.Counter(recs[i]["city"] for i in ID[k[t]])
    print(f"視線が境界の中の無効値に触れる観測点 {t.sum()}/{len(k)}", {x: f"{y / a[x]:.0%}" for x, y in b.most_common(8)})
    sys.path.insert(0, str(REPO)); import fujiview
    page = (WORK / "page_53afd87d.html").read_text(encoding="utf-8")
    rows = {}
    for d in json.JSONDecoder().raw_decode(page[re.search(r"const DATA\s*=\s*", page).end():])[0]:
        if d["tab"] == "camp" or (d["tab"] == "home" and d["area"] and d["area"] >= 1000):
            rows.setdefault((re.sub(r"\s+", "", (d["loc"] or "").replace("静岡県", "")), d["area"], d["price"]), d)
    hit = [(d, fujiview.lookup(d["loc"], d["machi"])) for d in rows.values()]
    print(f"12-23 の {len(rows)}行のうち、観測点だけで「一部未評価」に変わる行: 大字 {sum(bool(h) and (d['machi'], h['oaza']) in coast for d, h in hit)}・市町だけ {sum(h is None and d['machi'] in {x for x, _ in coast} for d, h in hit)}")
