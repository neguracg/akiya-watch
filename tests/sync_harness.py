# -*- coding: utf-8 -*-
"""R13 画面の独立試験（P3 未送信の印・P4 別荘地の切替）の道具。AW-20261225-HO02

watch.run が書いた報告の script を、node の中の「ブラウザ代わり」で動かす。
- localStorage は再読込（load）をまたいで残る。再読込は script をもう一度最初から動かす。
- 時計は偽物（advance で進める）。fetch は応答せず溜まり、試験が1件ずつ
  「サーバに届く」「画面に応答が返る」を別々に決める（古い送信が後から届く順を作れる）。
- サーバ（FakeServer）は今の state-api と同じで、PUT の state で全体を置き換える。
DOM と HTMLの読み取りは tests/test_carryover_js.py の代用品を読んで使い、
JSが innerHTML で作った部品を押せるように、ここで足す。
"""
import copy
import html as htmllib
import json
import re
import shutil
import subprocess
import threading
import urllib.parse

from carryover_harness import World, _real_filters, ok, site
from test_carryover_js import _DOM_JS, _Tree

NODE = shutil.which("node")

# ---------------------------------------------------------------- node 側
_EXTRA_JS = r"""
function parseHTML(h){
  const root={kids:[]}, st=[root];
  const re=/<!--[\s\S]*?-->|<\/([a-zA-Z][\w-]*)\s*>|<([a-zA-Z][\w-]*)((?:[^>"']|"[^"]*"|'[^']*')*)>|[^<]+|</g;
  let m;
  while((m=re.exec(h))){
    const top=st[st.length-1];
    if(m[1]){for(let i=st.length-1;i>0;i--)if(st[i].tag===m[1].toLowerCase()){st.length=i;break;}}
    else if(m[2]){
      const attrs={}, ar=/([^\s=\/"']+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g; let a;
      while((a=ar.exec(m[3])))attrs[a[1].toLowerCase()]=unesc(a[2]??a[3]??a[4]??'');
      const e=new El(m[2],attrs); e.checked='checked' in attrs;
      top.kids.push(e); if(top instanceof El)e.parentNode=top;
      if(!VOID.has(e.tag)&&!/\/\s*$/.test(m[3]))st.push(e);
    } else if(!m[0].startsWith('<!--'))top.kids.push({raw:m[0]});
  }
  return root.kids;
}
Object.defineProperty(El.prototype,'innerHTML',{configurable:true,
  set(h){this.kids=parseHTML(String(h));this.kids.forEach(k=>{if(k instanceof El)k.parentNode=this;});},
  get(){return this.kids.map(ser).join('');}});
El.prototype.insertAdjacentHTML=function(pos,h){parseHTML(String(h)).forEach(n=>this._adjacent(pos,n));};
Object.defineProperty(El.prototype,'disabled',{configurable:true,
  get(){return 'disabled' in this.attrs;},set(v){if(v)this.attrs.disabled='';else delete this.attrs.disabled;}});
const __match=El.prototype.matches;
El.prototype.matches=function(sel){return String(sel).split(',').some(s=>__match.call(this,s));};
ROOT.querySelectorAll('input').forEach(e=>{e.checked='checked' in e.attrs;});

const DOCL={}, WINL={};
function fire(target,type,extra){
  let stopped=false;
  const ev=Object.assign({type,target,button:0,defaultPrevented:false,
    stopPropagation(){stopped=true;},stopImmediatePropagation(){stopped=true;},
    preventDefault(){this.defaultPrevented=true;}},extra||{});
  const run=(obj,list)=>{ev.currentTarget=obj;(list||[]).slice().forEach(f=>f.call(obj,ev));
    if(typeof obj['on'+type]==='function')obj['on'+type](ev);};
  if(target instanceof El)for(let n=target;n&&!stopped;n=n.parentNode)run(n,n.listeners[type]);
  if(!stopped&&target!==globalThis)run(document,DOCL[type]);
  if(!stopped)run(globalThis,WINL[type]);
}
document.addEventListener=(t,f)=>{(DOCL[t]=DOCL[t]||[]).push(f);};
def('addEventListener',(t,f)=>{(WINL[t]=WINL[t]||[]).push(f);});
function press(el){
  if(el.disabled)return;
  const box=el.tag==='input'&&el.attrs.type==='checkbox';
  if(box)el.checked=!el.checked;
  fire(el,'click');
  if(box){fire(el,'input');fire(el,'change');}
}
El.prototype.click=function(){press(this);};

// ---- 外の世界（再読込をまたぐ物は __host が持つ）----
def('localStorage',__host.storage); def('sessionStorage',__host.session);
def('location',{search:__host.search,href:'https://example.invalid/'+__host.search});
def('fetch',__host.fetch); def('setTimeout',__host.setTimeout); def('clearTimeout',__host.clearTimeout);
def('setInterval',__host.setInterval); def('clearInterval',__host.clearTimeout);
def('requestAnimationFrame',f=>__host.setTimeout(f,16)); def('queueMicrotask',__host.queueMicrotask);
def('URLSearchParams',__host.URLSearchParams); def('AbortController',__host.AbortController);
def('AbortSignal',__host.AbortSignal); def('navigator',{userAgent:'test',onLine:true});
def('console',{log(){},warn(){},error(){},info(){},debug(){}});
const __RD=Date;
def('Date',class extends __RD{constructor(...a){if(a.length)super(...a);else super(__host.now());}static now(){return __host.now();}});

// ---- 試験から見る・触る口（画面に見える物だけ）----
const TABLES=['mainTbl','newTbl','favTbl','hiddenTbl'];
const SECTIONS=['secNg','secGone','secSummary'];
const strip=h=>unesc(h.replace(/<[^>]*>/g,' '));
const shown=e=>{for(let n=e;n;n=n.parentNode)if(n.hidden||n.style.display==='none')return false;return true;};
function rowsOf(id){
  return document.getElementById(id).querySelectorAll('tr').filter(tr=>!tr.closest('thead')&&!tr.closest('tfoot')
    &&tr.children.filter(c=>c.tag==='td').length>3);
}
function rowBy(id,token){
  const r=rowsOf(id).find(tr=>strip(ser(tr)).includes(token));
  if(!r)throw new Error('行が無い: '+id+' '+token);
  return r;
}
function villaBox(){
  const WORD='別荘地を除く';
  return ROOT.querySelectorAll('input').filter(e=>e.attrs.type==='checkbox'&&shown(e)).find(e=>{
    const lab=e.closest('label');
    const forLab=e.id?ROOT.querySelectorAll('label').find(l=>l.attrs.for===e.id):null;
    return [lab,forLab,e.parentNode].some(n=>n&&n.textContent.includes(WORD));
  })||null;
}
globalThis.__page={
  view(){
    const rows={},markup={};
    TABLES.forEach(id=>{rows[id]=rowsOf(id).map(tr=>strip(ser(tr)));});
    TABLES.concat(SECTIONS).forEach(id=>{markup[id]=document.getElementById(id).innerHTML;});
    const body=ser(BODY)+Object.values(DETACHED).map(ser).join('');
    return {rows,markup,text:strip(body)};
  },
  button(table,token,labels){
    const b=rowBy(table,token).querySelectorAll('button').find(x=>labels.includes(x.textContent.trim()));
    if(!b)throw new Error('ボタンが無い: '+table+' '+token+' '+labels);
    press(b);
  },
  mark(table,token,word){
    let found=null;
    const walk=e=>e.children.forEach(c=>{if(c.textContent.replace(/\s/g,'').replace(/：/g,':').includes(word)){found=c;walk(c);}});
    walk(rowBy(table,token));
    if(!found)throw new Error('目印が無い: '+token+' '+word);
    press(found);
  },
  tab(name){press(ROOT.querySelectorAll('.tab-btn').find(b=>b.dataset.tab===name));},
  input(id,value){const e=document.getElementById(id);e.value=String(value);fire(e,'input');fire(e,'change');},
  villa(){const b=villaBox();return b?{checked:!!b.checked,disabled:!!b.disabled}:null;},
  villaPress(){const b=villaBox();if(!b)throw new Error('「別荘地を除く」のチェックが無い');press(b);},
  press(word){
    const b=ROOT.querySelectorAll('button').find(x=>x.textContent.includes(word));
    if(!b)throw new Error('ボタンが無い: '+word);
    press(b);
  },
  leave(kind){
    if(kind==='pagehide'){fire(globalThis,'pagehide');return;}
    document.hidden=true;fire(document,'visibilitychange');document.hidden=false;
  },
};
"""

