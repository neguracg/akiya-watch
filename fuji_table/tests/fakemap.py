"""31_fujimap と同じ形の小さな合成データ(標高タイルと町丁境界)を書く。

形は実物を見て写した(2026-12-26):
- data/dem/14/{x}/{y}.txt … 256行×256列のカンマ区切り。値の無い画素は "e"。提供の無いタイルは {y}.404(中身 nodata)。
- data/boundary/estat_{14,19,22}.zip … r2ka{県}.shp/.shx/.dbf/.prj(cp932)。
  使う項目は PREF_NAME・CITY_NAME・S_NAME・HCODE(8101=町丁・字等、8154=水面調査区)・
  KIHON1(町丁コード。文字4)・KIHON2(文字2)。
"""
import io
import math
import zipfile
from pathlib import Path

import numpy as np
import shapefile

WORLD = 2 ** 14 * 256  # z14 の全世界の画素数
PRJ = ('GEOGCS["GCS_JGD_2011",DATUM["D_JGD_2011",SPHEROID["GRS_1980",6378137.0,298.257222101]],'
       'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]]')


def pixel_of(lat, lon):
    """全世界の画素座標(連続値)。画素 i の中央は i+0.5。"""
    s = math.sin(math.radians(lat))
    return (lon + 180) / 360 * WORLD, (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * WORLD


def lonlat_of(px, py):
    """画素座標(連続値。配列可)を緯度経度にする。"""
    lon = np.asarray(px, float) / WORLD * 360 - 180
    lat = np.degrees(np.arctan(np.sinh(math.pi * (1 - 2 * np.asarray(py, float) / WORLD))))
    return lat, lon


def tile_latlon(tx, ty):
    """タイルの256×256画素の中央の緯度経度。"""
    cols = tx * 256 + np.arange(256) + 0.5
    rows = ty * 256 + np.arange(256) + 0.5
    px, py = np.meshgrid(cols, rows)
    return lonlat_of(px, py)


def write_tile(root, tx, ty, z=None, void=None):
    """z(256×256の実数)と void(真の画素は "e")を書く。z=None は提供の無いタイル(.404)。"""
    folder = Path(root) / "data" / "dem" / "14" / str(tx)
    folder.mkdir(parents=True, exist_ok=True)
    if z is None:
        (folder / f"{ty}.404").write_text("nodata", encoding="utf-8")
        return
    text = np.char.mod("%.2f", np.asarray(z, float))
    if void is not None:
        text = np.where(void, "e", text)
    (folder / f"{ty}.txt").write_text("\n".join(",".join(row) for row in text), encoding="utf-8", newline="\n")


def write_boundary(root, records, codes=True):
    """records=[dict(pref, city, name, rings=[[(lon,lat),...],...], hcode=8101, kihon1="", kihon2="")]。pref は "14"・"19"・"22"。
    codes=False は KIHON1・KIHON2 の項目そのものを書かない。"""
    names = {"14": "神奈川県", "19": "山梨県", "22": "静岡県"}
    folder = Path(root) / "data" / "boundary"
    folder.mkdir(parents=True, exist_ok=True)
    for pref in names:
        rows = [r for r in records if r["pref"] == pref]
        if not rows:  # 3県とも置く。空の県には、対象外の市の小さな区画を1つ(遠くに)
            rows = [dict(pref=pref, city="対象外市", name="対象外", rings=[square(135.0, 30.0, 0.001)])]
        shp, shx, dbf = io.BytesIO(), io.BytesIO(), io.BytesIO()
        w = shapefile.Writer(shp=shp, shx=shx, dbf=dbf, shapeType=shapefile.POLYGON, encoding="cp932")
        for field, size in (("KEY_CODE", 11), ("PREF", 2), ("CITY", 3), ("S_AREA", 6), ("PREF_NAME", 12),
                            ("CITY_NAME", 20), ("S_NAME", 96)):
            w.field(field, "C", size)
        w.field("HCODE", "N", 4, 0)
        if codes:
            w.field("KIHON1", "C", 4)
            w.field("KIHON2", "C", 2)
        for n, r in enumerate(rows):
            w.poly([clockwise(ring) for ring in r["rings"]])
            code = [r.get("kihon1", ""), r.get("kihon2", "")] if codes else []
            w.record(f"{pref}100{n:06d}", pref, "100", f"{n:06d}", names[pref], r["city"], r["name"], r.get("hcode", 8101), *code)
        w.close()
        with zipfile.ZipFile(folder / f"estat_{pref}.zip", "w") as z:
            for ext, data in (("shp", shp), ("shx", shx), ("dbf", dbf)):
                z.writestr(f"r2ka{pref}.{ext}", data.getvalue())
            z.writestr(f"r2ka{pref}.prj", PRJ)


def square(lon, lat, size):
    return [(lon, lat), (lon, lat + size), (lon + size, lat + size), (lon + size, lat)]


def clockwise(ring):
    """shapefile の外周は時計回り。閉じた並びにして返す。"""
    pts = list(ring)
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    area = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:]))
    return pts if area < 0 else pts[::-1]
