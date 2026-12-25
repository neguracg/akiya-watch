# -*- coding: utf-8 -*-
"""R13の画面（契約P）の独立試験の部品。AW-20261225-HO02

watch.run が書いた報告ページの script を node で動かし、押す・入力する・読み直すを行う。
返すのは画面に見える結果（各表の行・件数・欄の値）と localStorage の中身だけ。
DOMの代用品は test_carryover_js の _DOM_JS に、要素を押せる・表を要素として読めるための差し替えを
後ろへ足して使う（元のファイルは変えない）。CSSによる見え方は対象外。
"""
import json
import re
import shutil
import subprocess

import yaml

from carryover_harness import LOC, LOC2, LOC3, World, failed, item, ok, site, zero  # noqa: F401（試験側へ渡す）
from test_carryover_js import _DOM_JS, _Tree

NODE = shutil.which("node")

FAV, HIDDEN, PRICE = "akiyawatch_fav", "akiyawatch_hidden", "akiyawatch_price"
SARACHI, IE, CAMP, RENT = "更地", "家付き土地", "キャンプ場土地", "賃貸"
TAB_IDS = {SARACHI: "sarachi", IE: "ie", CAMP: "camp", RENT: "rent"}

_PATCH_JS = r"""
const H_listen=[];
document.addEventListener=(t,f)=>{H_listen.push([t,f]);};
globalThis.getSelection=()=>'';
const H_timers=new Map(); let H_timerId=0;
globalThis.setTimeout=(f,ms)=>{H_timers.set(++H_timerId,[f,ms||0]);return H_timerId;};
globalThis.clearTimeout=id=>{H_timers.delete(id);};
const H_store=new Map(Object.entries(STORE));
def('localStorage',{getItem:k=>H_store.has(k)?H_store.get(k):null,
  setItem:(k,v)=>{H_store.set(k,String(v));},removeItem:k=>{H_store.delete(k);}});
if(SERVER!==null){
  location.search='?u=ken';
  def('fetch',(url,o)=>Promise.resolve({ok:true,status:200,
    json:()=>Promise.resolve({state:(o&&o.method==='PUT')?null:SERVER})}));
}
// 数値欄は、数でない値を入れると空になる（実ブラウザと同じ）
function H_numberInput(e){
  if(e.tag!=='input'||e.attrs.type!=='number')return;
  let v='';
  const put=x=>{const s=x==null?'':String(x);v=(s.trim()!==''&&Number.isFinite(Number(s)))?s:'';};
  put(e.value);
  Object.defineProperty(e,'value',{get:()=>v,set:put,configurable:true});
}
function H_parse(html){
  const top=new El('fragment',{}), stack=[top];
  const re=/<(\/?)([a-zA-Z][\w-]*)((?:\s+[^\s=\/>]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?)*)\s*\/?>|([^<]+)|(<)/g;
  for(const m of String(html).matchAll(re)){
    const cur=stack[stack.length-1];
    if(m[4]!==undefined||m[5]!==undefined){cur.kids.push({raw:m[4]!==undefined?m[4]:'&lt;'});continue;}
    const tag=m[2].toLowerCase();
    if(m[1]){for(let i=stack.length-1;i>0;i--)if(stack[i].tag===tag){stack.length=i;break;}continue;}
    const attrs={};
    for(const a of m[3].matchAll(/([^\s=\/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g))
      attrs[a[1]]=unesc(a[2]!==undefined?a[2]:a[3]!==undefined?a[3]:a[4]!==undefined?a[4]:'');
    const e=new El(tag,attrs); e.checked='checked' in attrs; H_numberInput(e);
    e.parentNode=cur; cur.kids.push(e);
    if(!VOID.has(tag))stack.push(e);
  }
  return top.kids;
}
Object.defineProperty(El.prototype,'innerHTML',{configurable:true,
  get(){return this.kids.map(ser).join('');},
  set(h){const kids=H_parse(h);kids.forEach(k=>{if(k instanceof El)k.parentNode=this;});this.kids=kids;}});
function H_one(e,part){
  const tag=part.match(/^[\w-]+/); if(tag&&tag[0].toLowerCase()!==e.tag)return false;
  const bare=part.replace(/\[[^\]]*\]/g,'');
  for(const m of bare.matchAll(/#([\w-]+)/g))if(e.id!==m[1])return false;
  for(const m of bare.matchAll(/\.([\w-]+)/g))if(!e.classList.contains(m[1]))return false;
  if(bare.includes(':checked')&&!e.checked)return false;
  for(const m of part.matchAll(/\[([\w-]+)(?:=['"]?([^'"\]]*)['"]?)?\]/g))
    if(!(m[1] in e.attrs)||(m[2]!==undefined&&e.attrs[m[1]]!==m[2]))return false;
  return true;
}
El.prototype.matches=function(sel){
  return sel.split(',').some(chain=>{
    const parts=chain.trim().split(/[\s>]+/);
    if(!H_one(this,parts[parts.length-1]))return false;
    let e=this.parentNode;
    for(let i=parts.length-2;i>=0;i--){while(e&&!H_one(e,parts[i]))e=e.parentNode;if(!e)return false;e=e.parentNode;}
    return true;
  });
};
El.prototype.querySelectorAll=function(sel){
  const out=[];const walk=e=>e.children.forEach(c=>{if(c.matches(sel))out.push(c);walk(c);});walk(this);return out;};
function H_dispatch(target,type){
  let stopped=false;
  const ev={type,target,key:'',button:0,stopPropagation(){stopped=true;},preventDefault(){}};
  for(let e=target;e&&!stopped;e=e.parentNode)(e.listeners[type]||[]).forEach(f=>f(ev));
  if(!stopped)H_listen.filter(([t])=>t===type).forEach(([t,f])=>f(ev));
}
ROOT.querySelectorAll('input').forEach(H_numberInput);
"""

