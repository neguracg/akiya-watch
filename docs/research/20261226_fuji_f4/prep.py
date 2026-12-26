"""公開ファイルを、市町ごとの引きやすい形に直す（F4）。

使い方: python -X utf8 -I prep.py <作業フォルダ>
  作業フォルダ/abr/   mt_parcel_city*.csv.zip・mt_parcel_pos_city*.csv.zip（collect.py の出力）
  作業フォルダ/isj/   街区レベル位置参照情報 14000・19000・22000-24.0a.zip
出力 作業フォルダ/prep/<市町コード>.pkl:
  names {(大字の正規形, 丁目): [(町字ID, 住居表示フラグ, 元の名)]}, ids {町字ID: 地番IDの集合},
  pos {(町字ID, 地番ID): [(緯度, 経度, 縮尺, 法務省の字コード)]}, isj {(大字の正規形, 丁目, 本番): [(緯度, 経度, 住居表示, 小字)]}
"""
import csv
import io
import pickle
import re
import sys
import unicodedata
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

KAN = {c: i for i, c in enumerate("〇一二三四五六七八九")}


def num(s):
    """「十二」「12」「１２」→ 12。"""
    s = unicodedata.normalize("NFKC", s)
    if s.isdigit():
        return int(s)
    a, ten, b = s.rpartition("十")
    return ((KAN[a] if a else 1) * 10 if ten else 0) + (KAN[b] if b else 0)


def norm(s):
    """大字名の表記ゆれをそろえる（照合の時だけ使う。設計 §4 と同じ範囲＋旧字の﨑）。"""
    s = re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or ""))
    s = re.sub(r"^大字", "", s)
    return s.translate(str.maketrans("ヶガが竃﨑", "ケケケ竈崎"))


def split_chome(name):
    """「今泉八丁目」→ (今泉, 8)。丁目が無ければ 0。"""
    name = norm(name)
    m = re.search(r"([二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九]|\d+)丁目$", name)   # 「与一三丁目」は 与一＋三
    return (name[:m.start()], num(m[1])) if m else (name, 0)


def reader(path, enc):
    with zipfile.ZipFile(path) as z:
        n = [x for x in z.namelist() if x.endswith(".csv")][0]
        yield from csv.reader(io.TextIOWrapper(z.open(n), encoding=enc, newline=""))


def city(args):
    work, code = args
    names, ids, pos = {}, defaultdict(set), defaultdict(list)
    it = reader(work / f"abr/mt_parcel_city{code}.csv.zip", "utf-8-sig")
    h = {c: i for i, c in enumerate(next(it))}
    m, p, o, c, f, a, w = (h[x] for x in ("machiaza_id", "prc_id", "oaza_cho", "chome", "rsdt_addr_flg", "city", "ward"))
    place = ""
    for r in it:
        ids[r[m]].add(r[p])
        if r[m] not in names:
            names[r[m]] = (*split_chome(r[o] + r[c]), int(r[f] or 0), r[o] + r[c])
            place = r[a] + r[w]
    q = work / f"abr/mt_parcel_pos_city{code}.csv.zip"
    if q.exists():
        it = reader(q, "utf-8-sig")
        h = {c: i for i, c in enumerate(next(it))}
        for r in it:
            pos[(r[h["machiaza_id"]], r[h["prc_id"]])].append(
                (float(r[h["rep_lat"]]), float(r[h["rep_lon"]]), r[h["rep_scale"]], r[h["moj_map_oaza_code"]] + r[h["moj_map_chome_code"]] + r[h["moj_map_koaza_code"]]))
    byname = defaultdict(list)
    for mid, (oaza, ch, flg, raw) in names.items():
        byname[(oaza, ch)].append((mid, flg, raw))
    return code, place, dict(byname), dict(ids), dict(pos)


if __name__ == "__main__":
    work = Path(sys.argv[1])
    out = work / "prep"
    out.mkdir(exist_ok=True)
    codes = [re.search(r"city(\d+)", p.name)[1] for p in sorted((work / "abr").glob("mt_parcel_city*.csv.zip"))]
    isj = defaultdict(lambda: defaultdict(list))
    for pref in ("14", "19", "22"):
        it = reader(work / f"isj/{pref}000-24.0a.zip", "cp932")
        h = {c: i for i, c in enumerate(next(it))}
        g = [h[x] for x in ("市区町村名", "大字・丁目名", "小字・通称名", "街区符号・地番", "緯度", "経度", "住居表示フラグ", "更新後履歴フラグ")]
        for r in it:
            c, o, k, n, la, lo, f, hist = (r[i] for i in g)
            if hist == "3":        # 削除
                continue
            isj[re.sub(r"^.+?郡", "", c)][(*split_chome(o), n)].append((float(la), float(lo), int(f), k))
    with ProcessPoolExecutor(6) as ex:
        for code, place, names, ids, pos in ex.map(city, [(work, c) for c in codes]):
            place = re.sub(r"^.+?郡", "", place)
            with open(out / f"{code}.pkl", "wb") as f:
                pickle.dump({"code": code, "place": place, "names": names, "ids": ids, "pos": pos, "isj": dict(isj.get(place, {}))}, f, 5)
            print(code, place, "町字", len(names), "座標", len(pos), "街区レベル", sum(map(len, isj.get(place, {}).values())))
