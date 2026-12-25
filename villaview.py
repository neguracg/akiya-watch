"""別荘地の判定（villa.py）を巡回の記録・画面・CSVへ渡し、画面の「別荘地を除く」切替を動かす。

# @owns 画面の「別荘地を除く」切替（状態・件数・目印）と、判定の結果を記録・画面・CSVへ渡す形

契約の正本: docs/tasks/20261225_r13_contract.md の P4・P7（説明欄と題名の先頭の名前は 20261226_ho06_contract.md の Q・R・V）。判定そのものは villa.py だけが持ち、ここは呼ぶだけ。
辞書は run()・rebuild() の初めに1回読み、filters に載せて _make_record と報告へ渡す（attach）。
辞書を載せていない filters では、何も足さない。説明文の引用は、記録にもページにも入れない。
"""
import logging
from pathlib import Path

import villa

KEY = "_villa"                      # filters に載せる辞書の項目名
_PATH = ("data", "villa", "villa_areas.csv")
_USED = "確認済"
_UNNAMED = "「別荘地内」などの記載があります（名前は辞書にありません）"


def attach(filters: dict, base_dir: Path) -> None:
    dic = villa.load(base_dir.joinpath(*_PATH))
    if dic.error:
        logging.getLogger("akiya-watch").warning(f"別荘地の辞書が使えない（除外エリアは今のとおり働く）: {dic.error}")
    filters[KEY] = dic


def comment_of(card, selector: str) -> str:
    """カードの説明の要素の文字（契約Q1・V5）。当たった要素を改行でつなぎ、要素の中の空白と<br>は半角空白にする。"""
    texts = (" ".join(el.get_text(" ").split()) for el in card.select(selector))
    return "\n".join(t for t in texts if t)


def judged(filters: dict, machi, location, headline, description, comment="") -> dict:
    """巡回した掲載に付ける3項目（所在地・見出し・カードの全文・説明欄で判定する）。"""
    dic = filters.get(KEY)
    if dic is None:
        return {}
    return villa.judge(dic, machi=machi, location=location, headline=headline, description=description,
                       comment=comment)


def csv_value(dic, p: dict) -> str:
    """CSVの「別荘地」列。確定の名前（複数は「・」）。賃貸は空。"""
    if dic is None or p.get("tab") == "rent" or villa.level(dic, p) != villa.CONFIRMED:
        return ""
    return "・".join(villa.names(dic, p))


def config(filters: dict):
    """画面の CONFIG.villa。辞書を載せていなければ None（切替を出さない）。"""
    dic = filters.get(KEY)
    if dic is None:
        return None
    if dic.error:   # ファイルの場所（実行した端末の絶対パス）は公開ページに出さない
        kind, _, detail = dic.error.partition(": ")
        reasons = {"ValueError": detail, "FileNotFoundError": "辞書のファイルがありません"}
        return {"error": f"別荘地の辞書が使えません（{reasons.get(kind, '辞書のファイルを読めません')}）"}
    return {"error": "", "names": [n for a in dic.areas.values() if a["status"] == _USED
                                   for n in (a["name"], *a["aliases"])]}


def row_html(filters: dict) -> str:
    """検索条件の「除外エリア」の下の置き場。中身は更地・家付き土地のタブでだけ JS が入れる。"""
    return "" if filters.get(KEY) is None else "<div class='prow' id='villaRow' style='display:none'></div>"


def _why(item: dict) -> str:
    basis, where = item["basis"], item["where"]
    if basis == "A":
        return "所在地に名前"
    if basis == "B":
        return f"{where}に「内」などの記載"
    if basis == "C":
        return "見出しが名前と種類だけ"
    if basis == "T":
        return "題名の先頭に名前（所在地の大字も一致）"
    return f"{where}に名前（近く・外などの書き方）" if basis == "N" else f"{where}に名前"


def _listing(dic, p: dict):
    """掲載1件の (level, 名前, 根拠の行)。"""
    level = villa.level(dic, p)
    if level not in (villa.CONFIRMED, villa.UNKNOWN):
        return level, [], []
    names = villa.names(dic, p)
    saved = p if p.get("villa_dict") == dic.version else villa.judge(
        dic, machi=p.get("machi"), location=p.get("location"), headline=p.get("text"))
    lines = [f"{dic.areas[v['id']]['name']}：{_why(v)}" for v in saved.get("villa") or []
             if dic.areas.get(v["id"], {}).get("name") in names]
    if not lines and saved.get("villa_unnamed"):
        lines = [_UNNAMED]
    return level, names, lines


