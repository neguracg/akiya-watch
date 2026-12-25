"""候補の物件が既存の収集に無いかを調べる（評価専用の読み取りだけの道具）。

# @owns 候補の物件が既存の収集に無いかの判定（評価専用）

契約: docs/tasks/20261225_r13_contract.md M-a・M-c。区分の表: docs/tasks/20261225_coverage_expansion_design.md §4。
製品の巡回・表示から import しない。通信しない。画面の名寄せには流用しない。
「純増候補」は、調べた集合に無かったという意味だけを持つ。
"""
import random
import re
import unicodedata
from dataclasses import dataclass
from datetime import date

import fujiview

NOT_COMPARABLE, SAME, PRICE_DIFFERS, LIKELY = "比較不可", "同じ", "値段違い", "同じらしい"
NEW, NEW_INCOMPLETE = "純増候補", "純増候補（既存側不完全）"
_CATEGORY_NAME = {2: SAME, 3: PRICE_DIFFERS, 4: LIKELY}
_VERDICT_KEY = {"新規": "確認済みの純増", "既存と同じ": "既存と同じだった", "判断できない": "判断できない"}
_WARN_DAYS = 3
_ERA_BASE = {"昭和": 1925, "平成": 1988, "令和": 2018}
_BUILT_RE = re.compile(r"(?:((?:19|20)\d{2})|(昭和|平成|令和)(元|\d{1,2}))年(?:(\d{1,2})月)?(?:築|建築)?")


@dataclass
class Report:
    rows: list
    counts: dict
    warnings: list


def _key(item: dict) -> tuple:
    return (str(item.get("source") or ""), str(item["id"]))


# ---- 1件どうしの区分 ---------------------------------------------------------

def _known(value) -> bool:
    return value is not None and value != ""


def _near(a, b) -> bool:
    """面積の差が1.0㎡以下か（小数の誤差は丸めてから比べる）。"""
    return round(abs(a - b), 6) <= 1.0


def _year_month(built):
    if not _known(built):
        return None
    year, _, month = str(built).partition("-")
    return int(year), int(month) if month else None


def _built_match(a, b):
    """True=一致 / False=食い違い / None=どちらかが不明。片方が年だけなら年で比べる。"""
    x, y = _year_month(a), _year_month(b)
    if x is None or y is None:
        return None
    return x[0] == y[0] and (x[1] is None or y[1] is None or x[1] == y[1])


def _building_match(a, b):
    if a is None or b is None:
        return None
    return _near(a, b)


def _price_match(a, b):
    if a is None or b is None:
        return None
    return a == b


def _comparable(item: dict) -> bool:
    return (_known(item.get("town")) and _known(item.get("oaza"))
            and item.get("land_sqm") is not None)


def _judge(a: dict, b: dict):
    """(区分, 一致した詳細項目の数)。同じ土地と言えなければ None。"""
    if not (_comparable(a) and _comparable(b)):
        return None
    if (a["town"], a["oaza"]) != (b["town"], b["oaza"]) or not _near(a["land_sqm"], b["land_sqm"]):
        return None
    price = _price_match(a.get("price_man"), b.get("price_man"))
    building = _building_match(a.get("building_sqm"), b.get("building_sqm"))
    built = _built_match(a.get("built"), b.get("built"))
    if price is True and (building is True or built is True):
        category = 2
    elif building is True and price is False and built is not False:
        category = 3
    else:
        category = 4
    return category, sum(x is True for x in (price, building, built))


def classify(candidate: dict, existing_one: dict):
    """設計§4の区分（2=同じ・3=値段違い・4=同じらしい）。どれでもなければ None。"""
    judged = _judge(candidate, existing_one)
    return judged[0] if judged else None


# ---- 束ね --------------------------------------------------------------------

