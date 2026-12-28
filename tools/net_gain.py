"""候補の物件が既存の収集に無いかを調べる（評価専用の読み取りだけの道具）。

# @owns 候補の物件が既存の収集に無いかの判定（評価専用）

契約: docs/tasks/20261225_r13_contract.md M-a・M-c・M-d。区分の表: docs/tasks/20261225_coverage_expansion_design.md §4。
製品の巡回・表示から import しない。通信しない。画面の名寄せには流用しない。
「純増候補」は、調べた集合に無かったという意味だけを持つ。
"""
import random
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date

import fujiview

NOT_COMPARABLE, SAME, PRICE_DIFFERS, LIKELY = "比較不可", "同じ", "値段違い", "同じらしい"
NEW, NEW_INCOMPLETE = "純増候補", "純増候補（既存側不完全）"
_CATEGORY_NAME = {2: SAME, 3: PRICE_DIFFERS, 4: LIKELY}
_VERDICT_KEY = {"新規": "確認済みの純増", "既存と同じ": "既存と同じだった", "判断できない": "判断できない"}
_WARN_DAYS = 3
_UNKNOWN_TOWN = "市町不明"
_LINK_LETTERS = "ヶケッツガが"   # 地名の間に入る1字。同じ字とみなす
_ERA_BASE = {"昭和": 1925, "平成": 1988, "令和": 2018}
_BUILT_RE = re.compile(r"(?:((?:19|20)\d{2})|(昭和|平成|令和)(元|\d{1,2}))年(?:(\d{1,2})月)?(?:築|建築)?")


@dataclass
class Report:
    rows: list
    counts: dict
    warnings: list
    uncomparable: dict   # 既存側で読めず比べられなかった件数（市町 → 件数）


def _key(item: dict) -> tuple:
    return (str(item.get("source") or ""), str(item["id"]))


# ---- 表記の統一 ---------------------------------------------------------------

def _compact(text) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(text or "")))


def _fold(name: str) -> str:
    """地名の間の「ヶ・ケ・ッ・ツ・ガ・が」を1つに寄せる（先頭と末尾の字は寄せない）。長さは変えない。"""
    last = len(name) - 1
    return "".join("ケ" if 0 < i < last and ch in _LINK_LETTERS else ch for i, ch in enumerate(name))


def _town(value):
    """市町は県・郡と空白を除く。何も残らなければ None。"""
    name = re.sub(r"^(?:北海道|東京都|京都府|大阪府|[^市区町村郡]{2,3}県)", "", _compact(value))
    return re.sub(r"^.+?郡(?=.+[町村]$)", "", name) or None


def _unify_oaza(value, town):
    """空白と先頭の「大字」を除き、字（あざ）より後ろを落として、間の1字を寄せる。

    「字」で切るのは、前の部分がその市町の大字として表にある時だけ（「本字千本」は切らない）。
    切れる所が2つ以上あれば、一番長い大字を採る。
    """
    name = _compact(value).removeprefix("大字")
    if "字" in name[1:]:
        known = {_fold(n) for n in fujiview.load_table().get(town) or {}}
        cuts = [i for i, ch in enumerate(name) if i and ch == "字" and _fold(name[:i]) in known]
        if cuts:
            name = name[:max(cuts)]
    return _fold(name) or None


def _unify(item: dict) -> dict:
    """比べる前の写し。渡された記録は書き換えない。"""
    town = _town(item.get("town"))
    return {**item, "town": town, "oaza": _unify_oaza(item.get("oaza"), town)}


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
    """(区分, 一致した詳細項目の数)。同じ土地と言えなければ None。表記は統一済みで渡す。"""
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
    judged = _judge(_unify(candidate), _unify(existing_one))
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
                category = _judge(items[i], items[j])[0]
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


def _coverage_by_town(coverage: dict) -> dict:
    """市町（表記を統一） → 既存側が不完全か。表記違いが2つあれば、1つでも不完全なら不完全。"""
    result = {}
    for town, status in coverage.items():
        incomplete = status["total"] == 0 or status["done"] < status["total"]
        result[_town(town)] = result.get(_town(town), False) or incomplete
    return result


def _reject_duplicates(keys: list, label: str) -> None:
    duplicated = sorted(str(k) for k, n in Counter(keys).items() if n > 1)
    if duplicated:
        raise ValueError(f"{label}が重複している: {duplicated[:5]}")