_DRIVER_JS = r"""
function H_need(sel,from){const e=(from||ROOT).querySelector(sel);if(!e)throw new Error('HARNESS: 要素が無い '+sel);return e;}
const H_text=e=>e.textContent.trim();
const H_head=th=>H_text(th).replace(/[▲▼⚑]/g,'').trim();
function H_rows(id){
  const t=H_need('#'+id), heads=t.querySelectorAll('thead th').map(H_head), out=[];
  t.querySelectorAll('tbody tr').forEach(tr=>{
    const a=tr.querySelectorAll('a').find(x=>H_text(x)==='詳細'); if(!a)return;
    const cells={}; tr.children.forEach((td,i)=>{cells[heads[i]]=H_text(td);});
    const star=tr.querySelectorAll('button').map(H_text).find(x=>x==='★'||x==='☆')||'';
    out.push({url:a.attrs.href,cells,star});
  });
  return out;
}
const H_links=id=>H_need('#'+id).querySelectorAll('a').map(a=>a.attrs.href);
function H_snap(extra){
  return Object.assign({main:H_rows('mainTbl'),new:H_rows('newTbl'),fav:H_rows('favTbl'),hidden:H_rows('hiddenTbl'),
    cnt:H_text(H_need('#cnt')),cntTop:H_text(H_need('#cntTop')),ng:H_links('secNg'),gone:H_links('secGone'),
    summary:H_text(H_need('#secSummary')),carry:H_text(H_need('#carryLine')),
    priceMin:H_need('#priceMinInput').value,priceMax:H_need('#priceMaxInput').value,
    storage:Object.fromEntries(H_store)},extra||{});
}
function H_button(label,from){
  const b=(from||ROOT).querySelectorAll('button').find(x=>H_text(x)===label);
  if(!b)throw new Error('HARNESS: ボタンが無い '+label);return b;
}
function H_openColumn(header){
  const th=H_need('#mainTbl').querySelectorAll('thead th').find(x=>H_head(x)===header);
  if(!th)throw new Error('HARNESS: 列が無い '+header);
  H_dispatch(th,'click'); return H_need('#popup');
}
const H_STEP={
  tab:label=>{H_dispatch(H_button(label),'click');},
  press:(table,url,label,text)=>{
    const rows=H_need('#'+table+'Tbl').querySelectorAll('tbody tr').filter(tr=>
      tr.querySelectorAll('a').some(a=>H_text(a)==='詳細'&&a.attrs.href===url)&&(!text||H_text(tr).includes(text)));
    if(rows.length!==1)throw new Error('画面: '+table+' の表の行が '+rows.length+' 件で押せない '+url);
    const labels=label==='★'?['★','☆']:[label];
    const b=rows[0].querySelectorAll('button').find(x=>labels.includes(H_text(x)));
    if(!b)throw new Error('画面: 行にボタンが無い '+label);
    H_dispatch(b,'click');
  },
  type:(id,value)=>{const e=H_need('#'+id);e.value=value;H_dispatch(e,'input');},
  column:(header,values)=>{
    const pop=H_openColumn(header), boxes=pop.querySelectorAll('input[type=checkbox]');
    values.forEach(v=>{if(!boxes.some(b=>b.value===v))throw new Error('画面: 絞り込みの選択肢が無い '+v+' / '+boxes.map(b=>b.value));});
    boxes.forEach(b=>{b.checked=values.includes(b.value);});
    H_dispatch(H_button('適用',pop),'click');
  },
  options:header=>{
    const pop=H_openColumn(header), values=pop.querySelectorAll('input[type=checkbox]').map(b=>b.value);
    H_dispatch(H_button('閉じる',pop),'click'); return {options:values};
  },
  sort:(header,dir)=>{
    const pop=H_openColumn(header);
    const b=pop.querySelectorAll('button').find(x=>H_text(x).includes(dir));
    H_dispatch(b,'click');
  },
  reset:()=>{H_dispatch(H_button('条件をリセット'),'click');},
};
async function H_settle(){
  for(let i=0;i<5;i++){
    await new Promise(r=>setImmediate(r));
    for(const [id,[f,ms]] of [...H_timers])if(ms<5000){H_timers.delete(id);f();}
  }
}
(async()=>{
  await H_settle();
  const out=[H_snap()];
  for(const [name,...args] of STEPS){const extra=H_STEP[name](...args);await H_settle();out.push(H_snap(extra));}
  process.stdout.write(JSON.stringify(out),()=>process.exit(0));
})().catch(e=>{process.stderr.write(String(e&&e.stack||e));process.exit(1);});
"""