_DRIVER_JS = r"""
'use strict';
const vm=require('vm'), readline=require('readline');
let PAGE_SRC='', DOM_SRC='', EXTRA_SRC='', TREE_SRC='';
const store=new Map(), sess=new Map();
let quota=false, now=Date.parse('2026-12-25T09:00:00+09:00');
let page=null, pageNo=0, timers=[], timerNo=0;
const reqs=[]; let reported=0; const errors=[];
const drain=async()=>{for(let i=0;i<25;i++)await new Promise(r=>setImmediate(r));};
process.on('unhandledRejection',e=>{errors.push('unhandled: '+String(e&&e.stack||e));});
const mkStorage=(m,canFail)=>({
  getItem:k=>m.has(String(k))?m.get(String(k)):null,
  setItem:(k,v)=>{if(canFail&&quota){const e=new Error('quota');e.name='QuotaExceededError';throw e;}m.set(String(k),String(v));},
  removeItem:k=>{m.delete(String(k));}, clear:()=>m.clear(),
  key:i=>[...m.keys()][i]??null, get length(){return m.size;},
});
class Signal{constructor(){this.aborted=false;this.ls=[];this.reason=undefined;this.onabort=null;}
  addEventListener(t,f){if(t==='abort')this.ls.push(f);} removeEventListener(t,f){this.ls=this.ls.filter(x=>x!==f);}
  _abort(){if(this.aborted)return;this.aborted=true;this.ls.slice().forEach(f=>f({type:'abort'}));if(this.onabort)this.onabort({type:'abort'});}}
class Controller{constructor(){this.signal=new Signal();} abort(){this.signal._abort();}}
const named=name=>{const e=new Error(name);e.name=name;return e;};
function boot(search){
  const me=++pageNo; timers=[];
  const later=(f,ms,every,args)=>{const id=++timerNo;timers.push({id,at:now+Math.max(0,+ms||0),f,every,args,page:me});return id;};
  const host={
    search, storage:mkStorage(store,true), session:mkStorage(sess,false), now:()=>now,
    setTimeout:(f,ms,...a)=>later(f,ms,null,a), setInterval:(f,ms,...a)=>later(f,ms,Math.max(1,+ms||1),a),
    clearTimeout:id=>{timers=timers.filter(t=>t.id!==id);}, queueMicrotask,
    URLSearchParams, AbortController:Controller,
    AbortSignal:{timeout:ms=>{const s=new Signal();later(()=>s._abort(),ms,null,[]);return s;}},
    fetch:(url,opts)=>{
      opts=opts||{};
      const r={id:reqs.length+1,page:me,url:String(url),method:String(opts.method||'GET').toUpperCase(),
        key:decodeURIComponent(String(url).split('?')[0].split('/').pop()),
        body:opts.body===undefined?null:String(opts.body),keepalive:!!opts.keepalive,state:'open'};
      reqs.push(r);
      return new Promise((resolve,reject)=>{
        r.resolve=resolve; r.reject=reject;
        const s=opts.signal;
        if(s){const stop=()=>{if(r.state==='open'){r.state='aborted';reject(named('AbortError'));}};
          if(s.aborted)stop();else s.addEventListener('abort',stop);}
      });
    },
  };
  const ctx=vm.createContext({__host:host});
  page={no:me,ctx};
  vm.runInContext(TREE_SRC+DOM_SRC+EXTRA_SRC+PAGE_SRC,ctx,{filename:'page.js'});
}
async function advance(ms){
  const end=now+ms;
  for(let n=0;n<10000;n++){
    await drain();
    const due=timers.filter(t=>t.at<=end).sort((a,b)=>a.at-b.at||a.id-b.id)[0];
    if(!due)break;
    now=Math.max(now,due.at);
    if(due.every)due.at=now+due.every; else timers=timers.filter(t=>t!==due);
    due.f(...due.args);
  }
  now=end; await drain();
}
const COMMANDS={
  init(a){TREE_SRC='const TREE='+a.tree+';const STORE={};\n';DOM_SRC=a.dom+'\n';EXTRA_SRC=a.extra+'\n';PAGE_SRC=a.script;},
  load(a){boot(a.search);},
  async advance(a){await advance(a.ms);},
  storage(){return Object.fromEntries(store);},
  setStorage(a){if(a.value===null)store.delete(a.key);else store.set(a.key,a.value);},
  quota(a){quota=!!a.on;},
  respond(a){
    const r=reqs[a.id-1];
    if(!page||r.page!==page.no||r.state!=='open')return false;
    r.state='answered';
    if(a.error){r.reject(new TypeError('network error'));return true;}
    const J=vm.runInContext('JSON',page.ctx), text=JSON.stringify(a.body);
    r.resolve({ok:a.status>=200&&a.status<300,status:a.status,headers:{get:()=>null},
      json:()=>Promise.resolve(J.parse(text)),text:()=>Promise.resolve(text)});
    return true;
  },
  states(){return {page:page&&page.no,list:reqs.map(r=>({id:r.id,state:r.state,page:r.page}))};},
  call(a){return page.ctx.__page[a.name](...a.args);},
};
const rl=readline.createInterface({input:process.stdin});
let chain=Promise.resolve();
rl.on('line',line=>{chain=chain.then(async()=>{
  const c=JSON.parse(line); let out={ok:true};
  try{out.result=await COMMANDS[c.cmd](c.args||{});await drain();}
  catch(e){out={ok:false,error:String(e&&e.stack||e)};}
  out.requests=reqs.slice(reported).map(r=>({id:r.id,page:r.page,method:r.method,key:r.key,body:r.body,keepalive:r.keepalive}));
  reported=reqs.length;
  out.errors=errors.splice(0);
  process.stdout.write(JSON.stringify(out)+'\n');
});});
rl.on('close',()=>chain.then(()=>process.exit(0)));
"""


