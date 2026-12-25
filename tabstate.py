"""タブごとの所属と検索条件。

# @owns タブ（更地・家付き土地・キャンプ場土地・賃貸）ごとの掲載の所属と、検索条件の状態・保存・復元

契約の正本: docs/tasks/20261225_r13_contract.md の P2・P6の5・P7の7。
JS は watch の _FILTER_JS より前に連結する。LS_*・lsGet・lsSave と画面の状態 S は呼び先の時点で使える。
価格の保存は既存の項目名（min・maxSarachi…）を残し、タブ別の下限（minSarachi…）を足す。
除外エリアの照合もここ（タブごとの条件）。LIFULL売買だけは掲載名も見る（契約 P8-1）。
キャンプ用の収集先の家付きのうち filters.house_towns の市町の物は、家付き土地の一覧にも出す（契約 P5・P6の6）。
"""
from urllib.parse import urlsplit

from shubetsu import HOUSE_SHUBETSU


def house_towns(filters: dict) -> list:
    """設定の市町名。無い・空・配列でない時は空（今と全く同じ）。"""
    towns = filters.get("house_towns")
    return [t for t in towns if isinstance(t, str) and t] if isinstance(towns, list) else []


def log_unknown_towns(results: list, filters: dict, log) -> None:
    """市町が読めず家付き土地に出せない件数を巡回のログに出す（設定がある時だけ）。"""
    if not house_towns(filters):
        return
    count = sum(1 for r in results if r.get("tab") == "camp"
                for p in r["props"] if p.get("shubetsu") in HOUSE_SHUBETSU and not p.get("machi"))
    log.info(f"市町が読めず、家付き土地に出さないキャンプ用の収集先の家付き: {count}件")


def embed(p: dict) -> dict:
    """ページの掲載1件に足す項目。LIFULL売買だけ掲載名（hd）を渡し、除外エリアの照合に使う。

    以前は掲載名が所在地だったので、住所を所在地にしても今隠れている物件が戻らないようにする。
    """
    host = urlsplit(p["url"]).hostname or ""
    lifull_sale = (host == "homes.co.jp" or host.endswith(".homes.co.jp")) and p.get("tab") != "rent"
    return {"hd": p["text"]} if lifull_sale else {}


