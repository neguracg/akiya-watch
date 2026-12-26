"""市町の判定を「所在地の先頭の市町が登録済みならそれ、違えば今のまま」にした時の差（通信なし・書き込みなし）。"""
import sys,json,glob,collections,yaml; sys.path.insert(0,'.')
import watch,municipality
watch._MACHI_NAMES=watch._build_machi_names(yaml.safe_load(open('urls.yaml',encoding='utf-8'))['filters'])
c=collections.Counter(); n=0; first=collections.Counter(); ex=[]
for f in glob.glob('data/snapshots/*.json'):
    for v in json.load(open(f,encoding='utf-8')).get('keys',{}).values():
        n+=1; loc=v.get('location') or ''; now=watch.extract_machi(loc) if loc else None
        if not loc: continue
        lead=municipality.leading(loc,watch._MACHI_NAMES); new=next((m for m in watch._MACHI_NAMES if lead and lead==m),None) or now
        first[bool(lead)]+=1
        if new!=now: c[(now,new)]+=1; ex.append((f[15:-5],loc[:30],now,new,v.get('machi'),v.get('shubetsu')))
print(n,first,c); [print(e) for e in ex[:30]]
