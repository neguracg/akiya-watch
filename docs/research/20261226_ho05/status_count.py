import sys,io,yaml,json,os,collections
sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding="utf-8"); sys.dont_write_bytecode=True; sys.path.insert(0,".")
import watch,re
c=yaml.safe_load(open("urls.yaml",encoding="utf-8"));C=collections.Counter();S=collections.defaultdict(lambda:[0,0,0,0]);U=("takken_","sumaimy_","eheya_","housedo_","jmty_")
for s in c["sites"]:
    d=re.sub(r"https?://(www\.)?","",s["url"]).split("/")[0]; i=s["id"]
    ex="LIFULL" if "homes.co.jp" in d else "日本マウント" if d=="resort-estate.com" else "根拠未登録" if i.startswith(U) else "監視のみ" if watch.get_adapter(i) is None else ""
    C[(s.get("status"),ex)]+=1
    if s.get("status")=="verified" and not ex:
        p=f"data/snapshots/{i}.json"; k=json.load(open(p,encoding="utf-8")) if os.path.exists(p) else {}
        g=S[("第1便 " if i.startswith("kodate_result_") else "")+d]; g[0]+=1; g[1]+=len(k.get("keys",{})); g[2]+=str(k.get("fetched_at"))[:10]=="2026-12-25"
for k,n in sorted(C.items(),key=str): print(n,k)
print("残る",sum(v[0] for v in S.values())); [print("  ",k,v[:3]) for k,v in sorted(S.items(),key=lambda x:-x[1][0])]
