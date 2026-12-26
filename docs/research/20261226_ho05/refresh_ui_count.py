import sys,io
sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding="utf-8")
from pathlib import Path
from playwright.sync_api import sync_playwright
R="()=>[...document.querySelectorAll('#mainTbl tbody tr')].filter(r=>r.querySelector('td.detailcell a')).length"
with sync_playwright() as p:
    b=p.chromium.launch(channel="chrome",headless=True)
    for f in sys.argv[1:]:
        ex=[];pg=b.new_context(viewport={"width":1280,"height":900}).new_page(); pg.on("pageerror",lambda e:ex.append(str(e)[:80]))
        n=[0]
        def rt(r):
            if r.request.url.startswith("file:"): r.continue_()
            else: n[0]+=1; r.abort()
        pg.route("**/*",rt); pg.goto((Path(f)/"reports/index.html").as_uri(),timeout=60000); out={}
        for t in ("sarachi","ie","camp","rent"):
            pg.click(f".tab-btn[data-tab={t}]"); out[t]=(pg.evaluate(R),pg.evaluate("()=>(document.getElementById('carryLine')||{}).textContent||''"),pg.evaluate("()=>(document.getElementById('cntTop')||{}).textContent||''")[:90])
        print(Path(f).name,"JSエラー",ex,"外部通信(遮断)",n[0]); [print("  ",k,v) for k,v in out.items()]
    b.close()
