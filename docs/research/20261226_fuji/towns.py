"""e-Stat 小地域の境界と、キャンプ場土地の市町（urls.yaml の filters.camp.tiers）。"""
import re
import unicodedata

import numpy as np
import shapefile
import shapely
from shapely.geometry import shape

from fujilib import FUJIMAP, REPO


def camp_towns():
    text = (REPO / "urls.yaml").read_text(encoding="utf-8")
    block = text[text.index("    tiers:"):text.index("  # ---- 賃貸タブ")]
    block = re.sub(r"#.*", "", block)
    out = [t.strip() for g in re.findall(r"\[([^\]]*)\]", block) for t in g.split(",") if t.strip()]
    assert len(out) == 45, len(out)
    return out


def norm_oaza(s):
    """旧 oaza_scores.normalize_oaza と同じ決まり（写し）。"""
    s = s or ""
    if s.startswith("大字"):
        s = s[2:]
    s = re.sub(r"[一二三四五六七八九十〇0-9０-９]+丁目$", "", s)
    s = re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))
    return re.sub(r"\([^()]*\)$", "", s)


def areas(only=None):
    """[{pref, city, name(元の名), oaza(正規化), geom}]。水面調査区(8154)は除く。"""
    only = set(only) if only else None
    out = []
    for code in ("14", "19", "22"):
        sf = shapefile.Reader(str(FUJIMAP / f"data/boundary/estat_{code}.zip"), encoding="cp932")
        for sr in sf.iterShapeRecords():
            d = sr.record.as_dict()
            if d["HCODE"] != 8101 or (only and d["CITY_NAME"] not in only):
                continue
            g = shape(sr.shape.__geo_interface__)
            out.append({"pref": d["PREF_NAME"], "city": d["CITY_NAME"], "name": (d["S_NAME"] or "").strip(),
                        "oaza": norm_oaza((d["S_NAME"] or "").strip()), "area": d["AREA"],
                        "geom": g if g.is_valid else g.buffer(0)})
    return out


def inside(geom, step_m, lat0=None):
    """範囲の中の、step_m 間隔の格子点 (lat, lon)。格子は全体で共通（隣の範囲と重ならない）。"""
    dlat = step_m / 111320.0
    dlon = step_m / (111320.0 * np.cos(np.radians(35.085)))
    x0, y0, x1, y1 = geom.bounds
    la = np.arange(np.ceil(y0 / dlat), np.floor(y1 / dlat) + 1) * dlat
    lo = np.arange(np.ceil(x0 / dlon), np.floor(x1 / dlon) + 1) * dlon
    if not len(la) or not len(lo):
        return np.empty(0), np.empty(0)
    LO, LA = np.meshgrid(lo, la)
    shapely.prepare(geom)
    m = shapely.contains_xy(geom, LO.ravel(), LA.ravel())
    return LA.ravel()[m], LO.ravel()[m]
