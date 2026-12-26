import json,sys,io,re
sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding="utf-8")
a,b=[{(o["site"],o["key"]):o for o in json.load(open(p,encoding="utf-8"))} for p in sys.argv[1:3]]
assert a.keys()==b.keys(); print(len(a))
for k in a:
    if a[k]["level"]!=b[k]["level"] or a[k]["villa"]!=b[k]["villa"]:
        o=b[k]; print(a[k]["level"],"→",o["level"],o["site"],o["machi"],o["loc"][:28],o["shu"],a[k]["villa"],o["villa"],[x[1][30:110] for x in o["occ"]][:2])
print("候補ページで名前か別荘地内がある物")
for k,o in a.items():
    if k[0].startswith("cand_") and (o["occ"] or o["unnamed"]): print(o["level"],o["site"],o["machi"],o["loc"][:30],[x[1] for x in o["occ"]][:2],o["unnamed"])