class Snap(dict):
    """ある時点の画面。main/new/fav/hidden は表の行 {url, cells, star} の並び。"""

    def urls(self, table="main"):
        return [r["url"] for r in self[table]]

    def row(self, url, table="main"):
        found = [r for r in self[table] if r["url"] == url]
        assert len(found) == 1, f"{table} の {url} の行が {len(found)} 件: {self.urls(table)}"
        return found[0]

    def marks(self, key):
        """保存されている印の値（契約の形 {bdk, snap} の配列）。"""
        entries = json.loads(self["storage"].get(key, "[]"))
        assert all(set(e) == {"bdk", "snap"} for e in entries), f"保存の形が {{bdk, snap}} でない: {entries}"
        return [e["bdk"] for e in entries]

    def price(self):
        return json.loads(self["storage"][PRICE])

    @property
    def total(self):
        m = re.search(r"全(\d+)件中", self["cnt"])
        assert m, self["cnt"]
        return int(m.group(1))


def stored(**values):
    """localStorage の初期値（値は JSON にして入れる）。"""
    return {k: json.dumps(v, ensure_ascii=False) for k, v in values.items()}


def plain_marks(*keys):
    """画面の外で付けた印（保存してある内容は無し）。"""
    return [{"bdk": k, "snap": None} for k in keys]


def browse(result, *steps, tab=SARACHI, storage=None, server=None):
    """報告ページを開いて steps を順に行う。戻り値は [開いた直後, 1手目の後, …] の Snap。

    storage は localStorage の生の値（前に開いた Snap["storage"] をそのまま渡すと読み直し）。
    server を渡すと ?u=ken で開き、状態APIの GET がその state を返す。
    """
    tree = _Tree()
    tree.feed(result.html)
    script = "\n;\n".join(re.findall(r"<script[^>]*>(.*?)</script>", result.html, re.S))
    store = dict(storage or {})
    store["akiyawatch_tab"] = json.dumps(TAB_IDS[tab])
    if server is not None:
        store["akiyawatch_ukey"] = "ken"
    js = "\n".join([
        "const TREE=" + json.dumps(tree.root, ensure_ascii=False) + ";",
        "const STORE=" + json.dumps(store, ensure_ascii=False) + ";",
        "const SERVER=" + json.dumps(server, ensure_ascii=False) + ";",
        "const STEPS=" + json.dumps([list(s) for s in steps], ensure_ascii=False) + ";",
        _DOM_JS, _PATCH_JS, script, _DRIVER_JS,
    ])
    out = subprocess.run([NODE, "-"], input=js, capture_output=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr[-1500:]
    return [Snap(s) for s in json.loads(out.stdout)]


class ScreenWorld(World):
    """見出しを掲載ごとに指定でき、filters に項目を足せる World。"""

    def _record(self, base_url, it, filters):
        import watch

        extra = dict(it["extra"])
        url = base_url + it["slug"]
        text = extra.pop("headline", None) or f"売地 {it['slug']}"
        return watch._make_record(url, text, it["price"], it["area"], False, text, filters,
                                  location=it["loc"], **extra)

    def set_filters(self, **extra):
        path = self.base / "urls.yaml"
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
        config["filters"].update(extra)
        path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")

    def url(self, sid, slug):
        return next(s["url"] for s in self.sites if s["id"] == sid) + slug


def prop(result, sid, slug):
    """巡回の結果から掲載1件（url の末尾が slug）。"""
    found = [p for p in result.row(sid)["props"] if p["url"].endswith("/" + slug)]
    assert len(found) == 1, f"{sid} の {slug} が {len(found)} 件"
    return found[0]


def house(slug, loc=LOC, price=500, area=500, kind="中古戸建", **extra):
    """家付きの掲載（中古戸建・古家付き土地・空き家）。"""
    if kind == "古家付き土地":
        extra.setdefault("headline", f"古家付き売地 {slug}")
    return item(slug, loc, price=price, area=area, default_type=kind, **extra)


def land(slug, loc=LOC, price=500, area=500, **extra):
    return item(slug, loc, price=price, area=area, **extra)


def rent(slug, loc=LOC, price=10, area=100):
    return item(slug, loc, price=price, area=area, shubetsu_override="賃貸戸建", madori="4LDK")
