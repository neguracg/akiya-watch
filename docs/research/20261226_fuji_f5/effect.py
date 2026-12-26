"""F5 の効果の見込み（12-23 の行）。検証D の50m格子（旧い式）と F4 の match.json・locate.json で数える。リポジトリの根で動かす。製品コードではない。"""
import sys,json,collections; sys.path[:0]=['docs/research/20261226_fuji','docs/research/20261226_fuji_f4']
import numpy as np, towns
from fujilib import WORK
from prep import split_chome,norm,num
import unicodedata,re
W='C:/Claude/tmp/akiya-fuji-f4/'
g=np.load(WORK/'grid50.npz'); recs=towns.areas(towns.camp_towns()); n=len(recs)
mx=np.full(n,-1.);np.fmax.at(mx,g['id'],g['v']); mn=np.full(n,999.);np.fmin.at(mn,g['id'],g['v'])
A=collections.defaultdict(list)
for i,r in enumerate(recs):
    if r['name']: o,c=split_chome(r['name']); A[(r['city'],norm(re.sub(r'\(.*','',o)))].append((c,i))
m=json.load(open(W+'match.json',encoding='utf-8'))
c=collections.Counter()
for r in m:
    if not r['class'].startswith('丁目まで'): continue
    t=unicodedata.normalize('NFKC',r['loc']); d=int(re.search(r'(\d+)\D*$',t)[1]); o=norm(re.sub(r'\d+\D*$','',t[t.find(r['machi'])+len(r['machi']):]))
    q=A.get((r['machi'],o))
    if not q: c['境界に大字なし']+=1; continue
    s=[i for k,i in q if k==d]
    if not s: c['境界に丁目なし']+=1; continue
    w=max(mx[i] for _,i in q); lo=min(mn[i] for _,i in q); a=max(mx[i] for i in s); b=min(mn[i] for i in s)
    c['狭まる']+=1; c['大字60以上→丁目60未満']+=(w>=60 and a<60); c['大字1以上→丁目0']+=(w>=.5 and a<.5); c['幅が半分以下']+=((a-b)<=(w-lo)/2)
print('丁目',dict(c))
l=json.load(open(W+'locate.json',encoding='utf-8')); side=dict(json.load(open(W+'side.json',encoding='utf-8')))
key=lambda r:r['machi']+r['oaza']+str(r['chome'] or '')+' '+'-'.join(str(x) for x in r['lot'] if x)
sure=[r for r in l if r['inside'] and r['scale'] and (side[key(r)] or 999)<=100]; c=collections.Counter()
for r in sure:
    q=[i for _,i in A[(r['machi'],norm(r['oaza']))]] or [i for k,v in A.items() if k[0]==r['machi'] and k[1].startswith(norm(r['oaza'])) for _,i in v]
    if not q: c['大字なし']+=1; print(r['machi'],r['oaza']); continue
    w=max(mx[i] for i in q); c['確か']+=1
    if r['more']: c['複数筆・一部']+=1
    elif not r['sA']: c['面積なし']+=1
    else:
        lo,hi=[max(1,round(x)) if x>0 else 0 for x in r['sA'][1:]]; c['狭い範囲が出る']+=1; c['最小=最大']+=lo==hi; c['うち0']+=(lo==hi==0); c['広い最大60以上で狭い最大60未満']+=(w>=60 and hi<60); c['狭い最小60以上']+=lo>=60; c['狭い最大>広い最大']+=hi>w+.5
        c['半径50以下']+=r['rad']<=50; c['半径100以下']+=r['rad']<=100
print('地番',dict(c))
