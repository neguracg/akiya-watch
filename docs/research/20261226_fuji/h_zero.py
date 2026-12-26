"""H. RV01 の D1: 0点の境目。3,000m未満を0とする規則をやめ、山体を海の手前で切った時の0と正（200m格子）。

使い方: a_issues.py と a_top.py が書いた a.npz・top.npz を読む。数え直すのは山体の中の点と、抜き取りだけ（約40秒）。
`h_zero.py ranges` は、d_grid.py の50m格子（grid50.npz）で最大が0だった小地域の全点だけを数え直す（約40秒）。
0か正かは、四捨五入する前の「見えている標高差の合計」で決める。製品コードではない。
"""
import math
import sys
import time
from multiprocessing import Pool

import numpy as np

import b_check as B
import engine as E
from fujilib import *

_g = {}


def init():
    _g["d"] = load()


def score(dem, la, lo, side=0.0, sched=E.COARSE):
    """[点数(丸める前), 見えている標高差の合計m, 見える山体の最高標高m, 山体が海で切れたか]。side: 剣ヶ峰から視線に直角の距離m。"""
    dest = None
    if side:
        _, az = E.dist_bearing(la, lo)
        dest = E.place(az + np.pi / 2, np.full(len(la), float(side)))
    d, D, z, void = E.profiles(dem, la, lo, sched, dest)
    obs = E.sample(dem, *ll2px(la, lo))[0] + OBS_H
    n = np.arange(len(d))[None, :]
    live = d[None, :] <= D[:, None] + 1e-6
    ang = np.where(live, (z - curv(d)[None, :] - obs[:, None]) / d[None, :], -np.inf)
    seen = live & (ang >= np.maximum.accumulate(ang, 1))
    start, foot, _ = E.body_start(d, D, z, 50.0)
    sea = np.where((void & live).any(1), len(d) - np.argmax((void & live)[:, ::-1], 1), 0)   # 剣ヶ峰に一番近い海の次
    cut = sea > start
    start = np.where(cut, sea, start); foot = np.where(cut, 0.0, foot)
    body = live & (n >= start[:, None])
    env = np.maximum(np.maximum.accumulate(np.where(body, z, foot[:, None]), 1), foot[:, None])
    gain = (np.diff(env, axis=1, prepend=foot[:, None]) * (seen & body)).sum(1)
    top = np.where(body, z, -np.inf).max(1)
    return np.stack([100 * gain / (top - foot), gain, np.where(body & seen, z, 0).max(1), cut], 1)


def work(a):
    return score(_g["d"], *a)


def go(p, la, lo, side=0.0):
    o = np.argsort(E.dist_bearing(la, lo)[0]); js = [o[i:i + 500] for i in range(0, len(o), 500)]
    v = np.empty((len(la), 4))
    for j, x in zip(js, p.imap(work, [(la[j], lo[j], side) for j in js])): v[j] = x
    return v


