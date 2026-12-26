"""確認用ページの前後比較。usage: ui_diff.py <before.html> <after.html>... 初期条件で見える行のリンク集合と件数・JSエラー。外部通信は遮断。"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
R="()=>[...document.querySelectorAll('#mainTbl tbody tr')].map(r=>[...r.querySelectorAll('a[href^=http]')].map(a=>a.href).filter(h=>!/google|gsi\\.go/.test(h))).filter(x=>x.length)"
base={}
with sync_playwright() as p:
    b=p.chromium.launch(channel="chrome",headless=True)
    for f in sys.argv[1:]:
        for w,h in ((1280,900),(375,812)):
            ex=[]; pg=b.new_context(viewport={"width":w,"height":h}).new_page(); pg.on("pageerror",lambda e:ex.append(str(e)[:80]))
            pg.route("**/*",lambda r:r.continue_() if r.request.url.startswith("file:") else r.abort())
            pg.goto(Path(f).resolve().as_uri(),timeout=60000); out=[]
            for t in ("sarachi","ie","camp","rent"):
                pg.click(f".tab-btn[data-tab={t}]"); rows=pg.evaluate(R); links={x for r in rows for x in r}
                k=(w,t); base.setdefault(k,links); out.append(f"{t}:行{len(rows)} 消えたリンク{len(base[k]-links)} 増えた{len(links-base[k])}")
            print(Path(f).name,w,"JSエラー",ex,"|",*out,flush=True); pg.close()
    b.close()
