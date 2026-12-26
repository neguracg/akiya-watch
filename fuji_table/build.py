"""表を1回作る実行入口。契約 T5・T6。

# @owns 富士山可視度の表の作成手順と書き出し

    python -m fuji_table.build --fujimap <31_fujimap> --work <作業フォルダ> --out <表のパス> [--workers N]

作業フォルダには、標高の1枚(約430MB)と、点ごとの値(points.npz・points_regions.json。確かめ用)を置く。
"""
import argparse
import json
import multiprocessing
import os
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from fuji_table import viewscore
from fuji_table.regions import camp_cities, grid_points, load_regions
from fuji_table.rows import TownPoints, table_rows
from fuji_table.terrain import LAND, MISSING, SHORE_M, DemTerrain

VERSION = 1
GRID_M, FINE_GRID_M = 50, 12.5
MAX_WORKERS = 10
URLS_YAML = Path(__file__).resolve().parents[1] / "urls.yaml"
# 出典のURLは、取得に使った 31_fujimap のコード(analyze/fetch_dem.py・oaza_scores.py)の記載
GSI_URL = "https://maps.gsi.go.jp/development/ichiran.html"
ESTAT_URL = ("https://www.e-stat.go.jp/gis/statmap-search/data?dlserveyId=A002005212020"
             "&code={code}&coordSys=1&format=shape&downloadType=5&datum=2011")

_terrain = None  # 子プロセスが使う地形


def _init(terrain):
    global _terrain
    _terrain = terrain


def _town(terrain, region):
    """1小地域の全点の値を確定する。戻りは (TownPoints, 点ごとの記録)。"""
    for grid_m in (GRID_M, FINE_GRID_M):
        lat, lon = grid_points(region.geom, grid_m)
        result, sided = viewscore.settle_sided(terrain, lat, lon)
        if (result.state != viewscore.AT_SEA).any():
            break  # 評価した点か未評価の点がある。無ければ細かい格子で取り直す
    ok = result.state == viewscore.OK
    town = TownPoints(region.city, region.name, region.oaza, grid_m,
                      result.score[ok].tolist(), result.top[ok].tolist(),
                      int((result.state == viewscore.UNKNOWN).sum()))
    return town, {"lat": lat, "lon": lon, "score": result.score, "state": result.state,
                  "top": result.top, "sided": sided, "grid_m": grid_m}


def _task(job):
    index, region = job
    return index, _town(_terrain, region)


def _run(terrain, regions, workers, report=None):
    """全小地域を計算して、regions の順の [(TownPoints, 点ごとの記録)] を返す。"""
    out, done, started = [None] * len(regions), 0, time.time()

    def store(index, value):
        nonlocal done
        out[index] = value
        done += 1
        if report and (done % 200 == 0 or done == len(regions)):
            count = sum(len(v[1]["lat"]) for v in out if v)
            report(f"  {done}/{len(regions)} 小地域 {count} 点 {time.time() - started:.0f}秒")

    workers = min(int(workers), MAX_WORKERS, len(regions))
    if workers <= 1:
        for index, region in enumerate(regions):
            store(index, _town(terrain, region))
        return out
    # 行列の計算は使わないので、子の BLAS は1本にする(子1本の確保が約550MB→約60MB)
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    # 広い小地域から配る(最後に1本だけが長く残らないように)
    jobs = sorted(enumerate(regions), key=lambda job: -job[1].geom.area)
    with multiprocessing.Pool(workers, initializer=_init, initargs=(terrain,)) as pool:
        for index, value in pool.imap_unordered(_task, jobs):
            store(index, value)
    return out


def collect(terrain, regions, workers=1):
    return [town for town, _ in _run(terrain, regions, workers)]


def write_table(path, rows, meta):
    head = {"version": VERSION, "generated": meta["generated"], "grid_m": GRID_M,
            "method": meta["method"], "sources": meta["sources"]}
    dump = lambda value: json.dumps(value, ensure_ascii=False, allow_nan=False)
    # 書ける形かを先に全部確かめてから、一時ファイルへ書いて差し替える
    text = dump(head)[:-1] + ',\n"rows": [\n' + ",\n".join(dump(row) for row in rows) + "\n]}\n"
    path = Path(path)
    temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        temp.write_text(text, encoding="utf-8", newline="\n")
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def table_meta(terrain):
    day = lambda stamp: datetime.fromtimestamp(stamp).date().isoformat()
    sources = [{"name": "国土地理院 標高タイル(DEM10B)", "url": GSI_URL, "date": day(terrain.meta["dem_mtime"])}]
    for code, pref in (("14", "神奈川県"), ("19", "山梨県"), ("22", "静岡県")):
        sources.append({"name": f"e-Stat 国勢調査2020 小地域境界({pref})", "url": ESTAT_URL.format(code=code),
                        "date": day(terrain.meta["boundary_mtime"])})
    method = {"peak": list(viewscore.PEAK), "radius_m": viewscore.R, "refraction_k": viewscore.K,
              "eye_m": viewscore.EYE, "rise_m": viewscore.RISE, "core_m": viewscore.CORE, "top_m": viewscore.TOP,
              "steps_m": [list(step) for step in viewscore.STEPS], "side_m": list(viewscore.SIDES),
              "grid_m": GRID_M, "fine_grid_m": FINE_GRID_M, "shore_hole_below_m": SHORE_M}
    return {"generated": datetime.now().astimezone().isoformat(timespec="seconds"),
            "method": method, "sources": sources}


