import json,re,os,sys,io,pathlib,collections
sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding="utf-8")
D=pathlib.Path(sys.argv[1]); print(sorted(p.name for p in D.glob("batch*")))
def ids(o): return set(re.findall(r"/kodate/detail-([0-9A-Za-z_-]+)",json.dumps(o,ensure_ascii=False)))
b={}
for l in open(D/"batch2_full_2003.jsonl",encoding="utf-8-sig"):
    if l.strip():
        o=json.loads(l); 
        if not b: print("鍵",list(o)[:20])
        t=json.dumps(o,ensure_ascii=False)
        h=next((k for k,w in (("H123","asunarokan"),("H124","maruwa8006"),("H125","r-fudousan5"),("H127","turukame")) if w in t),"?"); b.setdefault(h,set()).update(ids(o))
s=json.load(open(D/"batch3_sanyo_full_2302.json",encoding="utf-8-sig")); S=ids(s)
print({k:len(v) for k,v in b.items()},"H126",len(S))
for k,v in b.items(): print(k,"H126に在る",len(v&S),"無い",len(v-S))
u=b.get("H124",set())|b.get("H125",set()); print("H124∪H125",len(u),"うちH126に無い",len(u-S),"5件の和",len(S.union(*b.values())))
