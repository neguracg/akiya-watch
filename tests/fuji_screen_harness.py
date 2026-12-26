# -*- coding: utf-8 -*-
"""富士山の列（F3）の画面の独立試験の部品。FUJI-20261226-HO02

tests/screen_harness.py の node の代用品をそのまま使い、後ろへ足りない物を足す（元のファイルは変えない）。
- 属性の onclick を実行する・捕捉の段の listener・insertAdjacentHTML を要素にする
- ページの <style> を読んで、説明（.tip）が見えるか・セルの色を計算する（押すと開く作り方を問わない）
- 富士山の列の小窓の操作と、セルの読み取り
CSSの置き方（横あふれ・字の大きさ）は対象外。
"""
import json
import re
import subprocess

from screen_harness import CAMP, NODE, TAB_IDS, Snap, _DRIVER_JS, _PATCH_JS
from test_carryover_js import _DOM_JS, _Tree

_MORE_DOM_JS = r"""
document.addEventListener=(t,f,o)=>{H_listen.push([t,f,o===true||!!(o&&o.capture)]);};
H_dispatch=function(target,type){
  let stopped=false, immediate=false;
  const ev={type,target,key:'',button:0,defaultPrevented:false,
    stopPropagation(){stopped=true;},stopImmediatePropagation(){stopped=true;immediate=true;},
    preventDefault(){this.defaultPrevented=true;}};
  const call=(f,obj)=>{if(!immediate){ev.currentTarget=obj;f.call(obj,ev);}};
  H_listen.filter(([t,f,c])=>t===type&&c).forEach(([t,f])=>call(f,document));
  for(let e=target;e&&!stopped;e=e.parentNode){
    immediate=false;
    if(e.attrs['on'+type])call(new Function('event',e.attrs['on'+type]),e);
    if(typeof e['on'+type]==='function')call(e['on'+type],e);
    (e.listeners[type]||[]).slice().forEach(f=>call(f,e));
  }
  if(!stopped){immediate=false;H_listen.filter(([t,f,c])=>t===type&&!c).forEach(([t,f])=>call(f,document));}
};
El.prototype.insertAdjacentHTML=function(pos,h){
  const kids=H_parse(String(h)), p=pos.toLowerCase(); kids.forEach(k=>{if(k instanceof El)k.parentNode=null;});
  if(p==='afterbegin'||p==='afterend')kids.reverse();
  kids.forEach(n=>this._adjacent(p,n));
};
Object.defineProperty(El.prototype,'firstElementChild',{configurable:true,get(){return this.children[0]||null;}});
Object.defineProperty(El.prototype,'lastElementChild',{configurable:true,get(){return this.children[this.children.length-1]||null;}});
Object.defineProperty(El.prototype,'childNodes',{configurable:true,get(){return this.kids;}});
const H_puts=[];
if(SERVER!==null){
  def('fetch',(url,o)=>{if(o&&o.method==='PUT')H_puts.push(JSON.parse(o.body).state);
    return Promise.resolve({ok:true,status:200,json:()=>Promise.resolve({state:(o&&o.method==='PUT')?null:SERVER})});});
}
"""

