"""別荘地の判定を、保存済みの一覧ページのカード全文で測る（通信なし・AW-20261226-HO05）。
使い方: python 20261226_villa_card_measure.py <リポジトリの写し> <出力json> <証拠フォルダ>  （版ごとに実行し level と villa を比べる）"""
import sys,pathlib,logging,collections,re,json,io
sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding="utf-8")
sys.dont_write_bytecode=True
R=sys.argv[1]; sys.path.insert(0,R)
import yaml,watch,fetchstate as fs,villa,pacing,kodate_result
logging.disable(50)
D=sys.argv[3].rstrip("/")+"/"
c=yaml.safe_load(open(R+"/urls.yaml",encoding="utf-8")); f=c["filters"]
watch._MACHI_NAMES=watch._build_machi_names(f); watch._expand_camp_tiers(c["sites"],f)
def nf(u,s): raise fs.RobotsDenied(u)
watch.fetch=nf; watch.time.sleep=lambda s:None
dic=villa.load(R+"/data/villa/villa_areas.csv"); print("辞書",dic.version,repr(dic.error))
seen={}; COM={}; orig=watch._make_record; ck=lambda:0
def mk(url,text,price,area,est,flag,filters,**k):
    COM[(cur,url+"|"+text[:60])]=k.get("comment","")
    r=orig(url,text,price,area,est,flag,filters,**k); seen[(cur,r["key"])]=(r,flag); return r
watch._make_record=mk
jobs=[(s,p) for s in c["sites"] for p in [pathlib.Path(D+"real/"+s["id"]+".html")] if p.exists() and s.get("tab")!="rent"]
by={s["id"]:s for s in c["sites"]}
for n,p in (("suumo_chuko_atami","suumo_atami"),("lifull_chuko_izu","lifull_chuko_izu"),("lifull_chuko_nagaizumi","lifull_chuko_nagaizumi"),("lifull_chuko_shimizu","lifull_chuko_shimizu"),("lifull_chuko_susono","lifull_chuko_susono")):
    s=by.get(n) or {**by["lifull_chuko_nagaizumi"],"id":n}
    jobs.append((s,pathlib.Path(D+"412/"+p+".html")))
for n,p in (("resortbukken_kawaguchiko","rk1"),("resortbukken_kawaguchiko","rk2"),("resort_estate_shizuoka","re1"),("u2_land","u1"),("tokaiyajima_izu","t1")):
    if n in by: jobs.append((by[n],pathlib.Path(D+"html/"+p+".html")))
for s,p in jobs:
    cur=s["id"]; pacing._RESUME.clear()
    try: watch.get_adapter(cur)(p.read_text(encoding="utf-8",errors="replace"),s["url"],[],f,None)
    except (fs.Incomplete,pacing.Continue): pass
HK=next(s for s in c["sites"] if s["id"].startswith("kodate_result_"))["filter_keywords"]
for p in sorted(pathlib.Path(D+"cand").glob("*.html")):
    cur="cand_"+p.stem
    try: kodate_result.read(p.read_text(encoding="utf-8",errors="replace"),"https://example.invalid/kodate/",HK,f)
    except Exception as e: print("cand",p.stem,type(e).__name__)
out=[];cnt=collections.Counter()
town9="函南町 伊豆の国市 三島市 沼津市 清水町 長泉町 裾野市 熱海市 伊豆市".split()
for (sid,k),(r,flag) in seen.items():
    h=villa.judge(dic,machi=r["machi"],location=r["location"],headline=r["text"],description=flag, **({"comment":COM.get((sid,k),"")} if "comment" in villa.judge.__kwdefaults__ else {}))
    lv=villa.level(dic,{**r,**h}); cnt[lv]+=1
    t=villa._lines(flag); occ=[]
    for a,b,ids in villa._occurrences(dic,t):
        if any(dic.areas[i]["status"]=="確認済" for i in ids): occ.append((ids[0],t[max(0,a-45):a]+"《"+t[a:b]+"》"+t[b:b+45]))
    out.append(dict(site=sid,key=k,tab=by.get(sid,{}).get("tab","home"),machi=r["machi"],loc=r["location"],text=r["text"],flag=flag,level=lv,villa=h["villa"],unnamed=h["villa_unnamed"],occ=occ,shu=r["shubetsu"]))
json.dump(out,open(sys.argv[2],"w",encoding="utf-8"),ensure_ascii=False,indent=0)
print("カード",len(seen),dict(cnt)); 
u=[o for o in out if o["occ"] or o["unnamed"]]
print("名前が全文にある/名称なし",len(u),collections.Counter((o["level"],o["machi"] in town9) for o in u))
print(collections.Counter((o["level"],o["site"]) for o in u))