# inTabBucket が使う HOUSE_TYPES は _FILTER_JS の const（呼ぶのは初回 render 以後）
JS = r"""
// タブ(sarachi/ie/camp/rent)への所属判定。キャンプ場土地(camp)・賃貸(rent)は独立タブ:
// 各タブは自分のtabのレコードのみ、homeレコードは更地/家付きのみ。
// NGエリア該当ログ等、DATAをタブ別に絞り込む他の描画でも同じ判定を使い回す。
// 2026-09-05(B3): home由来(更地/家付き)でも面積がCONFIG.campAmin(1,000㎡)以上なら、
// 再クロールせずcampタブにも表示する（沼津・三島・函南等のSUUMO/LIFULL既存監視の
// 大面積土地をキャンプ場土地タブでも見せる）。DATA(inTabBucket)とDISAPPEARED
// (inTabBucketDisappeared)の両方から呼ぶ共通判定。
function isLargeHomeForCamp(siteTab,areaSqm){
  return siteTab==='home'&&CONFIG.campAmin!=null&&areaSqm!=null&&areaSqm>=CONFIG.campAmin;
}
function inTabBucket(d,tab){
  if(tab==='camp')return d.tab==='camp'||isLargeHomeForCamp(d.tab,d.area);
  if(tab==='rent')return d.tab==='rent';
  if(d.tab==='camp'||d.tab==='rent')return false;
  const isHouse=HOUSE_TYPES.has(d.shubetsu);
  if(tab==='sarachi')return !isHouse;
  if(tab==='ie')return isHouse;
  return true;
}
// 除外エリアの照合。全タブ共通のロジック（賃貸だけ特別扱いにしない＝個人の使い分けはタブ別の
// リストの中身で吸収する。どのエリアを入れるかは利用者がタブごとに選ぶ）。
function excludedByArea(d){
  const loc=d.loc||'', name=d.hd||'';   // hd は LIFULL売買の掲載名だけ
  return curExareas().some(a=>a.on&&a.name&&(loc.includes(a.name)||name.includes(a.name))&&!villaFreed(a.name));
}
// 一覧・新着・件数・お気に入り・非表示・掲載サイトの候補の所属。inTabBucket に、キャンプ用の収集先の
// 対象市町の家付き(CONFIG.houseTowns)を家付き土地にも足す。NGログ・消滅・サマリは inTabBucket のまま。
function inListBucket(d,tab){
  if(inTabBucket(d,tab))return true;
  return tab==='ie'&&d.tab==='camp'&&HOUSE_TYPES.has(d.shubetsu)&&(CONFIG.houseTowns||[]).includes(d.machi);
}
// お気に入り/非表示のスナップショットはtabを持たない旧形式で保存されている場合があるため、
// その場合だけ互換維持として全タブに表示する（tabがあれば inListBucket と同じ判定）。
function inTabBucketOrUntagged(d,tab){return d.tab==null?true:inListBucket(d,tab);}

// ---- 状態 ----
// 列の絞り込み(cf)と価格の下限(priceMin)はタブごと。並べ替えは全タブ共通。S.cf・S.priceMin は今のタブの分を指す。
// キャンプ場土地(camp)・賃貸(rent)タブは既定で価格・面積を絞らない（手広く構えて目で選ぶ方針）
const FLOOR_NAMES={sarachi:'minSarachi',ie:'minIe',camp:'minCamp',rent:'minRent'};  // 保存の項目名
function defState(){return{tab:'sarachi',floors:{sarachi:0,ie:0,camp:0,rent:0},cfs:{sarachi:{},ie:{},camp:{},rent:{}},
  get priceMin(){return this.floors[this.tab];},set priceMin(v){this.floors[this.tab]=v;},
  get cf(){return this.cfs[this.tab];},
  priceMaxSarachi:1500,priceMaxIe:3000,priceMaxCamp:null,priceMaxRent:null,amin:CONFIG.amin,amax:null,aminCamp:null,amaxCamp:null,aminRent:null,amaxRent:null,sort:{k:null,d:1}};}

// 状態 s の価格・面積を保存の形にする
function priceValue(s){
  // min は旧いページが読む項目。更地の下限を書き続ける
  const price={min:s.floors.sarachi,maxSarachi:s.priceMaxSarachi,maxIe:s.priceMaxIe,maxCamp:s.priceMaxCamp,maxRent:s.priceMaxRent};
  for(const t in FLOOR_NAMES)price[FLOOR_NAMES[t]]=s.floors[t];
  return price;
}
function areaValue(s){return {min:s.amin,max:s.amax,minCamp:s.aminCamp,maxCamp:s.amaxCamp,minRent:s.aminRent,maxRent:s.amaxRent};}
function saveState(){
  lsSave(LS_TAB,S.tab);
  lsSave(LS_PRICE,priceValue(S));
  lsSave(LS_AREA_FILTER,areaValue(S));
}
// 保存された価格の条件を S へ。数でも null でもない値は、その項目が無いとみなす
function restorePrice(price,S){
  if(!price||typeof price!=='object')return;
  const num=v=>typeof v==='number'&&Number.isFinite(v), known=v=>v===null||num(v);
  const perTab=Object.entries(FLOOR_NAMES).filter(([t,n])=>known(price[n]));
  if(perTab.length)perTab.forEach(([t,n])=>{S.floors[t]=price[n];});
  else if(num(price.min))S.floors.sarachi=S.floors.ie=S.floors.camp=price.min;  // 旧い保存は売買3タブへ。賃貸は0
  if(num(price.maxSarachi))S.priceMaxSarachi=price.maxSarachi;
  if(num(price.maxIe))S.priceMaxIe=price.maxIe;
  if(known(price.maxCamp))S.priceMaxCamp=price.maxCamp;
  if(known(price.maxRent))S.priceMaxRent=price.maxRent;
}
function isTab(t){return t==='sarachi'||t==='ie'||t==='camp'||t==='rent';}
function restoreArea(area,S){
  if(area){S.amin=(area.min!=null?area.min:S.amin);S.amax=(area.max!=null?area.max:S.amax);
    if(area.minCamp!==undefined)S.aminCamp=area.minCamp;if(area.maxCamp!==undefined)S.amaxCamp=area.maxCamp;
    if(area.minRent!==undefined)S.aminRent=area.minRent;if(area.maxRent!==undefined)S.amaxRent=area.maxRent;}
}
function restoreState(){
  const tab=lsGet(LS_TAB,null);
  if(isTab(tab))S.tab=tab;
  restorePrice(lsGet(LS_PRICE,null),S);
  restoreArea(lsGet(LS_AREA_FILTER,null),S);
}
"""