_MORE_STEPS_JS = r"""
function H_split(s){const out=[];let d=0,cur='';
  for(const c of s){if(c==='('||c==='[')d++;if(c===')'||c===']')d--;if(c===','&&!d){out.push(cur);cur='';}else cur+=c;}
  out.push(cur);return out.map(x=>x.trim()).filter(Boolean);}
function H_decls(body){const out={};String(body).split(';').forEach(d=>{const i=d.indexOf(':');if(i<0)return;
  let p=d.slice(0,i).trim().toLowerCase(),v=d.slice(i+1).trim();const imp=/!important/i.test(v);
  v=v.replace(/!important/i,'').trim();if(p==='background-color')p='background';out[p]=[v,imp];});return out;}
function H_media(head){return head.replace(/^@media/,'').split(',').some(part=>{
  if(/print/.test(part))return false;
  const conds=[...part.matchAll(/\(\s*([\w-]+)\s*(?::\s*([^)]+))?\)/g)];
  if(!conds.length)return /screen|all/.test(part);
  return conds.every(([_,k,v])=>k==='max-width'?innerWidth<=parseFloat(v):k==='min-width'?innerWidth>=parseFloat(v):false);});}
function H_spec(sel){const s=sel.replace(/:not\(([^)]*)\)/g,' $1 ');
  return (s.match(/#[\w-]+/g)||[]).length*10000
    +(s.match(/\.[\w-]+|\[[^\]]*\]|(?<!:):(?!:)[\w-]+/g)||[]).length*100
    +(s.replace(/\[[^\]]*\]|[#.:][\w-]+/g,' ').match(/(^|[\s>+~])[a-zA-Z][\w-]*/g)||[]).length;}
function H_parseCss(css){const out=[];let order=0;
  const walk=text=>{let i=0;while(i<text.length){
    const open=text.indexOf('{',i);if(open<0)break;
    const head=text.slice(i,open).trim();let depth=1,j=open+1;
    while(j<text.length&&depth){if(text[j]==='{')depth++;else if(text[j]==='}')depth--;j++;}
    const body=text.slice(open+1,j-1);
    if(head.startsWith('@media')){if(H_media(head))walk(body);}
    else if(!head.startsWith('@'))H_split(head).forEach(sel=>out.push({sel,spec:H_spec(sel),decls:H_decls(body),order:order++}));
    i=j;}};
  walk(css.replace(/\/\*[\s\S]*?\*\//g,''));return out;}
let H_cssRules=null;   // 画面を写すたびに読み直す（script が <style> を足しても拾う）
function H_rules(){
  if(!H_cssRules)H_cssRules=H_parseCss(CSS_TEXT+ROOT.querySelectorAll('style').map(e=>e.textContent).join('\n'));
  return H_cssRules;}
const H_HEAT=['#1a7d36','#66bb6a','#ffe082','#ffb74d','#ef9a9a'];
function H_attr(e,name){
  if(name.startsWith('data-')){const v=e.dataset[camel(name.slice(5))];if(v!==undefined)return String(v);}
  return e.attrs[name];}
function H_compound(e,part){
  const re=/(#[\w-]+)|(\.[\w-]+)|(\[[^\]]*\])|(::?[\w-]+(?:\((?:[^()]|\([^()]*\))*\))?)|(\*)|([\w-]+)/g;
  for(const m of part.matchAll(re)){
    if(m[1]){if(e.id!==m[1].slice(1))return false;}
    else if(m[2]){if(!e.classList.contains(m[2].slice(1)))return false;}
    else if(m[3]){const a=m[3].slice(1,-1).match(/^([\w-]+)(?:([~^$*|]?=)['"]?([^'"]*)['"]?)?$/);
      if(!a)return false;const v=H_attr(e,a[1]);if(v===undefined)return false;
      if(a[2]&&!(a[2]==='='?v===a[3]:a[2]==='^='?v.startsWith(a[3]):a[2]==='$='?v.endsWith(a[3]):v.includes(a[3])))return false;}
    else if(m[4]){const p=m[4], sib=e.parentNode?e.parentNode.children:[e];
      if(p.startsWith(':not(')){if(H_split(p.slice(5,-1)).some(x=>H_sel(e,x)))return false;}
      else if(p===':checked'){if(!e.checked)return false;}
      else if(p===':first-child'){if(sib[0]!==e)return false;}
      else if(p===':last-child'){if(sib[sib.length-1]!==e)return false;}
      else return false;}
    else if(m[6]){if(e.tag!==m[6].toLowerCase())return false;}
  }
  return true;}
function H_sel(e,sel){
  const t=sel.replace(/\s*(?<![\[\w])([>+])\s*/g,' $1 ').trim().split(/\s+/);
  if(t.includes('+')||t.includes('~'))return false;
  const rec=(el,i)=>{
    if(!H_compound(el,t[i]))return false;
    if(i===0)return true;
    if(t[i-1]==='>')return !!el.parentNode&&rec(el.parentNode,i-2);
    for(let a=el.parentNode;a;a=a.parentNode)if(rec(a,i-1))return true;
    return false;};
  return rec(e,t.length-1);}
function H_computed(e,prop){
  let best=null;
  const put=(v,w,o)=>{if(!best||w>best.w||(w===best.w&&o>=best.o))best={v,w,o};};
  H_rules().forEach(r=>{const d=r.decls[prop];if(d&&H_sel(e,r.sel))put(d[0],(d[1]?1e9:0)+r.spec,r.order);});
  const inline=H_decls(e.attrs.style||'')[prop];
  if(prop==='display'){
    if(e.style&&e.style.display)return e.style.display;
    if(inline&&inline[0]!=='none')put(inline[0],1e6,1e9);
  }else{
    const set=e.style&&(e.style[prop]||(prop==='background'&&e.style.backgroundColor));
    if(set)return set;
    if(inline)put(inline[0],(inline[1]?1e9:0)+1e6,1e9);
  }
  return best?best.v:'';}
function H_visible(e,top){
  for(let n=e;n;n=n.parentNode){
    const d=H_computed(n,'display');
    if(d==='none'||(n.hidden&&!d))return false;
    if(H_computed(n,'visibility')==='hidden'||H_computed(n,'opacity')==='0')return false;
    if(n===top)break;
  }
  return true;}
const H_walk=e=>[e,...e.children.flatMap(H_walk)];
const H_raw=k=>unesc(String(k.raw).replace(/<[^>]*>/g,''));
const H_allText=e=>e.kids.map(k=>k instanceof El?H_allText(k):H_raw(k)).join('');
const H_plain=e=>e.kids.map(k=>k instanceof El?(k.classList.contains('tip')?'':H_plain(k)):H_raw(k)).join('').trim();
function H_tr(table,url){
  const rows=H_need('#'+table+'Tbl').querySelectorAll('tbody tr').filter(tr=>
    tr.querySelectorAll('a').some(a=>H_text(a)==='詳細'&&a.attrs.href===url));
  if(rows.length!==1)throw new Error('画面: '+table+' の表の行が '+rows.length+' 件 '+url);
  return rows[0];}
const H_td=(tr,k)=>tr.children.find(x=>x.dataset.k===k)||null;
function H_fujiCell(tr){
  const td=H_td(tr,'fuji'); if(!td)return null;
  const all=H_walk(td);
  const one=c=>{const f=all.filter(x=>x.classList.contains(c));return f.length===1?H_plain(f[0]):null;};
  const inTip=x=>{for(let n=x;n&&n!==td;n=n.parentNode)if(n.classList.contains('tip'))return true;return false;};
  return {fujiv:one('fujiv'),fujis:one('fujis'),
    tips:all.filter(x=>x.classList.contains('tip')&&H_visible(x,td)).map(H_allText),
    titles:all.map(x=>x.attrs.title).filter(Boolean),
    heat:[...new Set(all.filter(x=>!inTip(x)).map(x=>String(H_computed(x,'background')).toLowerCase())
      .filter(v=>H_HEAT.includes(v)))],   // 色を td に付けても中の要素に付けても同じに読む
    look:all.filter(x=>!inTip(x)).map(x=>[x.tag,x.className,x.attrs.style||'',
      ...['background','color','opacity','filter'].map(p=>H_computed(x,p))].join('|')).join(' / '),
    marked:tr.classList.contains('marked')};}
const H_snapBase=H_snap;
H_snap=function(extra){
  H_cssRules=null;
  const fuji={};
  for(const t of ['main','new','fav','hidden']){
    fuji[t]={};
    H_need('#'+t+'Tbl').querySelectorAll('tbody tr').forEach(tr=>{
      const a=tr.querySelectorAll('a').find(x=>H_text(x)==='詳細'); if(a)fuji[t][a.attrs.href]=H_fujiCell(tr);});
  }
  const main=H_need('#mainTbl'), help=ROOT.querySelector('.fujihelp');
  return H_snapBase(Object.assign({fuji,
    headers:main.querySelectorAll('thead th').map(H_head),
    chips:H_need('#colChips').querySelectorAll('button').map(H_head),
    legend:main.querySelectorAll('tfoot').map(e=>e.textContent).join(''),
    helpShown:!!help&&H_visible(help),
    puts:H_puts.slice()},extra||{}));
};
const H_hit=e=>{H_dispatch(e,'click');};
Object.assign(H_STEP,{
  hit:(table,url)=>{const td=H_td(H_tr(table,url),'fuji');H_hit(td.querySelector('.fujiv')||td);},
  hitTip:(table,url)=>{const td=H_td(H_tr(table,url),'fuji');H_hit(H_need('.tip',td));},
  hitLoc:(table,url)=>{H_hit(H_td(H_tr(table,url),'loc'));},
  outside:()=>{H_hit(H_need('h1'));},
  popup:()=>{const pop=H_openColumn('富士山'), box=pop.querySelector('#fujiUnk');
    const got={fmin:H_need('#fmin',pop).value,fmax:H_need('#fmax',pop).value,unk:box?box.checked:null};
    H_hit(H_button('閉じる',pop));return {popup:got};},
  apply:(min,max,unk)=>{const pop=H_openColumn('富士山');
    H_need('#fmin',pop).value=min;H_need('#fmax',pop).value=max;
    if(unk!==null){const box=H_need('#fujiUnk',pop);if(box.checked!==unk){box.checked=unk;H_dispatch(box,'change');}}
    H_hit(H_button('適用',pop));},
  clear:()=>{H_hit(H_button('解除',H_openColumn('富士山')));},
  hasUnk:header=>{const pop=H_openColumn(header), got={hasUnk:!!pop.querySelector('#fujiUnk'),popText:H_text(pop)};
    H_hit(H_button('閉じる',pop));return got;},
  range:(header,min,max)=>{const pop=H_openColumn(header);
    H_need('#fmin',pop).value=min;H_need('#fmax',pop).value=max;H_hit(H_button('適用',pop));},
  passes:(cf,url)=>{const d=DATA.find(x=>x.url===url);return {passes:fujiPasses(cf,d)};},
});
"""