def other(a):
    """b_check の別の書き方。海（標高の無い画素）より観測点側を、海面0mの1点に置き換えて山体を切る。"""
    la, lo = a
    def h(y, x):
        n = 2 ** 14 * 256; s = math.sin(math.radians(y))
        i = math.floor((x + 180) / 360 * n - .5); j = math.floor((.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n - .5)
        for u, w in ((i, j), (i + 1, j), (i, j + 1), (i + 1, j + 1)):
            t = B.height(y, x); k = (u // 256, w // 256)
            if B._tiles[k] is None or B._tiles[k][w % 256][u % 256] == "e": h.sea = True
        return t
    h.sea = False
    v = B.independent(la, lo, hfun=h)[0]
    return v, h.sea


def ranges():
    import towns
    t0 = time.time(); g = np.load(WORK / "grid50.npz"); la, lo, v, ID = g["la"], g["lo"], g["v"], g["id"]
    recs = towns.areas(towns.camp_towns()); n = len(recs)
    mx = np.full(n, -1.0); np.fmax.at(mx, ID, v); na = np.bincount(ID[np.isnan(v)], minlength=n); cnt = np.bincount(ID, minlength=n)
    print(f"小地域 {n}: 点が1つも無い {(cnt == 0).sum()}・全点が未評価 {((cnt > 0) & (na == cnt)).sum()}・一部未評価 {((na > 0) & (na < cnt)).sum()}・最大0（一部未評価を除く） {((mx >= 0) & (mx < .5) & (na == 0)).sum()}")
    byo = {}
    for i, r in enumerate(recs): byo.setdefault((r["city"], r["oaza"]), []).append(i)
    hole = [k for k, q in byo.items() if any(cnt[i] == 0 for i in q) and any(cnt[i] > 0 for i in q)]
    print(f"大字 {len(byo)}: 点のある小地域と点の無い小地域が混ざる {len(hole)}、市町では {len({r['city'] for i, r in enumerate(recs) if cnt[i] == 0})}市町")
    z = np.flatnonzero((mx[ID] >= 0) & (mx[ID] < .5) & (na[ID] == 0))
    with Pool(7, init) as p: x = go(p, la[z], lo[z])
    new = np.zeros(n); np.maximum.at(new, ID[z], np.where(x[:, 1] > 0, np.maximum(1, np.round(x[:, 0])), 0))
    smt = np.zeros(n); np.maximum.at(smt, ID[z], np.where(x[:, 1] > 0, x[:, 2], 0)); up = np.flatnonzero(new > 0)
    print(f"最大0の小地域の点 {len(z)} を数え直すと、正になる小地域 {len(up)}（最大の点数 {new.max():.0f}、山頂部が見える {(smt[up] >= 3000).sum()}）",
          {c: sum(recs[i]["city"] == c for i in up) for c in sorted({recs[i]["city"] for i in up})})
    print(f"{time.time() - t0:.0f}秒")


if __name__ == "__main__":
    if sys.argv[1:] == ["ranges"]:
        ranges(); sys.exit()
    t0 = time.time(); a = np.load(WORK / "a.npz", allow_pickle=True); t = np.load(WORK / "top.npz")["r50"]
    la, lo, names, town = a["la"], a["lo"], a["names"], a["town"]
    part, top, inside = t[:, 0], t[:, 1], t[:, 2] == 0
    old = np.where(top >= 3000, part, 0)
    print(f"点 {len(la)}（山体の中 {inside.sum()}）。前の設計で0: {(old < .5).sum()}、うち山体の一部が見える {((old < .5) & (part > 0)).sum()}"
          f"（3,000m未満の規則 {((part >= .5) & (top < 3000)).sum()}・四捨五入 {((part > 0) & (part < .5)).sum()}）")
    m = (old < .5) & (part > 0)
    print("  その点数: 中央 {:.1f}・95% {:.1f}・最大 {:.1f}".format(*np.percentile(part[m], [50, 95, 100])), f"内訳: 山体の中で3,000m未満 {(m & inside & (top < 3000)).sum()}・山体の外で3,000m以上 {(m & ~inside & (top >= 3000)).sum()}")
    for k in ("r30", "r100", "r200"):
        q = np.load(WORK / "top.npz")[k][:, 0]
        print(f"  登り返し50m→{k[1:]}m（3,000m未満の規則なし・海で切る前）: 5点以上変わる {(abs(q - part) >= 5).mean():.1%}、正→0 {((part > 0) & (q <= 0)).sum()}、0→正 {((part <= 0) & (q > 0)).sum()}、入れ替わる点の正の側の最大 {np.maximum(part, q)[(part > 0) != (q > 0)].max():.1f}")
    with Pool(7, init) as p:
        i = np.flatnonzero(inside); v = go(p, la[i], lo[i]); c = v[:, 3] > 0; d = v[:, 0] - part[i]
        print(f"山体を海で切る: 切れた点 {c.sum()}（{ {str(names[k]): int((c & (town[i] == k)).sum()) for k in np.unique(town[i][c])} }）"
              f" 点数の変化 最小{d.min():.2f} 最大{d.max():.2f}、切れない点の変化の最大 {abs(d[~c]).max():.4f}、正→0 {((part[i] > 0) & (v[:, 1] <= 0)).sum()} 0→正 {((part[i] <= 0) & (v[:, 1] > 0)).sum()}")
        new = part.copy(); new[i] = v[:, 0]; st = top.copy(); st[i] = v[:, 2]; pos = new > 0
        print(f"新しい決まり: 0 {(~pos).sum()}（山体の中 {(~pos & inside).sum()}）、正 {pos.sum()}、うち山頂部(3,000m以上)が見えない {(pos & (st < 3000)).sum()}（点数の最大 {new[pos & (st < 3000)].max():.1f}）、0超0.5未満 {(pos & (new < .5)).sum()}")
        r = np.random.default_rng(1); z = r.choice(np.flatnonzero(~pos), 6000, replace=False)
        s = np.stack([go(p, la[z], lo[z], q) for q in (-500., -250., 250., 500.)])
        g = s[:, :, 1].max(0) > 0
        print(f"左右の線（0の点から無作為6,000）: どれかで正 {g.sum()}、点数の最大 {s[:, :, 0].max():.1f}、山頂部まで見える {(s[:, :, 2].max(0) >= 3000).sum()}")
        low = np.flatnonzero(pos & (new < 1.5)); zin = np.flatnonzero(~pos & inside); zout = np.flatnonzero(~pos & ~inside)
        k = np.concatenate([r.choice(low, 60, replace=False), zin[:30], r.choice(zout, 60, replace=False)])
        x = p.map(other, [(float(la[q]), float(lo[q])) for q in k], chunksize=4)
        f = go(p, la[k], lo[k]); f10 = np.concatenate([score(load(), la[[q]], lo[[q]], sched=((200000, 10),)) for q in k])
        use = np.array([not y[1] for y in x]); w = np.array([y[0] for y in x])
        print(f"別の書き方との比べ（境目の{len(k)}点。海を通る{(~use).sum()}点は別の書き方が海で切らないので除く）")
        for nme, e in (("10m刻み", f10), ("粗い刻み", f)):
            q = use & ((w > 0) != (e[:, 1] > 0))
            print(f"  {nme}: 0/正の食い違い {q.sum()}/{use.sum()}、食い違いの正の側の点数の最大 {np.maximum(w, e[:, 0])[q].max(initial=0):.2f}、差の最大 {abs(w - e[:, 0])[use].max():.2f}")
    print(f"{time.time() - t0:.0f}秒")
