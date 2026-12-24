# -*- coding: utf-8 -*-
"""単位3の独立試験・画面側（契約 D6・D7、受入 C2〜C4・C6）。AKIYA-20261225-ERV02

watch.run が書いた reports/index.html の script を node で実際に動かし、描画結果だけを見る
（内部の関数名は使わない）。DOMの代用品は下の _DOM_JS。CSSによる見え方は対象外。
"""
import json
import re
import shutil
import subprocess
from html.parser import HTMLParser

import pytest

import watch
from carryover_harness import (LOC, LOC2, World, failed, item, md_forms, ok, partial, site)

_NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(_NODE is None, reason="node が無いので画面側の試験は省略")

_VOID = {"meta", "input", "br", "hr", "img", "link"}


class _Tree(HTMLParser):
    """生成HTMLの静的な部分を {tag, attrs, children} にする（script/style の中身は除く）。"""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.root = {"tag": "root", "attrs": {}, "children": []}
        self.stack = [self.root]
        self.skip = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip = True
            return
        node = {"tag": tag, "attrs": {k: (v or "") for k, v in attrs}, "children": []}
        self.stack[-1]["children"].append(node)
        if tag not in _VOID:
            self.stack.append(node)

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = False
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i]["tag"] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if not self.skip:
            self.stack[-1]["children"].append(data)

    def handle_entityref(self, name):
        self.handle_data(f"&{name};")

    def handle_charref(self, name):
        self.handle_data(f"&#{name};")