class Page(Snap):
    def cell(self, url, table="main"):
        cells = self["fuji"][table]
        assert url in cells, f"{table} の表に {url} の行が無い: {list(cells)}"
        assert cells[url] is not None, f"{table} の表に富士山の列が無い"
        return cells[url]


def browse(result, *steps, tab=CAMP, storage=None, server=None):
    """報告ページを開いて steps を順に行う。戻り値は [開いた直後, 1手目の後, …] の Page。"""
    tree = _Tree()
    tree.feed(result.html)
    script = "\n;\n".join(re.findall(r"<script[^>]*>(.*?)</script>", result.html, re.S))
    css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", result.html, re.S))
    store = dict(storage or {})
    store["akiyawatch_tab"] = json.dumps(TAB_IDS[tab])
    if server is not None:
        store["akiyawatch_ukey"] = "ken"
    js = "\n".join([
        "const TREE=" + json.dumps(tree.root, ensure_ascii=False) + ";",
        "const STORE=" + json.dumps(store, ensure_ascii=False) + ";",
        "const SERVER=" + json.dumps(server, ensure_ascii=False) + ";",
        "const STEPS=" + json.dumps([list(s) for s in steps], ensure_ascii=False) + ";",
        "const CSS_TEXT=" + json.dumps(css, ensure_ascii=False) + ";",
        _DOM_JS, _PATCH_JS, _MORE_DOM_JS, script, _DRIVER_JS, _MORE_STEPS_JS,
    ])
    out = subprocess.run([NODE, "-"], input=js, capture_output=True, encoding="utf-8", timeout=90)
    assert out.returncode == 0, out.stderr[-1500:]
    return [Page(s) for s in json.loads(out.stdout)]
