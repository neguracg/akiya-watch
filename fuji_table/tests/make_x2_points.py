"""X2 の比べる点と、別の書き方の値を作る(試験では実行しない。作り直す時だけ手で動かす)。

    python -m fuji_table.tests.make_x2_points

点は固定の乱数で選び、値は docs/research/20261226_fuji/b_check.py の independent() だけで出す
(製品の fuji_table は import しない)。型は、境目・裾野・海岸・遠方・一般。
剣ヶ峰までの線(10mおき)のどこかで、周りの4画素が「値なし・タイルなし」に触れる点は、
b_check が海で切らないので比べる対象から外し、型ごとに数える(設計§7 X2・指示)。
"""
import json
import math
import random
from pathlib import Path

from fuji_table.tests import bcheck

SEED = 20261226
OUT = Path(__file__).with_name("fixtures") / "x2_points.json"
EARTH = 6371000.0
STEP = 10.0
WANT = {"裾野": 40, "海岸": 35, "遠方": 40, "境目・0": 30, "境目・小さい正": 30, "一般": 35}


def destination(lat, lon, bearing, dist):
    p, l, d = math.radians(lat), math.radians(lon), dist / EARTH
    p2 = math.asin(math.sin(p) * math.cos(d) + math.cos(p) * math.sin(d) * math.cos(bearing))
    l2 = l + math.atan2(math.sin(bearing) * math.sin(d) * math.cos(p), math.cos(d) - math.sin(p) * math.sin(p2))
    return math.degrees(p2), math.degrees(l2)


def arc(lat1, lon1, lat2, lon2):
    """大円の距離(m)と、点1から点2への方位(rad)。"""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    bearing = math.atan2(math.sin(dl) * math.cos(p2), math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl))
    return 2 * EARTH * math.asin(math.sqrt(h)), bearing


class Raw:
    def __init__(self, module):
        self.b = module

    def is_void_pixel(self, px, py):
        self.b.raw(px, py)  # b_check のタイル読み込みを使う
        tile = self.b._tiles[(px // 256, py // 256)]
        return tile is None or tile[py % 256][px % 256] == "e"

    def touches_void(self, lat, lon):
        n = 2 ** 14 * 256
        x = (lon + 180) / 360 * n - 0.5
        s = math.sin(math.radians(lat))
        y = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n - 0.5
        i, j = math.floor(x), math.floor(y)
        return any(self.is_void_pixel(i + a, j + c) for a in (0, 1) for c in (0, 1))

    def line_touches_void(self, lat, lon):
        dist, bearing = arc(lat, lon, *bcheck.PEAK)
        return any(self.touches_void(*destination(lat, lon, bearing, k * STEP)) for k in range(int(dist // STEP) + 1))


def main():
    b = bcheck.load()
    raw = Raw(b)
    rng = random.Random(SEED)
    chosen = {name: [] for name in WANT}
    excluded = {name: 0 for name in WANT}
    seen = set()

    def around_peak(lo_km, hi_km):
        lat, lon = destination(*bcheck.PEAK, rng.uniform(0, 2 * math.pi), rng.uniform(lo_km * 1000, hi_km * 1000))
        return round(lat, 6), round(lon, 6)

    def inside(lat, lon):
        return 34.58 < lat < 35.60 and 138.20 < lon < 139.30

    def usable(name, lat, lon):
        if not inside(lat, lon) or (lat, lon) in seen:
            return False
        seen.add((lat, lon))
        if raw.touches_void(lat, lon):
            return False  # 観測点が海の上。比べる候補にしない
        if raw.line_touches_void(lat, lon):
            excluded[name] += 1
            return False
        return True

    def value(lat, lon):
        part = b.independent(lat, lon)[0]
        bcheck.trim(b)
        return part

    def add(name, lat, lon, part):
        chosen[name].append({"kind": name, "lat": lat, "lon": lon, "part": round(part, 4)})
        print(name, len(chosen[name]), lat, lon, round(part, 3), flush=True)

    for name, lo_km, hi_km in (("裾野", 5, 15), ("遠方", 45, 80), ("一般", 15, 45)):
        while len(chosen[name]) < WANT[name]:
            lat, lon = around_peak(lo_km, hi_km)
            if usable(name, lat, lon):
                add(name, lat, lon, value(lat, lon))

    # 海岸: 500m先の8方向のどこかに海(値なし)がある陸の点
    while len(chosen["海岸"]) < WANT["海岸"]:
        lat, lon = round(rng.uniform(34.60, 35.40), 6), round(rng.uniform(138.30, 139.28), 6)
        if not inside(lat, lon) or raw.touches_void(lat, lon):
            continue
        if not any(raw.touches_void(*destination(lat, lon, k * math.pi / 4, 500)) for k in range(8)):
            continue
        if usable("海岸", lat, lon):
            add("海岸", lat, lon, value(lat, lon))

    # 境目: 0 の点と、そこから100〜800m隣の正の点を探し(境目・0)、2点の間を二分して 0<v<5 の点を取る(境目・小さい正)
    tries = 0
    while (len(chosen["境目・小さい正"]) < WANT["境目・小さい正"] or len(chosen["境目・0"]) < WANT["境目・0"]) and tries < 1500:
        tries += 1
        lat, lon = around_peak(12, 60)
        if not usable("境目・0", lat, lon) or value(lat, lon) != 0:
            continue
        found = None
        for dist in (100, 300, 800):
            for k in range(4):
                near = tuple(round(v, 6) for v in destination(lat, lon, k * math.pi / 2, dist))
                if not raw.line_touches_void(*near):
                    part = value(*near)
                    if part > 0:
                        found = (dist, near, part)
                        break
            if found:
                break
        if not found:
            continue
        if len(chosen["境目・0"]) < WANT["境目・0"]:
            add("境目・0", lat, lon, 0.0)
        low, (dist, high, part) = (lat, lon), found
        for _ in range(8):
            if 0 < part < 5:
                if len(chosen["境目・小さい正"]) < WANT["境目・小さい正"] and high not in seen:
                    seen.add(high)
                    add("境目・小さい正", *high, part)
                break
            mid = (round((low[0] + high[0]) / 2, 6), round((low[1] + high[1]) / 2, 6))
            if raw.line_touches_void(*mid):
                break
            v = value(*mid)
            if v > 0:
                high, part = mid, v
            else:
                low = mid

    points = [p for name in WANT for p in chosen[name]]
    OUT.write_text(json.dumps({"seed": SEED, "tries_border": tries, "excluded_sea_lines": excluded, "points": points},
                              ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("points", len(points), "excluded", excluded, "border tries", tries, {n: len(v) for n, v in chosen.items()})


if __name__ == "__main__":
    main()