_DOM_JS = r"""
const VOID=new Set(['meta','input','br','hr','img','link']);
const escH=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
const unesc=s=>s.replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"').replace(/&#39;|&#x27;/g,"'").replace(/&amp;/g,'&');
const camel=s=>s.replace(/-(\w)/g,(_,c)=>c.toUpperCase());
class El{
  constructor(tag,attrs){
    this.tagName=String(tag).toUpperCase(); this.tag=String(tag).toLowerCase(); this.attrs=Object.assign({},attrs);
    this.kids=[]; this.parentNode=null; this.listeners={}; this.dataset={}; this.offsetHeight=0;
    for(const k in this.attrs)if(k.startsWith('data-'))this.dataset[camel(k.slice(5))]=this.attrs[k];
    this.style={display:/display\s*:\s*none/.test(this.attrs.style||'')?'none':'',setProperty(){}};
    this.value=this.attrs.value||''; this.checked=false; this.hidden='hidden' in this.attrs;
    const el=this, set=()=>new Set((el.attrs.class||'').split(/\s+/).filter(Boolean)), put=s=>{el.attrs.class=[...s].join(' ');};
    this.classList={add:(...c)=>{const s=set();c.forEach(x=>s.add(x));put(s);},
      remove:(...c)=>{const s=set();c.forEach(x=>s.delete(x));put(s);},
      contains:c=>set().has(c),
      toggle:(c,on)=>{const s=set();const want=on===undefined?!s.has(c):!!on;want?s.add(c):s.delete(c);put(s);return want;}};
  }
  get id(){return this.attrs.id||'';} set id(v){this.attrs.id=v;}
  get className(){return this.attrs.class||'';} set className(v){this.attrs.class=v;}
  get title(){return this.attrs.title||'';} set title(v){this.attrs.title=v;}
  setAttribute(k,v){this.attrs[k]=String(v);} getAttribute(k){return k in this.attrs?this.attrs[k]:null;}
  removeAttribute(k){delete this.attrs[k]; if(k==='hidden')this.hidden=false;}
  _node(x){ if(x instanceof El||(x&&x.raw!==undefined))return x; return {raw:escH(x)}; }
  _insert(i,items){
    const nodes=[];
    for(const it of items){const n=this._node(it); if(n instanceof El&&n.tag==='fragment'){nodes.push(...n.kids);} else nodes.push(n);}
    nodes.forEach(n=>{if(n instanceof El){n.remove();n.parentNode=this;}});
    this.kids.splice(i<0?this.kids.length:i,0,...nodes);
  }
  append(...x){this._insert(-1,x);} appendChild(x){this._insert(-1,[x]);return x;}
  prepend(...x){this._insert(0,x);}
  insertBefore(x,ref){const i=ref?this.kids.indexOf(ref):-1;this._insert(i,[x]);return x;}
  replaceChildren(...x){this.kids=[];this._insert(-1,x);}
  removeChild(x){x.remove();return x;}
  remove(){const p=this.parentNode;if(p){const i=p.kids.indexOf(this);if(i>=0)p.kids.splice(i,1);this.parentNode=null;}}
  _beside(off,items){const p=this.parentNode;if(p)p._insert(p.kids.indexOf(this)+off,items);}
  after(...x){this._beside(1,x);} before(...x){this._beside(0,x);}
  replaceWith(...x){this._beside(1,x);this.remove();}
  _adjacent(pos,n){({beforebegin:()=>this.before(n),afterbegin:()=>this.prepend(n),
    beforeend:()=>this.append(n),afterend:()=>this.after(n)})[pos.toLowerCase()]();}
  insertAdjacentHTML(pos,h){this._adjacent(pos,{raw:String(h)});}
  insertAdjacentText(pos,t){this._adjacent(pos,{raw:escH(t)});}
  insertAdjacentElement(pos,e){this._adjacent(pos,e);return e;}
  set innerHTML(h){this.kids=[{raw:String(h)}];}
  get innerHTML(){return this.kids.map(ser).join('');}
  set textContent(t){this.kids=[{raw:escH(t)}];}
  get textContent(){return unesc(this.innerHTML.replace(/<[^>]*>/g,''));}
  set innerText(t){this.textContent=t;} get innerText(){return this.textContent;}
  get parentElement(){return this.parentNode;}
  get children(){return this.kids.filter(k=>k instanceof El);}
  get firstChild(){return this.kids[0]||null;}
  get nextSibling(){const p=this.parentNode;return p?p.kids[p.kids.indexOf(this)+1]||null:null;}
  get nextElementSibling(){const p=this.parentNode;return p?p.children[p.children.indexOf(this)+1]||null:null;}
  addEventListener(t,f){(this.listeners[t]=this.listeners[t]||[]).push(f);}
  click(){const e={target:this,stopPropagation(){},preventDefault(){}};(this.listeners.click||[]).forEach(f=>f(e));}
  matches(sel){
    const last=sel.trim().split(/[\s>]+/).pop().replace(/:[\w-]+(\([^)]*\))?/g,'');
    const tag=last.match(/^[\w-]+/); if(tag&&tag[0].toLowerCase()!==this.tag)return false;
    for(const m of last.matchAll(/#([\w-]+)/g))if(this.id!==m[1])return false;
    for(const m of last.matchAll(/\.([\w-]+)/g))if(!this.classList.contains(m[1]))return false;
    for(const m of last.matchAll(/\[([\w-]+)(?:=['"]?([^'"\]]*)['"]?)?\]/g))
      if(!(m[1] in this.attrs)||(m[2]!==undefined&&this.attrs[m[1]]!==m[2]))return false;
    return true;
  }
  querySelectorAll(sel){const out=[];const walk=e=>e.children.forEach(c=>{if(sel.split(',').some(s=>c.matches(s)))out.push(c);walk(c);});walk(this);return out;}
  querySelector(sel){return this.querySelectorAll(sel)[0]||null;}
  closest(sel){for(let e=this;e;e=e.parentNode)if(e.matches(sel))return e;return null;}
  contains(x){for(let e=x;e;e=e.parentNode)if(e===this)return true;return false;}
  getBoundingClientRect(){return {left:0,top:0,right:0,bottom:0,width:0,height:0};}
}
function ser(n){
  if(!(n instanceof El))return n.raw;
  if(n.hidden||n.style.display==='none')return '';
  const a=Object.entries(n.attrs).map(([k,v])=>' '+k+'="'+escH(v)+'"').join('');
  return VOID.has(n.tag)?'<'+n.tag+a+'>':'<'+n.tag+a+'>'+n.kids.map(ser).join('')+'</'+n.tag+'>';
}
function build(j){const e=new El(j.tag,j.attrs);j.children.forEach(c=>e.append(typeof c==='string'?{raw:c}:build(c)));return e;}
const ROOT=build(TREE);
const HTML=ROOT.querySelector('html')||ROOT, BODY=ROOT.querySelector('body')||HTML;
const DETACHED={};
const def=(k,v)=>Object.defineProperty(globalThis,k,{value:v,configurable:true,writable:true});
const storage=init=>{const m=new Map(Object.entries(init));return{getItem:k=>m.has(k)?m.get(k):null,
  setItem:(k,v)=>{m.set(k,String(v));},removeItem:k=>{m.delete(k);}};};
def('document',{body:BODY,documentElement:HTML,hidden:false,
  getElementById:id=>ROOT.querySelector('#'+id)||DETACHED[id]||(DETACHED[id]=new El('div',{id})),
  querySelector:s=>ROOT.querySelector(s),querySelectorAll:s=>ROOT.querySelectorAll(s),
  createElement:t=>new El(t,{}),createTextNode:t=>({raw:escH(t)}),createDocumentFragment:()=>new El('fragment',{}),
  addEventListener(){}});
def('window',globalThis); def('addEventListener',()=>{}); def('innerWidth',1200); def('scrollX',0); def('scrollY',0);
def('location',{search:'',href:''}); def('localStorage',storage(STORE)); def('sessionStorage',storage({}));
def('fetch',()=>Promise.reject(new Error('no network')));
function snapshot(){
  const inner=id=>document.getElementById(id).innerHTML;
  return {view:ser(BODY)+Object.values(DETACHED).map(ser).join(''),main:inner('mainTbl'),hidden:inner('hiddenTbl'),
          summary:inner('secSummary'),count:document.getElementById('cnt').textContent};
}
"""


