"""一覧の行（同じ物件の群）の見せ方と、★・非表示の照合。

# @owns 一覧の行ごとの表示する掲載の選び方と、★・非表示の印の照合・付け外し

契約の正本: docs/tasks/20261225_r13_contract.md の P1・P6（設計は 20261225_code_quality_design.md の §3 Q1・Q2）。
JS は watch の _FILTER_JS より前に連結し、render() と document click がここの関数を呼ぶ。
保存・同期の形（{bdk, snap} の配列）は変えない。旧い key の印は書き換えず、掲載の aliases で当てる。

照合の決まりは1つだけ: 掲載の key か aliases に印の値がある（marked）。URL や行の一致では当てない。
行の★点灯・非表示は「今までの代表（群の先頭）・表示する掲載・新着の欄の表示」の3つで見る（rowState）。
"""


def embed(p: dict) -> dict:
    """ページの掲載1件に足す項目。旧い key（history.py が引き継いだ掲載だけにある）。"""
    return {"al": p["aliases"]} if p.get("aliases") else {}


# 使う passFilters・normLoc（_FILTER_JS）と inListBucket（tabstate.py）は関数なので巻き上げで呼べる
JS = r"""
// ---- 行（群）: 所在地+面積+価格が一致する掲載。listings は報告の順（先頭が今までの代表）----
// daysAgo = 群の中の最小のfirst_seen経過日数（重複掲載のどれかが直近なら群ごと新着扱い）。
const GROUPS=[],KIDX={},GROUP_OF=new Map(),LIVE=new Map();  // LIVE: key・aliases → 今の掲載の並び
function keysOf(d){return d.al?[d.dk,...d.al]:[d.dk];}
function buildGroups(){
  DATA.forEach((d,i)=>{
    d._i=i;
    d._dk = d.loc ? (normLoc(d.loc)+'|'+d.area+'|'+d.price) : ('u'+i);
    if(KIDX[d._dk]===undefined){KIDX[d._dk]=GROUPS.length;GROUPS.push({dk:d._dk,listings:[],sites:[],daysAgo:null});}
    const g=GROUPS[KIDX[d._dk]];
    g.listings.push(d); GROUP_OF.set(d,g);
    if(!g.sites.includes(d.site))g.sites.push(d.site);
    if(d.days_ago!=null&&(g.daysAgo==null||d.days_ago<g.daysAgo))g.daysAgo=d.days_ago;
    keysOf(d).forEach(k=>{if(!LIVE.has(k))LIVE.set(k,[]);LIVE.get(k).push(d);});
  });
}

// 旧形式(bdk文字列の配列)は snapshot=null として読む。保存は {bdk, snap} の配列。
function kvMap(raw){
  const m=new Map();
  (Array.isArray(raw)?raw:[]).forEach(e=>{
    if(typeof e==='string')m.set(e,null);
    else if(e&&e.bdk)m.set(e.bdk,e.snap||null);
  });
  return m;
}
function kvList(map){return [...map.entries()].map(([bdk,snap])=>({bdk,snap}));}
function loadKV(key){return kvMap(lsGet(key,[]));}
function saveKV(key,map){lsSave(key,kvList(map));}
function saveHidden(){saveKV(LS_HIDDEN,HIDDEN);}
function saveFav(){saveKV(LS_FAV,FAVOR);}

// 掲載から表示用スナップショットを作る（レコードを浅くコピー）。掲載が消えた後もこれで出し続ける
function snapOf(d){
  const keys=['url','dk','loc','price','area','tsubo','shubetsu','shubetsu_reason',
    'rb','rbreason','setsudo','machi','chimoku','first_seen','site','interests','cautions','zokujin','tab',
    'madori','chikunen','kanrihi','shikikin','reikin','fuji','fuji_lo','fuji_med','fuji_max','fuji_n','fuji_oaza',
    'fuji_st','fuji_na','fuji_n60','fuji_nt','fuji_g','fuji_lv','fuji_why','fuji_p_lo','fuji_p_hi','fuji_p_by'];
  const o={}; keys.forEach(k=>o[k]=d[k]); return o;
}

// 掲載に印があるか（照合はこの1つだけ）
function marked(map,d){return keysOf(d).some(k=>map.has(k));}
// 今のタブと条件で出る掲載から行の状態を作る。出る掲載が無ければ null（行を出さない）
function rowState(g){
  const passing=villaHides(g)?[]:g.listings.filter(passFilters);   // 別荘地の行は丸ごと隠す(villaview.py)
  if(!passing.length)return null;
  const shown=passing[0];
  const recent=passing.find(d=>d.days_ago!=null&&d.days_ago<=CONFIG.newWindowDays)||shown;  // 新着の欄の表示
  const spots=[g.listings[0],shown,recent];   // 印を見る掲載。先頭はどのタブの物でも使う
  return {g,shown,recent,spots,hidden:spots.some(d=>marked(HIDDEN,d)),lit:spots.some(d=>marked(FAVOR,d))};
}
// rowHtml へ渡す1行。rep=この欄で表示する掲載、key=ボタンで保存する値、mark=赤枠(rowmark)の単位
function rowView(g,d,lit){return {dk:g.dk,rep:d,sites:g.sites,daysAgo:g.daysAgo,lit,key:d.dk,mark:g.listings[0].dk};}
// お気に入り・非表示の欄: 掲載ごとに1行。印が今の掲載に当たれば最新の内容、当たらなければ保存した内容
function markedViews(map){
  const out=[],seen=new Set();
  map.forEach((snap,key)=>{
    const live=LIVE.get(key);
    if(live){
      const d=live.find(x=>inListBucket(x,S.tab));
      if(d&&!seen.has(d)){seen.add(d);out.push(rowView(GROUP_OF.get(d),d,marked(FAVOR,d)));}
    } else if(snap&&inTabBucketOrUntagged(snap,S.tab)){
      // snapshotのdays_agoは保存時点の値のまま古びるため持たず、新着扱いにはしない(daysAgo:null)。
      out.push({dk:key,rep:snap,sites:[snap.site||'—'],daysAgo:null,gone:true,key,lit:FAVOR.has(key)});
    }
  });
  return out;
}
// 別のタブの「今までの代表」の印だけで隠れている行は、このタブの非表示の欄にも出して戻せるようにする
function otherTabHiders(states){
  return states.filter(s=>!inListBucket(s.spots[0],S.tab)&&marked(HIDDEN,s.spots[0])
      &&!s.spots.slice(1).some(d=>marked(HIDDEN,d)))
    .map(s=>rowView(s.g,s.spots[0],marked(FAVOR,s.spots[0])));
}

// 押したボタンの掲載（今の掲載は data-i、消えた掲載は保存した内容）
function pressedListing(btn){
  const i=btn.dataset.i, key=btn.dataset.bdk;
  if(i!=null)return DATA[i];
  const live=LIVE.get(key);   // 今の掲載があればその内容を保存する
  return live?live[0]:(FAVOR.get(key)||HIDDEN.get(key)||{dk:key,loc:'',price:null,area:null});
}
// 印を消す: 押した欄の値と、その掲載・行を今のタブで点けている（隠している）掲載の分（旧い key を含む）
function clearMarks(map,btn){
  map.delete(btn.dataset.bdk);
  if(btn.dataset.i==null)return;
  const d=DATA[btn.dataset.i], g=GROUP_OF.get(d), state=rowState(g);
  [d,g.listings[0],...(state?state.spots:[])].forEach(x=>keysOf(x).forEach(k=>map.delete(k)));
}
// ★・非表示・戻すのボタン。押した対象なら処理して true
function markClick(e){
  const btn=e.target.closest('.favbtn')||e.target.closest('.hidebtn')||e.target.closest('.restorebtn');
  if(!btn)return false;
  e.stopPropagation();
  const key=btn.dataset.bdk;
  if(btn.classList.contains('favbtn')){
    if(btn.classList.contains('on')||FAVOR.has(key))clearMarks(FAVOR,btn); else FAVOR.set(key,snapOf(pressedListing(btn)));
    saveFav();
  } else {
    if(btn.classList.contains('restorebtn'))clearMarks(HIDDEN,btn); else HIDDEN.set(key,snapOf(pressedListing(btn)));
    saveHidden();
  }
  render();
  return true;
}
"""
