"""手計算できる合成地形(契約T1の sample の口)と、そのための球面の幾何。

座標は剣ヶ峰を原点にした (x=東へm, y=北へm)。r=剣ヶ峰からの距離。
観測点を剣ヶ峰の真南 D m に置くと、正面の線は x=0 を北へ進み、観測点から d m の所は r=D-d。
左右 s m の目標へ向かう線は、観測点から d m の所で x = s*d/D を通る。
山は r だけで決まる形(放射対称)にするので、正面の線の断面は式そのものになる。

製品の計算(遮り・山体・点数)はここに書かない。
"""
import math

import numpy as np

PEAK = (35.3606, 138.7274)
R = 6371000.0
LAND, SEA, MISSING = 0, 1, 2


def place(x, y):
    """剣ヶ峰から方位 atan2(x, y)・距離 hypot(x, y) の点の緯度経度(球面の順問題)。"""
    bearing, d = math.atan2(x, y), math.hypot(x, y) / R
    p, l = math.radians(PEAK[0]), math.radians(PEAK[1])
    p2 = math.asin(math.sin(p) * math.cos(d) + math.cos(p) * math.sin(d) * math.cos(bearing))
    l2 = l + math.atan2(math.sin(bearing) * math.sin(d) * math.cos(p), math.cos(d) - math.sin(p) * math.sin(p2))
    return math.degrees(p2), math.degrees(l2)


def places(*points):
    """[(x, y), ...] を (緯度の配列, 経度の配列) にする。"""
    pairs = [place(x, y) for x, y in points]
    return np.array([p[0] for p in pairs], float), np.array([p[1] for p in pairs], float)


def distance_bearing(lat1, lon1, lat2, lon2):
    """点1から点2への大円の距離(m)と方位(rad)。配列可。"""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dl = np.radians(np.asarray(lon2) - np.asarray(lon1))
    h = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    bearing = np.arctan2(np.sin(dl) * np.cos(p2), np.cos(p1) * np.sin(p2) - np.sin(p1) * np.cos(p2) * np.cos(dl))
    return 2 * R * np.arcsin(np.sqrt(h)), bearing


def xy(lat, lon):
    d, b = distance_bearing(PEAK[0], PEAK[1], lat, lon)
    return d * np.sin(b), d * np.cos(b)


class Box:
    """xmin<=x<=xmax かつ ymin<=y<=ymax。"""

    def __init__(self, xmin, xmax, ymin, ymax):
        self.lim = (xmin, xmax, ymin, ymax)

    def mask(self, x, y):
        a, b, c, d = self.lim
        return (x >= a) & (x <= b) & (y >= c) & (y <= d)


class Ring:
    """r0<=r<=r1 の輪。"""

    def __init__(self, r0, r1):
        self.lim = (r0, r1)

    def mask(self, x, y):
        r = np.hypot(x, y)
        return (r >= self.lim[0]) & (r <= self.lim[1])


class Terrain:
    """profile=[(r, z), ...](rの昇順。間は直線、外は端の値)に、壁・海・欠損を重ねる。"""

    def __init__(self, profile=((0.0, 0.0),), walls=(), sea=(), missing=()):
        self.rs = [float(r) for r, _ in profile]
        self.zs = [float(z) for _, z in profile]
        self.walls, self.sea, self.missing = list(walls), list(sea), list(missing)

    def sample(self, lat, lon):
        lat, lon = np.asarray(lat, float), np.asarray(lon, float)
        x, y = xy(lat, lon)
        x, y = np.nan_to_num(x), np.nan_to_num(y)
        z = np.asarray(np.interp(np.hypot(x, y), self.rs, self.zs), float).copy()
        kind = np.zeros(z.shape, dtype=np.int8)
        for area, height in self.walls:
            z[area.mask(x, y)] = height
        for area in self.sea:
            m = area.mask(x, y)
            z[m], kind[m] = 0.0, SEA
        for area in self.missing:
            m = area.mask(x, y)
            z[m], kind[m] = np.nan, MISSING
        return z, kind


class Recorder:
    """問い合わせた点を全部覚える平地(0m)。線の引き方と標本の間隔を見る。"""

    def __init__(self):
        self.lat, self.lon = [], []

    def sample(self, lat, lon):
        lat, lon = np.asarray(lat, float), np.asarray(lon, float)
        self.lat.append(lat.ravel().copy())
        self.lon.append(lon.ravel().copy())
        return np.zeros(lat.shape), np.zeros(lat.shape, dtype=np.int8)

    def points(self):
        lat, lon = np.concatenate(self.lat), np.concatenate(self.lon)
        ok = np.isfinite(lat) & np.isfinite(lon)
        return lat[ok], lon[ok]


def cone(height, base_r, top_r=1000.0):
    """半径 top_r の平らな山頂(高さ height)と、base_r で0mになる斜面。"""
    return ((0.0, height), (top_r, height), (base_r, 0.0))


def box_lonlat(xmin, xmax, ymin, ymax):
    """ローカル座標の長方形を、経度緯度の shapely 多角形にする(頂点を順に place する)。"""
    from shapely.geometry import Polygon

    corners = [(xmin, ymin), (xmin, ymax), (xmax, ymax), (xmax, ymin)]
    return Polygon([(lon, lat) for lat, lon in (place(x, y) for x, y in corners)])