def compare(candidates: list, existing: list, coverage: dict, *, today: str) -> Report:
    """候補を束ねた代表ごとに、束ねた既存側との区分を出す。

    today は契約の引数。区分にも警告にも使わない（取得日の差は組の中の2つの日付で見る）。
    """
    _reject_duplicates([c["id"] for c in candidates], "候補の id ")
    _reject_duplicates([_key(e) for e in existing], "既存側の (source, id) ")
    originals = {c["id"]: c for c in candidates}
    existing = [_unify(e) for e in existing]
    incomplete = _coverage_by_town(coverage)
    uncomparable = dict(Counter(e["town"] or _UNKNOWN_TOWN for e in existing if not _comparable(e)))

    theirs_by_place = {}
    for members, _ in _bundle(existing):
        if _comparable(members[0]):
            theirs_by_place.setdefault((members[0]["town"], members[0]["oaza"]), []).append(members)

    bundles = _bundle([_unify(c) for c in candidates])
    counts = {name: 0 for name in (NOT_COMPARABLE, SAME, PRICE_DIFFERS, LIKELY, NEW, NEW_INCOMPLETE)}
    rows, far_pairs = [], []
    for members, _ in bundles:
        head, match, match_source, hits, gap = members[0], "", "", [], None
        if not _comparable(head):
            category = NOT_COMPARABLE
        else:
            for other in theirs_by_place.get((head["town"], head["oaza"]), []):
                pair = _best_pair(members, other)
                if pair:
                    hits.append((pair[0], _key(other[0]), pair[1], pair[2]))
            if hits:
                rank, existing_key, a, b = min(hits, key=lambda h: (h[0], h[1]))
                category, gap = _CATEGORY_NAME[rank[0]], _day_gap(a, b)
                match_source, match = existing_key
                if gap is not None and gap > _WARN_DAYS:
                    far_pairs.append(f"取得日の差が{_WARN_DAYS}日を超える組: 候補 {a['id']} と "
                                     f"既存 {b['id']}（{gap}日）")
            else:
                category = NEW_INCOMPLETE if incomplete.get(head["town"], True) else NEW
        counts[category] += 1
        rows.append({"candidate": originals[head["id"]], "category": category, "match": match,
                     "match_source": match_source, "match_count": len(hits), "bundled": [m["id"] for m in members[1:]],
                     "day_gap": gap})
    counts["候補の総数"] = len(candidates)
    counts["束の数"] = sum(len(members) > 1 for members, _ in bundles)
    counts["同じらしいだけの束の数"] = sum(likely_only for _, likely_only in bundles)

    towns = {m["town"] for members, _ in bundles for m in members if m["town"]}
    towns |= {town for town in incomplete if town}
    warnings = [f"既存側が不完全な市町: {town}" for town in sorted(towns) if incomplete.get(town, True)]
    warnings += [f"既存側に比べられない物がある: {town} {n}件"
                 for town, n in sorted(uncomparable.items())]
    warnings += far_pairs
    undated = sorted(str(c["id"]) for c in candidates if not c.get("as_of"))
    if undated:
        warnings.append(f"候補に取得日が無い（{len(undated)}件）: {', '.join(undated)}")
    return Report(rows, counts, warnings, uncomparable)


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


def _read_oaza(location, town):
    """所在地の市町の直後（市町の字が無ければ先頭）から読めた大字を、表の表記で返す。

    文中のどこかの地名は拾わず（「熱海市「南熱海グリーンヒル」」を熱海にしない）、
    間の1字は寄せて比べる（「川原ヶ谷」＝「川原ケ谷」）。名前の一覧は fujiview.load_table から借りる。
    大字の行が無く小字ごとの行しか無い時は、地番の手前までを大字とする（切る所は fujiview._HEAD_CUT_RE）。
    """
    names = fujiview.load_table().get(town) or {}
    text = _compact(location)
    for start in [m.end() for m in re.finditer(re.escape(town), text)] or [0]:
        rest = re.sub(r"^(?:大字|字)", "", text[start:])
        hits = [n for n in names if _fold(rest[:len(n)]) == _fold(n)]
        if hits:
            return max(hits, key=len)
        head = fujiview._HEAD_CUT_RE.split(rest, maxsplit=1)[0]
        parts = sorted(n for n in names if _fold(n[:len(head)]) == _fold(head))
        if len(head) >= 2 and parts:
            return parts[0][:len(head)]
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
        town = _town(record.get("machi"))
        items.append({
            "id": f"{source}:{key}", "source": source, "town": town,
            "oaza": _read_oaza(record.get("location"), town) if town else None,
            "land_sqm": record.get("area_sqm") or None, "building_sqm": None,
            "price_man": record.get("price_man") or None,
            "built": _built(record.get("chikunen")), "as_of": as_of,
            "url": record.get("url") or "",
        })
    return items
