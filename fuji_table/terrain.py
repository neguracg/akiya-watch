"""標高の口（陸・海・欠損の区別を含む）。契約 T1。

# @owns 標高の読み方と、値の無い画素が海か陸の欠損かの見分け

実物は 31_fujimap の標高タイル(z14)を読むだけで使い、作業フォルダに1枚の表(0.1m刻みの uint16)を作る。
その表は、同じ PC の複数のプロセスが mmap で共有する。
"""
import hashlib
import json
import math
import os
from pathlib import Path

import numpy as np
import shapely

from fuji_table.regions import PREF_CODES, iter_areas

LAND, SEA, MISSING = 0, 1, 2

ZOOM = 14
WORLD = 2 ** ZOOM * 256          # 全世界の画素数
_FORMAT = 2                      # 1枚の表の作り方を変えたら上げる
SHORE_M = 5.0                    # 囲む画素の最低の標高がこれ未満の穴は、海岸の低い水面とみなして海(裁定T-ル)
_SEA, _HOLE, _ABSENT = 65535, 65534, 65533   # 値でない画素の印(海・陸の穴・用意の無いタイル)
_SCALE, _OFFSET = 10.0, 500.0    # 符号 = (標高 + _OFFSET) * _SCALE
_AROUND = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]


def classify_void(void, land):
    """値の無い画素のうち、境界の外の値の無い画素と8方向でつながる物が SEA、残りが MISSING。"""
    void, land = np.asarray(void, bool), np.asarray(land, bool)
    kind = np.zeros(void.shape, np.uint8)
    kind[void] = MISSING
    kind[void & ~land] = SEA
    rows, cols = np.nonzero(void & land)
    height, width = void.shape
    while rows.size:
        near = np.zeros(rows.size, bool)
        for dr, dc in _AROUND:
            r, c = rows + dr, cols + dc
            ok = (r >= 0) & (r < height) & (c >= 0) & (c < width)
            near[ok] |= kind[r[ok], c[ok]] == SEA
        if not near.any():
            break
        kind[rows[near], cols[near]] = SEA
        rows, cols = rows[~near], cols[~near]
    return kind


def shore_holes(kind, height_at):
    """MISSING の穴(8方向でつながる一かたまり)のうち、囲む画素の最低の標高が SHORE_M 未満の物の画素 [(行, 列)]。

    height_at(行, 列) は標高m(値の無い所は None)。囲む画素に値が1つも無い穴は、欠損のまま。
    """
    height, width = kind.shape
    left = set(zip(*(axis.tolist() for axis in np.nonzero(kind == MISSING))))
    out = []
    while left:
        hole = [left.pop()]
        lowest = math.inf
        for r, c in hole:           # 見つけた画素を足しながらたどる
            for dr, dc in _AROUND:
                near = r + dr, c + dc
                if near in left:
                    left.remove(near)
                    hole.append(near)
                elif 0 <= near[0] < height and 0 <= near[1] < width and kind[near] == LAND:
                    z = height_at(*near)
                    if z is not None:
                        lowest = min(lowest, z)
        if lowest < SHORE_M:
            out.extend(hole)
    return out


def _pixel_lonlat(px, py):
    lon = px / WORLD * 360 - 180
    lat = np.degrees(np.arctan(np.sinh(math.pi * (1 - 2 * py / WORLD))))
    return lon, lat


def _scan(folder):
    """{(x, y): パス}。値のあるタイルは .txt、提供の無いタイル(海)は .404。"""
    tiles = {}
    for xdir in folder.iterdir():
        if xdir.is_dir() and xdir.name.isdigit():
            for f in xdir.iterdir():
                if f.suffix in (".txt", ".404") and f.stem.isdigit():
                    key = int(xdir.name), int(f.stem)
                    if f.suffix == ".txt" or key not in tiles:
                        tiles[key] = f
    if not tiles:
        raise FileNotFoundError(f"標高タイルが無い: {folder}")
    return tiles


def _read_tile(path):
    text = path.read_text(encoding="utf-8").replace("e", "nan").replace("\n", ",").strip(",")
    values = np.array(text.split(","), dtype=np.float64)
    if values.size != 65536:
        raise ValueError(f"標高タイルの形が違う: {path}")
    return values.reshape(256, 256)