def _bundle(items: list) -> list:
    """区分2〜4でつながる物を1束にする。戻り値は (束の中身, 区分4だけでつながったか) の並び。

    中身・束の順はどちらも (source,id) 順なので、入力の順で結果が変わらない。
    """
    items = sorted(items, key=_key)
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    places = {}
    for i, item in enumerate(items):
        if _comparable(item):
            places.setdefault((item["town"], item["oaza"]), []).append(i)
    strong = []  # 区分2・3でつながった組の片方
    for indexes in places.values():
        indexes.sort(key=lambda i: items[i]["land_sqm"])
        for n, i in enumerate(indexes):
            for j in indexes[n + 1:]:
                if not _near(items[i]["land_sqm"], items[j]["land_sqm"]):
                    break   # 土地面積順なので、これより後ろも離れている
                category = classify(items[i], items[j])
                if category < 4:
                    strong.append(i)
                parent[find(i)] = find(j)
    groups = {}
    for i, item in enumerate(items):
        groups.setdefault(find(i), []).append(item)
    strong_roots = {find(i) for i in strong}
    ordered = sorted(groups.items(), key=lambda pair: _key(pair[1][0]))
    return [(members, len(members) > 1 and root not in strong_roots) for root, members in ordered]


# ---- 候補と既存の比較 ---------------------------------------------------------

def _day_gap(a: dict, b: dict):
    x, y = a.get("as_of"), b.get("as_of")
    if not x or not y:
        return None
    return abs((date.fromisoformat(x) - date.fromisoformat(y)).days)


def _best_pair(mine: list, theirs: list):
    """束どうしで一番強い組: 区分が小さい順、一致した項目の多い順、(source,id) の順。"""
    best = None
    for a in mine:
        for b in theirs:
            judged = _judge(a, b)
            if judged:
                rank = (judged[0], -judged[1])
                if best is None or rank < best[0]:
                    best = (rank, a, b)
    return best


def _incomplete(coverage: dict, town) -> bool:
    status = coverage.get(town)
    return not status or status["total"] == 0 or status["done"] < status["total"]


def compare(candidates: list, existing: list, coverage: dict, *, today: str) -> Report:
    """候補を束ねた代表ごとに、束ねた既存側との区分を出す。

    today は契約の引数。区分にも警告にも使わない（取得日の差は組の中の2つの日付で見る）。
    """
    ids = [c["id"] for c in candidates]
    duplicated = sorted({str(i) for i in ids if ids.count(i) > 1}) if len(set(ids)) != len(ids) else []
    if duplicated:
        raise ValueError(f"候補の id が重複している: {duplicated[:5]}")

    theirs_by_place = {}
    for members, _ in _bundle(existing):
        if _comparable(members[0]):
            theirs_by_place.setdefault((members[0]["town"], members[0]["oaza"]), []).append(members)

    bundles = _bundle(candidates)
    counts = {name: 0 for name in (NOT_COMPARABLE, SAME, PRICE_DIFFERS, LIKELY, NEW, NEW_INCOMPLETE)}
    rows, far_pairs = [], []
    for members, _ in bundles:
        head, match, hits, gap = members[0], "", [], None
        if not _comparable(head):
            category = NOT_COMPARABLE
        else:
            for other in theirs_by_place.get((head["town"], head["oaza"]), []):
                pair = _best_pair(members, other)
                if pair:
                    hits.append((pair[0], _key(other[0]), pair[1], pair[2]))
            if hits:
                rank, existing_key, a, b = min(hits, key=lambda h: (h[0], h[1]))
                category, match, gap = _CATEGORY_NAME[rank[0]], existing_key[1], _day_gap(a, b)
                if gap is not None and gap > _WARN_DAYS:
                    far_pairs.append(f"取得日の差が{_WARN_DAYS}日を超える組: 候補 {a['id']} と "
                                     f"既存 {b['id']}（{gap}日）")
            else:
                category = NEW_INCOMPLETE if _incomplete(coverage, head["town"]) else NEW
        counts[category] += 1
        rows.append({"candidate": head, "category": category, "match": match,
                     "match_count": len(hits), "bundled": [m["id"] for m in members[1:]],
                     "day_gap": gap})
    counts["候補の総数"] = len(candidates)
    counts["束の数"] = sum(len(members) > 1 for members, _ in bundles)
    counts["同じらしいだけの束の数"] = sum(likely_only for _, likely_only in bundles)

    towns = {c["town"] for c in candidates if c.get("town")}
    towns |= set(coverage)
    warnings = [f"既存側が不完全な市町: {town}" for town in sorted(towns) if _incomplete(coverage, town)]
    warnings += far_pairs
    undated = sorted(str(c["id"]) for c in candidates if not c.get("as_of"))
    if undated:
        warnings.append(f"候補に取得日が無い（{len(undated)}件）: {', '.join(undated)}")
    return Report(rows, counts, warnings)


