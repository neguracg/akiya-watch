"""B. 独立した検算。engine.py の式・関数・モザイクは使わず、別の書き方で計算して比べる。

(a) 合成地形: 手計算の値と engine.score を比べる。
(b) 実地形: 標高タイルの原文を直接読み、楕円体の直交座標で弦を引き、10m刻みで1点ずつ遮へいを判定する。
"""
import math
import sys

import numpy as np

import engine
import fujilib as L

# ---------- (b) 別の書き方 ----------
_tiles = {}


def raw(px, py):
    """z14 の画素(全世界の通し番号)の標高。無ければ0（海）。"""
    key = (px // 256, py // 256)
    if key not in _tiles:
        f = L.DEM / str(key[0]) / f"{key[1]}.txt"
        _tiles[key] = [ln.split(",") for ln in f.read_text(encoding="utf-8").split()] if f.exists() else None
    t = _tiles[key]
    if t is None:
        return 0.0
    v = t[py % 256][px % 256]
    return 0.0 if v == "e" else float(v)


def height(lat, lon):
    n = 2 ** 14 * 256
    x = (lon + 180) / 360 * n - .5
    s = math.sin(math.radians(lat))
    y = (.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n - .5
    i, j = math.floor(x), math.floor(y); u, v = x - i, y - j
    return ((raw(i, j) * (1 - u) + raw(i + 1, j) * u) * (1 - v)
            + (raw(i, j + 1) * (1 - u) + raw(i + 1, j + 1) * u) * v)


A, F = 6378137.0, 1 / 298.257222101   # GRS80
E2 = F * (2 - F)


def ecef(lat, lon):
    p, l = math.radians(lat), math.radians(lon); N = A / math.sqrt(1 - E2 * math.sin(p) ** 2)
    return (N * math.cos(p) * math.cos(l), N * math.cos(p) * math.sin(l), N * (1 - E2) * math.sin(p))


def geodetic_surface(x, y, z):
    """楕円体の表面へ戻した緯度経度。"""
    lon = math.atan2(y, x); q = math.hypot(x, y); lat = math.atan2(z, q * (1 - E2))
    for _ in range(4):
        N = A / math.sqrt(1 - E2 * math.sin(lat) ** 2); h = q / math.cos(lat) - N
        lat = math.atan2(z, q * (1 - E2 * N / (N + h)))
    return math.degrees(lat), math.degrees(lon)


def independent(lat, lon, rise=50.0, step=10.0, obs=2.0, hfun=height, refr=0.13):
    p, q = ecef(lat, lon), ecef(L.KLAT, L.KLON)
    chord = math.dist(p, q); n = max(2, round(chord / step))
    prof, s, prev = [], 0.0, p                       # (道のり, 標高)
    for i in range(1, n + 1):
        t = i / n
        la, lo = geodetic_surface(*(a + (b - a) * t for a, b in zip(p, q)))
        c = ecef(la, lo); s += math.dist(prev, c); prev = c
        prof.append((s, hfun(la, lo)))
    # 屈折は「半径を 1/(1-k) 倍にした地球の上を光がまっすぐ進む」で入れ、平面の直交座標に置く
    Re = 6371000.0 / (1 - refr)
    def xy(dist, z):
        return (Re + z) * math.sin(dist / Re), (Re + z) * math.cos(dist / Re)
    ox, oy = xy(0.0, hfun(lat, lon) + obs)
    # 外へ向かって山体の終わりを探す（1点ずつ）
    total = s; low = None; end = 0; foot = None
    for i in range(len(prof) - 1, -1, -1):
        dist, z = prof[i]
        if total - dist < 5000:
            continue
        if low is None or z < low[0]:
            low = (z, i)
        elif z - low[0] >= rise:
            end, foot = low[1], low[0]; break
    if foot is None:
        foot = min(z for _, z in prof)
    top = max(z for _, z in prof[end:])
    # 視線: 直前までで最も高い方向 (hx, hy) より反時計回り(上)なら見える
    hx, hy = 0.0, -1.0; got = 0.0; reached = foot; lowest = None
    for i, (dist, z) in enumerate(prof):
        x, y = xy(dist, z); vx, vy = x - ox, y - oy
        visible = hx * vy - hy * vx >= 0
        if visible:
            hx, hy = vx, vy
        if i >= end:
            if visible and z > reached:
                got += z - reached
            if visible and (lowest is None or z < lowest):
                lowest = z
            reached = max(reached, z)
    return (100 * got / (top - foot), 0.0 if lowest is None else 100 * (top - max(lowest, foot)) / (top - foot))


# ---------- (a) 合成地形 ----------
def synth():
    """平地・1つの壁・剣ヶ峰の位置だけの崖。engine の標高の読み取りだけを差し替える。"""
    bad = 0
    keep = engine.sample
    try:
        for Dkm, wall_km, wall_h in ((40, 10, 0), (40, 10, 300), (40, 25, 900), (60, 0.1, 5), (60, 20, 1200), (80, 60, 2000), (60, 20, 1500)):
            # 剣ヶ峰から南へ Dkm の点
            lat, lon = engine.place(np.array([math.pi]), np.array([Dkm * 1000.0]))
            base, top, foot_r = 0.0, 3776.0, 8000.0   # 山体は半径8kmの円すい、ほかは0m
            def fake(dem, row, col):
                n = 2.0 ** 14
                la = np.degrees(np.arctan(np.sinh(math.pi * (1 - 2 * (row / 256 + L.Y0) / n)))); lo = (col / 256 + L.X0) / n * 360 - 180
                r, _ = engine.dist_bearing(la, lo)
                z = np.where(r < foot_r, top * (1 - r / foot_r), base)
                near = np.abs((Dkm * 1000 - r) - wall_km * 1000) < 26   # 壁の厚さ
                return np.where(near & (wall_h > 0), wall_h, z).astype(np.float32), np.zeros(z.shape, bool)
            engine.sample = fake
            part, low = engine.score(None, lat, lon, rise=50.0 if wall_h >= 50 or not wall_h else 4.0, sched=((200000, 10),))
            # 手計算: 観測点2m。壁の手前の面(観測点側の最初の刻み)を通る線と円すいの斜面の交点
            D = Dkm * 1000.0
            def hand():
                c = lambda x: (1 - .13) * x * x / (2 * 6371000.0)
                slope = -math.inf
                if wall_h:
                    dw = next(x for x in range(10, int(D), 10) if abs(x - wall_km * 1000) < 26)
                    slope = (wall_h - c(dw) - 2) / dw
                # 平地自身の水平線: (−c(x)−2)/x の最大
                xh = min(math.sqrt(2 * 2 * 6371000.0 / .87), D - foot_r)
                slope = max(slope, (-c(xh) - 2) / xh)
                # 円すい z=top*(1-(D-x)/foot_r) と、線 2+slope*x+c(x) の交点を二分法で
                f = lambda x: top * (1 - (D - x) / foot_r) - (2 + slope * x + c(x))
                a, b = D - foot_r, D
                if f(b) < 0: return 0.0
                if f(a) >= 0: return 100.0
                for _ in range(60):
                    m = (a + b) / 2; a, b = (m, b) if f(m) < 0 else (a, m)
                return 100 * (top - top * (1 - (D - b) / foot_r)) / top
            h = hand(); bad += abs(h - part[0]) > .3
            print(f"  D={Dkm}km 壁={wall_h}m@{wall_km}km  手計算 {h:6.2f}  engine part {part[0]:6.2f} low {low[0]:6.2f}")
    finally:
        engine.sample = keep
    # 柱の式の検算（論点1の式。剣ヶ峰に立つ柱のどこから上が見えるか）
    D, d, z, o = 60e3, 20e3, 1200.0, 2.0
    Re = 6371000 / .87
    P = lambda s, h: ((Re + h) * math.sin(s / Re), (Re + h) * math.cos(s / Re))
    (x0, y0), (x1, y1) = P(0, o), P(d, z)
    a, b = 0.0, 9000.0
    for _ in range(60):
        m = (a + b) / 2; x, y = P(D, m); a, b = (m, b) if (x1 - x0) * (y - y0) - (y1 - y0) * (x - x0) < 0 else (a, m)
    cc = lambda x: .87 * x * x / (2 * 6371000)
    old = o + (z - cc(d) - o) * D / d
    print(f"  柱の式 D=60km d=20km z=1200m: 平面座標の幾何 {b:.1f}m ／ 指示書の式 {old + cc(D):.1f}m ／ 旧式 {old:.1f}m")
    return bad


POINTS = {  # 名前: 緯度経度（地形の型を変えて選んだ。C の地点とは別）
    "御殿場の平地": (35.300, 138.935), "函南 丹那盆地": (35.1085, 139.0165), "伊豆市 修善寺の谷": (34.972, 138.930),
    "朝霧の草地": (35.413, 138.560), "愛鷹の南麓": (35.170, 138.815), "箱根 仙石原": (35.265, 139.005),
    "沼津 内浦の谷": (35.010, 138.880), "清水 興津の谷": (35.090, 138.500), "東伊豆 稲取": (34.780, 139.030),
    "南伊豆": (34.660, 138.850), "秦野": (35.380, 139.220), "身延": (35.370, 138.440), "西湖の西": (35.495, 138.660),
    "須走": (35.365, 138.860), "富士宮 粟倉": (35.260, 138.660), "十里木の南": (35.235, 138.800),
}

if __name__ == "__main__":
    print("(a) 合成地形"); print("  外れ(0.3点超):", synth())
    dem = L.load()
    print("(b) 実地形: 別の書き方・10m刻み  vs engine（粗い刻み／10m刻み）")
    worst = 0
    pts = dict(POINTS)
    rng = np.random.default_rng(20261226)
    for i in range(int(sys.argv[1]) if len(sys.argv) > 1 else 0):
        la, lo = engine.place(rng.uniform(0, 2 * math.pi), rng.uniform(6e3, 7.5e4)); la, lo = float(la), float(lo)
        if 34.6 < la < 35.6 and 138.2 < lo < 139.3 and height(la, lo) > 0:
            pts[f"無作為{i}"] = (la, lo)
    dif = []
    for name, (la, lo) in pts.items():
        a = independent(la, lo)
        e = engine.score(dem, [la], [lo]); f = engine.score(dem, [la], [lo], sched=((200000, 10),))
        dif.append((a[0] - f[0][0], a[0] - e[0][0], f[0][0], name))
        if not name.startswith("無作為"):
            print(f"  {name:12s} 別計算 part {a[0]:6.2f} low {a[1]:6.2f} | engine10m {f[0][0]:6.2f} {f[1][0]:6.2f} | engine粗 {e[0][0]:6.2f} {e[1][0]:6.2f}")
    d = np.array([[x[0], x[1]] for x in dif])
    print(f"  {len(d)}点 差の絶対値: 10m刻み 中央{np.median(abs(d[:,0])):.3f} 95%{np.percentile(abs(d[:,0]),95):.2f} 最大{abs(d[:,0]).max():.2f} ／ 粗い刻み 中央{np.median(abs(d[:,1])):.3f} 95%{np.percentile(abs(d[:,1]),95):.2f} 最大{abs(d[:,1]).max():.2f}")
    print("  0か正かの食い違い", sum((x[2] > .5) != (x[2] + x[0] > .5) for x in dif))
    for x in sorted(dif, key=lambda x: -abs(x[0]))[:5]: print("   差の大きい点", x[3], pts[x[3]], round(x[2] + x[0], 1), round(x[2], 1))
