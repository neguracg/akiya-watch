"""画面の設定と★・非表示の、端末（localStorage）と状態API（?u=キー）の同期。

# @owns 端末の保存の読み書きと状態APIとの同期（利用者キー・未送信の印・送信の順）

契約の正本: docs/tasks/20261225_r13_contract.md の P3・P7の3〜5・8・P9。
JS は watch の _FILTER_JS より前に連結する（利用者の切り替えの消去と未送信分の戻しを、画面が
保存を読むより先に行うため）。reloadAllStateFromLocalStorage が使う S・HIDDEN 等は呼ぶ時点で使える。
状態API は PUT の内容で全体を置き換える。API は変えない。

未送信の印: akiyawatch_pending_<利用者キー> = {seq, unsure, flying, items:{項目名:{v:版, val:値, base:元の値}}}
  seq=使った最大の版（項目を消しても戻さない）/ unsure=結果の分からない送信があった /
  flying=送信を始めて結果を受け取っていない（画面が落ちた後は unsure として扱う）
  base=最初の未送信の操作の直前に画面が使っていた値。サーバの値を受け取ったら base→val の差分だけを
  サーバの値へ当てる（merge3）。利用者が触っていない物を、手元の古い値や既定値で置き換えないため。
"""

JS = r"""
// ---- localStorage (akiyawatch_ プレフィックス) ----
const LS_TAB='akiyawatch_tab', LS_PRICE='akiyawatch_price';
const LS_AREA_FILTER='akiyawatch_area', LS_HIDDEN='akiyawatch_hidden';
const LS_FAV='akiyawatch_fav', LS_EXAREAS='akiyawatch_exareas';
const LS_OLD_EXAREAS='akiya.exareas.v2';
const LS_VILLA='akiyawatch_villa';
const SYNC_ITEMS=[['tab',LS_TAB],['price',LS_PRICE],['area',LS_AREA_FILTER],['hidden',LS_HIDDEN],
  ['fav',LS_FAV],['exareas',LS_EXAREAS],['villa',LS_VILLA]];   // 状態APIの項目名と端末のキー
const MEM=new Map();  // 端末に書けなかった値（容量超過）。有る間はこちらを読むので同じ動きが続く
function lsRaw(k){if(MEM.has(k))return MEM.get(k);try{return localStorage.getItem(k);}catch(e){return null;}}
function lsGet(k,def){try{const v=JSON.parse(lsRaw(k));return v==null?def:v;}catch(e){return def;}}
// lsSaveRaw: 端末への書き込みのみ（送らない）。lsSave: 書き込み＋未送信の印＋送信の予約。
function lsSaveRaw(k,v){const s=JSON.stringify(v);try{localStorage.setItem(k,s);MEM.delete(k);}catch(e){MEM.set(k,s);}}
function lsRemove(k){MEM.delete(k);try{localStorage.removeItem(k);}catch(e){}}

// ---- 状態同期（多端末共有。任意機能＝?u=キーが無い/不正なブラウザではUKEY=nullになり、
// 以降のfetchは一切発生せず、未送信の印も作らない）----
const SYNC_API='https://staff.negura.website/akiya-state';
const LS_UKEY='akiyawatch_ukey';
function isValidUkey(v){return typeof v==='string'&&/^[a-z0-9_-]{1,32}$/.test(v);}
// ?u= > localStorage記憶 > null の優先順。?u=off は記憶を消して明示的に同期解除する。
// UKEY_INVALID: ?u=は付いていたが形式不正だったことを覚えておき、後段でバッジに警告を出すためのフラグ
// （UKEY自体はnullのまま＝形式不正の値を記憶キーへフォールバックさせることはしない）。
let UKEY_INVALID=false;
function resolveUkey(){
  let params=[];
  try{params=new URLSearchParams(location.search).getAll('u');}catch(e){}
  if(params.length){
    // ?u=ken&u=off のように複数指定されていても、offが1つでも含まれていれば停止を優先する（大小文字無視）。
    if(params.some(v=>String(v).trim().toLowerCase()==='off')){
      try{localStorage.removeItem(LS_UKEY);}catch(e){}
      return null;
    }
    const uParam=params[0]; // offが無ければ従来どおり最初の指定を採用
    if(isValidUkey(uParam)){try{localStorage.setItem(LS_UKEY,uParam);}catch(e){} return uParam;}
    UKEY_INVALID=true; // 記憶キーへは意図的にフォールバックしない（不正値の温存を防ぐ）
    return null;
  }
  let stored=null;
  try{stored=localStorage.getItem(LS_UKEY);}catch(e){}
  return isValidUkey(stored)?stored:null;
}
// resolveUkey()がLS_UKEYを書き換える前の値を読んでおく（キー切替検知用）。
let _prevUkeyRaw=null;
try{_prevUkeyRaw=localStorage.getItem(LS_UKEY);}catch(e){}
const UKEY=resolveUkey();
// KEY_SWITCHED: 「前回このブラウザで使ったキーと違う」または「このブラウザで初めてキーを使う」。
// この場合はローカルの状態をシードに使わない＝サーバ側だけを適用する（サーバが空なら空のまま始める）。
// 前の利用者のお気に入り等が別人のキーへ初回シードでアップロードされてしまう事故を防ぐため
// （実例: ?u=ayakoで開いたら前の利用者のローカル★がayakoのサーバ状態へ初回シードされてしまった）。
// 同じキーの再訪なら従来どおりローカルを維持する。未送信の印は利用者ごとのキーなので残る。
const KEY_SWITCHED=(UKEY!=null&&UKEY!==_prevUkeyRaw);
if(KEY_SWITCHED){SYNC_ITEMS.forEach(([n,k])=>lsRemove(k));lsRemove(LS_OLD_EXAREAS);}

// ---- 未送信の印 ----
function pendKey(){return 'akiyawatch_pending_'+UKEY;}
// 壊れた保存は無いものとして扱う
function readPend(){
  const out={seq:0,unsure:false,flying:false,items:{}};
  const p=UKEY?lsGet(pendKey(),null):null;
  if(!p||typeof p!=='object'||!p.items||typeof p.items!=='object')return out;
  if(Number.isFinite(p.seq))out.seq=p.seq;
  out.unsure=p.unsure===true; out.flying=p.flying===true;
  SYNC_ITEMS.forEach(([n])=>{const it=p.items[n];if(it&&Number.isFinite(it.v)&&it.val!=null)out.items[n]=it;});
  return out;
}
function writePend(p){lsSaveRaw(pendKey(),p);}
function hasPending(p){return Object.keys(p.items).length>0;}
// prev=この操作の直前に画面が使っていた値
function markPending(name,val,prev){
  const p=readPend(), old=p.items[name];
  p.seq=Math.max(p.seq+1,Date.now());   // 保存が壊れても版が戻らない
  // 元の値は最初の未送信の操作の時の物を持ち続ける。元の値の無い控えには後から付けない（足すだけの扱い）
  let base=old?old.base:prev;
  // 送った値が届いたかもしれない間に戻す操作をした時は、戻した事も差分に残す
  if(old&&base!==undefined&&(p.unsure||p.flying))base=merge3(val,prev,base);
  p.items[name]={v:p.seq,val:val,base:base};
  writePend(p);
}

// ---- 3方向の突き合わせ ----
// 元の値 base → 手元の値 mine で変わった所だけを theirs へ当てる。並び（★・非表示・除外エリア）は
// 名前ごと、まとまりは項目ごと。同じ所を両方で変えていれば手元が勝つ。theirs に無い所は手元の値。
// base が無い時は、並びは手元にある物を足すだけ（何も消さない）、ほかは手元の値。
const sameValue=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const isGroup=v=>!!v&&typeof v==='object'&&!Array.isArray(v);
function merge3(base,mine,theirs){
  if(theirs===undefined)return mine;
  if(mine===undefined)return theirs;
  if(Array.isArray(mine)&&Array.isArray(theirs)){
    const byName=a=>new Map((Array.isArray(a)?a:[]).filter(e=>e).map(e=>[e.bdk||e.name,e]));
    const b=byName(base), m=byName(mine), out=byName(theirs);
    b.forEach((e,k)=>{if(!m.has(k))out.delete(k);});
    m.forEach((e,k)=>{if(base===undefined?!out.has(k):!sameValue(b.get(k),e))out.set(k,e);});
    return [...out.values()];
  }
  if(isGroup(mine)&&isGroup(theirs)){
    const out={};
    Object.keys(Object.assign({},theirs,mine)).forEach(k=>{out[k]=merge3(base&&base[k],mine[k],theirs[k]);});
    return out;
  }
  return base!==undefined&&sameValue(base,mine)?theirs:mine;
}
// サーバの値を、画面が使う値の形にする（読み方は端末の保存の復元と同じ）。読めなければ undefined
function serverValue(name,v){
  if(name==='price'){const s=defState();restorePrice(v,s);return priceValue(s);}
  if(name==='area'){const s=defState();restoreArea(v,s);return areaValue(s);}
  if(name==='hidden'||name==='fav')return kvList(kvMap(v));
  if(name==='exareas')   // 配列1本の旧い形は loadExareas と同じく売買3タブへ
    return normalizeExareasByTab(Array.isArray(v)?{sarachi:v,ie:v,camp:v,rent:[]}:v);
  if(name==='villa')return villaValues(v);
  return isTab(v)?v:undefined;
}
// 画面が今使っている値（項目名→JSON）。値が変わらない保存を未送信にせず、差分の元の値にする
let SHOWN={};
function noteShown(){
  const now={tab:S.tab,price:priceValue(S),area:areaValue(S),hidden:kvList(HIDDEN),fav:kvList(FAVOR),
    exareas:EXAREAS,villa:villaValues(lsGet(LS_VILLA,null))};
  Object.keys(now).forEach(n=>{SHOWN[n]=JSON.stringify(now[n]);});
}
// 読み込みの最初: 未送信の値を手元の値にする。結果を受け取らないまま落ちた送信は「結果不明」
if(UKEY){
  const p=readPend();
  SYNC_ITEMS.forEach(([n,k])=>{if(p.items[n])lsSaveRaw(k,p.items[n].val);});
  if(p.flying){p.flying=false;p.unsure=hasPending(p);writePend(p);}
}
// 呼び出し側（お気に入り/非表示/条件）は lsSave を使えば自動で同期対象になる。
function lsSave(k,v){
  lsSaveRaw(k,v);
  const item=SYNC_ITEMS.find(([n,key])=>key===k);
  if(UKEY&&item){
    const name=item[0], now=JSON.stringify(v), before=SHOWN[name];
    if(before!==now){
      markPending(name,v,before===undefined?undefined:JSON.parse(before));
      SHOWN[name]=now;
    }
  }
  scheduleSync();
}

// PULLED: このページ表示中にGETが200で完了し、サーバ状態の適用 or シードのどちらかが
// 確定したときだけtrue。falseの間はscheduleSync/syncPushNow/flushSyncNowが一切pushしない
// （貧弱なローカル状態でサーバの正データを上書きする事故を防ぐ）。
let PULLED=false;
if(UKEY_INVALID)setSyncStatus('invalid'); // ?u=形式不正を無言のままにしない
let _syncTimer=null;
const FLYING=[];  // このページで応答を待っている送信
let AGAIN=false;  // 送信中にあった操作（終わってからまとめて送る）
// 連続保存（★連打等）で毎回PUTしないためのデバウンス。
// UKEYが無い、またはpull未完走(PULLED=false)なら即return＝fetch自体を作らない。
function scheduleSync(){
  if(!UKEY||!PULLED)return;
  if(_syncTimer)clearTimeout(_syncTimer);
  _syncTimer=setTimeout(()=>{_syncTimer=null;if(hasPending(readPend()))syncPushNow();},800);
}
// 未送信の項目は控えの値を送る（端末に書けなくても送れる）。未保存(=null)の項目は含めない：
// 「サーバに無いキー＝ローカルを維持」という syncPull 側の意味論と対で、null でサーバの値を消さない。
function buildStatePayload(p){
  const out={v:1};
  SYNC_ITEMS.forEach(([n,k])=>{
    let val=p.items[n]?p.items[n].val:lsGet(k,null);
    if(n==='villa'&&!Object.keys(val=villaValues(val)).length)val=null;   // 壊れた値は送らない
    if(val!=null)out[n]=val;
  });
  return out;
}
function fetchWithTimeout(url,opts,ms){
  const ctrl=new AbortController();
  const timer=setTimeout(()=>ctrl.abort(),ms||8000);
  const o=Object.assign({credentials:'omit'},opts,{signal:ctrl.signal});
  return fetch(url,o).finally(()=>clearTimeout(timer));
}
function send(keepalive){
  const p=readPend(), body=JSON.stringify({state:buildStatePayload(p)});
  const s={body,keepalive,overlapped:FLYING.length>0,vers:Object.entries(p.items).map(([n,it])=>[n,it.v,it.val])};
  // 重なった送信は届く順が分からない。どちらの成功も「確かに届いた」に数えない
  if(s.overlapped){FLYING.forEach(f=>{f.overlapped=true;});p.unsure=true;}
  FLYING.push(s);
  if(s.vers.length){p.flying=true;writePend(p);}   // 送る前に控える（画面が落ちても残る）
  let req;
  try{req=fetchWithTimeout(SYNC_API+'/state/'+encodeURIComponent(UKEY),
    {method:'PUT',keepalive,headers:{'Content-Type':'application/json'},body},8000);}
  catch(e){req=Promise.reject(e);}
  // 失敗(429含む)は静かに扱う。端末には保存済みで、未送信の印も残るので次の機会に送る
  return req.then(
    res=>{sent(s,res.ok?'ok':'refused');setSyncStatus(res.ok?'synced':(res.status===404?'unregistered':'local'));},
    ()=>{sent(s,'unknown');setSyncStatus('local');});
}
// 成功で消すのは、送った時と版が同じ項目だけ。結果の分からない送信の後は、次の成功では消さず、
// もう一度送って成功したら消す（古い内容が後から届いて上書きしても、手元に印が残るように）。
// 失敗では何も消さず、こちらから繰り返し送り直さない。
function sent(s,result){
  FLYING.splice(FLYING.indexOf(s),1);
  const p=readPend();
  let confirm=false;
  if(result==='unknown'||s.overlapped)p.unsure=true;
  if(result==='ok'){
    if(s.overlapped)confirm=true;
    else if(p.unsure){p.unsure=false;confirm=true;}
    else s.vers.forEach(([n,v,val])=>{   // 確かに届いた。送信中に次の操作があれば、元の値を届いた値へ進める
      const it=p.items[n]; if(!it)return;
      if(it.v===v)delete p.items[n]; else it.base=val;
    });
  }
  if(!hasPending(p))p.unsure=confirm=false;
  p.flying=FLYING.length>0&&hasPending(p);
  if(lsRaw(pendKey())!=null)writePend(p);
  if((AGAIN||confirm)&&!FLYING.length){AGAIN=false;scheduleSync();}
}
// 送信は1つずつ
function syncPushNow(){
  if(!UKEY||!PULLED)return;
  if(FLYING.length){AGAIN=true;return;}
  return send(false);
}
// リモート優先で上書きした後、localStorageから状態一式を読み直して再描画する
// （restoreState/HIDDEN/FAVOR/EXAREASの再構築＋applyStateToControls/updateTabUI/renderの一式）。
// S=defState()を先に行うのは、restoreStateが「値が非nullの項目だけSを上書きする」設計のため。
// これをやらないと、サーバに無いキーの分だけ古いメモリ上のS（pull前の値）が残留し、
// 次のユーザー操作でのsaveStateでサーバへ書き戻ってしまう。
// ただしS.sort/S.cfsはlocalStorageに永続化されない純UI状態(同期対象外)のため、
// defState()に巻き込まれて黙って消えないよう退避・復元する。
function reloadAllStateFromLocalStorage(){
  const prevSort=S.sort, prevCfs=S.cfs;
  S=defState();
  S.sort=prevSort; S.cfs=prevCfs;
  restoreState();
  HIDDEN=loadKV(LS_HIDDEN);
  FAVOR=loadKV(LS_FAV);
  EXAREAS=loadExareas();
  applyStateToControls();
  updateTabUI();
  render();
  noteShown();
}
// サーバの値を端末へ。未送信でない項目はサーバの値のまま、未送信の項目は差分だけをサーバの値へ当てる
function applyServer(st){
  const p=readPend();
  SYNC_ITEMS.forEach(([n,k])=>{
    if(st[n]==null)return;   // サーバに無い項目は手元の値のまま
    const it=p.items[n];
    if(!it){if(n!=='villa')lsSaveRaw(k,st[n]);return;}
    const theirs=serverValue(n,st[n]), val=merge3(it.base,it.val,theirs);
    // 元の値は受け取ったサーバの値にする。結果不明の間は、後から届く古い送信で戻されても
    // 同じ差分をもう一度当てられるように、差分を保つ元の値にする
    if(!p.unsure)it.base=theirs;
    else if(it.base!==undefined)it.base=merge3(it.val,it.base,val);
    it.val=val;
    lsSaveRaw(k,val);
  });
  if(hasPending(p))writePend(p);
  if(!p.items.villa)mergeVilla(st.villa);
}
async function syncPull(){
  if(!UKEY)return;
  setSyncStatus('syncing');
  noteShown();   // 最初の await より前＝利用者の操作より前に、画面が使っている値を控える
  try{
    const res=await fetchWithTimeout(SYNC_API+'/state/'+encodeURIComponent(UKEY),{method:'GET'},8000);
    if(res.status===404){setSyncStatus('unregistered');return;} // 未知キー→同期を諦める(PULLEDは立てない=push禁止のまま)
    if(!res.ok){setSyncStatus('local');return;} // 5xx等→ローカル継続。PULLEDは立てない(=以後push禁止)。
    const data=await res.json();
    const st=(data&&data.state)?data.state:null;
    // 実質空（キーが無い、または全キーがnull）のレコードは「レコード未作成」と同じ扱いにする。
    // でないと、まっさらな端末が先にGETしただけで既存の★・非表示が全消去される。
    const hasContent=!!(st&&Object.keys(st).some(k=>k!=='v'&&st[k]!=null));
    // GET自体はここで確定＝以後pushしても安全（サーバの実データ or その不在を確認済み）。
    // 下のシード分岐が呼ぶsyncPushNow()自身がPULLEDガードを持つため、その前にtrueにする必要がある。
    PULLED=true;
    if(hasContent){
      // 項目ごとのマージ: サーバに値がある(非null)項目はサーバ優先で端末へ書き戻す。
      // 未送信の項目は手元の差分をサーバの値へ当て、この後に送る。
      // (丸ごと「サーバ優先 or ローカルpush」の二択だと、触っていない項目まで巻き添えで失われる)
      applyServer(st);
      reloadAllStateFromLocalStorage();
      setSyncStatus('synced');
      // マージ後の端末は全項目が揃っている(サーバ由来+ローカル由来)ため、
      // ここで送ってもサーバ側の他の項目が消えることはない。未送信が無ければ送らない。
      if(hasPending(readPend()))scheduleSync();
    }else{
      // サーバが実質空 → ローカルを正として押し返す（空レコードでの全消去を防ぐ）。
      await syncPushNow();
    }
  }catch(e){
    // ネットワークエラー/タイムアウト → 静かにlocalStorageのまま継続（エラーダイアログは出さない）。
    // PULLEDは立てない(=以後push禁止のまま。貧弱なローカル状態でサーバの正データを上書きしない)。
    setSyncStatus('local');
  }
}
// デバウンス中の離脱（日付ドロップダウンの即時遷移・タブを閉じる等）で保留中の変更が
// 消えるのを防ぐ。UKEY無し/pull未完走(PULLED=false)の端末には一切影響しない(fetchを作らない)。
// sendBeaconはPUTを送れないため使わない。keepalive:trueのfetchでページ離脱後も送信を継続させる。
function flushSyncNow(){
  if(!UKEY||!PULLED)return;
  const p=readPend();
  if(!hasPending(p))return; // 送るべき変更が無ければ何もしない
  if(_syncTimer){clearTimeout(_syncTimer);_syncTimer=null;}
  // visibilitychange と pagehide は続けて起きる。同じ内容を離脱用に送っている最中なら重ねない
  const body=JSON.stringify({state:buildStatePayload(p)});
  if(FLYING.some(f=>f.keepalive&&f.body===body))return;
  send(true);
}
// pagehideはwindowに発火するイベントで、documentのリスナには届かない(実測確認済み)。
// documentに登録すると常時発火せず、デバウンス中の離脱(日付ドロップダウンの即時遷移等)で
// 保留中のPUTが飛ばずに消える。visibilitychangeはdocumentで正しく発火するのでそのまま。
window.addEventListener('pagehide',flushSyncNow);
document.addEventListener('visibilitychange',()=>{if(document.hidden)flushSyncNow();});
// 沈黙故障に気づくための小さな表示。UKEYがnullの間はこの関数自体が呼ばれない
// （syncPull/syncPushNowが先頭でreturnするため）ので、既定の見た目は一切変わらない。
function setSyncStatus(kind){
  const el=document.getElementById('syncStatus'); if(!el)return;
  el.style.display='inline-block';
  el.classList.remove('st-syncing','st-synced','st-local','st-unregistered','st-invalid');
  el.classList.add('st-'+kind);
  const labels={syncing:'☁ 同期中…',synced:'☁ '+UKEY,local:'⚠ ローカルのみ',unregistered:'⚠ キー未登録',invalid:'⚠ キーが正しくありません'};
  const tips={
    syncing:'この端末の検索条件・お気に入り・非表示を他の端末と照合しています。',
    synced:'この端末の検索条件・お気に入り・非表示は「'+UKEY+'」という名前で他の端末と共有されています。',
    local:'他の端末と通信できていません。この端末には保存されているので操作は失われません。',
    unregistered:'「'+UKEY+'」はまだ使えない名前です。共有するには登録が必要です（この端末には保存されています）。',
    invalid:'URLの?u=の形式が正しくありません（半角英数字と-_のみ、32文字以内）。この端末はローカルのみで動作します。'
  };
  const lab=document.getElementById('syncStatusLabel'); if(lab)lab.textContent=labels[kind]||'';
  const tip=document.getElementById('syncStatusTip'); if(tip)tip.textContent=tips[kind]||'';
}
"""
