"""保存済みの記録（検出日・消滅・未確認）の読み書きと、今回の一覧との突き合わせ。

# @owns 1サイトの保存記録（data/snapshots・data/archive）の読み書きと、検出日・消滅・unseen の更新

契約の正本: docs/tasks/20261225_contract.md の C2〜C4・C8。「今回の結果を保存・消滅に使ってよいか」
の判断は fetchstate が持ち、ここはその結果（vanish）を受けて記録を更新するだけ。
"""
import json
import os

# 2026-07-26以降: --rebuild が種別・間取り・敷金礼金・建築可否等を正確に復元できるよう、判定済みの
# 確定値も保存する（カード全文(flag_text)は保存しない＝判定結果だけで rebuild は再現できるため）。
# verdict は _make_record が必ず非None文字列で設定するため、--rebuild 側はこのキーの有無を
# 「新形式スナップショットか」の目印として使う（古いスナップショットとの後方互換の分岐）。
_KEPT = ("shubetsu", "shubetsu_reason", "madori", "chikunen", "kanrihi", "shikikin", "reikin",
         "rebuild_mark", "rebuild_reason", "chimoku", "toshikeikaku", "setsudo", "tsubo_man",
         "verdict", "interest", "caution", "ng_areas", "zokujinsei", "machi", "tab", "area_estimated")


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


def merge(snapshot: dict, archive: dict, props: list, today: str, site_name: str, vanish: bool):
    """今回の一覧を記録へ反映する。戻り値は (keys, unseen, 新着の物件)。archive は書き換える。

    vanish が偽（上限・範囲制限）の時は、見えなくなった物件を消滅にせず unseen に残す（自動削除しない）。
    """
    prev, unseen = snapshot.get("keys", {}), snapshot.get("unseen", {})
    current, added = {}, []
    for p in props:
        old = prev.get(p["key"]) or unseen.get(p["key"])
        first = old.get("first_seen") if isinstance(old, dict) else None
        p["first_seen"], p["last_seen"] = first or today, today
        if not first:
            added.append(p)
        current[p["key"]] = {
            "first_seen": p["first_seen"], "last_seen": today,
            "location": p["location"], "price_man": p["price_man"],
            "area_sqm": p["area_sqm"], "url": p["url"], "text": p["text"],
            **{name: p.get(name) for name in _KEPT},
        }
    lost = {k: v for k, v in {**unseen, **prev}.items() if k not in current and isinstance(v, dict)}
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
