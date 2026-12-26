"""富士山可視度: 表の読込・状態・画面とCSVの文字。所在地→範囲の規則は fujiplace.py。

# @owns 富士山可視度の表（fuji_scores.json）の読込、状態の決定、画面とCSVへ渡す項目と文字
# @owns 大字名の一覧（fujimap oaza_scores.json）の読込と大字の一致（load_table・oaza_hit）

契約の正本: docs/tasks/20261226_fuji_contract.md の V・S。要件は docs/SPEC.md §14。

表は2つある。点数の表 data/fujimap/fuji_scores.json（fuji_table/ が作る。画面とCSVの値）と、
旧い表 data/fujimap/oaza_scores.json（今は大字名の辞書。地区の目印・別荘地の判定・tools/net_gain.py が使う）。
どちらが読めなくても、巡回・保存・ほかの列は変えない。
"""
import json
import re
from dataclasses import dataclass
from html import escape
from pathlib import Path

import fujiplace

DEFAULT_TABLE_PATH = Path(__file__).resolve().parent / "data" / "fujimap" / "oaza_scores.json"
SCORES_PATH = Path(__file__).resolve().parent / "data" / "fujimap" / "fuji_scores.json"
SCORES_VERSION = 1
UNREADABLE = "評価データを読めない"

# マップ本体と詳しい説明（fujimap docs/index.html・score.html）の公開先URL。
# 置き場が未決のため既定は None（未設定）。決まったらこの1行だけ書き換える。
# None のときは一覧にはリンクを出さず「PCのfujimapで見る」案内だけを出す。
DOC_BASE_URL = None

_KANJI_RE = re.compile(r"[一-鿿々]")  # CJK統合漢字（々含む）

_index_cache = None  # {city: {oaza: row}}。load_table() が実ファイルを読んで埋めるキャッシュ


def oaza_hit(oaza: str, text: str) -> bool:
    """大字名がtext中に単独の地名として出現するかを判定する（interest_groups の地区の目印用）。

    地番は「大字名+数字」で続くのが通常のため、一致直後が別の漢字だと「地名の続き」
    （＝実は別の大字）である疑いが強い。例: 御殿場市の対象大字「神山」は、一致直後に
    「平」が続く「神山平」（対象外の別の大字。2026-09-05実測で本番データに出現し発見）
    まで拾ってしまう。直後が「字」（大字+字+小字の継続。例:「深沢字二子」）のときだけは
    正しい継続として許容し、それ以外の漢字が続く場合は不一致として扱う。
    watch.py からは `from fujiview import oaza_hit as _oaza_hit` で参照する。
    """
    start = 0
    while True:
        idx = text.find(oaza, start)
        if idx == -1:
            return False
        tail = text[idx + len(oaza): idx + len(oaza) + 1]
        if not tail or tail == "字" or not _KANJI_RE.match(tail):
            return True
        start = idx + 1  # この出現は別地名の一部。次の出現を探す


def load_table(path=None):
    """oaza_scores.json を読み {city: {oaza: row}} の索引にして返す。

    path省略時は DEFAULT_TABLE_PATH をモジュール内キャッシュ付きで読む（プロセス内で
    実ファイルアクセスは1回だけ。2回目以降はキャッシュを返す）。path明示時は常にその
    ファイルで読み直し、以降のキャッシュもそれに置き換える（テストが fixture を注入する
    ための経路。他の呼び出し元は path を渡さない）。
    ファイルが無ければ空索引を返し、標準出力に1行だけ注意を出す（起動のたびに毎回ではなく、
    実際に読み込みを試みた＝キャッシュ未生成の時だけ）。
    """
    global _index_cache
    if path is None:
        if _index_cache is not None:
            return _index_cache
        path = DEFAULT_TABLE_PATH
    p = Path(path)
    if not p.exists():
        # cp932環境（Windowsコンソールのデフォルト）でも落ちないよう、この1行は
        # cp932にない記号（em dash等）を使わない（watch.py側のUTF-8 reconfigureが
        # 先に効いていない単体import・pytest実行時でも安全に出せるようにするため）。
        print(f"[fujiview] 大字名の一覧が見つかりません: {p}"
              "（地区の目印と別荘地の判定は、この一覧なしで続けます。data/fujimap/README.md 参照）")
        _index_cache = {}
        return _index_cache
    raw = json.loads(p.read_text(encoding="utf-8"))
    idx = {}
    for row in raw.get("rows", []):
        city, oaza = row.get("city"), row.get("oaza")
        if not city or not oaza:
            continue
        idx.setdefault(city, {})[oaza] = row
    _index_cache = idx
    return _index_cache


