"""E・F・G. 公開したページ（reports/index.html の埋め込み）のキャンプ場土地タブの物件で測る。

引数: ページのコミット（既定 53afd87d＝2026-12-23。SUUMO を含む最後の全件の日）。12-25(48611a16) は SUUMO が取れなかった日。

所在地の生の一覧は WORK に書く（リポジトリへは件数だけ）。
"""
import collections
import json
import re
import subprocess
import sys
import unicodedata

import numpy as np

import towns
from fujilib import *

sys.path.insert(0, str(REPO))
import fujiview

REV = sys.argv[1] if len(sys.argv) > 1 else "53afd87d"
s = subprocess.run(["git", "-C", str(REPO), "show", f"{REV}:reports/index.html"], capture_output=True, check=True,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.decode("utf-8").replace("\r\n", "\n")
def emb(n):
    return json.JSONDecoder().raw_decode(s[s.index(f"\nconst {n}=") + len(n) + 8:])[0]
data, cfg = emb("DATA"), emb("CONFIG")
camp = [d for d in data if d["tab"] == "camp" or (d["tab"] == "home" and d["area"] is not None and d["area"] >= cfg["campAmin"])]  # tabstate.inTabBucket と同じ
grp = {}
for i, d in enumerate(camp):                      # listrows.buildGroups と同じ束ね方（同じ物件の行）
    k = f"{re.sub(chr(92) + 's+', '', (d['loc'] or '').replace('静岡県', '', 1))}|{d['area']}|{d['price']}" if d["loc"] else f"u{i}"
    grp.setdefault(k, d)
rows = list(grp.values())
recs = towns.areas(towns.camp_towns()); byo = collections.defaultdict(list)
for i, r in enumerate(recs): byo[(r["city"], r["oaza"])].append(i)
g = np.load(WORK / "grid50.npz"); o = np.argsort(g["id"], kind="stable"); idc = g["id"][o]; vv = g["v"][o]
at = np.searchsorted(idc, np.arange(len(recs) + 1)); val = [vv[at[i]:at[i + 1]] for i in range(len(recs))]
la_, lo_ = g["la"][o], g["lo"][o]
table = fujiview.load_table()
print("公開ページ", re.search("<title>(.*?)</title>", s).group(1), "全掲載", len(data), "キャンプ場土地の掲載", len(camp), "行（同じ物件を束ねた数）", len(rows), "収集先のタブ別", collections.Counter(d["tab"] for d in rows))

# ---------- E ----------
have = {c for c, _ in byo}; m = collections.Counter(d["machi"] or "(市町が読めない)" for d in rows)
print("E: 市町の数", len(m), "境界に無い市町", {k: v for k, v in m.items() if k not in have})
bad = collections.Counter(recs[i]["city"] for i in range(len(recs)) if np.isnan(val[i]).any())
print("E: 標高の範囲の外の点を含む市町", {c: f"{sum(np.isnan(val[i]).sum() for i in range(len(recs)) if recs[i]['city'] == c)}点/{sum(len(val[i]) for i in range(len(recs)) if recs[i]['city'] == c)}点" for c in bad})
print("E: 名前の無い小地域", collections.Counter(r["city"] for r in recs if not r["name"]))

# ---------- F ----------
NOT_AZA = re.compile(r"^(中古|土地|売|新築|の|駅|全|分譲|約|他|外|付近|周辺|内|徒歩|\d+(?:DK|LDK|K\b))")
def text(d): return unicodedata.normalize("NFKC", d["loc"] or "")
def residual(d):
    t = text(d); i = t.find(d["machi"]) if d["machi"] else -1
    return re.sub(r"^\s*(?:大字)?", "", t[i + len(d["machi"]):] if i >= 0 else t)
def hit(d):
    h = fujiview.lookup(d["loc"], d["machi"])
    if not h: return None, None, "なし"
    if h["method"] == "group":
        p = h["oaza"].split("〜")[0]
        return h, [k for k in table[d["machi"]] if k.startswith(p)], "細分の束ね"
    r = re.sub(r"\s+", "", residual(d))
    return h, [h["oaza"]], "先頭一致" if r.startswith(h["oaza"]) else "途中の一致"
NUM = re.compile(r"^(?:[一二三四五六七八九十\d]+丁目)?\d+(?:[-の]\d+)*(?=番|号|-|,|、|地|他|外|\s|$|[^\d.LDKkm万円㎡年月分室階丁])")
def level(d, h, names):
    if not d["machi"]: return "読めない"
    r = residual(d)
    if not h:
        if re.search(r"[「『]|別荘|団地|高原|タウン|ビレッジ|ランド", r): return "市町＋別荘地などの名前だけ"
        if re.match(r"\s*[一二三四五六七八九十\d]+丁目\s*\d", r) or re.match(r"[^\s\d(「]{1,12}\d+", r): return "地番・番地まで"
        if re.match(r"\s*[一二三四五六七八九十\d]+丁目|[^\s\d(「]{1,8}(?:[\s(「]|$)", r) and not re.match(r"\s*(土地|の|$)", r): return "大字・町丁まで"
        return "市町だけ"
    n = names[0] if len(names) == 1 else h["oaza"].split("〜")[0]
    r0 = re.sub(r"\s+", "", r) if not re.match(r"\s*\S*" + re.escape(n), r) else r
    i = r0.find(n); rest = r0[i + len(n):] if i >= 0 else r0
    if re.match(r"\S{0,5}駅", rest): return "名前の取り違え（駅名・別荘地名の一部）"
    if h["method"] != "group" and re.search(r"[「『][^」』]*" + re.escape(n), r) and not re.sub(r"\s+", "", r).startswith(n): return "名前の取り違え（駅名・別荘地名の一部）"
    rest = re.sub(r"^\s+(?=\d+番)", "", rest)
    rest = rest.split("「")[0]
    if NUM.match(rest): return "地番・番地まで"
    mm = re.match(r"(?:大字|字)?([^\s\d(,、「…]{1,14}?)(?=\d|[\s(,、「…]|$)", rest)
    if mm and not NOT_AZA.match(mm.group(1)) and mm.group(1).strip("."):
        return "地番・番地まで" if NUM.match(rest[mm.end():]) and not re.search("丁目$", mm.group(1)) else ("大字・町丁まで" if re.fullmatch("[一二三四五六七八九十]+丁目", mm.group(1)) else "字・小字・地区名まで")
    return "大字・町丁まで"
out = []
for d in rows:
    h, names, how = hit(d); out.append((d, h, names, how, level(d, h, names)))
with open(WORK / f"f_rows_{REV}.tsv", "w", encoding="utf-8") as f:
    for d, h, n, how, lv in sorted(out, key=lambda x: (x[4], x[3])): f.write(f"{lv}\t{how}\t{d['machi']}\t{(d['loc'] or '')[:60]!r}\t{h and h['oaza']}\n")
print("F: 位置の細かさ × 今の照合")
c = collections.Counter((lv, how) for *_, how, lv in out)
hows = ["先頭一致", "途中の一致", "細分の束ね", "なし"]; print("| 細かさ | 行 | " + " | ".join(hows) + " |")
for lv, n in collections.Counter(x[4] for x in out).most_common(): print(f"| {lv} | {n} | " + " | ".join(str(c[(lv, k)]) for k in hows) + " |")
# 同じ大字の細分があるのに、単独の行だけに決めている（範囲の取りこぼし）
def wide(d, h, names):
    """所在地の文字と矛盾しない小地域の全部（大字の行＋それで始まる細分の行）。"""
    if len(names) > 1: return names
    n = names[0]; r = re.sub(r"\s+", "", residual(d)); r = r[r.find(n) + len(n):] if n in r else ""
    sib = [k for k in table[d["machi"]] if k.startswith(n) and k != n]
    named = [k for k in sib if r and r.startswith(k[len(n):])]
    return named or [n, *sib]
def rng_of(city, names):
    x = [val[i] for n in names for i in byo[(city, n)]]; x = np.concatenate(x) if x else np.empty(0); x = x[~np.isnan(x)]
    return (x.min(), np.median(x), x.max(), len(x)) if len(x) else None
W = []
for d, h, names, how, lv in out:
    if not h or lv.startswith("名前の取り違え"): W.append(None); continue
    w = wide(d, h, names); W.append((rng_of(d["machi"], names), rng_of(d["machi"], w), len(w) - len(names)))
k = [x for x in W if x and x[2] > 0]; print("F: 単独の行に決めたが、同じ名で始まる別の小地域がある行", len(k), "うち広げると最大が5点以上増える", sum(1 for x in k if x[0] is None or x[1][2] - x[0][2] >= 5), "最大の増え", max([x[1][2] - x[0][2] for x in k if x[0]], default=0))
print("F:   その内訳", collections.Counter((d["machi"] + h["oaza"], round(x[0][2]), round(x[1][2])) for (d, h, *_), x in zip(out, W) if x and x[2] > 0 and x[0] and x[1][2] - x[0][2] >= 5))
print("F: 50mの点が1つも入らない", sum(1 for x in W if x and x[1] is None))
print("F: 丁目だけの町（下田市など）で名前が空になり表に無い小地域", collections.Counter(r["city"] for r in recs if r["name"] and not r["oaza"]))
import csv, io, zipfile
z = zipfile.ZipFile(FUJIMAP / "data/boundary/isj_22.zip"); n = [x for x in z.namelist() if x.endswith("2022.csv")][0]
isj = list(csv.DictReader(io.StringIO(z.read(n).decode("cp932"))))
print("F: 位置参照情報の列", list(isj[0]), "行", len(isj), "番地・街区の列があるか", any("街区" in c or "番地" in c for c in isj[0]))
names_isj = {(re.sub(r"^.+郡", "", r["市区町村名"]), towns.norm_oaza(r["大字町丁目名"])) for r in isj}
sz = [d for d in rows if any(c == d["machi"] for c, _ in names_isj)]
miss = [x for x in out if not x[1] and x[0]["machi"]]
print("F: 今決まらない行のうち、位置参照情報の大字名（代表点だけ）なら先頭が合う行", sum(any(re.sub(r"\s+", "", residual(x[0])).startswith(b) for a, b in names_isj if a == x[0]["machi"] and b) for x in miss), "/", len(miss))
print("F: 範囲の幅(最大-最小)の中央", np.median([x[1][2] - x[1][0] for x in W if x and x[1]]).round(), " 幅10以下", sum(1 for x in W if x and x[1] and x[1][2] - x[1][0] <= 10), "/", sum(1 for x in W if x and x[1]))

# ---------- G ----------
P = [(d, h, w) for (d, h, *_), w in zip(out, W) if w and w[1]]
hi = np.array([h["hi"] for d, h, w in P]); lo = np.array([h["lo"] for d, h, w in P]); om = np.array([h["max"] for d, h, w in P])
nr = np.array([w[1][:3] for *_, w in P]); same = np.array([w[0][2] if w[0] else np.nan for *_, w in P])
print(f"G: 比べた行 {len(P)}（今も新も値がある）。 今の上限(p90)→新の最大 平均{(nr[:, 2] - hi).mean():+.1f}  今の下限(p10)→新の最小 平均{(nr[:, 0] - lo).mean():+.1f}  今の最大(表示なし)→新の最大 平均{(nr[:, 2] - om).mean():+.1f}")
print("| 今の値(p90) | 新の最大60以上 | 30以上 | 1以上 |")
for t in (1, 10, 30, 60): print(f"| {t}未満（{(hi < t).sum()}行） | {((hi < t) & (nr[:, 2] >= 60)).sum()} | {((hi < t) & (nr[:, 2] >= 30)).sum()} | {((hi < t) & (nr[:, 2] >= .5)).sum()} |")
print("  見逃し(60未満→60以上)のうち、今の表の最大(max)でも60以上だった＝p90で落ちていた", ((hi < 60) & (nr[:, 2] >= 60) & (om >= 60)).sum())
print("  今0と出ている行(max=0)", (om == 0).sum(), "うち新の最大が正", ((om == 0) & (nr[:, 2] >= .5)).sum())
for t in (60, 80): print(f"  甘かった: 今{t}以上（{(hi >= t).sum()}行）→新の最大が{t}未満 {((hi >= t) & (nr[:, 2] < t)).sum()} / 新の中央が30未満 {((hi >= t) & (nr[:, 1] < 30)).sum()} / 新の最大が30未満 {((hi >= t) & (nr[:, 2] < 30)).sum()}")
# 同じ条件どうし: 今の表の max・p50（200m格子）と、新の同じ200m格子の最大・中央
dla = 50 / 111320; dlo = 50 / (111320 * np.cos(np.radians(35.085)))
on200 = (np.rint(la_ / dla).astype(int) % 4 == 0) & (np.rint(lo_ / dlo).astype(int) % 4 == 0); v200 = [vv[at[i]:at[i + 1]][on200[at[i]:at[i + 1]]] for i in range(len(recs))]
L = []
for d, h, w in P:
    x = np.concatenate([v200[i] for n in hit(d)[1] for i in byo[(d["machi"], n)]]); x = x[~np.isnan(x)]
    if len(x) and h["n"]: L.append((h["max"], x.max(), h["med"], np.median(x), h["hi"], np.percentile(x, 90)))
L = np.array(L); print(f"  200m格子どうし（{len(L)}行）")
for n, a, b in (("最大", 0, 1), ("中央", 2, 3), ("p90", 4, 5)):
    e = L[:, b] - L[:, a]; print(f"    {n}: 平均{e.mean():+.1f} 10点以上下がる{(e <= -10).sum()} 10点以上上がる{(e >= 10).sum()} 60以上→60未満 {((L[:, a] >= 60) & (L[:, b] < 60)).sum()} 60未満→60以上 {((L[:, a] < 60) & (L[:, b] >= 60)).sum()} 正→0 {((L[:, a] >= .5) & (L[:, b] < .5)).sum()}")
print("  今100・100（下限も100）", (lo >= 100).sum(), "うち新の最小が50未満", ((lo >= 100) & (nr[:, 0] < 50)).sum(), "新の最大が95未満", ((lo >= 100) & (nr[:, 2] < 95)).sum())
print("  今も新も0", ((om == 0) & (nr[:, 2] < .5)).sum(), " 新の最大が0", (nr[:, 2] < .5).sum(), " 新の最大60以上", (nr[:, 2] >= 60).sum(), "/", len(P))
no = [x for x, w in zip(out, W) if not (w and w[1])]; print("  値が付かない行（今も新も位置が決まらない・取り違え）", len(no), collections.Counter(x[4] for x in no))
seen = {}
for (d, h, w), a, b in zip(P, hi, nr[:, 2]):
    if a < 60 <= b: seen.setdefault((d["machi"], h["oaza"]), [0, a, b]); seen[(d["machi"], h["oaza"])][0] += 1
print("  新の最大60以上のうち、新の中央が10未満", ((nr[:, 2] >= 60) & (nr[:, 1] < 10)).sum(), " 30未満", ((nr[:, 2] >= 60) & (nr[:, 1] < 30)).sum())
town = {c: rng_of(c, [n for (x, n) in byo if x == c]) for c in {x[0]["machi"] for x in no if x[0]["machi"]}}
print("  位置が市町までの行に市町全体の範囲を付けた場合（市町: 行数, 最小〜最大, 中央）", [(c, sum(x[0]["machi"] == c for x in no), f"{t[0]:.0f}〜{t[2]:.0f}", round(t[1])) for c, t in town.items()])
sd = set(np.load(WORK / "side_ids.npy").tolist()) if (WORK / "side_ids.npy").exists() else set()
print("  新の最大0の行のうち、左右±500mの線なら見える点がある小地域の行", sum(1 for (d, h, w), b in zip(P, nr[:, 2]) if b < .5 and any(i in sd for i in byo[(d["machi"], h["oaza"])])))
print("  見逃しの大字（件数, 今のp90, 新の最大）", sorted(((k[0] + k[1], v[0], int(v[1]), int(round(v[2]))) for k, v in seen.items()), key=lambda x: -x[1])[:25])
