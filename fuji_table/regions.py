"""町丁の境界と名前。契約 T3。

# @owns 町丁・大字の名前のそろえ方と、範囲の中の格子点
"""
import math
import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapefile
import shapely
import yaml
from shapely.geometry import shape

PREF_CODES = ("14", "19", "22")
HCODE_WATER = 8154  # 水面調査区
# 格子は全体で共通(緯度・経度の0からの整数倍)。経度の間隔はこの緯度の値に固定する
_M_PER_DEG, _GRID_LAT = 111320.0, 35.085
_KANJI = {c: i for i, c in enumerate("〇一二三四五六七八九")}
# 境界データの誤字の訂正 (市町, 元の名前, 正しい名前)。load_regions だけで当てる(裁定T-カ)。
# 足す時は、根拠を2つ注釈に書く: 町丁コードが正しい名前の細分と同じ事と、地番マスターの大字に正しい名前だけが在る事。
TYPOS = (
    # 町丁コード0060がほかの宇久須の細分と同じ。地番マスターの西伊豆町の大字8つに「宇久須」は在り「宇九須」は無い
    ("西伊豆町", "宇九須月原", "宇久須月原"),
)


@dataclass
class Region:
    pref: str
    city: str
    name: str
    oaza: str
    geom: object


def _kanji_int(s):
    total, digit = 0, 0
    for c in s:
        if c in ("十", "百"):
            total += (digit or 1) * (10 if c == "十" else 100)
            digit = 0
        else:
            digit = digit * 10 + _KANJI[c]
    return total + digit


def town_name(raw):
    s = re.sub(r"\s+", "", unicodedata.normalize("NFKC", raw or ""))
    if s.startswith("大字"):
        s = s[2:]
    return re.sub(r"([一二三四五六七八九十百〇]+)丁目", lambda m: f"{_kanji_int(m[1])}丁目", s)


def oaza_name(raw):
    s = town_name(raw)
    while True:
        t = re.sub(r"\([^()]*\)$", "", s)
        if t == s:
            t = re.sub(r"[0-9]+丁目$", "", s)
        if not t or t == s:  # 除くと空になる物(下田市の「1丁目」)は残す
            return s
        s = t


def iter_areas(boundary_dir):
    """3県の小地域(水面の調査区を除く)を (属性, 図形) で返す。図形は経度・緯度。"""
    for code in PREF_CODES:
        reader = shapefile.Reader(str(Path(boundary_dir) / f"estat_{code}.zip"), encoding="cp932")
        with reader:
            for sr in reader.iterShapeRecords():
                record = sr.record.as_dict()
                if record["HCODE"] == HCODE_WATER:
                    continue
                geom = shape(sr.shape.__geo_interface__)
                yield record, geom if geom.is_valid else geom.buffer(0)


def _align_oaza(members):
    """町丁コード(KIHON1)が同じ組 [(KIHON2, Region)] は同じ大字の細分なので、oaza をそろえる(裁定T-ワ)。"""
    bases = sorted({region.oaza for sub, region in members if sub == "00"}, key=len)
    if bases:  # 枝番00の名前で始まる物を、その名前に
        for _, region in members:
            region.oaza = next((base for base in bases if region.oaza.startswith(base)), region.oaza)
        return
    names = {region.oaza for _, region in members}
    head = os.path.commonprefix(sorted(names))
    if len(names) >= 2 and len(head) >= 2:  # 00が無い組は、全部に共通の頭
        for _, region in members:
            region.oaza = head


def load_regions(boundary_dir, cities):
    wanted = set(cities)
    out, groups = [], {}
    fixes = {(city, wrong): right for city, wrong, right in TYPOS}
    seen, cities_seen = set(), set()
    for record, geom in iter_areas(boundary_dir):
        if record["CITY_NAME"] not in wanted:
            continue
        raw = (record["S_NAME"] or "").strip()
        key = record["CITY_NAME"], raw
        cities_seen.add(key[0])
        if key in fixes:
            seen.add(key)
            raw = fixes[key]
        region = Region(record["PREF_NAME"], record["CITY_NAME"], town_name(raw), oaza_name(raw), geom)
        out.append(region)
        code = str(record.get("KIHON1") or "").strip()
        if code and region.name:  # コードや名前の無い小地域は組にしない
            groups.setdefault((region.city, code), []).append((str(record.get("KIHON2") or "").strip(), region))
    gone = [key for key in fixes if key[0] in cities_seen and key not in seen]
    if gone:  # 境界データが直った・名前が変わった時に、訂正が黙って効かなくならないようにする
        raise ValueError(f"誤字の訂正の一覧(regions.TYPOS)の名前が境界データに無い。一覧を見直す: {gone}")
    for members in groups.values():
        _align_oaza(members)
    return out


def camp_cities(urls_yaml):
    tiers = yaml.safe_load(Path(urls_yaml).read_text(encoding="utf-8"))["filters"]["camp"]["tiers"]
    return list(dict.fromkeys(city for tier in tiers.values() for city in tier))


def grid_points(geom, step_m):
    dlat = step_m / _M_PER_DEG
    dlon = step_m / (_M_PER_DEG * math.cos(math.radians(_GRID_LAT)))
    x0, y0, x1, y1 = geom.bounds
    la = np.arange(np.ceil(y0 / dlat), np.floor(y1 / dlat) + 1) * dlat
    lo = np.arange(np.ceil(x0 / dlon), np.floor(x1 / dlon) + 1) * dlon
    if not len(la) or not len(lo):
        return np.empty(0), np.empty(0)
    lon, lat = np.meshgrid(lo, la)
    shapely.prepare(geom)
    inside = shapely.contains_xy(geom, lon.ravel(), lat.ravel())
    return lat.ravel()[inside], lon.ravel()[inside]