# tools/net_gain.py が大字の手前までを切るのに使う
_HEAD_CUT_RE = re.compile(r"[0-9０-９\-－‐ー、,，字（(「]")


# ---------------------------------------------------------------- 点数の表（V1）

@dataclass
class Scores:
    index: dict   # {市町: {"町丁": {名前: 行}, "大字": {名前: 行}, "市町": 行}}
    error: str    # 正常なら空


_scores_cache = None
_noticed = False


def _notice(text: str) -> None:
    """標準出力へ、実行につき1回だけ。件数分は出さない。"""
    global _noticed
    if not _noticed:
        _noticed = True
        print(f"[fujiview] {text}", flush=True)


def _index_of(rows: list) -> dict:
    """行でない物と、kind・city・name の欠けた行は、どの所在地とも結び付かないので入れない。"""
    index = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        kind, city, name = row.get("kind"), row.get("city"), row.get("name")
        if kind not in (fujiplace.CHOU, fujiplace.OOAZA, fujiplace.CITY):
            continue
        if not (isinstance(city, str) and city and isinstance(name, str)):
            continue
        entry = index.setdefault(city, {fujiplace.CHOU: {}, fujiplace.OOAZA: {}})
        if kind == fujiplace.CITY:
            entry[kind] = row
        elif name:
            entry[kind][name] = row
    return index


def _read_scores(path: Path) -> Scores:
    """理由の文には端末の絶対パスを入れない（画面と公開ログへ出さない）。"""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Scores({}, "評価の表のファイルがありません")
    except Exception as e:  # noqa: BLE001 表の障害を巡回へ波及させない（V4）
        return Scores({}, f"評価の表を読めません（{type(e).__name__}）")
    if not isinstance(raw, dict) or type(raw.get("version")) is not int or raw["version"] != SCORES_VERSION:
        return Scores({}, "評価の表の版が違います")
    rows = raw.get("rows")
    index = _index_of(rows) if isinstance(rows, list) else {}
    return Scores(index, "" if index else "評価の表に使える行がありません")


def load_scores(path=None) -> Scores:
    """path 省略時は SCORES_PATH を1回だけ読む。明示した時は読み直して、以後の覚えにする。"""
    global _scores_cache
    if path is None:
        if _scores_cache is not None:
            return _scores_cache
        path = SCORES_PATH
    _scores_cache = _read_scores(Path(path))
    if _scores_cache.error:
        _notice(f"{_scores_cache.error}。富士山の欄は全部「不明」にして続けます")
    return _scores_cache


# ---------------------------------------------------------------- 状態と項目（V2・V3・V4）

def state_of(n, na, mx) -> str:
    """ok・zero・part・none（設計§4の表）。状態はここだけで決める。"""
    if n == 0 or (na > 0 and mx == 0):
        return "none"
    if mx == 0:
        return "zero"
    return "part" if na > 0 else "ok"


def _none_fields(why: str) -> dict:
    return {"fuji": None, "fuji_max": None, "fuji_lo": None, "fuji_med": None, "fuji_n": None,
            "fuji_na": None, "fuji_n60": None, "fuji_nt": None, "fuji_g": None, "fuji_oaza": None,
            "fuji_lv": "", "fuji_st": "none", "fuji_why": why}


def _place_fields(place) -> dict:
    row = place.row
    fujiplace.check_row(row)
    n, na = row["n"], row["na"]
    state = state_of(n, na, row["max"])
    why = "" if state != "none" else ("評価できた点が無い" if n == 0 else "一部未評価")
    fields = _none_fields(why)
    fields.update(fuji_st=state, fuji_n=n, fuji_na=na, fuji_n60=row["n60"], fuji_nt=row["nt"],
                  fuji_g=row["g"], fuji_oaza=place.name, fuji_lv=place.level)
    if state != "none":
        fields.update(fuji=row["max"], fuji_max=row["max"], fuji_lo=row["min"], fuji_med=row["med"])
    return fields