def _land_at_void(void, boundary_dir, x0, y0):
    """値の無い画素のうち、町丁境界の中にある物。境界は3県の全部(対象の市町に限らない)。"""
    land = np.zeros(void.shape, bool)
    height, width = void.shape
    for _, geom in iter_areas(boundary_dir):
        west, south, east, north = geom.bounds
        cols = [int((lon + 180) / 360 * WORLD) - x0 * 256 for lon in (west, east)]
        rows = [int((0.5 - math.asinh(math.tan(math.radians(lat))) / (2 * math.pi)) * WORLD) - y0 * 256
                for lat in (north, south)]
        r0, r1 = max(rows[0] - 1, 0), min(rows[1] + 2, height)
        c0, c1 = max(cols[0] - 1, 0), min(cols[1] + 2, width)
        if r0 >= r1 or c0 >= c1:
            continue
        r, c = np.nonzero(void[r0:r1, c0:c1])
        if not r.size:
            continue
        r, c = r + r0, c + c0
        lon, lat = _pixel_lonlat(x0 * 256 + c + 0.5, y0 * 256 + r + 0.5)
        shapely.prepare(geom)
        inside = shapely.contains_xy(geom, lon, lat)
        land[r[inside], c[inside]] = True
    return land


def _prepare(fujimap_dir, work_dir):
    """1枚の表と、その説明(JSON)を作る。入力が同じなら作り直さない。説明のパスを返す。"""
    fujimap, work = Path(fujimap_dir), Path(work_dir)
    tiles = _scan(fujimap / "data" / "dem" / str(ZOOM))
    zips = [fujimap / "data" / "boundary" / f"estat_{code}.zip" for code in PREF_CODES]
    sign = hashlib.sha256(str(_FORMAT).encode())
    for f in [tiles[key] for key in sorted(tiles)] + zips:
        st = f.stat()
        sign.update(f"{f}|{st.st_size}|{st.st_mtime_ns}\n".encode())
    name = f"dem_{sign.hexdigest()[:16]}"
    meta_path = work / f"{name}.json"
    if meta_path.exists() and (work / f"{name}.npy").exists():
        return meta_path

    work.mkdir(parents=True, exist_ok=True)
    x0, x1 = min(k[0] for k in tiles), max(k[0] for k in tiles)
    y0, y1 = min(k[1] for k in tiles), max(k[1] for k in tiles)
    shape_ = ((y1 - y0 + 1) * 256, (x1 - x0 + 1) * 256)
    temp = work / f"{name}.{os.getpid()}.tmp.npy"
    try:
        mosaic = np.lib.format.open_memmap(temp, mode="w+", dtype=np.uint16, shape=shape_)
        void = np.zeros(shape_, bool)
        absent = []
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                at = slice((y - y0) * 256, (y - y0 + 1) * 256), slice((x - x0) * 256, (x - x0 + 1) * 256)
                f = tiles.get((x, y))
                if f is None:
                    absent.append(at)
                elif f.suffix == ".404":
                    void[at] = True
                else:
                    z = _read_tile(f)
                    bad = np.isnan(z)
                    z = np.where(bad, 0, z)
                    if z.min() <= -_OFFSET or z.max() >= _SEA / _SCALE - _OFFSET - 1:
                        raise ValueError(f"標高が想定の範囲の外: {f}")
                    mosaic[at] = np.round((z + _OFFSET) * _SCALE).astype(np.uint16)
                    void[at] = bad
        land = _land_at_void(void, fujimap / "data" / "boundary", x0, y0)
        kind = classify_void(void, land)
        in_boundary = int(np.count_nonzero(land))
        del void, land
        read = {}

        def height_at(r, c):  # 穴を囲む画素は少ないので、丸める前の値をタイルから読み直す
            key = x0 + c // 256, y0 + r // 256
            f = tiles.get(key)
            if f is None or f.suffix != ".txt":
                return None
            if key not in read:
                read[key] = _read_tile(f)
            z = read[key][r % 256, c % 256]
            return None if np.isnan(z) else float(z)

        shore = shore_holes(kind, height_at)
        for at in shore:
            kind[at] = SEA
        holes = 0
        for r in range(0, shape_[0], 1024):
            block, k = mosaic[r:r + 1024], kind[r:r + 1024]
            block[k == SEA] = _SEA
            block[k == MISSING] = _HOLE
            holes += int(np.count_nonzero(k == MISSING))
        for at in absent:  # 海にも陸の穴にもしない。範囲の外と同じ
            mosaic[at] = _ABSENT
        mosaic.flush()
        del mosaic, kind, block, k
        os.replace(temp, work / f"{name}.npy")
    finally:
        if temp.exists():
            temp.unlink()

    meta = {"name": name, "x0": x0, "y0": y0, "shape": shape_, "tiles": len(tiles),
            "void_in_boundary": in_boundary, "holes": holes, "shore_hole_pixels": len(shore),
            "dem_mtime": max(f.stat().st_mtime for f in tiles.values()),
            "boundary_mtime": max(f.stat().st_mtime for f in zips)}
    temp_meta = work / f"{name}.{os.getpid()}.tmp.json"
    temp_meta.write_text(json.dumps(meta), encoding="utf-8")
    os.replace(temp_meta, meta_path)
    return meta_path