def _row_key(d: dict):
    """画面で1行にまとまる単位（listrows.py の _dk と同じ: 所在地+面積+価格）。所在地が無ければまとめない。"""
    loc = d["loc"]
    return ("".join(loc.replace("静岡県", "", 1).split()), d["area"], d["price"]) if loc else id(d)


def annotate(filters: dict, props: list, data: list) -> None:
    """ページの掲載（data。props と同じ並び）へ判定を足す。

    vm=確定 c／不明 u、vn=名前、vw=根拠の行、vs=未再判定、vg=行として確定（villa.group_confirmed）。
    """
    dic = filters.get(KEY)
    if dic is None or dic.error:
        return
    rows = {}
    for p, d in zip(props, data):
        if d["tab"] == "rent":
            continue
        level, names, lines = _listing(dic, p)
        if level == villa.STALE:
            d["vs"] = 1
        elif level in (villa.CONFIRMED, villa.UNKNOWN):
            d.update(vm="c" if level == villa.CONFIRMED else "u", vn=names, vw=lines)
        rows.setdefault(_row_key(d), []).append((p, d))
    for members in rows.values():
        if not villa.group_confirmed(dic, [p for p, _ in members]):
            continue
        confirmed = [d for _, d in members if d.get("vm") == "c"]
        shared = {"n": list(dict.fromkeys(n for d in confirmed for n in d["vn"])),
                  "w": list(dict.fromkeys(x for d in confirmed for x in d["vw"]))}
        for _, d in members:
            d["vg"] = shared


# 目印は所在地の下の行に出す（所在地の欄は幅を超えると省略記号で切れるため。表の列は増やさない）
# 狭い画面は1行にして省略記号（行が伸びすぎないように。全文は押すと出る）
CSS = (
    ".listtbl .villamark{display:block;white-space:normal;margin:1px 0 0;padding:0 3px;font-size:10px;"
    "line-height:1.3;text-align:left;border:1px solid #b08968;border-radius:3px;background:#fff7ec;"
    "color:#6b4a2b;cursor:pointer;}"
    ".arow.delegated label{color:#999;}.arow .villanote{display:block;color:#999;font-size:11px;}"
    "@media(max-width:700px){.listtbl .villamark{width:100%;box-sizing:border-box;white-space:nowrap;"
    "overflow:hidden;text-overflow:ellipsis;}}"
)

