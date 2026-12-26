import sys,io,csv,json,collections
sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding="utf-8"); sys.dont_write_bytecode=True
sys.path.insert(0,sys.argv[1]); import villa
dic=villa.load(); P=""+sys.argv[2]+"/villa_truth/truth.csv"
rows=list(csv.DictReader(open(P,encoding="utf-8-sig"))); print(collections.Counter(r["truth"] for r in rows)); C=collections.Counter(); seen=set()
def lv(r,m): 
    h=villa.judge(dic,machi=m,location=r["location"],headline=r["text"]); return villa.level(dic,{**r,"machi":m,**h}),h
for r in rows:
    l,h=lv(r,r["machi"]); C[(r["truth"],l,"市町空" if not r["machi"] else "")]+=1
    if r["truth"]=="中" and l!="確定" and r["machi"]:
        k=(r["location"],r["text"]); 
        if k in seen: continue
        seen.add(k); print("漏れ",r["site"],r["machi"],"|",r["location"][:30],"|",r["text"][:90].replace("\n"," "),"|",r["reason"][:40],[(v["id"],v["basis"],v["where"]) for v in h["villa"]])
print(C)
# 市町が空の漏れ: 見出しから市町を補ったら
f=0;n=0;ex=[]
import re
for r in rows:
    if r["truth"]=="中" and not r["machi"]:
        n+=1; ms=set()
        for i in dic.areas.values():
            for a in (i["name"],*i["aliases"]):
                if villa._norm(a) in villa._norm(r["text"]+r["location"]): ms|=set(i["towns"])
        ok=any(lv(r,m)[0]=="確定" for m in ms); f+=ok
        if not ok: ex.append((r["location"][:25],r["text"][:80]))
print("市町が空",n,"市町が入れば確定",f); 
for e in dict.fromkeys(ex): print("  残",e)