# ---- 人の確認 ----------------------------------------------------------------

def _new_rows(report: Report) -> list:
    return [r for r in report.rows if r["category"] in (NEW, NEW_INCOMPLETE)]


def confirmed(report: Report, reviews: dict) -> dict:
    """人が確認した分だけを数える。見ていない分は推計しない。"""
    targets = {r["candidate"]["id"] for r in _new_rows(report)}
    result = {"見た件数": 0, "確認済みの純増": 0, "既存と同じだった": 0, "判断できない": 0}
    for cid, verdict in reviews.items():
        if cid not in targets:
            raise ValueError(f"純増候補でない id: {cid}")
        if verdict not in _VERDICT_KEY:
            raise ValueError(f"未知の判定: {verdict!r}（{cid}）")
        result["見た件数"] += 1
        result[_VERDICT_KEY[verdict]] += 1
    return result


def sample(report: Report, source: str, n: int = 20, seed: int = 0) -> list:
    """代表がその業者の純増候補から、確認する物を無作為に選ぶ（n未満なら全件）。"""
    pool = sorted((r["candidate"] for r in _new_rows(report) if r["candidate"].get("source") == source),
                  key=_key)
    return pool if len(pool) <= n else random.Random(seed).sample(pool, n)


# ---- 保存記録からの変換 -------------------------------------------------------

def _built(text):
    """「1990年10月」「平成2年」を 'YYYY-MM' / 'YYYY' にする。築年数・範囲などは None。"""
    head = unicodedata.normalize("NFKC", str(text or "")).split("/")[0].strip()
    found = _BUILT_RE.fullmatch(head)
    if not found:
        return None
    year, era, era_year, month = found.groups()
    if era:
        number = 1 if era_year == "元" else int(era_year)
        if number == 0:
            return None
        year = _ERA_BASE[era] + number
    if month is None:
        return str(year)
    return f"{year}-{int(month):02d}" if 1 <= int(month) <= 12 else str(year)


def _oaza(location, town):
    """所在地の市町の直後（または先頭）から大字が読めた時だけ返す。

    fujiview.lookup は文中のどこかの地名も拾う（「熱海市「南熱海グリーンヒル」」→熱海）ので、
    ここではその読みを採らない。
    """
    hit = fujiview.lookup(location or "", town)
    if not hit:
        return None
    name = hit["oaza"]
    if hit["method"] == "group":   # 「仁科〜(6小地域)」は大字「仁科」
        name = name.split("〜(")[0]
    text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", location))
    head = r"(?:大字|字)?" + re.escape(name)
    if re.search(re.escape(town) + head, text) or re.match(head, text):
        return name
    return None


def _is_rent(record: dict) -> bool:
    kind = record.get("shubetsu") or ""
    return record.get("tab") == "rent" or kind.startswith("賃貸") or kind == "駐車場"


def from_snapshot(snapshot: dict, source: str, as_of: str) -> list:
    """保存記録（data/snapshots の JSON 全体）の今の一覧（keys）を1件の形にする。賃貸は除く。"""
    items = []
    for key, record in snapshot.get("keys", {}).items():
        if _is_rent(record):
            continue
        town = record.get("machi") or None
        items.append({
            "id": f"{source}:{key}", "source": source, "town": town,
            "oaza": _oaza(record.get("location"), town) if town else None,
            "land_sqm": record.get("area_sqm") or None, "building_sqm": None,
            "price_man": record.get("price_man") or None,
            "built": _built(record.get("chikunen")), "as_of": as_of,
            "url": record.get("url") or "",
        })
    return items
