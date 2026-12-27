"""番地の周りの点数の表を作る実行入口。契約: docs/tasks/20261227_fuji_f5_contract.md の B(表の形は L3)。

# @owns 番地の周りの点数の表の作成手順と書き出し

    python -m fuji_table.lots --fujimap <31_fujimap> --parcels <番地の資料> --isj <街区の資料> \
        --work <作業フォルダ> --out <出力フォルダ> [--workers N] [--cities 市町,…]

点数は F1 の viewscore(look・points・settle)で出す。20m格子は全部の番地で共通なので、点の値は市町ごとに
1回だけ計算して、円どうしで使い回す。
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import os
import re
import time
import zipfile
from collections import Counter, defaultdict
from collections.abc import Mapping
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import lru_cache, partial
from pathlib import Path

import numpy as np
import shapely

import fujiplace
from fuji_table import build, regions as region_names, terrain as terrain_reader, viewscore
from fuji_table.regions import PREF_CODES, camp_cities, grid_step, load_regions, town_name
from fuji_table.terrain import DemTerrain

VERSION = 1
RADII = (50, 100, 200)
GRID_M = 20
NEAR_NUMBERS, NEAR_M = 5, 100.0   # 本番の差が1〜5の別の番地が100m以内にある
DEFAULT_WORKERS, MAX_WORKERS = 6, 10
ABR_URL = "https://dataset.address-br.digital.go.jp/"
ISJ_URL = "https://nlftp.mlit.go.jp/isj/agreement.html"

# 格子は F1 の grid_points と同じ(緯度・経度の0からの整数倍)。点は (緯度の番号, 経度の番号) で1つに決まる
_DLAT, _DLON = grid_step(GRID_M)
_ROW = 10_000_000          # 格子の番号 = 緯度の番号 * _ROW + 経度の番号
_CIRCLES = 500             # 一度に広げる円の数(親の作業メモリを抑える)
_JOB = 1000                # 子に一度に渡す点の数

_CHOME = re.compile(r"(\d+)丁目(?:\([^()]*\))*$")
_NUMBER = re.compile(r"\d+(-\d+){0,2}")           # 所在地から読める番地の形
_TABLE_FILE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{12}\.tsv\.gz")


@dataclass(slots=True)
class Parcel:
    oaza: str
    chome: int
    number: str
    lat: float | None
    lon: float | None
    scale: str
    rsdt: bool
    block: bool
    count: int


def _fold(name):
    """照合の時だけの形。表記ゆれ(竈／竃、ヶ／ケ／ガ／が)の規則は F2 の fujiplace の物を呼ぶ(写さない)。"""
    return fujiplace.fold(town_name(name))


# ---------------------------------------------------------------- 入力の資料

@contextmanager
def _table(path, encoding):
    """ZIP の中の CSV を (列名→位置, 行) で読む。"""
    with zipfile.ZipFile(path) as z:
        member = next(n for n in z.namelist() if n.endswith(".csv"))
        with io.TextIOWrapper(z.open(member), encoding=encoding, newline="") as text:
            rows = csv.reader(text)
            yield {column: i for i, column in enumerate(next(rows))}, rows


def _city_name(city, ward=""):
    return re.sub(r"^.+?郡(?=.+[町村]$)", "", city + ward)


def _city_files(folder):
    """{市町: (番地の一覧, 代表点)}。どの市町のファイルかは、1行目の市町・区の名前で決める。"""
    out = {}
    for listing in sorted(Path(folder).glob("mt_parcel_city*.csv.zip")):
        with _table(listing, "utf-8-sig") as (h, rows):
            first = next(rows, None)
        if first is None:
            continue
        city = _city_name(first[h["city"]], first[h["ward"]])
        if city in out:
            raise ValueError(f"同じ市町の番地の一覧が2つある: {city}")
        out[city] = (listing, listing.with_name(listing.name.replace("mt_parcel_city", "mt_parcel_pos_city")))
    return out


def _positions(path):
    """{(町字ID, 地番ID): [(緯度, 経度, 縮尺)]}。代表点の無い市町(ファイルが無い)は空。"""
    out = defaultdict(list)
    if path.exists():
        with _table(path, "utf-8-sig") as (h, rows):
            town, lot, lat, lon, scale = (h[c] for c in ("machiaza_id", "prc_id", "rep_lat", "rep_lon", "rep_scale"))
            for r in rows:
                if r[lat] and r[lon]:
                    out[r[town], r[lot]].append((float(r[lat]), float(r[lon]), r[scale].strip()))
    return out


@lru_cache(maxsize=1)
def _blocks(isj_folder):
    """{(市町, 大字・丁目): {住居表示の街区の番号}}。"""
    out = defaultdict(set)
    for code in PREF_CODES:
        with _table(Path(isj_folder) / f"{code}000-24.0a.zip", "cp932") as (h, rows):
            city, town, number, flag = (h[c] for c in ("市区町村名", "大字・丁目名", "街区符号・地番", "住居表示フラグ"))
            for r in rows:
                if r[flag] == "1" and r[number].isdecimal():
                    out[_city_name(r[city]), _fold(r[town])].add(int(r[number]))
    return out


def parcels(folder, isj_folder, city):
    files = _city_files(folder).get(city)
    if files is None:
        raise FileNotFoundError(f"番地の一覧が無い市町: {city}")
    listing, located = files
    positions, blocks = _positions(located), _blocks(str(isj_folder))
    found = {}   # (大字, 丁目, 番地) -> [住居表示, 街区あり, {(緯度, 経度)}, {縮尺}]
    with _table(listing, "utf-8-sig") as (h, rows):
        town, lot, name, ward, oaza_at, chome_at, rsdt = (h[c] for c in (
            "machiaza_id", "prc_id", "city", "ward", "oaza_cho", "chome", "rsdt_addr_flg"))
        numbers = [h[c] for c in ("prc_num1", "prc_num2", "prc_num3")]
        for r in rows:
            if _city_name(r[name], r[ward]) != city:
                continue
            chome = 0
            if r[chome_at]:
                matched = _CHOME.search(town_name(r[chome_at]))
                if not matched:   # 黙って「丁目なし」に混ぜると、別の番地と取り違える
                    raise ValueError(f"丁目の書き方が想定と違う: {city} {r[chome_at]!r}")
                chome = int(matched[1])
            parts = [r[i].strip() for i in numbers]
            while parts and not parts[-1]:
                parts.pop()
            number = "-".join(str(int(p)) if p.isdecimal() else p for p in parts)
            entry = found.setdefault((town_name(r[oaza_at]), chome, number), [False, False, set(), set()])
            if r[rsdt] == "1":
                entry[0] = True
            # 街区の印は rsdt を見ない(裁定B-ハ): 住居表示の町でも rsdt が町ごと0の所がある
            if parts and parts[0].isdecimal():
                entry[1] |= int(parts[0]) in blocks.get((city, _fold(r[oaza_at] + r[chome_at])), ())
            for lat, lon, scale in positions.get((r[town], r[lot]), ()):
                entry[2].add((lat, lon))
                entry[3].add(scale)
    out = []
    for (oaza, chome, number), (is_rsdt, block, spots, scales) in found.items():
        lat, lon = min(spots) if spots else (None, None)
        scale = "" if not scales or "" in scales else min(scales)
        out.append(Parcel(oaza, chome, number, lat, lon, scale, is_rsdt, block, len(spots)))
    return out


# ---------------------------------------------------------------- 載せる番地と丁目の一覧

def _main_number(number):
    head = number.split("-")[0]
    return int(head) if head.isdecimal() else None


def _neighbour_finder(parcels):
    """同じ大字・同じ丁目に、本番の差が1〜5の番地の代表点が100m以内にあるかを調べる関数。

    相手は、代表点が1つに決まっている番地なら、ほかの条件は問わない。
    """
    east = viewscore.R * _DLAT / _DLON   # 経度1ラジアンの長さ(格子の基準の緯度で)
    cell = NEAR_M * 1.1   # 東西の縮尺のずれ(1%未満)があっても、隣の升までで足りる大きさ
    cell_of = lambda p: (int(math.radians(p.lon) * east // cell), int(math.radians(p.lat) * viewscore.R // cell))
    cells = defaultdict(list)
    for p in parcels:
        n = _main_number(p.number)
        if p.count == 1 and n is not None:
            cells[(_fold(p.oaza), p.chome, n, *cell_of(p))].append((p.lat, p.lon))

    def found(p):
        n = _main_number(p.number)
        if n is None:
            return False
        oaza, (x, y) = _fold(p.oaza), cell_of(p)
        width = viewscore.R * math.cos(math.radians(p.lat))
        for gap in range(1, NEAR_NUMBERS + 1):
            for other in (n - gap, n + gap):
                for gx in (x - 1, x, x + 1):
                    for gy in (y - 1, y, y + 1):
                        for lat, lon in cells.get((oaza, p.chome, other, gx, gy), ()):
                            if math.hypot(math.radians(lon - p.lon) * width,
                                          math.radians(lat - p.lat) * viewscore.R) <= NEAR_M:
                                return True
        return False

    return found


def _screen(parcels, regions):
    """(載せる番地, 条件ごとに落とした数)。落とす数は、最初に当たった条件に数える。"""
    dropped = Counter()
    towns = defaultdict(list)    # 大字 -> [(Region, 丁目)]
    for region in regions:
        if region.oaza:
            matched = _CHOME.search(region.name)
            towns[_fold(region.oaza)].append((region, int(matched[1]) if matched else 0))
    candidates = defaultdict(list)
    for i, p in enumerate(parcels):
        if p.count != 1:
            dropped["座標が2つ以上" if p.count else "座標が無い"] += 1
        elif not p.scale:
            dropped["縮尺が空"] += 1
        else:
            candidates[_fold(p.oaza)].append(i)
    inside = {}   # 番地の位置 -> Region の大字の文字
    for oaza, at in candidates.items():
        lat = np.array([parcels[i].lat for i in at])
        lon = np.array([parcels[i].lon for i in at])
        chome = np.array([parcels[i].chome for i in at])
        for region, number in towns.get(oaza, ()):
            shapely.prepare(region.geom)
            hit = shapely.contains_xy(region.geom, lon, lat) & ((chome == 0) | (chome == number))
            for k in np.flatnonzero(hit):
                inside.setdefault(at[k], region.oaza)
        dropped["同じ大字・丁目の境界の外"] += sum(i not in inside for i in at)
    near = _neighbour_finder(parcels)
    kept = []
    for i in sorted(inside):
        if near(parcels[i]):
            kept.append(replace(parcels[i], oaza=inside[i]))
        else:
            dropped["前後5番の番地が100m以内に無い"] += 1
    # 表記ゆれの2つの大字が同じ名前になって番地が重なる物は、どちらか決められないので両方載せない
    seen = Counter((p.oaza, p.chome, p.number) for p in kept)
    unique = [p for p in kept if seen[p.oaza, p.chome, p.number] == 1]
    dropped["同じ番地が2件"] += len(kept) - len(unique)
    return unique, dropped


def eligible(parcels, regions):
    return _screen(parcels, regions)[0]


def chome_lists(parcels, regions):
    """1つの市町の (chomes, guess)。どちらも {大字: [丁目の数…]}。"""
    spelled = {}   # 照合の形 -> 表の大字の名前(境界データの文字を先に)
    known, boundary, listed, mains = (defaultdict(set) for _ in range(4))
    for region in regions:
        if not region.oaza:
            continue
        key = _fold(region.oaza)
        spelled.setdefault(key, region.oaza)
        matched = _CHOME.search(region.name)
        if matched:
            number, base = int(matched[1]), region.name[:matched.start()]
            known[key].add(number)
            if _fold(base) == key:
                boundary[key].add(number)
            else:   # 大字より細かい名前の丁目。読み方が2通りあるかを見る方(chomes)にだけ両方の名前で入れる
                spelled.setdefault(_fold(base), base)
                known[_fold(base)].add(number)
    for p in parcels:
        if not p.oaza:
            continue
        key = _fold(p.oaza)
        spelled.setdefault(key, p.oaza)
        if p.chome:
            known[key].add(p.chome)
            listed[key].add(p.chome)
        elif (number := _main_number(p.number)) is not None:
            mains[key].add(number)
    chomes = {spelled[key]: sorted(numbers) for key, numbers in known.items()}
    guess = {}
    for key, numbers in boundary.items():
        ok = sorted(n for n in (numbers & listed.get(key, set())) - mains.get(key, set()) if 1 <= n <= 99)
        if ok:
            guess[spelled[key]] = ok
    return chomes, guess


# ---------------------------------------------------------------- 円の中の点数の範囲

def _stencil():
    """円の中心に一番近い格子点からの (緯度の番号の差, 経度の番号の差)。半径200mの円を余裕を持って覆う。"""
    reach = max(RADII) // GRID_M + 3
    di, dj = np.meshgrid(np.arange(-reach, reach + 1), np.arange(-reach, reach + 1), indexing="ij")
    keep = np.hypot(di, dj) * GRID_M <= max(RADII) + 2 * GRID_M
    return di[keep], dj[keep]


_STENCIL = _stencil()


def _around(lat, lon):
    """代表点(n個)の周りの格子点: (格子の番号 n×k, 代表点からの距離m n×k)。"""
    di, dj = _STENCIL
    i = np.round(lat / _DLAT).astype(np.int64)[:, None] + di
    j = np.round(lon / _DLON).astype(np.int64)[:, None] + dj
    distance, _ = viewscore.distance_bearing(lat[:, None], lon[:, None], i * _DLAT, j * _DLON)
    return i * _ROW + j, distance


def _front(terrain, lat, lon):
    """正面の線だけの (点数, 状態)。"""
    seen = viewscore.look(terrain, lat, lon)
    state = np.array(seen.state, np.int8)
    score = np.where(state == viewscore.OK, viewscore.points(seen.gain, seen.span), -1)
    return score.astype(np.int16), state


def _sided(terrain, lat, lon):
    """左右の線まで見た (点数, 状態)。正面が全部0点の点だけを渡す(settle は、渡した中の最大が0の時に左右を見る)。"""
    got = viewscore.settle(terrain, lat, lon)
    return got.score.astype(np.int16), np.array(got.state, np.int8)


def _circle(at, distance, radius, score, state):
    """1つの半径の (出せるか, 最小, 最大, 数えた点)。at・distance は 円×点。"""
    inside = distance <= radius
    kind = state[at]
    counted = inside & (kind == viewscore.OK)      # 海の上の点は数えない
    good = counted.any(1) & ~(inside & (kind == viewscore.UNKNOWN)).any(1)
    values = score[at]
    return good, np.where(counted, values, 101).min(1), np.where(counted, values, -1).max(1), counted


def _ranges(points, front, sided):
    """ranges の本体。front・sided は (lat, lon) -> (点数, 状態)。同じ点は1回ずつしか渡さない。"""
    if not len(points):
        return []
    lat, lon = np.array(points, float).T
    count = len(lat)
    batches = [slice(a, min(a + _CIRCLES, count)) for a in range(0, count, _CIRCLES)]
    parts = []
    for batch in batches:
        grid, distance = _around(lat[batch], lon[batch])
        parts.append(np.unique(grid[distance <= max(RADII)]))
        if len(parts) >= 32:
            parts = [np.unique(np.concatenate(parts))]
    ids = np.unique(np.concatenate(parts))
    row, column = np.divmod(ids, _ROW)
    # 格子点の後ろに代表点を並べる
    all_lat, all_lon = np.concatenate([row * _DLAT, lat]), np.concatenate([column * _DLON, lon])
    score, state = front(all_lat, all_lon)

    def circles(batch):
        grid, distance = _around(lat[batch], lon[batch])
        at = np.where(distance <= max(RADII), np.searchsorted(ids, grid), 0)
        own = len(ids) + np.arange(batch.start, batch.stop)
        return np.column_stack([at, own]), np.column_stack([distance, np.zeros(len(own))])

    good, low, high, zero = ({r: np.zeros(count, t) for r in RADII} for t in (bool, np.int16, np.int16, bool))
    need = np.zeros(len(all_lat), bool)
    for batch in batches:
        at, distance = circles(batch)
        for r in RADII:
            good[r][batch], low[r][batch], high[r][batch], counted = _circle(at, distance, r, score, state)
            zero[r][batch] = good[r][batch] & (high[r][batch] == 0)
            need[at[counted & zero[r][batch][:, None]]] = True
    if need.any():   # 最大が0の円だけ、その円の点に左右の線を当てる
        pick = np.flatnonzero(need)
        side_score, side_state = score.copy(), state.copy()
        side_score[pick], side_state[pick] = sided(all_lat[pick], all_lon[pick])
        for batch in batches:
            if not any(zero[r][batch].any() for r in RADII):
                continue
            at, distance = circles(batch)
            for r in RADII:
                redo = np.flatnonzero(zero[r][batch])
                if redo.size:
                    to = batch.start + redo
                    good[r][to], low[r][to], high[r][to], _ = _circle(
                        at[redo], distance[redo], r, side_score, side_state)
    best = np.full(count, -1, np.int16)
    for r in RADII:   # 大きい円の最大は、小さい円の最大より下げない
        high[r] = np.where(good[r], np.maximum(high[r], best), high[r])
        best = np.where(good[r], high[r], best)
    columns = {r: (good[r].tolist(), low[r].tolist(), high[r].tolist()) for r in RADII}
    return [{r: (columns[r][1][i], columns[r][2][i]) if columns[r][0][i] else None for r in RADII}
            for i in range(count)]


def ranges(terrain, points):
    return _ranges(points, partial(_front, terrain), partial(_sided, terrain))


# ---------------------------------------------------------------- 書き出し

def _replace(path, data):
    temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        temp.write_bytes(data)
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def _listed_files(out):
    """index.json が指すファイル(この道具の名前の形の物だけ)。読めなければ空。"""
    try:
        index = json.loads((out / "index.json").read_text(encoding="utf-8"))
        return {e["file"] for e in index["cities"].values() if _TABLE_FILE.fullmatch(e["file"])}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return set()


def write_lots(out, city_rows, chomes, guess, meta):
    files, cities = {}, {}
    for city in sorted(city_rows):
        lines = []
        for p, values in sorted(city_rows[city], key=lambda row: (row[0].oaza, row[0].chome, row[0].number)):
            if all(values[r] is None for r in RADII):
                continue
            fields = [p.oaza, str(p.chome), p.number, str(int(p.block))]
            for r in RADII:
                fields += ["", ""] if values[r] is None else [str(int(v)) for v in values[r]]
            lines.append("\t".join(fields) + "\n")
        data = gzip.compress("".join(lines).encode("utf-8"), mtime=0)
        # 名前に中身の印を入れる: 中身が変われば別の名前になり、前の index.json が指すファイルを書き換えない
        name = f"{hashlib.sha256(city.encode()).hexdigest()[:8]}-{hashlib.sha256(data).hexdigest()[:12]}.tsv.gz"
        files[name] = data
        cities[city] = {"file": name, "rows": len(lines)}
    ordered = lambda by: {c: {o: sorted(by[c][o]) for o in sorted(by[c])} for c in sorted(by)}
    index = {"version": VERSION, "generated": meta["generated"], "method": meta["method"],
             "sources": meta["sources"], "cities": cities, "chomes": ordered(chomes), "guess": ordered(guess)}
    # 書ける形かを先に全部確かめてから書く。index.json の差し替えが最後
    text = json.dumps(index, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    out = Path(out)
    old = _listed_files(out)
    out.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        _replace(out / name, data)
    _replace(out / "index.json", text)
    for name in old - set(files):
        (out / name).unlink(missing_ok=True)


# ---------------------------------------------------------------- 実行

_terrain = None   # 子プロセスが使う地形


def _init(terrain):
    global _terrain
    _terrain = terrain


def _job(task):
    kind, lat, lon = task
    return (_front if kind == "front" else _sided)(_terrain, lat, lon)


def _spread(pool, kind, lat, lon):
    """点を分けて子に配り、順につなぐ。"""
    tasks = [(kind, lat[a:a + _JOB], lon[a:a + _JOB]) for a in range(0, len(lat), _JOB)]
    results = list(pool.map(_job, tasks))
    return np.concatenate([r[0] for r in results]), np.concatenate([r[1] for r in results])


def _city(city, parcel_folder, isj_folder, regions, front, sided):
    """1つの市町の結果(途中の結果として残す形)。"""
    everything = parcels(parcel_folder, isj_folder, city)
    chomes, guess = chome_lists(everything, regions)
    kept, dropped = _screen(everything, regions)
    readable = [p for p in kept if _NUMBER.fullmatch(p.number)]
    dropped["番地が数字3段までの形でない"] += len(kept) - len(readable)
    tally = Counter()

    def counted(kind, evaluate):
        def run(lat, lon):
            tally[kind] += len(lat)
            return evaluate(lat, lon)
        return run

    values = _ranges([(p.lat, p.lon) for p in readable], counted("front", front), counted("sided", sided))
    none = {str(r): sum(v[r] is None for v in values) for r in RADII}
    rows = [[p.oaza, p.chome, p.number, int(p.block), *(v[r] for r in RADII)]
            for p, v in zip(readable, values) if any(v[r] is not None for r in RADII)]
    return {"rows": rows, "chomes": chomes, "guess": guess,
            "counts": {"番地": len(everything), "条件を満たす番地": len(readable), "書く番地": len(rows),
                       "正面の線を見た点": tally["front"], "左右の線を見た点": tally["sided"],
                       "dropped": dict(dropped), "none": none}}


def _stamp(path):
    if not path.exists():
        return f"{path.name}|無し"
    st = path.stat()
    return f"{path.name}|{st.st_size}|{st.st_mtime_ns}"


def _signature(dem_name, inputs):
    """途中の結果を使い回してよいかの印: 作る側のコード・標高と境界・その市町の入力。"""
    sign = hashlib.sha256(dem_name.encode())
    for module_file in (__file__, viewscore.__file__, region_names.__file__, terrain_reader.__file__, fujiplace.__file__):
        sign.update(Path(module_file).read_bytes())
    for path in inputs:
        sign.update(_stamp(path).encode())
    return sign.hexdigest()


def _load_part(path, signature):
    try:
        part = json.loads(gzip.decompress(path.read_bytes()))
        return part["result"] if part["signature"] == signature else None
    except (OSError, EOFError, ValueError, KeyError, TypeError):
        return None


class _SavedRows(Mapping):
    """write_lots に渡す {市町: 行}。使う時に途中の結果から1市町分ずつ読む(約100万行を一度に持たない)。"""

    def __init__(self, parts):
        self._parts = parts   # {市町: (途中の結果のパス, 印)}

    def __iter__(self):
        return iter(self._parts)

    def __len__(self):
        return len(self._parts)

    def __getitem__(self, city):
        result = _load_part(*self._parts[city])
        if result is None:   # 自分が書いた直後に読めない時は、欠けた表を作らずに止める
            raise OSError(f"途中の結果を読み直せない: {city}")
        return [(Parcel(oaza, chome, number, None, None, "", False, bool(block), 1), dict(zip(RADII, values)))
                for oaza, chome, number, block, *values in result["rows"]]


def _member_date(path):
    with zipfile.ZipFile(path) as z:
        info = next(i for i in z.infolist() if i.filename.endswith(".csv"))
    return "{:04d}-{:02d}-{:02d}".format(*info.date_time[:3])


def _isj_date(path):
    """街区レベル位置参照情報の版の日付(メタデータの日付。無ければ中のファイルの日付)。"""
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if name.endswith(".xml"):
                matched = re.search(r"<date>\s*<date>(\d{4}-\d\d-\d\d)", z.read(name).decode("utf-8", "replace"))
                if matched:
                    return matched[1]
    return _member_date(path)


def _span(dates):
    """版の日付の幅。同じ日付なら1つ。"""
    first, last = min(dates), max(dates)
    return first if first == last else f"{first}〜{last}"


def _meta(dem, files, isj_files):
    base = build.table_meta(dem)   # 標高と境界の出典・計算の定数は F1 と同じ
    method = {k: v for k, v in base["method"].items() if k not in ("grid_m", "fine_grid_m")}
    method.update(grid_m=GRID_M, radii_m=list(RADII), neighbour_numbers=NEAR_NUMBERS, neighbour_m=NEAR_M)
    listed = _span([_member_date(listing) for listing, _ in files])
    dates = [_member_date(pos) for _, pos in files if pos.exists()]
    located = _span(dates) if dates else listed
    sources = [
        {"name": "デジタル庁 アドレス・ベース・レジストリ 地番マスター", "url": ABR_URL, "date": listed},
        {"name": "デジタル庁 アドレス・ベース・レジストリ 地番マスター位置参照拡張", "url": ABR_URL, "date": located},
        {"name": "法務省 登記所備付地図データ(地番マスター位置参照拡張の元の地図)", "url": ABR_URL, "date": located},
        {"name": "国土交通省 街区レベル位置参照情報 24.0a", "url": ISJ_URL, "date": max(map(_isj_date, isj_files))},
    ]
    return {"generated": base["generated"], "method": method, "sources": sources + base["sources"]}


def _report_totals(results, report):
    total, dropped, none = Counter(), Counter(), Counter()
    for result in results.values():
        counts = result["counts"]
        total.update({k: v for k, v in counts.items() if isinstance(v, int)})
        dropped.update(counts["dropped"])
        none.update(counts["none"])
    report(f"番地 {total['番地']}・条件を満たす {total['条件を満たす番地']}・表に書いた {total['書く番地']}")
    report("条件ごとに落とした数: " + "・".join(f"{k} {v}" for k, v in dropped.most_common()))
    report("半径ごとの出せない数(条件を満たす番地の中): " + "・".join(f"{r}m {none[str(r)]}" for r in RADII))
    report(f"正面の線を見た点 {total['正面の線を見た点']}・左右の線を見た点 {total['左右の線を見た点']}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m fuji_table.lots", description="番地の周りの点数の表を作る")
    parser.add_argument("--fujimap", required=True, help="31_fujimap のフォルダ(読むだけ)")
    parser.add_argument("--parcels", required=True, help="番地の一覧と代表点のフォルダ(読むだけ)")
    parser.add_argument("--isj", required=True, help="街区レベル位置参照情報のフォルダ(読むだけ)")
    parser.add_argument("--work", required=True, help="作業フォルダ(標高の1枚と、市町ごとの途中の結果)")
    parser.add_argument("--out", required=True, help="表の書き先のフォルダ")
    parser.add_argument("--workers", type=int, default=min(DEFAULT_WORKERS, os.cpu_count() or 1),
                        help=f"並列の数(上限{MAX_WORKERS})")
    parser.add_argument("--cities", help="市町を , で区切って指定(省略は urls.yaml の対象の全部)。表はこの市町だけになる")
    args = parser.parse_args(argv)
    report = lambda line: print(line, flush=True)
    started = time.time()
    workers = max(1, min(args.workers, MAX_WORKERS))
    cities = [c for c in args.cities.split(",") if c] if args.cities else camp_cities(build.URLS_YAML)
    files = _city_files(args.parcels)
    missing = [c for c in cities if c not in files]
    if missing:
        raise FileNotFoundError(f"番地の一覧が無い市町: {','.join(missing)}")
    dem = DemTerrain.open(args.fujimap, args.work)
    report(f"標高の用意 {time.time() - started:.0f}秒")
    regions = load_regions(Path(args.fujimap) / "data" / "boundary", cities)
    by_city = defaultdict(list)
    for region in regions:
        by_city[region.city].append(region)
    missing = [c for c in cities if c not in by_city]
    if missing:
        raise ValueError(f"境界データに無い市町: {','.join(missing)}")

    parts = Path(args.work) / "lots"
    parts.mkdir(parents=True, exist_ok=True)
    isj_files = [Path(args.isj) / f"{code}000-24.0a.zip" for code in PREF_CODES]
    results, saved, pool = {}, {}, None   # results は行を除いた数と丁目の一覧
    try:
        if workers > 1:
            os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # 子の確保を抑える(build と同じ)
            pool = ProcessPoolExecutor(workers, initializer=_init, initargs=(dem,))
            front, sided = partial(_spread, pool, "front"), partial(_spread, pool, "sided")
        else:
            front, sided = partial(_front, dem), partial(_sided, dem)
        for n, city in enumerate(cities, 1):
            at = time.time()
            part = parts / f"{city}.json.gz"
            signature = _signature(dem.meta["name"], [*files[city], *isj_files])
            result = _load_part(part, signature)
            resumed = result is not None
            if not resumed:
                result = _city(city, args.parcels, args.isj, by_city[city], front, sided)
                _replace(part, gzip.compress(json.dumps(
                    {"signature": signature, "result": result}, ensure_ascii=False).encode("utf-8"), mtime=0))
            saved[city] = part, signature
            results[city] = {key: result[key] for key in ("counts", "chomes", "guess")}
            counts = result["counts"]
            report(f"  {n}/{len(cities)} {city}: 番地 {counts['番地']}・条件を満たす {counts['条件を満たす番地']}"
                   f"・点 {counts['正面の線を見た点']}・{'途中の結果を使用' if resumed else f'{time.time() - at:.0f}秒'}")
    finally:
        if pool:
            pool.shutdown(cancel_futures=True)

    write_lots(args.out, _SavedRows(saved), {c: r["chomes"] for c, r in results.items()},
               {c: r["guess"] for c, r in results.items()}, _meta(dem, [files[c] for c in cities], isj_files))
    _report_totals(results, report)
    out = Path(args.out)
    written = [out / "index.json", *(out / name for name in _listed_files(out))]
    report(f"表: {len(written)} ファイル・{sum(p.stat().st_size for p in written)} バイト → {args.out}")
    report(f"所要 {time.time() - started:.0f}秒")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