def embed_fields(location: str, machi: str) -> dict:
    """画面の DATA へ埋め込む13項目。例外は外へ出さず、その物件だけ不明にする。"""
    try:
        scores = load_scores()
        if scores.error:
            return _none_fields(UNREADABLE)
        place = fujiplace.choose(scores.index, location, machi)
        return _none_fields(place.why) if place.why else _place_fields(place)
    except Exception as e:  # noqa: BLE001 1件の照合の失敗で巡回・ページ・CSVを止めない（V4）
        _notice(f"富士山の可視度を出せない掲載があります（{type(e).__name__}: {str(e)[:80]}）。その掲載だけ「不明」にします")
        return _none_fields(UNREADABLE)


def label(fields: dict) -> str:
    """画面の1段目の文字（V6）。JS の fujiLabel と同じ規則。"""
    state = fields.get("fuji_st")
    if state == "zero":
        return "0"
    if state not in ("ok", "part"):
        return "不明"
    lo, hi = fields["fuji_lo"], fields["fuji_max"]
    text = str(hi) if lo == hi else f"{lo}〜{hi}"
    return text + "＋" if state == "part" else text


def csv_fields(location: str, machi: str):
    """CSVの (表示, 最大) の2列。"""
    fields = embed_fields(location, machi)
    return label(fields), "" if fields["fuji_max"] is None else fields["fuji_max"]


def csv_extra(location: str, machi: str):
    """CSVの右端の (中央, 細かさ, 状態) の3列。"""
    fields = embed_fields(location, machi)
    state = {"ok": "評価済み", "zero": "評価済み", "part": "一部未評価"}.get(fields["fuji_st"], "不明")
    return "" if fields["fuji_med"] is None else fields["fuji_med"], fields["fuji_lv"], state


# ---------------------------------------------------------------- 説明欄（V7）

def help_html() -> str:
    """build_html_report が「参考情報（バッジの見方）」detailsの直後に足す説明ブロック。
    エスケープ済みの完成した文字列を返す（呼び出し側は H.append するだけ）。説明の文の正本はここ。

    class='fujihelp' はキャンプ場土地タブ以外で隠す手がかり（watch.py の CSS の
    `.fujihelp{display:none}` と `body[data-tab=camp] .fujihelp{display:block}` が対）。
    """
    if DOC_BASE_URL:
        base = escape(DOC_BASE_URL)
        links = (f"<a href='{base}/index.html' target='_blank' rel='noopener'>"
                 "富士山が見える場所マップ（地図）</a> ／ "
                 f"<a href='{base}/score.html' target='_blank' rel='noopener'>"
                 "点数の考え方（詳しい説明）</a>")
    else:
        links = ("PCの <code>C:\\Claude\\31_fujimap\\docs\\index.html</code> ／ "
                 "<code>score.html</code>（fujimapフォルダ）")
    try:
        error = load_scores().error
    except Exception as e:  # noqa: BLE001 説明欄の失敗でページを止めない（V4）
        _notice(f"富士山の評価の表を読めません（{type(e).__name__}）")
        error = UNREADABLE
    failed = ("<div class='note'><b>今回は評価できていません</b>（評価のデータを読めないため、"
              "富士山の欄は全部「不明」です。ほかの欄はいつもどおりです）</div>") if error else ""
    return (
        "<details class='refbox cond fujihelp'>"
        "<summary>富士山の見え度合いとは（0〜100）</summary>"
        + failed +
        "<div><b>数字の意味</b>: 富士山が麓のほうから<b>どれだけ</b>見えるか。100＝麓まで見える、0＝どこも見えない。"
        "低い数字は、山頂だけが見える場合も、裾野だけが見える場合もあります。</div>"
        "<div><code>0〜95</code>＝その範囲の中の一番小さい数字〜一番大きい数字</div>"
        "<div><code>0</code>＝50mおきの点で調べて、どこからも見えないという推定（点と点の間は確かめていません）</div>"
        "<div><code>不明</code>＝評価できていないという意味で、0点ではありません</div>"
        "<div><code>＋</code>＝範囲の一部だけを評価した印（残りはもっと高いかもしれません）</div>"
        "<div>並べ替えと絞り込みは<b>最大</b>の数字で効きます。絞り込みの「評価できていない所がある物件も出す」は、"
        "初めはオンです。欄を押すと内訳が出ます。</div>"
        "<div><b>位置の細かさ</b>: 町丁（丁目まで）・大字・市町のどれか。所在地の文字から分かる範囲全体の数字で、"
        "物件の正確な位置の値ではありません。</div>"
        "<div class='note'>地形だけの判定で、木・建物・天気は見ていません。最後は現地で確かめてください。"
        "近くの小さな起伏で数字が変わるので、細かい点差に意味はありません。</div>"
        "<div class='note'>出典: 国土地理院 標高タイル／e-Stat 国勢調査2020 小地域境界 を加工して作成。</div>"
        f"<div class='note'>地図と考え方の説明は、前の計算方法のものです: {links}</div>"
        "</details>"
    )


