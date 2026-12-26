"""A の追加: 「点数は正だが、見えているのは近くの斜面だけ」の数と、鞍部のしきい値への強さ。"""
from multiprocessing import Pool

import numpy as np

import engine as E
from fujilib import *

_g = {}
def init(): _g["d"] = load()
def work(a):
    r = E.score(_g["d"], a[1], a[2], rise=a[0], detail=True)
    return np.stack([r["part"], r["seen_top"], r["outside"]], 1)

if __name__ == "__main__":
    z = np.load(WORK / "a.npz"); la, lo = z["la"], z["lo"]; o = np.argsort(z["D"]); js = [o[i:i + 500] for i in range(0, len(o), 500)]
    res = {}
    with Pool(7, init) as p:
        for r in (30., 50., 100., 200.):
            v = np.empty((len(la), 3))
            for j, x in zip(js, p.imap(work, [(r, la[j], lo[j]) for j in js], chunksize=8)): v[j] = x
            res[r] = v
    np.savez(WORK / "top.npz", **{f"r{int(k)}": v for k, v in res.items()})
    a = res[50.]; pos = a[:, 0] >= .5
    print("正の点", pos.sum())
    for h in (1500, 2000, 2500, 3000, 3400, 3600, 3700):
        m = pos & (a[:, 1] < h); print(f"  見える山体の最高標高が{h}m未満: {m.sum()}（山体の中 {(m & (a[:, 2] == 0)).sum()}・外 {(m & (a[:, 2] > 0)).sum()}） その点数の最大 {a[m, 0].max() if m.any() else 0:.0f}")
    print("しきい値の感度（見える最高標高3000m未満は0点とする規則を足した時）")
    b = np.where(a[:, 1] >= 3000, a[:, 0], 0)
    for r in (30., 100., 200.):
        c = np.where(res[r][:, 1] >= 3000, res[r][:, 0], 0); d = c - b
        print(f"  50m→{r:.0f}m: 5点以上変わる {(abs(d) >= 5).mean():.1%} 最大{abs(d).max():.0f} 正→0 {((b >= .5) & (c < .5)).sum()} 0→正 {((b < .5) & (c >= .5)).sum()}")
    d, _ = E.dist_bearing(np.array([35.238056]), np.array([138.794028])); print("越前岳（出典の座標）までの距離", d.round())
