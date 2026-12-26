"""12/25に保存したトップページの導線の文字（種別・町名・価格・面積）を、main の保存記録と照合する（通信なし）。"""
import json,glob,re,sys
old=[(f.replace("\\","/").split("/")[-1][:-5],v) for f in glob.glob(sys.argv[1]+"/data/snapshots/*.json") for v in json.load(open(f,encoding="utf-8")).get("keys",{}).values()]
TOWN="函南町|伊豆の国市|三島市|沼津市|清水町|長泉町|裾野市|熱海市|伊豆市"
for l in open(sys.argv[2],encoding="utf-8-sig"):
    o=json.loads(l) if l.strip() else {}
    if o.get("host") not in ("daiichi-k.com","ir-commons.com","kimurafudousan.com","coco-land.co.jp"): continue
    print("==",o["host"],"導線",len(o["links"]),"robots",o.get("robots_http"),o.get("robots_http_final"))
    for k in o["links"]:
        t=k["label"]; m=re.search(f"({TOWN})([^\\s\\d（）(]{{2,6}})",t); p=re.search(r"([\d,]+)\s*万円",t); a=re.search(r"([\d.]+)\s*m",t)
        if not p: print("  -",k["url"],t[:40]); continue
        if not m: print("  9市町の外か町名なし",k["url"],t[:50]); continue
        town,oz=m[1],m[2][:2]; pr=int(p[1].replace(",","")); ar=float(a[1]) if a else None
        hit=[(s,q["price_man"],q["area_sqm"]) for s,q in old if q.get("machi")==town and oz in (q.get("location") or "") and ((ar and q.get("area_sqm") and abs(q["area_sqm"]-ar)<=1) or (not ar and q.get("price_man")==pr))]
        print("  ",k["url"],re.sub(r"\s+"," ",t)[:46],"→ 既存",hit[:3] or "なし")