# watch の _FILTER_JS より前に連結する。S・curExareas・render・placePopup は呼ぶ時点で使える
JS = r"""
const VILLA=CONFIG.villa||null;   // {error, names(確認済の名前と別名)}
const vnorm=s=>String(s).normalize('NFKC').replace(/\s+/g,'');
const VILLA_NAMES=new Set(((VILLA&&VILLA.names)||[]).map(vnorm));
let VILLA_IGNORE=false;  // 「切替だけをOFFにした時」の行数を数える間だけ true
function villaOn(tab){return !!VILLA&&!VILLA.error&&(tab==='sarachi'||tab==='ie');}
// 保存・送信・受信で使う形。真偽値でない値は無い物として扱う
function villaValues(v){
  const o={};
  if(v&&typeof v==='object'&&!Array.isArray(v))['sarachi','ie'].forEach(t=>{if(typeof v[t]==='boolean')o[t]=v[t];});
  return o;
}
function villaOperated(){return villaValues(lsGet(LS_VILLA,null))[S.tab];}  // 操作していなければ undefined
// 未操作の初期値: 既定の別荘地名を自分で外した・消した人は OFF、ほかは ON
function villaInitial(){
  const list=curExareas();
  return !(CONFIG.exareas||[]).some(n=>VILLA_NAMES.has(vnorm(n))&&!list.some(a=>a.name===n&&a.on));
}
function villaChecked(){const v=villaOperated();return v===undefined?villaInitial():v;}
// 除外エリアのうち別荘地の名前の項目は、切替を操作して OFF にした時だけ働かない（未操作の見え方は変えない）
function villaFreed(name){return villaOn(S.tab)&&VILLA_NAMES.has(vnorm(name))&&(VILLA_IGNORE||villaOperated()===false);}
function villaHides(g){return villaOn(S.tab)&&!VILLA_IGNORE&&villaChecked()&&g.listings.some(d=>d.vg);}
const VILLA_ROW="<label title='別荘地の中にあると確認できた物件を一覧から隠します'>"
  +"<input type='checkbox' id='villaChk'> <b>別荘地を除く</b></label> <span id='villaNote' class='cnt'></span>";
// 切替の行と件数。戻り値は件数表示の後ろに足す文。states は今の条件で出せる行
function renderVilla(states){
  const row=document.getElementById('villaRow');
  if(!VILLA||!row)return '';
  const sale=S.tab==='sarachi'||S.tab==='ie';
  row.style.display=sale?'':'none';
  if(!sale){row.innerHTML='';return '';}   // 対象外のタブには、隠れた部品も置かない
  if(!row.firstChild)row.innerHTML=VILLA_ROW;
  const box=document.getElementById('villaChk'), note=document.getElementById('villaNote');
  if(VILLA.error){box.checked=false;box.disabled=true;note.textContent=VILLA.error;return '';}
  box.disabled=false; box.checked=villaChecked();
  const shown=states.filter(s=>!s.hidden);
  let n=0;
  if(box.checked){
    VILLA_IGNORE=true;
    try{n=GROUPS.map(rowState).filter(s=>s&&!s.hidden).length-shown.length;}finally{VILLA_IGNORE=false;}
  }
  const stale=shown.filter(s=>!s.g.listings.some(d=>d.vg)&&s.g.listings.some(d=>d.vs)).length;
  note.textContent=[n>0?n+'件を除外中':'',stale>0?stale+'件は次の巡回で判定し直します':''].filter(Boolean).join(' / ');
  return n>0?'・別荘地'+n+'件を除外中':'';
}
(function(){
  const row=document.getElementById('villaRow'); if(!row)return;
  row.addEventListener('change',e=>{
    const box=e.target;
    if(box.id!=='villaChk'||!villaOn(S.tab))return;
    const v=villaValues(lsGet(LS_VILLA,null)); v[S.tab]=!!box.checked;   // 操作したタブだけ持つ
    lsSave(LS_VILLA,v); render();
  });
})();
// 除外エリアの編集画面の1行に付ける説明（切替に従う項目だけ）
function villaAreaNote(name){
  if(!villaOn(S.tab)||!VILLA_NAMES.has(vnorm(name)))return '';
  const unused=villaOperated()===undefined&&!villaInitial();
  return "<span class=villanote>"+(unused?'切替を使うと、別荘地の切替に含まれます':'別荘地の切替に含まれます')+"</span>";
}
// 所在地の後ろの目印。押すと名前と根拠の種類を出す（原文は持たない）
function villaMark(d){
  const m=d.vg?'c':d.vm;
  if(!m||!villaOn(S.tab)||d._i==null)return '';
  const label=m==='c'?'別荘地: '+(d.vg?d.vg.n:d.vn).join('・'):'別荘地かも';
  return "<button type=button class=villamark data-i='"+d._i+"'>"+esc(label)+"</button>";
}
function villaClick(e){
  const btn=e.target.closest('.villamark'); if(!btn)return false;
  e.stopPropagation();
  const d=DATA[btn.dataset.i], lines=d.vg?d.vg.w:d.vw, pop=document.getElementById('popup');
  pop.innerHTML="<div class=pr><b>"+((d.vg||d.vm==='c')?'別荘地の中の物件':'別荘地かもしれません')+"</b></div>"
    +(lines||[]).map(x=>"<div class=pr style='white-space:normal;max-width:260px'>"+esc(x)+"</div>").join('')
    +"<div class=pr><button data-act=close>閉じる</button></div>";
  pop.dataset.k='';
  placePopup(pop,btn);
  return true;
}
// 状態APIから受け取った切替の値。タブごとにマージし、サーバに無い操作済みの値は送り直す
// （古いページの送信は villa を知らずに全体を置き換えるため）
function mergeVilla(server){
  const theirs=villaValues(server), merged=Object.assign(villaValues(lsGet(LS_VILLA,null)),theirs);
  if(!Object.keys(merged).length)return;
  lsSaveRaw(LS_VILLA,merged);
  if(Object.keys(merged).some(t=>merged[t]!==theirs[t]))markPending('villa',merged,theirs);
}
"""
