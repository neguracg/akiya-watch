import sys,io,csv,json,collections,glob,re,os
sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding="utf-8"); sys.dont_write_bytecode=True
sys.path.insert(0,sys.argv[1]); import villa,yaml
d=villa.load(); P=""+sys.argv[2]+"/villa_truth/truth.csv"
def tag(m,text):
    t=villa._norm(text)
    for a,b,ids in villa._occurrences(d,t):
        us=[i for i in ids if d.areas[i]["status"]=="確認済"]
        if us and re.fullmatch(r"[【\[「『(〔《]?",t[:a]) and (not m or any(m in d.areas[i]["towns"] for i in us)): return True
    return False
C=collections.Counter()
for r in csv.DictReader(open(P,encoding="utf-8-sig")):
    if tag(r["machi"],r["text"]): C[r["truth"]]+=1
print("題名の先頭が確認済の名前: 正解",C)
# 保存中の売買記録のうち 9市町の家付き＋更地タブの物の level
c=yaml.safe_load(open("urls.yaml",encoding="utf-8")); T9=set(c["filters"]["house_towns"]); H={"中古戸建","古家付き土地","空き家"}
ex=c["filters"]["exclude_areas"]; L=collections.Counter(); X=collections.Counter(); S=[]
for s in c["sites"]:
    tab=s.get("tab","home"); p=f"data/snapshots/{s['id']}.json"
    if tab=="rent" or not os.path.exists(p): continue
    for k,v in json.load(open(p,encoding="utf-8")).get("keys",{}).items():
        house=v.get("shubetsu") in H
        if tab=="camp" and not (house and v.get("machi") in T9): continue
        l=villa.level(d,v); hidden=any(e in (v.get("location")or"") for e in ex) or ("homes.co.jp" in s["url"] and any(e in (v.get("text")or"") for e in ex))
        fit=v.get("price_man") is not None and v.get("area_sqm") is not None and v["area_sqm"]>=330 and v["price_man"]<=(3000 if v.get("shubetsu") in("中古戸建","空き家") else 1500)
        nm=any(any(d.areas[i]["status"]=="確認済" for i in ids) for t in (v.get("location"),v.get("text")) for _,_,ids in villa._occurrences(d,villa._norm(t)))
        L[(l,"除外エリアで既に隠れる" if hidden else "","初期条件に合う" if fit else "","題名か所在地に名前" if nm else "")]+=1
        if nm and l!="確定" and not hidden and fit: S.append((s["id"],v.get("fetched"),v["machi"],v["location"][:22],v["text"][:50],tag(v["machi"],v["text"])))
        if nm and l!="確定" and not hidden and fit and v["machi"] and tag(v["machi"],v["text"]):
            t=villa._norm(v["text"]); ps={q for a,b,ids in villa._occurrences(d,t)[:1] for i in ids for q in d.areas[i]["places"]}; hit=any(q[0]==v["machi"] and q[1] and q[1] in villa._norm(v["location"]) for q in ps); X[hit]+=1
for k,n in sorted(L.items(),key=lambda x:-x[1]): print(n,k)
print("初期条件に合い隠れない掲載",len(S),"うち市町が空",sum(not x[2] for x in S),"題名の先頭の名前",sum(X.values()),"大字も一致",X[True])
