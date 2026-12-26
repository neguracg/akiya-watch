"""位置参照拡張の代表点が、本当に筆の中にあるかを、別の出どころの筆の形で確かめる（F4）。

使い方: python -X utf8 -I validate_point.py <作業フォルダ>
  mlit/27228_Shapefile.zip   国交省 地番現況図の試作データ（大阪府泉南市。市の固定資産税の図。対象市町のものは無い）
  abr_check/mt_parcel*_city272281.csv.zip
同じ加工で作られた全国のデータなので、代表点の付け方の確かめに使う。対象市町での確かめではない。
"""
import csv
import io
import math
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapefile
from shapely.geometry import Point, shape

work = Path(sys.argv[1])


def plane(lat, lon, lat0, lon0):
    """緯度経度 → 平面直角座標（国土地理院の計算式。GRS80）。戻り値は (東, 北) m。"""
    a, F, m0 = 6378137.0, 298.257222101, 0.9999
    n = 1 / (2 * F - 1)
    A = [1 + n**2 / 4 + n**4 / 64, -3 / 2 * (n - n**3 / 8 - n**5 / 64), 15 / 16 * (n**2 - n**4 / 4),
         -35 / 48 * (n**3 - 5 / 16 * n**5), 315 / 512 * n**4, -693 / 1280 * n**5]
    al = [0, n / 2 - 2 / 3 * n**2 + 5 / 16 * n**3 + 41 / 180 * n**4, 13 / 48 * n**2 - 3 / 5 * n**3 + 557 / 1440 * n**4,
          61 / 240 * n**3 - 103 / 140 * n**4, 49561 / 161280 * n**4]
    p, l, p0 = math.radians(lat), math.radians(lon - lon0), math.radians(lat0)
    S0 = m0 * a / (1 + n) * (A[0] * p0 + sum(A[j] * math.sin(2 * j * p0) for j in range(1, 6)))
    Ab = m0 * a / (1 + n) * A[0]
    k = 2 * math.sqrt(n) / (1 + n)
    t = math.sinh(math.atanh(math.sin(p)) - k * math.atanh(k * math.sin(p)))
    xi, eta = math.atan2(t, math.cos(l)), math.atanh(math.sin(l) / math.sqrt(1 + t * t))
    x = Ab * (xi + sum(al[j] * math.sin(2 * j * xi) * math.cosh(2 * j * eta) for j in range(1, 5))) - S0
    y = Ab * (eta + sum(al[j] * math.cos(2 * j * xi) * math.sinh(2 * j * eta) for j in range(1, 5)))
    return y, x


def read(path):
    with zipfile.ZipFile(path) as z:
        yield from csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8-sig", newline=""))


name = {r["machiaza_id"]: r["oaza_cho"] + r["chome"] for r in read(work / "abr_check/mt_parcel_city272281.csv.zip")}
pos, scale = defaultdict(set), {}
for r in read(work / "abr_check/mt_parcel_pos_city272281.csv.zip"):
    p = r["prc_id"]
    k = (name[r["machiaza_id"]], "-".join(str(int(x)) for x in (p[:5], p[5:10], p[10:]) if int(x)))
    pos[k].add((float(r["rep_lat"]), float(r["rep_lon"])))
    scale[k] = r["rep_scale"]
z = zipfile.ZipFile(work / "mlit/27228_Shapefile.zip")
part = lambda e: io.BytesIO(z.read([n for n in z.namelist() if n.endswith(e)][0]))
sf = shapefile.Reader(shp=part(".shp"), dbf=part(".dbf"), shx=part(".shx"), encoding="cp932")
poly = defaultdict(list)
for i, r in enumerate(sf.iterRecords()):
    k = (r["大字名"], r["地番"])
    if k in pos:
        poly[k].append(i)
rows, dup = [], 0
for k, idx in poly.items():
    if len(idx) > 1 or len(pos[k]) > 1:
        dup += 1
        continue
    g = shape(sf.shape(idx[0]).__geo_interface__)
    g = g if g.is_valid else g.buffer(0)
    (la, lo), = pos[k]
    q = Point(plane(la, lo, 36.0, 136.0))
    far = max(math.dist(q.coords[0], v) for v in g.convex_hull.exterior.coords) / math.sqrt(g.area)
    rows.append((bool(scale[k]), g.distance(q), g.area, far))
rows = np.array(rows, float)
print("位置参照拡張の地番", len(pos), "形のある図と地番が一致", len(poly), "同じ地番が複数で除いた", dup)
print("| 縮尺の欄 | 比べた筆 | 代表点が筆の中 | 筆から5m以内 | 20m以内 | 100m以内 | 外れた時の最大 |")
print("|---|---|---|---|---|---|---|")
for f, n in ((1, "あり"), (0, "空")):
    d = rows[rows[:, 0] == f][:, 1]
    print(f"| {n} | {len(d)} | {(d == 0).mean():.1%} | {(d <= 5).mean():.1%} | {(d <= 20).mean():.1%} | {(d <= 100).mean():.1%} | {d.max():.0f}m |")
t = rows[(rows[:, 0] == 1) & (rows[:, 1] == 0) & (rows[:, 2] >= 50)][:, 3]
print("縮尺あり・筆の中・50㎡以上の", len(t), "筆: 代表点から筆の一番遠い角まで ÷ √面積 の 中央/90%/95%/99%", [round(float(np.percentile(t, q)), 2) for q in (50, 90, 95, 99)])
