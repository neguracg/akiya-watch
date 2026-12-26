"""2本目: 保存済みのデータに、掲載の地点の座標や地図へのリンクが残っているかを数える（F4）。通信はしない。

使い方: python -X utf8 -I saved_points.py <リポジトリ> <検証Fの作業フォルダ> <作業フォルダ> [<保存済みの一覧ページのHTMLのフォルダ>]
"""
import collections
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
PAT = {
    "緯度経度の数字": re.compile(r"(?<!\d)3[45]\.\d{4,}\s*[,/ 　&a-z=%\"':]{1,12}1[34]\d\.\d{4,}|(?<!\d)1[34]\d\.\d{4,}\s*[,/ 　&a-z=%\"':]{1,12}3[45]\.\d{4,}"),
    "地図へのリンク": re.compile(r"google\.[a-z.]+/maps|maps\.google|goo\.gl/maps|maps\.app\.goo|mapion|map\.yahoo|maps\.gsi", re.I),
    "緯度・経度の語や項目": re.compile(r"緯度|経度|latitude|longitude|latlng|\blat=|\blng=", re.I),
    "文中の「地図」": re.compile(r"地図|周辺マップ|MAP\b"),
}
repo, ref, work = map(Path, sys.argv[1:4])
rec, keys, hit = 0, collections.Counter(), collections.defaultdict(collections.Counter)
for f in sorted([*(repo / "data/snapshots").glob("*.json"), *(repo / "data/archive").glob("*.json")]):
    d = json.loads(f.read_text(encoding="utf-8"))
    for r in (d.get("keys") if isinstance(d.get("keys"), dict) else d).values():
        if not isinstance(r, dict):
            continue
        rec += 1
        keys.update(list(r))
        s = json.dumps(r, ensure_ascii=False)
        for n, p in PAT.items():
            if p.search(s):
                hit[n][urlsplit(r.get("url") or "").netloc] += 1
print("保存記録", rec, "件。項目:", ", ".join(sorted(keys)))
for n in PAT:
    print(f"  {n}: {sum(hit[n].values())}件", dict(hit[n].most_common(8)))
page = (ref / "page_53afd87d.html").read_text(encoding="utf-8").replace("\r\n", "\n")
data = json.JSONDecoder().raw_decode(page[page.index("\nconst DATA=") + 12:])[0]
print("公開ページの埋め込み", len(data), "件。", {n: sum(bool(p.search(json.dumps(r, ensure_ascii=False))) for r in data) for n, p in PAT.items()})
rows = json.loads((work / "match.json").read_text(encoding="utf-8"))
cfg = json.JSONDecoder().raw_decode(page[page.index("\nconst CONFIG=") + 14:])[0]
grp = {}
for i, d in enumerate(data):                                                  # match.py の load_rows と同じ束ね方
    if d["tab"] == "camp" or (d["tab"] == "home" and d["area"] is not None and d["area"] >= cfg["campAmin"]):
        k = re.sub(r"\s+", "", (d["loc"] or "").replace("静岡県", "", 1)) + f"|{d['area']}|{d['price']}" if d["loc"] else f"u{i}"
        grp.setdefault(k, d)
host = lambda r: urlsplit(r["url"] or "").netloc
rows = json.loads((work / "match.json").read_text(encoding="utf-8"))
al = collections.Counter(map(host, grp.values()))
a = collections.Counter(map(host, rows))
c = collections.Counter(host(r) for r in rows if r["class"] in ("丁目まで（番地が無い）", "丁目か地番か決まらない"))
b = collections.Counter(host(r) for r in rows if r["class"] == "座標が1つ")
print("| 掲載サイト | タブの行（1,730） | 地番・番地の行（692） | うち番地が無い | うち座標が1つに決まった |")
print("|---|---|---|---|---|")
for h, n in al.most_common():
    print(f"| {h} | {n} | {a[h]} | {c[h]} | {b[h]} |")
if len(sys.argv) > 4:
    MAP = re.compile(r"google\.[a-z.]+/maps[^\"' <]{0,40}|\"latitude\"|data-lat|latlng|maps\.googleapis[^\"' <]{0,20}|athome\.co\.jp/tochi/\d+/(?=map)|(?<=>)(?:全体)?地図(?:一覧)?(?=<)", re.I)
    files = sorted(Path(sys.argv[4]).rglob("*.html"))
    print("保存済みの一覧ページ", len(files), "枚。地図・座標の書き込みがある物:")
    for f in files:
        t = f.read_text(encoding="utf-8", errors="replace")
        m = collections.Counter(re.sub(r"\d{6,}", "N", x) for x in MAP.findall(re.sub(r"<!--.*?-->", "", t, flags=re.S)))   # 注釈の中（使っていない部品）は除く
        if m:
            print(" ", f.name, dict(m))
