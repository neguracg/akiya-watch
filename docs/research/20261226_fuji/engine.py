"""候補の方式の計算（曲率あり・近傍あり・山体は鞍部で区切る）。

用語: d=観測点からの距離、D=剣ヶ峰までの距離、見かけの高さ=標高-curv(d)。
2つの点数を出す。
  low : 指示書の式。100*(頂上-見える最低標高)/(頂上-麓)
  part: 山体の断面のうち、見えている標高差の割合（途中が隠れる分も引く）
"""
import numpy as np

from fujilib import *

COARSE = ((1000, 10), (5000, 20), (200000, 50))   # (この距離まで, 刻み)


def steps(maxd, sched=COARSE):
    out, a = [], 0.0
    for lim, st in sched:
        lim = min(lim, maxd)
        if a < lim:
            out.append(np.arange(a + st, lim + st, st)); a = out[-1][-1]
    return np.concatenate(out)


def sample(dem, row, col):
    """2×2画素の線形補間。標高の無い画素は0m（海）とし、触れたら旗を立てる。"""
    h, w = dem.shape
    r = row - .5; c = col - .5
    r0 = np.clip(np.floor(r), 0, h - 2).astype(np.int32); c0 = np.clip(np.floor(c), 0, w - 2).astype(np.int32)
    fr = np.clip(r - r0, 0, 1).astype(np.float32); fc = np.clip(c - c0, 0, 1).astype(np.float32)
    out = np.zeros(row.shape, np.float32); void = np.zeros(row.shape, bool)
    for dr, wr in ((0, 1 - fr), (1, fr)):
        for dc, wc in ((0, 1 - fc), (1, fc)):
            v = dem[r0 + dr, c0 + dc]; bad = v >= OUTSIDE
            void |= bad
            out += np.where(bad, 0, v / np.float32(10) - 100).astype(np.float32) * wr * wc
    return out, void


def dist_bearing(lat, lon):
    """剣ヶ峰からの距離(m)と方位(rad)。球。"""
    p0, p1 = np.radians(KLAT), np.radians(lat); dl = np.radians(lon - KLON)
    a = np.sin((p1 - p0) / 2) ** 2 + np.cos(p0) * np.cos(p1) * np.sin(dl / 2) ** 2
    az = np.arctan2(np.sin(dl) * np.cos(p1), np.cos(p0) * np.sin(p1) - np.sin(p0) * np.cos(p1) * np.cos(dl))
    return 2 * R * np.arcsin(np.sqrt(a)), az


def place(az, r):
    """剣ヶ峰から方位az・距離rの緯度経度。"""
    p0 = np.radians(KLAT); s = r / R
    la = np.arcsin(np.sin(p0) * np.cos(s) + np.cos(p0) * np.sin(s) * np.cos(az))
    lo = np.arctan2(np.sin(az) * np.sin(s) * np.cos(p0), np.cos(s) - np.sin(p0) * np.sin(la))
    return np.degrees(la), KLON + np.degrees(lo)


def profiles(dem, lat, lon, sched=COARSE, dest=None):
    """(d, D, 標高[点,距離], 触れた無効値)。D以遠は剣ヶ峰側の端の値で埋める。dest=(lat,lon)配列なら目標を変える。"""
    if dest is None:
        D, az = dist_bearing(lat, lon)
        knots = [place(az, D * (1 - f)) for f in (0, 1 / 3, 2 / 3, 1)]
    else:
        D, _ = dist_pair(lat, lon, *dest)
        knots = [(lat + (dest[0] - lat) * f, lon + (dest[1] - lon) * f) for f in (0, 1 / 3, 2 / 3, 1)]
    d = steps(float(D.max()), sched)
    f = np.minimum(d[None, :] / D[:, None], 1.0)
    # 大円の上の4点を通る3次式で、途中の画素位置を出す（全点で三角関数を使わないため）
    L = (-(4.5) * (f - 1 / 3) * (f - 2 / 3) * (f - 1), 13.5 * f * (f - 2 / 3) * (f - 1),
         -13.5 * f * (f - 1 / 3) * (f - 1), 4.5 * f * (f - 1 / 3) * (f - 2 / 3))
    row = col = 0
    for w, (la, lo) in zip(L, knots):
        r, c = ll2px(la, lo); row = row + w * r[:, None]; col = col + w * c[:, None]
    z, void = sample(dem, row, col)
    return d, D, z, void


def dist_pair(lat, lon, la2, lo2):
    p0, p1 = np.radians(lat), np.radians(la2)
    a = np.sin((p1 - p0) / 2) ** 2 + np.cos(p0) * np.cos(p1) * np.sin(np.radians(lo2 - lon) / 2) ** 2
    return 2 * R * np.arcsin(np.sqrt(a)), None


