"""保存済みの記録（検出日・消滅・未確認）の読み書きと、今回の一覧との突き合わせ。

# @owns 1サイトの保存記録（data/snapshots・data/archive）の読み書きと、検出日・消滅・unseen の更新

契約の正本: docs/tasks/20261225_contract.md の C2〜C4・C8。「今回の結果を保存・消滅に使ってよいか」
の判断は fetchstate が持ち、ここはその結果（vanish）を受けて記録を更新するだけ。
"""
import json
import os
from collections import Counter

from shubetsu import HOUSE_SHUBETSU

# 2026-07-26以降: --rebuild が種別・間取り・敷金礼金・建築可否等を正確に復元できるよう、判定済みの
# 確定値も保存する（カード全文(flag_text)は保存しない＝判定結果だけで rebuild は再現できるため）。
# verdict は _make_record が必ず非None文字列で設定するため、--rebuild 側はこのキーの有無を
# 「新形式スナップショットか」の目印として使う（古いスナップショットとの後方互換の分岐）。
_KEPT = ("shubetsu", "shubetsu_reason", "madori", "chikunen", "kanrihi", "shikikin", "reikin",
         "rebuild_mark", "rebuild_reason", "chimoku", "toshikeikaku", "setsudo", "tsubo_man",
         "verdict", "interest", "caution", "ng_areas", "zokujinsei", "machi", "tab", "area_estimated")
VILLA_KEPT = ("villa", "villa_dict", "villa_unnamed")   # 別荘地の判定（villa.py）。付いた掲載だけ保存する


def read_json(path) -> dict:
    """無ければ {}。壊れていれば握りつぶさず例外（上書きして記録を失わないため）。"""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"記録の形が違う: {path}")
    return data


def write_json(path, data: dict) -> None:
    """一時ファイルに書いてから置き換える。途中で失敗しても元を壊さず、一時ファイルも残さない。"""
    text = json.dumps(data, ensure_ascii=False, indent=2)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _identity(record: dict):
    """同じ掲載か比べる値 (市町, 所在地, 面積, 家か)。1つでも欠ければ None。"""
    machi, area, kind = record.get("machi"), record.get("area_sqm"), record.get("shubetsu")
    location = "".join((record.get("location") or "").split())   # 空白の差は無視
    return (machi, location, area, kind in HOUSE_SHUBETSU) if machi and location and area and kind else None


def _continued(prev: dict, unseen: dict, props: list, detail_id) -> dict:
    """見出しが変わって key が変わった掲載の {今回の key: 前回の key}。確かめられた組だけ（契約O2）。

    前回の keys にあって今回に無い記録と、今回あって前回の keys にも unseen にも無い物件で、詳細IDが
    前回・今回の両方で1件だけ、かつ市町・所在地・面積・家か土地かが一致する物。価格は見ない。
    """
    if detail_id is None:
        return {}
    olds = [(detail_id(v.get("url", "")), k, v) for k, v in prev.items() if isinstance(v, dict)]
    news = [(detail_id(p["url"]), p) for p in props]
    old_count, new_count = Counter(i for i, _, _ in olds), Counter(i for i, _ in news)
    keys_now = {p["key"] for p in props}
    gone = {i: (k, v) for i, k, v in olds
            if i and old_count[i] == 1 and new_count[i] == 1 and k not in keys_now and v.get("first_seen")}
    out = {}
    for i, p in news:
        if i in gone and p["key"] not in prev and p["key"] not in unseen:
            old_key, old = gone[i]
            if _identity(p) is not None and _identity(p) == _identity(old):
                out[p["key"]] = old_key
    return out


def merge(snapshot: dict, archive: dict, props: list, today: str, site_name: str, vanish: bool, detail_id=None):
    """今回の一覧を記録へ反映する。戻り値は (keys, unseen, 新着の物件)。archive は書き換える。

    vanish が偽（上限・範囲制限）の時は、見えなくなった物件を消滅にせず unseen に残す（自動削除しない）。
    detail_id（URL→物件ごとのID）を渡すと、同じ掲載だと確かめられた物は検出日と旧い key（aliases）を引き継ぐ。
    """
    prev, unseen = snapshot.get("keys", {}), snapshot.get("unseen", {})
    continued = _continued(prev, unseen, props, detail_id)
    current, added = {}, []
    for p in props:
        old_key = continued.get(p["key"])
        old = prev[old_key] if old_key else prev.get(p["key"]) or unseen.get(p["key"])
        old = old if isinstance(old, dict) else {}
        first = old.get("first_seen")
        p["first_seen"], p["last_seen"] = first or today, today
        if not first:
            added.append(p)
        past = [*(old.get("aliases") or []), *([old_key] if old_key else [])]
        aliases = [k for k in dict.fromkeys(past) if k != p["key"]]   # 古い順。自分の key は入れない
        if aliases:
            p["aliases"] = aliases
        current[p["key"]] = {
            "first_seen": p["first_seen"], "last_seen": today,
            "location": p["location"], "price_man": p["price_man"],
            "area_sqm": p["area_sqm"], "url": p["url"], "text": p["text"],
            **{name: p.get(name) for name in _KEPT},
            **{name: p[name] for name in VILLA_KEPT if name in p},
            **({"aliases": aliases} if aliases else {}),
        }
    carried = set(continued.values())   # 続きのある旧い key は消滅にも unseen にもしない
    lost = {k: v for k, v in {**unseen, **prev}.items()
            if k not in current and k not in carried and isinstance(v, dict)}
    if vanish:   # removed → archive 退避（消滅検出日を記録）
        for k, v in lost.items():
            if k not in archive:
                archive[k] = {
                    "first_seen": v.get("first_seen", today),
                    "last_seen": v.get("last_seen", today),
                    "location": v.get("location", ""), "price_man": v.get("price_man"),
                    "area_sqm": v.get("area_sqm"), "url": v.get("url", ""),
                    "text": v.get("text", ""), "removed_on": today, "site_name": site_name,
                }
        lost = {}
    for k in list(archive):   # 再出現したら archive から除去
        if k in current:
            del archive[k]
    return current, lost, added