class DemTerrain:
    """31_fujimap の標高。作るのは DemTerrain.open(fujimap_dir, work_dir)。"""

    def __init__(self, meta_path):
        self.meta_path = Path(meta_path)
        self.meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
        self._map()

    @classmethod
    def open(cls, fujimap_dir, work_dir):
        return cls(_prepare(fujimap_dir, work_dir))

    def _map(self):
        mosaic = np.load(self.meta_path.with_suffix(".npy"), mmap_mode="r")
        self._height, self._width = mosaic.shape
        self._flat = np.asarray(mosaic).reshape(-1)

    def __getstate__(self):  # 子プロセスへは場所だけを渡して開き直す
        return {"meta_path": self.meta_path, "meta": self.meta}

    def __setstate__(self, state):
        self.__dict__.update(state)
        self._map()

    def _corners(self, lat, lon):
        """(周りの4画素の符号[4,...], 重みを出す端数 fr・fc, 範囲の中か)。画素の値は画素の中央の高さ。"""
        lat, lon = np.asarray(lat, float), np.asarray(lon, float)
        col = (lon + 180) / 360 * WORLD - self.meta["x0"] * 256 - 0.5
        row = (0.5 - np.arcsinh(np.tan(np.radians(lat))) / (2 * math.pi)) * WORLD - self.meta["y0"] * 256 - 0.5
        r0, c0 = np.floor(row), np.floor(col)
        inside = (r0 >= 0) & (r0 <= self._height - 2) & (c0 >= 0) & (c0 <= self._width - 2)
        r0, c0 = np.where(inside, r0, 0), np.where(inside, c0, 0)
        fr, fc = np.where(inside, row - r0, 0), np.where(inside, col - c0, 0)
        at = r0.astype(np.int64) * self._width + c0.astype(np.int64)
        codes = [self._flat[at + step] for step in (0, 1, self._width, self._width + 1)]
        return codes, fr, fc, inside

    def sample(self, lat, lon):
        codes, fr, fc, inside = self._corners(lat, lon)
        weights = ((1 - fr) * (1 - fc), (1 - fr) * fc, fr * (1 - fc), fr * fc)
        z, missing = 0.0, ~inside
        for code, weight in zip(codes, weights):
            missing = missing | (code == _HOLE) | (code == _ABSENT)
            z = z + np.where(code == _SEA, 0.0, code / _SCALE - _OFFSET) * weight
        nearest = np.where(fr < 0.5, np.where(fc < 0.5, codes[0], codes[1]),
                           np.where(fc < 0.5, codes[2], codes[3]))
        sea = (nearest == _SEA) & ~missing
        kind = np.where(missing, MISSING, np.where(sea, SEA, LAND)).astype(np.int8)
        z = np.where(missing, np.nan, np.where(sea, 0.0, z))
        return z, kind

    def why_missing(self, lat, lon):
        """(用意の無い範囲に触れるか, 陸の穴に触れるか)。MISSING の理由の説明に使う。"""
        codes, _, _, inside = self._corners(lat, lon)
        outside, hole = ~inside, np.zeros(inside.shape, bool)
        for code in codes:
            outside = outside | (inside & (code == _ABSENT))
            hole = hole | (inside & (code == _HOLE))
        return outside, hole