def body_start(d, D, z, rise, core=5000.0):
    """断面ごとの山体の始まりの番号（観測点側）と麓の標高。

    剣ヶ峰から外へ、それまでの最低点から rise(m) 以上の登り返しが出たら、最低点までを山体とする。
    登り返しが無ければ観測点まで山体（番号0）。
    """
    r = D[:, None] - d[None, :]                      # 剣ヶ峰からの距離
    zz = np.where(r < core, np.inf, z)               # 山頂の近くは登り返しを見ない
    rev = zz[:, ::-1]
    low = np.minimum.accumulate(rev, axis=1)
    up = np.isfinite(rev) & (rev >= np.where(np.isfinite(low), low, 1e9) + rise)
    has = up.any(1); first = up.argmax(1)            # 登り返しが rise に届いた所
    n = z.shape[1]; idx = np.arange(n)
    # 最低点の位置: first より前で low が最後に更新された所
    upd = np.where(np.concatenate([np.ones((len(z), 1), bool), rev[:, 1:] < low[:, :-1]], 1), idx, 0)
    last = np.maximum.accumulate(upd, axis=1)
    at = np.where(has, last[np.arange(len(z)), first], n - 1)
    foot = np.where(has, low[np.arange(len(z)), first], np.where(r < 0, np.inf, z).min(1))
    return np.where(has, n - 1 - at, 0), foot, has


def score(dem, lat, lon, rise=50.0, sched=COARSE, near=0.0, obs_h=OBS_H, refr=K, detail=False, top_min=0.0):
    """top_min: 見えている山体の最高標高がこれ未満なら0点（足元の斜面しか見えない点を外す）。"""
    lat = np.asarray(lat, float); lon = np.asarray(lon, float)
    d, D, z, void = profiles(dem, lat, lon, sched)
    r, c = ll2px(lat, lon)
    ground, gvoid = sample(dem, r, c)
    zo = ground + obs_h
    live = d[None, :] <= D[:, None] + 1e-6
    drop = (1 - refr) * d * d / (2 * R)
    ang = ((z - drop[None, :]) - zo[:, None]) / d[None, :]
    ang = np.where(live & (d[None, :] > near), ang, -np.inf)
    horizon = np.maximum.accumulate(ang, axis=1)
    seen = live & (ang >= horizon)                   # この点まで見通せる
    start, foot, out = body_start(d, D, z, rise)
    body = live & (np.arange(len(d))[None, :] >= start[:, None])
    top = np.where(body, z, -np.inf).max(1)
    span = np.maximum(top - foot, 1.0)
    low = np.where(body & seen, z, np.inf).min(1)
    s_low = np.where(np.isfinite(low), 100 * (top - np.maximum(low, foot)) / span, 0.0)
    # 麓から頂上へ向かって新しく到達した標高の幅のうち、見えている分
    env = np.maximum.accumulate(np.where(body, z, foot[:, None]), axis=1)
    env = np.maximum(env, foot[:, None])
    gain = np.diff(env, axis=1, prepend=foot[:, None])
    s_part = 100 * (gain * (seen & body)).sum(1) / span
    seen_top = np.where(body & seen, z, 0).max(1)
    if top_min:
        s_part = np.where(seen_top >= top_min, s_part, 0.0)
    if not detail:
        return s_part, s_low
    i = np.where(out, start, 0)
    front = np.where(np.arange(len(d))[None, :] < i[:, None], ang, -np.inf)
    k = front.argmax(1)
    return {"part": s_part, "low": s_low, "D": D, "ground": ground, "foot": foot, "outside": out, "top": top,
            "body_r": D - d[np.minimum(start, len(d) - 1)], "block_d": np.where(out, d[k], np.nan),
            "block_z": z[np.arange(len(z)), k], "void": void.any(1) | gvoid,
            "seen_top": seen_top,
            "summit_seen": (seen & (np.abs(d[None, :] - D[:, None]) < 400)).any(1), "h": low}


def run(dem, lat, lon, batch=500, **kw):
    """距離の近い順に束ねて計算し、元の順で返す。"""
    lat = np.asarray(lat, float); lon = np.asarray(lon, float)
    D, _ = dist_bearing(lat, lon)
    o = np.argsort(D); a = np.empty(len(lat)); b = np.empty(len(lat))
    for i in range(0, len(o), batch):
        j = o[i:i + batch]
        a[j], b[j] = score(dem, lat[j], lon[j], **kw)
    return a, b
