"""1点から富士山がどれだけ見えるかの計算。契約 T2。

# @owns 富士山可視度の点数（視線の遮り・山体の範囲・0の決め方）

地形は Terrain（sample(lat, lon) -> (z, kind)）だけを通して読む。球面(半径R)の上で計算する。
"""
import math
from dataclasses import dataclass

import numpy as np

from fuji_table.terrain import LAND, MISSING, SEA

PEAK = (35.3606, 138.7274)
R = 6371000.0
K = 0.13
EYE = 2.0
RISE = 50.0
CORE = 5000.0
TOP = 3000.0
OK, UNKNOWN, AT_SEA = 0, 1, 2

# 標本の位置(観測点からの距離m)。(この距離まで, 刻み)。最後は以遠すべて
STEPS = ((2000.0, 10.0), (10000.0, 20.0), (None, 30.0))
SIDES = (-500.0, -250.0, 250.0, 500.0)
# 補間と座標の丸めの端数(1e-10m以下)の許し。これ以下の見える標高差は0。
# 3,000m・登り返し50mの境目は、これだけ足りなくても届いたと数える
_NOISE = 1e-6
_CHUNK_SAMPLES = 200_000  # 一度に持つ標本の数(作業メモリを抑える)


@dataclass
class Look:
    gain: object
    span: object
    top_seen: object
    state: object


@dataclass
class Settled:
    score: object
    top: object
    state: object


def _distance_bearing(lat1, lon1, lat2, lon2):
    """点1から点2への大円の距離(m)と方位(rad)。"""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dl = np.radians(np.asarray(lon2) - np.asarray(lon1))
    h = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    bearing = np.arctan2(np.sin(dl) * np.cos(p2), np.cos(p1) * np.sin(p2) - np.sin(p1) * np.cos(p2) * np.cos(dl))
    return 2 * R * np.arcsin(np.sqrt(h)), bearing


def _destination(lat, lon, bearing, distance):
    """点から方位bearing(rad)へ distance(m) 進んだ点。distance が負なら反対向き。"""
    p, l, s = np.radians(lat), np.radians(lon), distance / R
    p2 = np.arcsin(np.sin(p) * np.cos(s) + np.cos(p) * np.sin(s) * np.cos(bearing))
    l2 = l + np.arctan2(np.sin(bearing) * np.sin(s) * np.cos(p), np.cos(s) - np.sin(p) * np.sin(p2))
    return np.degrees(p2), np.degrees(l2)


def _steps(upto):
    """upto(m)以下の標本の距離。"""
    out, start = [], 0.0
    for limit, step in STEPS:
        end = upto if limit is None else min(limit, upto)
        if end > start:
            d = start + step * np.arange(1, int((end - start) / step) + 1)
            out.append(d)
            start = limit if limit is not None else end
        if limit is None or limit >= upto:
            break
    return np.concatenate(out) if out else np.empty(0)


def _line(lat, lon, to_lat, to_lon, f):
    """大円の上の、道のりの割合 f(点×標本)の緯度経度。

    大円の上の4点(0・1/3・2/3・1)を通る3次式で出す(標本ごとの三角関数を省く。75kmで誤差1mm未満)。
    """
    distance, bearing = _distance_bearing(lat, lon, to_lat, to_lon)
    knots = [(lat, lon), _destination(lat, lon, bearing, distance / 3),
             _destination(lat, lon, bearing, distance * 2 / 3), (to_lat, to_lon)]
    weights = (-4.5 * (f - 1 / 3) * (f - 2 / 3) * (f - 1), 13.5 * f * (f - 2 / 3) * (f - 1),
               -13.5 * f * (f - 1 / 3) * (f - 1), 4.5 * f * (f - 1 / 3) * (f - 2 / 3))
    out_lat = out_lon = 0.0
    for w, (a, o) in zip(weights, knots):
        out_lat = out_lat + w * np.reshape(a, (-1, 1))
        out_lon = out_lon + w * np.reshape(o, (-1, 1))
    return out_lat, out_lon


def _targets(lat, lon, side_m):
    """目標: 剣ヶ峰。side_m があれば、剣ヶ峰から観測点を見て右(正)・左(負)へずらした点。"""
    to_lat, to_lon = np.full(lat.shape, PEAK[0]), np.full(lat.shape, PEAK[1])
    if side_m:
        _, bearing = _distance_bearing(to_lat, to_lon, lat, lon)
        to_lat, to_lon = _destination(to_lat, to_lon, bearing + math.pi / 2, float(side_m))
    return to_lat, to_lon


def _profile(terrain, lat, lon, to_lat, to_lon, total, d):
    """点×標本の (標高, 種類, 目標より手前か)。目標より先の場所は目標の値で埋め、live で外す。"""
    live = d[None, :] <= total[:, None]
    f = np.minimum(d[None, :] / np.maximum(total, 1e-3)[:, None], 1.0)
    z, kind = terrain.sample(*_line(lat, lon, to_lat, to_lon, f))
    return z, kind, live


