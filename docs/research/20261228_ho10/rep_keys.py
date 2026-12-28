"""収集先を足す前後で、既存の行の代表 key と、行の中の key の並びが変わらないかを見る（通信なし・書き込みなし）。
usage: rep_keys.py <足す収集先の保存記録のフォルダ> <足す id>...   行のまとめ方は listrows.py の _dk と同じ（所在地+面積+価格）。"""
import collections, json, pathlib, re, sys
sys.path.insert(0, ".")
import yaml, carryover, watch
extra, ids = pathlib.Path(sys.argv[1]), sys.argv[2:]
C = yaml.safe_load(open("urls.yaml", encoding="utf-8"))
def order(sites):
    s = watch._disperse_by_domain([dict(x) for x in sites])
    return [r["id"] for r in carryover._fixed_order([{"id": x["id"]} for x in s], s)]
def rows(sites):
    G = collections.OrderedDict()
    for sid in order(sites):
        p = extra / f"{sid}.json" if sid in ids else pathlib.Path("data/snapshots") / f"{sid}.json"
        if not p.exists(): continue
        for k, v in json.loads(p.read_text(encoding="utf-8"))["keys"].items():
            loc = re.sub(r"\s+", "", (v.get("location") or "").replace("静岡県", "", 1))
            G.setdefault((loc, v.get("area_sqm"), v.get("price_man")) if loc else k, []).append((sid, k))
    return G
base = [s for s in C["sites"] if s["id"] not in ids]
prev = rows(base)
for n in range(1, len(ids) + 1):
    now = rows(base + [s for s in C["sites"] if s["id"] in ids[:n]])
    rep = [g for g in prev if now[g][0] != prev[g][0]]
    seq = [g for g in prev if [x for x in now[g] if x[0] != ids[n - 1]] != prev[g]]
    print(f"+{ids[n-1]}: 既存の行 {len(prev)} / 代表keyが替わった {len(rep)} / 既存の掲載の並びが替わった {len(seq)} / 新しい行 {len(now) - len(prev)} / 既存の行に加わった掲載 {sum(len(now[g]) - len(prev[g]) for g in prev)}")
    prev = now
