"""F5 の案A（座標のある全部の筆の表）の大きさの見積もり。点数は乱数で埋める。入力は F4 の prep.py の出力。製品コードではない。"""
import pickle,sys,gzip,zlib,json,random,collections
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
P=Path('C:/Claude/tmp/akiya-fuji-f4/prep')
def one(p):
    d=pickle.loads(p.read_bytes()); rnd=random.Random(1)
    mid={m:(k,f) for k,v in d['names'].items() for m,f,_ in v}
    out=collections.defaultdict(list); multi=0
    for (m,pid),pts in d['pos'].items():
        q={x[:3] for x in pts}
        if len(q)!=1: multi+=1; continue
        if not next(iter(q))[2]: continue
        out[mid[m][0]].append(pid)
    txt=[]
    for k in sorted(out):
        prev=0; L=[]
        for pid in sorted(out[k]):
            a,b,c=int(pid[:5]),int(pid[5:10]),int(pid[10:15] or 0)
            lo=rnd.randint(0,60); hi=lo+rnd.randint(0,39)
            L.append(f"{a-prev}{'-'+str(b) if b else ''}{'-'+str(c) if c else ''}:{lo},{hi},{max(0,lo-5)},{hi+3}"); prev=a
        txt.append(k[0]+str(k[1])+'|'+' '.join(L))
    raw='\n'.join(txt).encode()
    ch=[k for k in d['names'] if k[1]]; sure=0; amb=0
    for o,c in ch:
        z=[m for m,_,_ in d['names'].get((o,0),[])]
        if any(i.startswith(f'{c:05d}') for m in z for i in d['ids'][m]): amb+=1
        else: sure+=1
    return d['place'],sum(map(len,out.values())),multi,len(raw),len(zlib.compress(raw,9)),sure,amb
if __name__=='__main__':
    with ProcessPoolExecutor(10) as ex: R=list(ex.map(one,sorted(P.glob('*.pkl'))))
    print('市町',len(R),'筆',sum(r[1] for r in R),'複数座標',sum(r[2] for r in R),'文字',sum(r[3] for r in R)/1e6,'MB 圧縮',sum(r[4] for r in R)/1e6,'MB','丁目: 確か',sum(r[5] for r in R),'同じ数の本番あり',sum(r[6] for r in R))