class _Only:
    """欠損のうち1つの理由(0=用意の無い範囲, 1=陸の穴)だけを欠損にした地形。理由の見分けに使う。"""

    def __init__(self, dem, reason):
        self.dem, self.reason = dem, reason

    def sample(self, lat, lon):
        z, kind = self.dem.sample(lat, lon)
        other = (kind == MISSING) & ~self.dem.why_missing(lat, lon)[self.reason]
        return np.where(other, 0.0, z), np.where(other, LAND, kind)


def missing_reasons(dem, detail):
    """1小地域の未評価の点のうち、(用意の無い範囲に触れる点, 陸の穴に触れる点)の真偽の配列。"""
    pick = detail["state"] == viewscore.UNKNOWN
    lat, lon = detail["lat"][pick], detail["lon"][pick]
    sides = (0.0, *viewscore.SIDES) if detail["sided"] else (0.0,)
    out = []
    for reason in (0, 1):
        hit = np.zeros(len(lat), bool)
        for side in sides:
            hit |= viewscore.look(_Only(dem, reason), lat, lon, side_m=side).state == viewscore.UNKNOWN
        out.append(hit)
    return out


def _summary(dem, regions, results, report):
    total = {"OK": 0, "UNKNOWN": 0, "AT_SEA": 0}
    for _, detail in results:
        for label, value in (("OK", viewscore.OK), ("UNKNOWN", viewscore.UNKNOWN), ("AT_SEA", viewscore.AT_SEA)):
            total[label] += int((detail["state"] == value).sum())
    report(f"点: 評価 {total['OK']}・未評価 {total['UNKNOWN']}・海の上(数えない) {total['AT_SEA']}")
    report(f"左右の線まで見た小地域(正面の最大が0): {sum(d['sided'] for _, d in results)}")

    empty = [(r, t, d) for r, (t, d) in zip(regions, results) if not t.scores and not t.unknown]
    report(f"点の無い小地域(未評価1と数える): {len(empty)}")
    for region, _, detail in empty:
        why = "全部海の上" if len(detail["lat"]) else "12.5mの格子にも点が無い"
        report(f"  {region.city} {region.name or '(名前なし)'}: {why}")

    gaps = [(r, t, d) for r, (t, d) in zip(regions, results) if t.unknown]
    report(f"未評価の点を持つ小地域: {len(gaps)}")
    unexplained = 0
    for region, town, detail in gaps:
        outside, hole = missing_reasons(dem, detail)
        unexplained += int((~outside & ~hole).sum())
        report(f"  {region.city} {region.name or '(名前なし)'}: 評価 {len(town.scores)}・未評価 {town.unknown}"
               f"(用意の無い範囲 {int(outside.sum())}・陸の穴 {int(hole.sum())})")
    report(f"理由の付かない未評価の点: {unexplained}")
    report(f"陸の穴の画素: {dem.meta['holes']}(ほかに、海とした海岸の低い穴 {dem.meta['shore_hole_pixels']})")


def _save_points(work, regions, results):
    """点ごとの値を作業フォルダへ(表の12項目からは分からない事の確かめ用)。"""
    sizes = [len(d["lat"]) for _, d in results]
    cat = lambda key: np.concatenate([d[key] for _, d in results]) if results else np.empty(0)
    np.savez(Path(work) / "points.npz", region=np.repeat(np.arange(len(results)), sizes),
             lat=cat("lat"), lon=cat("lon"), score=cat("score"), state=cat("state"), top=cat("top"))
    listing = [{"city": r.city, "name": r.name, "oaza": r.oaza, "grid_m": d["grid_m"], "sided": d["sided"]}
               for r, (_, d) in zip(regions, results)]
    (Path(work) / "points_regions.json").write_text(json.dumps(listing, ensure_ascii=False), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m fuji_table.build", description="富士山可視度の表を作る")
    parser.add_argument("--fujimap", required=True, help="31_fujimap のフォルダ(読むだけ)")
    parser.add_argument("--work", required=True, help="作業フォルダ(標高の1枚を置く)")
    parser.add_argument("--out", required=True, help="表(JSON)の書き先")
    parser.add_argument("--workers", type=int, default=min(6, os.cpu_count() or 1), help="並列の数(上限10)")
    args = parser.parse_args(argv)
    report = lambda line: print(line, flush=True)
    started = time.time()

    dem = DemTerrain.open(args.fujimap, args.work)
    report(f"標高の用意 {time.time() - started:.0f}秒")
    regions = load_regions(Path(args.fujimap) / "data" / "boundary", camp_cities(URLS_YAML))
    report(f"小地域 {len(regions)}・市町 {len({r.city for r in regions})}・並列 {args.workers}")
    results = _run(dem, regions, args.workers, report)
    rows = table_rows([town for town, _ in results])
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    write_table(args.out, rows, table_meta(dem))
    _save_points(args.work, regions, results)
    _summary(dem, regions, results, report)
    report(f"表: {len(rows)} 行・{Path(args.out).stat().st_size} バイト → {args.out}")
    report(f"所要 {time.time() - started:.0f}秒")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
