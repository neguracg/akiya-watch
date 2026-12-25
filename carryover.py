"""報告に渡す行の組み立て（取得できなかったサイトの前回成功分の表示と、行の順）。

# @owns 保存記録から物件を復元して報告の行へ載せる事（前回成功分を出してよいかの判定・行の順・取得日の表示）

契約の正本: docs/tasks/20261225_contract.md の D・H。保存記録は読むだけで書かない。
watch の部品は関数の中で import する（watch がこのモジュールを読む側になるため）。
画面の部品（CSS・LINE_HTML・JS）もここに置き、watch.py は連結して呼ぶだけ。
"""
from datetime import date

import fetchstate
import history
import pacing

STALE_KEY = "stale_display_days"   # filters の設定名。無ければ前回分は出さない（値は未定・J2）
_NOT_TODAY = (fetchstate.PARTIAL, fetchstate.FAILED, fetchstate.NOT_RUN)


def _type_hint(url: str) -> str:
    """旧形式の保存だけに使う、物件のURLからの種別ヒント（更地/中古戸建）。"""
    return "中古戸建" if "chukoikkodate" in url or "/kodate/" in url else "更地"


def restore(snapshot: dict, site: dict, site_filters: dict) -> list:
    """保存記録（data/snapshots）から `_make_record` 相当のレコードを組み直す。通信はしない。

    2026-07-26以降の保存には判定済みの値（種別・間取り・敷金礼金・建築可否等）があるので
    そのまま使う（目印は "verdict"。_make_record が必ず入れる）。それより前の保存は
    所在地と見出しから `_make_record` で判定し直す（建築可否はほぼ不明になる）。
    key は保存の時の値をそのまま使う（★・非表示が引く値を変えない）。
    """
    import watch

    site_tab = site.get("tab", "home")
    props = []
    for key, v in (snapshot.get("keys", {}) or {}).items():
        if not isinstance(v, dict):
            continue
        url = v.get("url", "") or ""
        text = v.get("text", "") or ""
        location = v.get("location", "") or ""
        price, area = v.get("price_man"), v.get("area_sqm")

        if "verdict" in v:
            shubetsu = v.get("shubetsu") or "更地"
            rec = {
                "url": url, "text": text[:120],
                "price_man": price, "area_sqm": area, "area_estimated": bool(v.get("area_estimated")),
                "tsubo_man": v.get("tsubo_man"),
                "shubetsu": shubetsu, "shubetsu_reason": v.get("shubetsu_reason") or "",
                "ceiling_man": watch.ceiling_for(shubetsu, site_filters),
                "chimoku": v.get("chimoku") or "—", "toshikeikaku": v.get("toshikeikaku") or "—",
                "setsudo": v.get("setsudo"),
                "rebuild_mark": v.get("rebuild_mark") or "不明",
                "rebuild_reason": v.get("rebuild_reason") or "",
                "zokujinsei": bool(v.get("zokujinsei")),
                "verdict": v.get("verdict") or "数値不明",
                "interest": v.get("interest") or [], "caution": v.get("caution") or [],
                "ng_areas": v.get("ng_areas") or [],
                "location": location, "machi": v.get("machi") or "",
                "madori": v.get("madori"), "chikunen": v.get("chikunen"),
                "kanrihi": v.get("kanrihi"), "shikikin": v.get("shikikin"),
                "reikin": v.get("reikin"),
            }
        else:
            rec = watch._make_record(
                url, text, price, area, False, (location + " " + text).strip(), site_filters,
                location=location, default_type=_type_hint(url),
                shubetsu_override=("賃貸その他" if site_tab == "rent" else None))

        for name in history.VILLA_KEPT:   # 別荘地の判定は保存した物だけ（無ければ画面を作る時に判定し直す）
            rec.pop(name, None)
            if name in v:
                rec[name] = v[name]
        rec["key"] = key
        rec["first_seen"] = v.get("first_seen") or v.get("last_seen") or ""
        rec["last_seen"] = v.get("last_seen") or ""
        rec["tab"] = v.get("tab") or site_tab
        if v.get("aliases"):   # 引き継いだ掲載の旧い key（history.py）
            rec["aliases"] = v["aliases"]
        props.append(rec)
    return props


def disappeared_entries(archive: dict, site_name: str, tab: str, today: str) -> list:
    """消滅（掲載期間内）の一覧。要素は (サイト名, 記録, 経過日数, サイトのタブ)。"""
    import watch

    out = []
    for a in archive.values():
        d = watch._days_between(today, a.get("removed_on", today))
        if 0 <= d <= watch.DISAPPEAR_WINDOW_DAYS:
            out.append((a.get("site_name", site_name), a, d, tab))
    return out


def _age(snapshot: dict, today: str):
    """(最終成功日 YYYY-MM-DD, 今日までの日数)。保存日が読めなければ ("", None)。"""
    day = str(snapshot.get("fetched_at", ""))[:10]
    try:
        return day, (date.fromisoformat(today) - date.fromisoformat(day)).days
    except ValueError:
        return "", None


def _carry(row: dict, site: dict, site_filters: dict, limit: int, today: str) -> list:
    """今日取れなかったサイトの行へ前回成功分を載せる。戻り値は同じ条件で戻す消滅の一覧。"""
    import watch

    # 再掲しない: 運営者の禁止（republish: hold）と robots で不可
    if site.get("republish") == "hold" or row["reason"].startswith(fetchstate.ROBOTS):
        return []
    snapshot = watch.load_snapshot(row["id"])
    day, age = _age(snapshot, today)
    if age is None or not 0 <= age <= limit:
        return []
    props = restore(snapshot, site, site_filters)
    for p in props:
        p["tab"], p["as_of"] = row["tab"], "" if age == 0 else day   # 当日に取れた内容は前回分と示さない
    row["props"], row["carried"] = props, len(props)
    return disappeared_entries(watch.load_archive(row["id"]), row["name"], row["tab"], today)


