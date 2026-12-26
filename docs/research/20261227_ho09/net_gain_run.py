"""候補の純増を tools/net_gain.py で判定する（通信なし）。
usage: net_gain_run.py <repo> <候補のスナップショット.json>...   ファイル名（拡張子なし）を候補の名前に使う。"""
import collections, datetime, glob, json, pathlib, sys
repo = pathlib.Path(sys.argv[1]); sys.path.insert(0, str(repo))
import yaml, watch
from tools import net_gain
F = yaml.safe_load((repo / "urls.yaml").read_text(encoding="utf-8"))["filters"]
watch._MACHI_NAMES = watch._build_machi_names(F)
def load(p): return json.loads(pathlib.Path(p).read_text(encoding="utf-8"))
day = lambda d: str(d.get("fetched_at") or "")[:10] or None
cands = [pathlib.Path(a) for a in sys.argv[2:]]; skip = {c.stem for c in cands}
old = [x for f in glob.glob(str(repo / "data/snapshots/*.json")) if pathlib.Path(f).stem not in skip
       for d in [load(f)] for x in net_gain.from_snapshot(d, pathlib.Path(f).stem, day(d))]
for c in cands:
    d = load(c); mine = net_gain.from_snapshot(d, c.stem, day(d)); rec = {v.get("url"): v for v in d["keys"].values()}
    rep = net_gain.compare(mine, old, {}, today=datetime.date.today().isoformat())
    print("##", c.stem, "候補", len(mine), dict(rep.counts)); print("  注意", rep.warnings[:3], "既存側で比べられない", dict(rep.uncomparable) if len(rep.uncomparable) < 12 else len(rep.uncomparable))
    for r in rep.rows:
        x = r["candidate"]; v = rec.get(x["url"], {})
        if r["category"].startswith("純増"): print("  ", r["category"], x["town"], x["oaza"], x["price_man"], x["land_sqm"], v.get("verdict"), "別荘地" if v.get("villa") or v.get("ng_areas") else "")
print("既存", len(old))