class HarnessError(RuntimeError):
    """道具か画面の script が壊れた（契約の不一致＝AssertionError と区別する）。"""


class Request:
    def __init__(self, d):
        self.id, self.page, self.method = d["id"], d["page"], d["method"]
        self.key, self.keepalive = d["key"], d["keepalive"]
        self.body = json.loads(d["body"]) if d["body"] is not None else None

    @property
    def state(self):
        """PUT が送った状態。"""
        return self.body["state"]

    def __repr__(self):
        return f"<{self.method} {self.key} #{self.id} page{self.page}>"


class FakeServer:
    """state-api の代わり。PUT は送られた state で全体を置き換える。"""

    def __init__(self):
        self.states = {}

    def arrive(self, req):
        """サーバに届く（画面への応答はしない）。"""
        if req.method == "PUT":
            self.states[req.key] = copy.deepcopy(req.state)

    def body(self, req):
        if req.method == "PUT":
            return {"ok": True, "updated_at": "2026-12-25T00:00:00+00:00"}
        state = copy.deepcopy(self.states.get(req.key))
        return {"state": state, "updated_at": None if state is None else "2026-12-25T00:00:00+00:00"}


class Browser:
    """1台の端末。localStorage を持ち、load のたびに画面を最初から動かす。"""

    def __init__(self, result, server, workdir):
        if NODE is None:
            raise HarnessError("node が無い")
        tree = _Tree()
        tree.feed(result.html)
        script = "\n;\n".join(re.findall(r"<script[^>]*>(.*?)</script>", result.html, re.S))
        driver = workdir / "driver.js"
        driver.write_text(_DRIVER_JS, encoding="utf-8")
        self.server, self.log, self.page = server, [], 0
        self.proc = subprocess.Popen([NODE, str(driver)], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, encoding="utf-8")
        self._watchdog = threading.Timer(120, self.proc.kill)
        self._watchdog.daemon = True
        self._watchdog.start()
        self._cmd("init", tree=json.dumps(tree.root, ensure_ascii=False), dom=_DOM_JS,
                  extra=_EXTRA_JS, script=script)

    def close(self):
        self._watchdog.cancel()
        if self.proc.poll() is None:
            self.proc.stdin.close()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def _cmd(self, cmd, **args):
        self.proc.stdin.write(json.dumps({"cmd": cmd, "args": args}, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise HarnessError("node が終了した")
        out = json.loads(line)
        self.log += [Request(d) for d in out["requests"]]
        if not out["ok"] or out["errors"]:
            raise HarnessError(out.get("error") or "\n".join(out["errors"]))
        return out.get("result")

    # ---- 端末と時間 ----
    def load(self, search="?u=ken", leave=True):
        """開く／再読込。leave なら前の画面の離脱を先に起こす（実ブラウザの順）。"""
        if self.page and leave:
            self.leave("hidden")
            self.leave("pagehide")
        self._cmd("load", search=search)
        self.page += 1
        return self

    def advance(self, ms):
        self._cmd("advance", ms=ms)

    def settle(self):
        """まとめ送りの待ちを過ぎ、通信の時間切れには届かない長さだけ進める。"""
        self.advance(1500)

    def leave(self, kind="pagehide"):
        self._call("leave", kind)

    def storage(self):
        return self._cmd("storage")

    def stored(self, key):
        raw = self.storage().get(key)
        return None if raw is None else json.loads(raw)

    def set_storage(self, key, value, raw=False):
        if value is not None and not raw:
            value = json.dumps(value, ensure_ascii=False)
        self._cmd("setStorage", key=key, value=value)

    def quota(self, on=True):
        self._cmd("quota", on=on)

    # ---- 通信 ----
    def open(self, method=None):
        """今の画面が出して、まだ応答も打ち切りもされていない通信。"""
        info = self._cmd("states")
        ids = {x["id"] for x in info["list"] if x["state"] == "open" and x["page"] == info["page"]}
        return [r for r in self.log if r.id in ids and method in (None, r.method)]

    def puts(self, key=None, since=0):
        return [r for r in self.log if r.method == "PUT" and r.id > since and key in (None, r.key)]

    def last_id(self):
        self._cmd("states")
        return self.log[-1].id if self.log else 0

    def reply(self, req, status=200, body=None):
        """応答だけを画面へ返す（サーバの中身は変えない）。"""
        return self._cmd("respond", id=req.id, status=status,
                         body=self.server.body(req) if body is None else body)

    def ok(self, req):
        """サーバに届いて、成功の応答が返る。"""
        self.server.arrive(req)
        self.reply(req)

    def lose(self, req):
        """通信エラー。"""
        self._cmd("respond", id=req.id, error=True, status=0, body=None)

    def serve(self, rounds=8):
        """通信が通る状態。出た順に1件ずつ成功させ、新しい通信が出なくなるまで進める。"""
        for _ in range(rounds):
            self.settle()
            waiting = self.open()
            if not waiting:
                return
            for r in waiting:
                self.ok(r)
        raise AssertionError("成功の応答を返し続けても送信が止まらない（無限に送り直している）")

    def offline(self, rounds=4):
        """通信が通らない状態。出ている通信を全部通信エラーにする。"""
        for _ in range(rounds):
            self.settle()
            for r in self.open():
                self.lose(r)

    # ---- 画面の操作と読み取り ----
    def _call(self, name, *args):
        return self._cmd("call", name=name, args=list(args))

    def star(self, token, table="mainTbl"):
        self._call("button", table, token, ["★", "☆"])

    def hide(self, token):
        self._call("button", "mainTbl", token, ["非表示"])

    def tab(self, name):
        self._call("tab", name)

    def input(self, element_id, value):
        self._call("input", element_id, value)

    def press(self, word):
        self._call("press", word)

    def mark(self, token, word, table="mainTbl"):
        self._call("mark", table, token, word)

    def villa(self):
        """切替のチェックの状態。無ければ None。"""
        return self._call("villa")

    def toggle_villa(self):
        assert self.villa() is not None, "「別荘地を除く」のチェックが画面に無い"
        self._call("villaPress")

    def view(self):
        v = self._call("view")
        v["text"] = re.sub(r"\s+", "", htmllib.unescape(v["text"]))
        v["rows"] = {t: [re.sub(r"\s+", "", r) for r in rows] for t, rows in v["rows"].items()}
        return v

    def has(self, token, table="mainTbl"):
        return any(token in r for r in self.view()["rows"][table])

    def starred(self, token):
        """お気に入りの欄に出ているか。"""
        return self.has(token, "favTbl")

    def is_hidden(self, token):
        """非表示の欄にあって、一覧に無いか。"""
        v = self.view()["rows"]
        return any(token in r for r in v["hiddenTbl"]) and not any(token in r for r in v["mainTbl"])


def snap_locs(state, item):
    """保存の形（{bdk,snap} の配列。契約 P1）から、印の付いた所在地。"""
    return sorted(e["snap"]["loc"] for e in (state or {}).get(item) or [] if e.get("snap"))


def short(loc):
    """画面の所在地の欄に出る形。"""
    return urllib.parse.unquote(loc).replace("静岡県", "")


# ---------------------------------------------------------------- 報告を作る
class VillaWorld(World):
    """World に、説明文（カード全文）・見出し・除外エリア・別荘地の辞書を足す。

    item(..., head="見出し", body="説明文") を渡せる。見出し（保存に残る）とカード全文（head＋body。
    判定にだけ使い保存しない）は、実際のアダプタと同じく分けて渡す。辞書は BASE_DIR/data/villa/villa_areas.csv。
    """

    def __init__(self, tmp_path, monkeypatch, sites, dictionary=None, exclude=()):
        self.exclude = list(exclude)
        super().__init__(tmp_path, monkeypatch, sites)
        self.dictionary = tmp_path / "data" / "villa" / "villa_areas.csv"
        self.write_dictionary(dictionary)

    def write_dictionary(self, text):
        if text is None:
            self.dictionary.unlink(missing_ok=True)
            return
        self.dictionary.parent.mkdir(parents=True, exist_ok=True)
        self.dictionary.write_text(text, encoding="utf-8")

    def set_stale(self, stale):
        import yaml
        filters = copy.deepcopy(_real_filters())
        filters.pop("house_towns", None)   # 本番の設定に左右されない（要る試験は set_filters で足す）
        filters["stale_display_days"] = stale
        filters["exclude_areas"] = self.exclude
        (self.base / "urls.yaml").write_text(
            yaml.safe_dump({"filters": filters, "sites": self.sites}, allow_unicode=True,
                           sort_keys=False), encoding="utf-8")

    def _record(self, base_url, it, filters):
        import watch
        extra = dict(it["extra"])
        head = extra.pop("head", f"売地 {it['slug']}")
        body = extra.pop("body", "")
        full = f"{head} {body}".strip()
        url = base_url + it["slug"]
        return watch._make_record(url, head, it["price"], it["area"], False, full, filters,
                                  location=it["loc"], **extra)


__all__ = ["Browser", "FakeServer", "HarnessError", "NODE", "VillaWorld", "ok", "short", "site",
           "snap_locs"]