class _Rows(HTMLParser):
    """一覧表の行（tr[data-bdk]）ごとに、掲載サイト欄の文字・title と★の状態を取る。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.bdk, self.in_site = {}, None, False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "tr" and "data-bdk" in a:
            self.bdk = a["data-bdk"]
            self.rows[self.bdk] = {"text": "", "title": "", "fav": False}
        if self.bdk is None:
            return
        if tag == "td" and a.get("data-k") == "site":
            self.in_site = True
        if self.in_site and a.get("title"):
            self.rows[self.bdk]["title"] += " " + a["title"]
        classes = (a.get("class") or "").split()
        if "favbtn" in classes:
            self.rows[self.bdk]["fav"] = "on" in classes

    def handle_endtag(self, tag):
        if tag == "td":
            self.in_site = False
        if tag == "tr":
            self.bdk = None

    def handle_data(self, data):
        if self.in_site and self.bdk is not None:
            self.rows[self.bdk]["text"] += re.sub(r"\s+", "", data)


def _rows(fragment):
    p = _Rows()
    p.feed(fragment)
    return p.rows


def _text(fragment):
    out = []
    p = HTMLParser(convert_charrefs=True)
    p.handle_data = out.append
    p.feed(fragment)
    p.close()
    return re.sub(r"\s+", "", "".join(out))


def render(tmp_path, result, tab="sarachi", clicks=(), fav=(), hidden=()):
    """生成HTMLを動かし、[読み込み直後, clicks のタブを順に押した直後…] の描画を返す。"""
    tree = _Tree()
    tree.feed(result.html)
    script = "\n;\n".join(re.findall(r"<script[^>]*>(.*?)</script>", result.html, re.S))
    store = {"akiyawatch_tab": json.dumps(tab), "akiyawatch_fav": json.dumps(list(fav)),
             "akiyawatch_hidden": json.dumps(list(hidden))}
    js = "\n".join([
        "const TREE=" + json.dumps(tree.root, ensure_ascii=False) + ";",
        "const STORE=" + json.dumps(store, ensure_ascii=False) + ";",
        _DOM_JS, script, "const OUT=[snapshot()];",
        "for(const t of " + json.dumps(list(clicks)) + "){"
        "document.querySelectorAll('.tab-btn').find(b=>b.dataset.tab===t).click();OUT.push(snapshot());}",
        "process.stdout.write(JSON.stringify(OUT));",
    ])
    path = tmp_path / "page.js"
    path.write_text(js, encoding="utf-8")
    out = subprocess.run([_NODE, str(path)], capture_output=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr[-1500:]
    return json.loads(out.stdout)


@pytest.fixture
def make_world(tmp_path, monkeypatch):
    def _make(sites, stale=7):
        return World(tmp_path, monkeypatch, sites, stale)
    return _make


THREE = ("s_a", "s_b", "s_c")


def _three(make_world, n=2):
    """甲社・乙社（・丙社）が同じ物件を載せる。甲社が先に並ぶ＝代表。"""
    sites = [site(s, name) for s, name in zip(THREE[:n], ("甲社", "乙社", "丙社"))]
    w = make_world(sites)
    good = w.run({s: ok(item(s, LOC)) for s in THREE[:n]})
    return w, good


def _has_date(title, iso):
    """title の日付の書式は契約に無いので、YYYY-MM-DD と 月/日 のどちらも許す。"""
    return iso in title or _has_md(title, iso)


def _only_row(tmp_path, result):
    rows = _rows(render(tmp_path, result)[0]["main"])
    assert len(rows) == 1, f"重複掲載が1行にまとまっていない: {list(rows)}"
    return next(iter(rows.items()))


def _has_md(text, iso, suffix=""):
    return any(re.search(rf"(?<!\d){re.escape(m + suffix)}(?!\d)", text) for m in md_forms(iso))


# ---------------------------------------------------------------- D6 掲載サイト欄
def test_carried_representative_with_todays_listing(make_world, tmp_path):
    """D6・受入C4: 代表が前回分で当日の掲載が群にある → 日付と「ほか○○は本日確認」。"""
    w, _ = _three(make_world)
    w.age("s_a", 2)
    r = w.run(s_a=failed())
    _, row = _only_row(tmp_path, r)
    assert _has_md(row["text"], w.days_ago(2), "時点")
    assert re.search(r"ほか.+本日確認", row["text"])
    assert _has_date(row["title"], w.days_ago(2))
    assert r.data[0]["asof"] in md_forms(w.days_ago(2)) and r.data[1]["asof"] == ""


def test_carried_representative_without_todays_listing(make_world, tmp_path):
    """D6: 群に当日分が無ければ日付だけ。title に各掲載の取得日。"""
    w, _ = _three(make_world)
    w.age("s_a", 2)
    w.age("s_b", 3)
    r = w.run(s_a=failed(), s_b=failed())
    _, row = _only_row(tmp_path, r)
    assert _has_md(row["text"], w.days_ago(2), "時点")        # 代表の日付
    assert "本日確認" not in row["text"]
    assert _has_date(row["title"], w.days_ago(2)) and _has_date(row["title"], w.days_ago(3))


def test_carried_representative_with_stale_and_todays_members(make_world, tmp_path):
    """D6: 前回分の代表・前回分の掲載・当日の掲載が混ざる群。"""
    w, _ = _three(make_world, 3)
    w.age("s_a", 2)
    w.age("s_b", 3)
    r = w.run(s_a=failed(), s_b=failed())
    _, row = _only_row(tmp_path, r)
    assert _has_md(row["text"], w.days_ago(2), "時点")
    assert re.search(r"ほか.+本日確認", row["text"])
    assert _has_date(row["title"], w.days_ago(2)) and _has_date(row["title"], w.days_ago(3))


def test_single_carried_listing_shows_date(make_world, tmp_path):
    """D6・受入C1: 1件だけの群でも前回分は日付が出る。"""
    w, _ = _three(make_world, 1)
    w.age("s_a", 4)
    r = w.run(s_a=failed())
    _, row = _only_row(tmp_path, r)
    assert _has_md(row["text"], w.days_ago(4), "時点")
    assert "本日確認" not in row["text"]


def test_todays_representative_looks_as_before(make_world, tmp_path):
    """D6・受入C4: 代表が当日なら、群に前回分があっても欄の表示は全部成功の日と同じ。"""
    w, good = _three(make_world)
    before_bdk, before = _only_row(tmp_path, good)
    w.age("s_b", 2)
    r = w.run(s_b=failed())
    assert len(r.row("s_b")["props"]) == 1                    # 前提: 前回分が群にある
    bdk, row = _only_row(tmp_path, r)
    assert (bdk, row["text"]) == (before_bdk, before["text"])
    assert r.data[0]["asof"] == "" and r.data[1]["asof"] in md_forms(w.days_ago(2))


def test_all_success_day_is_unchanged(make_world, tmp_path):
    """D6・D7・受入C6: 全部成功の日は欄が今と同じで、日付も案内の1行も出ない。"""
    _, good = _three(make_world)
    view = render(tmp_path, good)[0]
    row = next(iter(_rows(view["main"]).values()))
    assert row["text"] == "甲社甲社ほか1件"                    # PC用・モバイル用の名前＋他の件数
    assert "甲社" in row["title"] and "乙社" in row["title"]
    text = _text(view["view"])
    assert "今日取れなかった" not in text and "本日確認" not in text
    assert not re.search(r"\d/\d+時点", text)


def test_representative_key_star_and_hidden_are_unchanged(make_world, tmp_path):
    """D6・D4・受入C3・C8: 前回分になっても代表の bdk・★・非表示は同じで、新着は増えない。"""
    sites = [site("s_a", "甲社"), site("s_b", "乙社")]
    w = make_world(sites)
    good = w.run(s_a=ok(item("a1", LOC), item("a2", LOC2)), s_b=ok(item("b1", LOC), item("b2", LOC2)))
    keys = [d["dk"] for d in good.data if d["url"].endswith(("/a1", "/a2"))]
    assert list(_rows(render(tmp_path, good)[0]["main"])) == keys     # 前提: 甲社が代表
    w.age("s_a", 2)
    w.age("s_b", 2)
    r = w.run(s_a=failed(), s_b=failed())
    view = render(tmp_path, r, fav=[keys[0]], hidden=[keys[1]])[0]
    main = _rows(view["main"])
    assert list(main) == [keys[0]] and main[keys[0]]["fav"]
    assert list(_rows(view["hidden"])) == [keys[1]]
    assert "新着0件" in re.sub(r"\s+", "", view["count"])


# ---------------------------------------------------------------- D7 今日取れなかったサイト
_LINE = re.compile(r"今日取れなかったサイトが(\d+)件あります（前回の内容を表示(\d+)件・表示なし(\d+)件）")


def _line(view):
    return set(_LINE.findall(_text(view["view"])))


def _seven_day_world(make_world):
    sites = [site("h_ok", "甲社"), site("h_recent", "乙社"), site("h_over", "丙社"),
             site("h_never", "丁社"), site("h_hold", "戊社", republish="hold"),
             site("r_recent", "己社", tab="rent", path="chintai"),
             site("r_ok", "庚社", tab="rent", path="chintai"), site("c_ok", "辛社", tab="camp")]
    w = make_world(sites)
    rent = lambda slug: ok(item(slug, LOC2, price=10, area=100, shubetsu_override="賃貸戸建",
                                madori="4LDK"))
    w.run(h_ok=ok(item("o1")), h_recent=ok(item("n1")), h_over=ok(item("v1")), h_never=failed(),
          h_hold=ok(item("d1")), r_recent=rent("r1"), r_ok=rent("r2"),
          c_ok=ok(item("c1", price=2000, area=1500)))
    for sid, n in (("h_ok", 1), ("h_recent", 2), ("h_over", 9), ("h_hold", 2), ("r_recent", 7),
                   ("r_ok", 1), ("c_ok", 1)):
        w.age(sid, n)
    return w


def test_line_counts_sites_of_current_tab(make_world, tmp_path):
    """D7: N・M・K はサイト数で、今のタブのサイトだけ。タブを切り替えると数え直す。"""
    w = _seven_day_world(make_world)
    r = w.run(h_recent=partial(), h_over=failed(), h_hold=failed(), r_recent=failed())
    sarachi, rent, camp, ie = render(tmp_path, r, clicks=["rent", "camp", "ie"])
    assert _line(sarachi) == {("4", "1", "3")}
    assert _line(rent) == {("1", "1", "0")}
    assert "今日取れなかった" not in _text(camp["view"])
    assert _line(ie) == {("4", "1", "3")}


def test_line_when_nothing_ran(make_world, tmp_path, monkeypatch):
    """D7・D2: 全サイト未実行でも数える。"""
    w = _seven_day_world(make_world)
    monkeypatch.setattr(watch, "RUN_WALLCLOCK_LIMIT", -1)
    r = w.run()
    sarachi, camp = render(tmp_path, r, clicks=["camp"])
    assert _line(sarachi) == {("5", "2", "3")}    # 前回分: h_ok・h_recent／出せない: over・never・hold
    assert _line(camp) == {("1", "1", "0")}       # c_ok は1日前の保存分


def test_summary_shows_last_success_of_over_limit_site(make_world, tmp_path):
    """受入C2・C6: 上限を超えたサイトは、サイト別サマリに最終成功日が出る。"""
    w = _seven_day_world(make_world)
    r = w.run(h_over=failed())
    summary = render(tmp_path, r)[0]["summary"]
    rows = [re.sub(r"<[^>]*>", "|", x) for x in re.findall(r"<tr\b[^>]*>.*?</tr>", summary, re.S)
            if "h_over" in x]
    assert len(rows) == 1
    assert w.days_ago(9) in rows[0] or _has_md(rows[0], w.days_ago(9))
