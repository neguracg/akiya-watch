"""誤消滅の証拠集め（読み取り専用。git の履歴だけを読み、通信も書き換えもしない）。

使い方: py docs/research/20261225_false_vanish_scan.py origin/main <出力CSV>
判定条件: 5件以上消え、総数が1割以上減り、その7割以上が3回以内に戻った回（最新回だけは2割以上の減少）。
しきい値で数が変わる集計で、復元の対象を決める物ではない（docs/tasks/20261224_chuko_coverage_design.md 単位2）。
"""
import subprocess,json,csv,sys,collections
g=lambda *a:subprocess.run(["git",*a],capture_output=True,text=True,encoding="utf-8").stdout
REF=sys.argv[1]
cs=[l.split() for l in g("log","--format=%h %ad","--date=format:%Y-%m-%d","--since=2026-06-01",REF,"--","data/snapshots").splitlines()][::-1]
p=subprocess.Popen(["git","cat-file","--batch"],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
def blob(ref):
    p.stdin.write((ref+"\n").encode());p.stdin.flush();h=p.stdout.readline().split()
    if h[-1]==b"missing":return None
    d=p.stdout.read(int(h[2]));p.stdout.read(1);return json.loads(d)
files=[f.split("/")[-1][:-5] for f in g("ls-tree","-r","--name-only",REF,"data/snapshots").split()]
rows=[];ev=[]
for f in files:
    s=[];last=None
    for c,d in cs:
        j=blob(f"{c}:data/snapshots/{f}.json")
        if j is None or j.get("fetched_at")==last:continue
        last=j.get("fetched_at");s.append((c,last[:10],j.get("keys",{})))
    if len(s)<2:continue
    cur=s[-1][2];arc=blob(f"{REF}:data/archive/{f}.json") or {}
    for i in range(1,len(s)):
        a,b=s[i-1][2],s[i][2];lost=[k for k in a if k not in b]
        if len(lost)<5 or len(a)-len(b)<0.7*len(lost) or len(b)>0.9*len(a):continue
        back=set()
        for j in range(i+1,min(i+4,len(s))):back|={k for k in lost if k in s[j][2]}
        latest=i==len(s)-1
        if not(len(back)>=0.7*len(lost) or (latest and len(b)<0.8*len(a))):continue
        n1=n2=0
        for k in lost:
            o=(a[k] or {}).get("first_seen") if isinstance(a[k],dict) else None
            if not o:continue
            if k in cur and cur[k].get("first_seen","")>=s[i][1] and cur[k]["first_seen"]>o:
                rows.append((f,s[i][1],"検出日",cur[k]["first_seen"],o,k));n1+=1
            elif k in arc and arc[k].get("removed_on")==s[i][1]:
                rows.append((f,s[i][1],"消滅記録",arc[k]["removed_on"],o,k));n2+=1
        ev.append((f,s[i][1],len(a),len(b),len(lost),len(back),n1,n2,s[i-1][0],s[i][0]))
best={}
for r in rows:
    q=(r[0],r[5],r[2])
    if q not in best or r[4]<best[q][4]:best[q]=r
for e in ev:print(*e)
print("事象",len(ev),"サイト",len({e[0] for e in ev}),"影響(重複除く)",collections.Counter(r[2] for r in best.values()),"検出日が7日以内=偽の新着",sum(r[2]=="検出日" and r[3]>="2026-12-18" for r in best.values()))
with open(sys.argv[2],"w",encoding="utf-8-sig",newline="") as o:
    w=csv.writer(o);w.writerow(["site_id","誤消滅日","影響","現在値","正しい検出日","key"]);w.writerows(sorted(best.values()))
