"""消込表#1357 案Aの机上検証（読み取り専用）。6ファイルを 53afd87d へ戻した時の差分だけを数える。
使い方: py docs/research/20261225_restore_316_check.py（実行の直前にも流し、変更コミットが ec32d2db だけか確かめる）
"""
import subprocess,json
g=lambda *a:subprocess.run(["git",*a],capture_output=True,text=True,encoding="utf-8").stdout
J=lambda r,p:json.loads(g("show",f"{r}:{p}") or "{}")
for s in("suumo_camp_shizuokashiaoi","suumo_camp_odawara","suumo_camp_hadano"):
    sp,ap=f"data/snapshots/{s}.json",f"data/archive/{s}.json"
    print(s,"変更コミット",g("log","--format=%h","53afd87d..origin/main","--",sp,ap).split())
    o,n=J("53afd87d",sp)["keys"],J("origin/main",sp)["keys"];ao,an=J("53afd87d",ap),J("origin/main",ap)
    lost=set(o)-set(n);print("  現在",len(n),"戻した後",len(o),"戻る",len(lost),"12/24だけの新規(次の巡回で再検出)",len(set(n)-set(o)),"消滅記録から外れる",len(set(an)-set(ao)),"消滅記録に戻る",len(set(ao)-set(an)),"誤消滅と一致",set(an)-set(ao)==lost,"検出日の相違",sum(o[k]["first_seen"]!=n[k]["first_seen"] for k in set(o)&set(n)),"価格等の更新",sum(o[k]["price_man"]!=n[k]["price_man"] for k in set(o)&set(n)))