def _fixed_order(rows: list, sites: list) -> list:
    """sites（_disperse_by_domain の順）どおり。ただし homes.co.jp はその後ろ、kodate_result_ は最後。"""
    def rank(pair):
        index, site = pair
        if site["id"].startswith("kodate_result_"):
            return 2, index
        return int(pacing.policy_for(site["url"])[0] == "homes.co.jp"), index

    order = {site["id"]: n for n, (_, site) in enumerate(sorted(enumerate(sites), key=rank))}
    return sorted(rows, key=lambda r: order[r["id"]])


def finish(rows: list, disappeared: list, sites: list, today: str, tab_filters: dict):
    """取得が終わった後に、報告へ渡す (行, 消滅の一覧) を作る。

    行の順は取得の順と切り離す（画面は先に並んだ掲載の key で★・非表示を引くため、順が変わると
    代表が替わる）。件数（raw・fit_cnt 等）は今日取れた分のまま。前回分の件数は carried。
    """
    import watch

    by_id = {s["id"]: s for s in sites}
    limit = tab_filters["home"].get(STALE_KEY)
    if limit is not None and not (type(limit) is int and limit >= 0):   # 真偽値も不可。巡回は止めない
        watch.log.warning(f"filters.{STALE_KEY} が0以上の整数でないため、前回分は表示しない: {limit!r}")
        limit = None
    for row in rows:
        row["carried"] = 0
        if limit is not None and row["state"] in _NOT_TODAY:
            disappeared = disappeared + _carry(row, by_id[row["id"]], tab_filters.get(row["tab"], tab_filters["home"]),
                                               limit, today)
        for p in row["props"]:
            p.setdefault("as_of", "")
    return _fixed_order(rows, sites), disappeared


def month_day(iso: str) -> str:
    """画面用の取得日（0埋めしない「12/23」）。当日分（空）は空のまま。"""
    if not iso:
        return ""
    d = date.fromisoformat(iso)
    return f"{d.month}/{d.day}"


# ---- 画面の部品 ----
# 掲載サイト欄は幅を超えると省略記号で切れるので、日付は欄の中の別の行に出す
CSS = (
    ".listtbl td.sitecell .carrynote{display:block;white-space:normal;font-size:11px;line-height:1.3;color:#8a4b00;}"
    ".listtbl td.sitecell .carrynote b{white-space:nowrap;}"   # 「12/24時点」は途中で折り返さない
    ".carryline{display:block;color:#8a4b00;font-size:12px;}"
)
LINE_HTML = "<span class='carryline' id='carryLine'></span>"   # 検索条件を閉じていても見える所に置く

# watch の _FILTER_JS より前に連結する（末尾の初回 render() がここの let を読むため。後ろだと TDZ）
JS = r"""
let CARRY_BY=null;  // 同じ物件の群(_dk) → Map(サイト名 → 取得日。当日は空)
function carryMembers(g){
  if(!CARRY_BY){
    CARRY_BY=new Map();
    DATA.forEach(d=>{const m=CARRY_BY.get(d._dk)||new Map();if(!d.asof||!m.has(d.site))m.set(d.site,d.asof);CARRY_BY.set(d._dk,m);});
  }
  return CARRY_BY.get(g.rep._dk)||new Map();
}
// 掲載サイト欄の title と、サイト名の後ろに付ける部分。代表が当日の分なら欄の表示は変えない
function carryNote(g){
  const others=g.sites.length-1, more=others>0?" <span class=muted>ほか"+others+"件</span>":"";
  const members=[...carryMembers(g)];
  if(!members.some(([s,a])=>a))return {title:g.sites.join(' / '),tail:more};
  const title=members.map(([s,a])=>s+'（'+(a?a+'時点':'本日')+'）').join(' / ');
  if(!g.rep.asof)return {title,tail:more};
  const now=[...new Set(members.filter(([s,a])=>!a).map(([s])=>mobileSite(s)))];
  const rest=now.length?"ほか"+(now.length>2?now.length+"件":esc(now.join('・')))+"は本日確認":(others>0?"ほか"+others+"件":"");
  return {title,tail:"<span class=carrynote><b>"+esc(g.rep.asof)+"時点</b> "+rest+"</span>"};
}
// 件数表示の下の1行。数えるのは今のタブに属するサイトの数。skipped は対象を選んだ更新で取りに行っていないサイト
function renderCarryLine(){
  const el=document.getElementById('carryLine'); if(!el)return;
  const mine=SUMMARY.filter(r=>siteBelongsToUiTab(r.tab,S.tab));
  const bad=r=>['部分','失敗','未実行'].includes(r.state);
  const skipped=mine.filter(r=>r.skipped), rows=mine.filter(r=>!r.skipped&&bad(r));
  const shown=list=>list.filter(r=>r.carried>0).length;
  const count=(label,list)=>label+shown(list)+'件・表示なし'+(list.length-shown(list))+'件）';
  const text=[];
  if(skipped.length)text.push('今回取り直したのは'+mine.filter(r=>!r.skipped&&!bad(r)).length+'件。ほかは前回の内容'+count('（表示',skipped));
  if(rows.length)text.push('今日取れなかったサイトが'+rows.length+'件あります'+count('（前回の内容を表示',rows));
  el.textContent=text.join('。');
}
"""
