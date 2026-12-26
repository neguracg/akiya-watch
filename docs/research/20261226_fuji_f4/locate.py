"""座標が1つに決まった行について、(1)大字の境界の中か (2)敷地の広がりの中で点数がどれだけ動くか を測る（F4）。

使い方: python -X utf8 -I locate.py <作業フォルダ>   （先に match.py と duplicate.py）
敷地の形は公開ファイルに無いので、掲載の面積Aから半径を決めた円で代える。
  √A×2.24 … validate_point.py で、代表点から筆の一番遠い角までの距離が、9割の筆で収まった倍率
点数は検証（docs/research/20261226_fuji/engine.py）の式。3,000m未満を0にする決まりは入れない（外部RV D1で直すため）。
"""
import collections
import json
import math
import sys
from pathlib import Path

import numpy as np
import shapely

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "20261226_fuji")]
import engine as E                                                            # noqa: E402
import towns                                                                  # noqa: E402
from fujilib import load                                                      # noqa: E402
from match import dist                                                        # noqa: E402
from prep import split_chome                                                  # noqa: E402

K90 = 2.24
MID = ((2000, 10), (10000, 20), (200000, 30))                                 # 設計 F1 の刻み


def disk(lat, lon, r):
    """中心と、半径rの円の中の格子点（間隔は r/6、最小2m・最大10m）。"""
    st = min(max(r / 6, 2.0), 10.0)
    g = np.arange(-math.ceil(r / st), math.ceil(r / st) + 1) * st
    y, x = np.meshgrid(g, g)
    k = np.hypot(x, y) <= r
    return lat + np.r_[0, y[k]] / 110940, lon + np.r_[0, x[k]] / (111320 * math.cos(math.radians(lat)))


if __name__ == "__main__":
    work = Path(sys.argv[1])
    res = json.loads((work / "match.json").read_text(encoding="utf-8"))
    hit = [r for r in res if r["class"] == "座標が1つ"]
    recs = towns.areas(towns.camp_towns())
    dem = load()
    for r in hit:
        la, lo, sc = r["pts"][0]
        p = shapely.Point(lo, la)
        inside = [(x["city"], *split_chome(x["name"])) for x in recs if x["geom"].covers(p)]
        r["inside"] = bool(inside) and inside[0][0] == r["machi"] and inside[0][1].startswith(r["oaza"])
        r["where"] = "".join(map(str, inside[0])) if inside else "(なし)"
        r["scale"] = sc
        q = [dist((la, lo), x) for x in r["isj"] if not x[2]]
        r["isj_near"] = min(q) if q else None
        for tag, rad in (("s30", 30), ("s100", 100), ("sA", K90 * math.sqrt(r["area"]) if r["area"] else None)):
            if rad is None:
                r[tag] = None
                continue
            a, b = disk(la, lo, min(rad, 400))
            s = E.run(dem, a, b, sched=MID)[0]
            r[tag] = [float(s[0]), float(s.min()), float(s.max())]
            if tag == "sA":
                r["rad"] = rad
    (work / "locate.json").write_text(json.dumps(hit, ensure_ascii=False), encoding="utf-8")
    print("行", len(hit), "縮尺の欄", collections.Counter(r["scale"] for r in hit))
    print("e-Stat の同じ大字の中", sum(r["inside"] for r in hit), "外", [(r["machi"] + r["oaza"], r["where"]) for r in hit if not r["inside"]])
    q = [r["isj_near"] for r in hit if r["isj_near"] is not None]
    print("街区レベルの本番の点がある", len(q), "距離 中央/最大", round(float(np.median(q))), round(max(q)), "300m超", sum(x > 300 for x in q))
    w = lambda r, t: r[t][2] - r[t][1]
    print("点数の幅（最大−最小）が5点以内 / 10点以内 / 20点超")
    for t, n in (("s30", "半径30m"), ("s100", "半径100m"), ("sA", "掲載面積からの半径")):
        d = np.array([w(r, t) for r in hit if r[t]])
        print(f"  {n}: {(d <= 5).sum()} / {(d <= 10).sum()} / {(d > 20).sum()} （{len(d)}行。幅の中央 {np.median(d):.1f}・最大 {d.max():.0f}）")
    side = dict(json.loads((work / "side.json").read_text(encoding="utf-8")))   # duplicate.py の出力（前後5番の地番までの距離）
    key = lambda r: r["machi"] + r["oaza"] + str(r["chome"] or "") + " " + "-".join(str(x) for x in r["lot"] if x)
    sure = [r for r in hit if r["inside"] and r["scale"] and (side[key(r)] or 999) <= 100]
    print("確かさの条件（大字の中・縮尺あり・前後5番の地番が100m以内）を全部満たす行", len(sure), "満たさない", [key(r) for r in hit if r not in sure])
    one = [r for r in sure if r["sA"] and not r["more"]]
    print("  うち1筆だけ・面積あり", len(one), "（半径 中央/最大", round(np.median([r["rad"] for r in one])), round(max(r["rad"] for r in one)), "m） 複数筆・一部・付近・面積なし", len(sure) - len(one))
    for k, name in ((K90, "9割"), (3.07, "95%"), (5.25, "99%")):
        d = []
        for r in one:
            la, lo, _ = r["pts"][0]
            s = E.run(dem, *disk(la, lo, k * math.sqrt(r["area"])), sched=MID)[0]
            d.append(s.max() - s.min())
        d = np.array(d)
        print(f"  半径 {k}×√面積（{name}の筆が収まる）: 幅3点以内 {(d <= 3).sum()} / 5点以内 {(d <= 5).sum()} / 10点以内 {(d <= 10).sum()} / 10点超 {(d > 10).sum()}")
    print("中心の点数", collections.Counter("0" if r["s30"][0] < .5 else "1-29" if r["s30"][0] < 30 else "30-59" if r["s30"][0] < 60 else "60以上" for r in sure))
