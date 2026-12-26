"""住居表示の番号か地番か見分けられない行を、国土地理院の住居表示住所に当てる（F4）。

使い方: python -X utf8 -I jusho.py <作業フォルダ>   （先に prep.py と match.py。gsi/<5けた>.zip を置く）
採るのは「丁目・街区・住居番号が住居表示住所に在り、同じ数字の地番が地番マスターに無い」行だけ。
"""
import collections
import json
import pickle
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parent.parent / "20261226_fuji"))
import engine as E                                                            # noqa: E402
from fujilib import load                                                      # noqa: E402
from locate import MID, disk                                                  # noqa: E402
from prep import reader, split_chome                                          # noqa: E402

work = Path(sys.argv[1])
res = json.loads((work / "match.json").read_text(encoding="utf-8"))
for i, r in enumerate(res):
    r["i"] = i
rows = [r for r in res if r["class"].startswith("住居表示")]
got = []
c = collections.Counter()
for p in sorted((work / "prep").glob("*.pkl")):
    d = pickle.loads(p.read_bytes())
    mine = [r for r in rows if r["machi"] == d["place"]]
    f = work / f"gsi/{d['code'][:5]}.zip"
    if not mine:
        continue
    if not f.exists():
        c["住居表示住所のファイルが無い"] += len(mine)
        continue
    addr = collections.defaultdict(set)
    for x in reader(f, "utf-8"):
        addr[(*split_chome(x[1]), x[2], x[3])].add((float(x[7]), float(x[6]), x[8]))
    for r in mine:
        a, b, b2 = r["lot"]
        lot = any(f"{a:05d}{b:05d}{b2:05d}" in d["ids"][m] for m, _, _ in d["names"][(r["oaza"], r["chome"])])
        home = addr.get((r["oaza"], r["chome"], str(a), str(b)), set()) if b else set()
        k = ("地番にも在る" if lot else "地番には無い") + "・" + ("住居番号に在る" if home else "住居番号に無い")
        c[k] += 1
        if home and not lot:
            assert len(home) == 1
            got.append((r, *next(iter(home))))
print("行", len(rows), dict(c))
print("採れる行（地番には無い・住居番号に在る）", len(got), "8列目の値", collections.Counter(x[3] for x in got))
dem = load()
for rad in (30, 50, 100):
    w = []
    for _, la, lo, _ in got:
        v = E.run(dem, *disk(la, lo, rad), sched=MID)[0]
        w.append(v.max() - v.min())
    print(f"  半径{rad}mの中の点数の幅: 5点以内 {sum(x <= 5 for x in w)} / 10点以内 {sum(x <= 10 for x in w)} / 10点超 {sum(x > 10 for x in w)}")
(work / "jusho.json").write_text(json.dumps([r["i"] for r, *_ in got]), encoding="utf-8")