def _scan(terrain, lat, lon, to_lat, to_lon, total):
    """同じくらいの長さの線の束を計算する。戻りは (gain, span, top_seen, state)。"""
    count = len(lat)
    steps = _steps(float(total.max()))
    d = steps if steps.size else np.array([10.0])
    z, kind, live = _profile(terrain, lat, lon, to_lat, to_lon, total, d)
    ground, ground_kind = terrain.sample(lat, lon)
    missing = (ground_kind == MISSING) | ((kind == MISSING) & live).any(1)
    state = np.where(ground_kind == SEA, AT_SEA, np.where(missing, UNKNOWN, OK))
    z = np.where(live & (kind != MISSING), z, 0.0)
    eye = np.where(ground_kind == MISSING, 0.0, ground) + EYE

    # 見かけの仰角が、そこまでで一番高い(同じを含む)標本が見える
    drop = (1 - K) * d * d / (2 * R)
    angle = np.where(live, (z - drop[None, :] - eye[:, None]) / d[None, :], -np.inf)
    seen = live & (angle >= np.maximum.accumulate(angle, axis=1))

    # 山体の端。目標から観測点へ向かってたどる(列を逆順にする)。
    n = len(d)
    far = live & (total[:, None] - d[None, :] > CORE)
    far_z = np.where(far, z, np.inf)[:, ::-1]
    low = np.minimum.accumulate(far_z, axis=1)
    with np.errstate(invalid="ignore"):  # 目標から5kmより外の標本がまだ無い所は inf-inf
        rising = far[:, ::-1] & (far_z - low >= RISE - _NOISE)
    sea = (live & (kind == SEA))[:, ::-1]
    rise_at = np.where(rising.any(1), rising.argmax(1), n)
    sea_at = np.where(sea.any(1), sea.argmax(1), n)
    by_sea = sea_at < rise_at          # 登り返しより先に海に出た → 海の手前まで。麓は0m
    by_rise = rise_at < sea_at         # 登り返し → それまでの最低点まで
    before = np.arange(n)[None, :] < rise_at[:, None]
    low_at = np.where(before, far_z, np.inf).argmin(1)
    start = np.where(by_sea, n - sea_at, np.where(by_rise, n - 1 - low_at, 0))
    body = live & (np.arange(n)[None, :] >= start[:, None])

    has_body = body.any(1)
    foot = np.where(by_sea | ~has_body, 0.0, np.where(body, z, np.inf).min(1))
    crest = np.maximum(np.maximum.accumulate(np.where(body, z, foot[:, None]), axis=1), foot[:, None])
    gain = (np.diff(crest, axis=1, prepend=foot[:, None]) * (seen & body)).sum(1)
    gain = np.where(gain > _NOISE, gain, 0.0)
    span = np.where(has_body, np.where(body, z, -np.inf).max(1), foot) - foot
    top_seen = (body & seen & (z >= TOP - _NOISE)).any(1)

    bad = state != OK
    gain, span = np.where(bad, np.nan, gain), np.where(bad, np.nan, span)
    return gain, span, np.where(bad, False, top_seen), np.broadcast_to(state, (count,))


def look(terrain, lat, lon, side_m=0.0):
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    count = len(lat)
    gain, span = np.full(count, np.nan), np.full(count, np.nan)
    top_seen, state = np.zeros(count, bool), np.zeros(count, np.int8)
    if not count:
        return Look(gain, span, top_seen, state)
    to_lat, to_lon = _targets(lat, lon, side_m)
    total, _ = _distance_bearing(lat, lon, to_lat, to_lon)
    order = np.argsort(total, kind="stable")   # 長さの近い線を束ねる
    at = 0
    while at < count:
        rows = max(1, _CHUNK_SAMPLES // max(1, len(_steps(float(total[order[at]])))))
        pick = order[at:at + rows]
        at += rows
        gain[pick], span[pick], top_seen[pick], state[pick] = _scan(
            terrain, lat[pick], lon[pick], to_lat[pick], to_lon[pick], total[pick])
    return Look(gain, span, top_seen, state)


def points(gain, span):
    gain, span = np.asarray(gain, float), np.asarray(span, float)
    out = np.zeros(gain.shape, np.int64)
    positive = gain > 0
    share = np.floor(100 * gain[positive] / span[positive] + 0.5)
    out[positive] = np.clip(share, 1, 100).astype(np.int64)   # 正の値は最低1
    out[~np.isfinite(gain)] = -1                              # 値の無い点を0にしない
    return out


def settle_sided(terrain, lat, lon):
    """settle と、左右の線まで見たか(= 正面の線の点数の最大が0だったか)を返す。"""
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    front = look(terrain, lat, lon)
    state = np.array(front.state)
    score = np.where(state == OK, points(front.gain, front.span), -1)
    top = np.array(front.top_seen)
    ok = np.flatnonzero(state == OK)
    sided = bool(ok.size) and int(score[ok].max()) == 0
    if sided:
        unknown = np.zeros(ok.size, bool)
        for side in SIDES:
            other = look(terrain, lat[ok], lon[ok], side_m=side)
            unknown |= other.state != OK
            score[ok] = np.maximum(score[ok], points(other.gain, other.span))
            top[ok] |= other.top_seen
        lost = ok[unknown]          # 1本でも欠損があれば、0とも言い切れないので未評価
        state[lost], score[lost], top[lost] = UNKNOWN, -1, False
    return Settled(score, top, state), sided


def settle(terrain, lat, lon):
    return settle_sided(terrain, lat, lon)[0]


def sees(terrain, lat, lon, to_lat, to_lon):
    lats, lons = np.array([lat, to_lat], float), np.array([lon, to_lon], float)
    z_ends, kind_ends = terrain.sample(lats, lons)
    if (kind_ends != LAND).any():
        return False
    total, _ = _distance_bearing(lats[:1], lons[:1], lats[1:], lons[1:])
    length = float(total[0])
    if length <= 0:
        return True
    steps = _steps(length)
    d = np.append(steps[steps < length - 1e-6], length)
    z, kind, _ = _profile(terrain, lats[:1], lons[:1], lats[1:], lons[1:], total, d)
    if (kind[0, :-1] == MISSING).any():
        return False
    z = np.append(z[0, :-1], z_ends[1])   # 目標は、その点そのものの地表
    angle = (z - (1 - K) * d * d / (2 * R) - z_ends[0] - EYE) / d
    return bool(angle[-1] >= angle.max())
