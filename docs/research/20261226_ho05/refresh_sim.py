"""対象を選んだ更新の模擬（通信を禁止し、使い捨ての写しだけに書く・AW-20261226-HO05）。
使い方: python 20261226_refresh_sim.py <試作を当てた写し> <保存済みの1頁> [対象id ...]"""
import sys,io,os,hashlib,socket,json,collections,logging
sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding="utf-8"); sys.dont_write_bytecode=True
from pathlib import Path
R=Path(sys.argv[1]); chosen=set(sys.argv[3:]); sys.path.insert(0,str(R)); os.chdir(R)
def refuse(*a,**k): raise AssertionError("通信しようとした")
socket.socket.connect=refuse; socket.create_connection=refuse
import watch,carryover
logging.disable(30); sent=[]
P=Path(sys.argv[2])
watch.robots_allowed=lambda u,s:(sent.append(u),True)[1]
watch.fetch=lambda u,s:(200,P.read_text(encoding="utf-8",errors="replace"))
H=lambda:{str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest() for d in("data","urls.yaml") for p in ((R/d).rglob("*") if (R/d).is_dir() else [R/d]) if p.is_file()}
a=H(); cap={}; o=watch.emit_reports
watch.emit_reports=lambda results,*x,**k:(cap.update(r=results,gone=x[2]),o(results,*x,**k))
rc=watch.run(chosen=chosen); b=H()
print("rc",rc,"送信先",sent); print("変わった記録",[k for k in b if a.get(k)!=b[k]],"消えた",[k for k in a if k not in b])
C=collections.Counter(); N=collections.Counter()
for r in cap["r"]:
    ages={p.get("as_of") for p in r["props"]}; C[(r["state"],"前回分" if r["carried"] else "なし",str(sorted(ages)))]+=1; N[str(sorted(ages))]+=len(r["props"])
for k in C.items(): print(k)
print("物件",dict(N),"新着",sum(r["added_cnt"] for r in cap["r"]),"消滅",len(cap["gone"]))
print("表示なし(記録あり)",[(r["id"],r["last_success"]) for r in cap["r"] if not r["props"] and watch.load_snapshot(r["id"]).get("keys")])
print("LIFULL前回分",sum(r["carried"] for r in cap["r"] if "homes.co.jp" in r["url"]),"日本マウント",sum(r["carried"] for r in cap["r"] if "resort-estate" in r["url"]))