# ---------------------------------------------------------------- 画面の列（S）。watch.py は連結して呼ぶだけ

CSS = (
    ".listtbl td[data-k=fuji]{cursor:pointer;line-height:1.25;}"
    # 欄の2段は、区切りのよい所（fujiWrap の <wbr>）でだけ折り返す。幅があれば1行のまま
    ".fujiv,.fujis{white-space:normal;word-break:keep-all;}.fujin{white-space:nowrap;}.fujis{font-size:10px;line-height:1.2;}"
    ".fujitip{position:fixed;z-index:60;box-sizing:border-box;width:260px;max-width:calc(100vw - 8px);"
    "max-height:calc(100vh - 8px);overflow:auto;background:#333;color:#fff;padding:6px 9px;border-radius:5px;"
    "font-size:12px;line-height:1.5;text-align:left;white-space:pre-line;font-weight:normal;cursor:auto;}"
    "@media(max-width:700px){.fujiv{font-size:11px;}.fujis{font-size:9px;}}"
)

# 状態（fuji_st）は Python（state_of）が決めた物を読むだけで、数から決め直さない。
# fuji_st の無い保存（前の計算の★・非表示）は「不明（旧い計算）」で、並べ替えの値も無しにする。
JS = r"""
// ---- 富士山の列(fujiview.py所有) ----
const FUJI_HEAT=[[80,'#1a7d36','#a9d3b4'],[60,'#66bb6a','#cde8ce'],[40,'#ffe082','#fff2c6'],[20,'#ffb74d','#ffe0b5'],[0,'#ef9a9a','#f9d9d9']];
function fujiValue(d){return d.fuji_st&&d.fuji_st!=='none'?d.fuji:null;}
function hFuji(v,lv){  // 色は最大で決める。市町の全体は薄い色
  if(v==null)return'';
  const h=FUJI_HEAT.find(x=>v>=x[0]), pale=lv==='市町';
  return 'background:'+h[pale?2:1]+(v>=80&&!pale?';color:#fff':'');
}
function fujiLabel(d){
  if(d.fuji_st==='zero')return'0';
  if(d.fuji_st!=='ok'&&d.fuji_st!=='part')return'不明';
  const s=d.fuji_lo===d.fuji_max?String(d.fuji_max):d.fuji_lo+'〜'+d.fuji_max;
  return d.fuji_st==='part'?s+'＋':s;
}
function fujiSub(d){
  if(!d.fuji_st)return'旧い計算';
  if(d.fuji_st==='none')return d.fuji_why||'';
  if(d.fuji_st==='zero')return'見えない（推定）・'+d.fuji_lv;
  const head=d.fuji_st==='part'?'一部未評価・':(d.fuji_med!=null?'中央'+d.fuji_med+'・':'');
  return head+d.fuji_lv+(d.fuji_nt===0?'・山頂は隠れる':'');
}
function fujiShare(k,n){  // 1点でもあれば0%と書かず、全部でなければ100%と書かない
  if(k===0)return'0%'; if(k===n)return'100%';
  const p=100*k/n; return p<1?'1%未満':(p>99?'99%以上':Math.round(p)+'%');
}
// 説明の文。行は「。」で終える（空白を詰めて読んでも数字がつながらない）
function fujiTip(d){
  if(!d.fuji_st)return'不明。前の計算で保存した内容なので、今の数字はありません（旧い計算）。';
  const out=[], n=d.fuji_n, na=d.fuji_na;
  if(d.fuji_lv)out.push('範囲: '+(d.fuji_lv==='市町'?d.fuji_oaza+'の全体／市町':d.fuji_oaza+'／'+d.fuji_lv));
  if(d.fuji_st==='zero'){
    out.push(d.fuji_g+'mおきの'+n+'点のどこからも、地形に隠れて見えないという計算です。点の間は確かめていません');
  } else if(d.fuji_st==='none'){
    out.push('不明の理由: '+d.fuji_why);
    if(n>0&&na>0)out.push('評価した'+n+'点は見えません。残り'+na+'点は評価できていません');
    else if(na>0)out.push('評価できなかった点: '+na);
  } else {
    out.push('最小'+d.fuji_lo+(d.fuji_med!=null?'・中央'+d.fuji_med:'')+'・最大'+d.fuji_max);
    out.push('60点以上の点: '+fujiShare(d.fuji_n60,n));
    out.push('山頂部が見える点: '+fujiShare(d.fuji_nt,n));
    out.push('評価した点: '+n+'／評価できなかった点: '+na);
  }
  return out.join('。\n')+'。';
}
// 欄の文字の折り返してよい所。狭い画面でも、2段のために列を広げて表を横にあふれさせない
const FUJI_BREAK_RE=/(〜|一部|見えない|山頂は|大字(?=（束)|評価(?=でき|デー)|できた|データを|対象の|市町で(?=ない)|市町が|決まら|場所が)/g;
function fujiWrap(s){return esc(s).replace(FUJI_BREAK_RE,'$1<wbr>').replace(/・/g,'<wbr>・').replace(/\d+＋/,'<span class=fujin>$&</span>');}
function fujiCell(d){
  return "<td style='"+hFuji(fujiValue(d),d.fuji_lv)+"' title=\""+esc(fujiTip(d))+"\"><div class=fujiv>"+fujiWrap(fujiLabel(d))
    +"</div><div class=fujis>"+fujiWrap(fujiSub(d))+"</div></td>";
}
// ---- 説明の開閉。欄を押すとその欄の中に開き、もう一度押すか別の所を押すと閉じる ----
function fujiPlaceTip(td,tip){  // 画面の外へ切れない位置に置く（表の横スクロール枠にも切られない fixed）
  const r=td.getBoundingClientRect(), w=document.documentElement.clientWidth||0, h=window.innerHeight||0;
  if(r.bottom<0||r.top>h){tip.remove();return;}
  const below=r.bottom+2, tall=tip.offsetHeight||0;
  tip.style.left=Math.max(4,Math.min(r.left,w-(tip.offsetWidth||0)-4))+'px';
  tip.style.top=(below+tall<=h-4?below:Math.max(4,r.top-tall-2))+'px';
}
function fujiClick(e){
  const td=e.target&&e.target.closest?e.target.closest('td[data-k=fuji]'):null;
  const was=td&&td.querySelector('.fujitip');
  document.querySelectorAll('.fujitip').forEach(x=>x.remove());
  if(!td)return false;
  closePopup(); const ap=document.getElementById('areaPop'); if(ap)ap.style.display='none';
  if(!was){
    const tip=document.createElement('div'); tip.className='tip fujitip'; tip.textContent=td.getAttribute('title');
    td.appendChild(tip); fujiPlaceTip(td,tip);
  }
  return true;
}
function fujiFollow(){const tip=document.querySelector('.fujitip'); if(tip)fujiPlaceTip(tip.parentNode,tip);}
window.addEventListener('scroll',fujiFollow,true);
window.addEventListener('resize',fujiFollow);
// ---- 絞り込み（設計§4の表） ----
function fujiPasses(cf,d){
  const unk=cf.unk!==false, v=fujiValue(d);
  if(v==null)return unk;
  if(d.fuji_st==='part'&&unk)return true;
  return (cf.min==null||v>=cf.min)&&(cf.max==null||v<=cf.max);
}
function fujiUnkBox(cf){
  return "<div class=pr style='white-space:normal;max-width:200px'><label><input type=checkbox id=fujiUnk"
    +(cf.unk===false?'':' checked')+"> 評価できていない所がある物件も出す</label><span class=muted>下限・上限は最大の数字で比べます</span></div>";
}
function fujiApply(min,max){  // 上下限が両方空でも、オフなら「不明を消す」条件として残す
  const unk=document.getElementById('fujiUnk').checked;
  if(min==null&&max==null&&unk)delete S.cf.fuji; else S.cf.fuji={t:'range',min:min,max:max,unk:unk};
}
function fujiLegend(){
  return "<span class=lgline>富士山: 地形だけで見た見え度合い0〜100（大きいほど見える。色は最大の数字。見方は↑参考情報）</span>";
}
"""
