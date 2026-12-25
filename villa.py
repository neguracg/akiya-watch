"""物件が別荘地の中にあるかを、名称辞書と掲載の文字から判定する。

# @owns 物件が別荘地の中にあるかの判定

契約の正本: docs/tasks/20261225_r13_contract.md の L。設計: docs/tasks/20261225_villa_filter_design.md §1〜§3。
誤って「確定」にしない事を優先し、迷う書き方は「不明」に倒す。
保存するのは id・根拠の種類・欄・辞書の版だけで、原文の引用は持たない。
このモジュールは watch を読まない（標準ライブラリだけ）。
"""
import csv
import hashlib
import io
import re
import unicodedata
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent / "data" / "villa" / "villa_areas.csv"
CONFIRMED, UNKNOWN, NONE, STALE, OFF = "確定", "不明", "", "未再判定", "判定なし"

_COLUMNS = ("id", "name", "aliases", "towns", "status", "evidence", "note")
_USED = "確認済"
_STATUSES = (_USED, "未確認", "別荘地でない")
_STRENGTH = {"A": 4, "B": 3, "C": 2, "名前だけ": 1, "N": 0}

# ---- 照合の正規化（L6）。以下の正規表現はすべて正規化した後の文字に当てる（全角の括弧・数字は半角になる）
_DASHES = str.maketrans({c: "ー" for c in "ｰ−－‐‑–—-"})


def _norm(text) -> str:
    return "".join(unicodedata.normalize("NFKC", str(text or "")).split()).translate(_DASHES)


_OPEN = r"[「『【(\[]*"
_CLOSE = r"[」』】)\]]*"
_KIND = r"(?:別荘地|分譲地)?"
_PARTICLE = r"(?:の|を|が|に|へ|は)?"
_PHASE = r"(?:第?[0-9]+(?:期|丁目|区画)|の一角)*"   # 「第2期の近く」「一角から」も打ち消す

# ---- N 打ち消し。名前の直後の語と、直前の「近くの」等だけを見る（同じ文の離れた所の語では消さない）
_NEG_WORDS = (
    r"(?:外(?![観壁構装灯])|以外|区域外|エリア外|で(?:は)?(?:ない|なく|無い|ありません|ございません)|じゃ(?:ない|ありません)"
    r"|近く|近隣|近接|隣|まで|から|より|方面|入口|入り口|手前|望[むめみま]|見え|見下ろ|見渡|にも|他の|別の"
    r"|管理事務所|管理センター|管理棟|事務所|センター|バス停|停留所|そば|傍|周辺|付近|向かい|麓|行き|経由)"
)
_NEG_AFTER = re.compile(_CLOSE + _KIND + _CLOSE + _PHASE + _CLOSE + _PARTICLE + _NEG_WORDS)
_NEG_BEFORE = re.compile(
    r"(?:近くの|近くに(?:は)?|近所の|近郊の|隣に(?:は)?|周辺に(?:は)?|近隣の?|隣の|隣接(?:する|した|の)|周辺の|付近の|向かいの|対岸の|そばの|麓の|以外の|他の|別の"
    r"|(?:他の?|別の)物件(?:は|も|では|の|:)?)" + _KIND + _OPEN + r"$"
)

# ---- B 述語と、その後ろで打ち消すもの（否定・施設・ほかの物件）
_PREDICATE = re.compile(
    _KIND + r"(?:内(?:の(?!よう|様)|に|、|,|☆|★)|に建つ|に佇む|にある(?!よう)|に位置する|の一角|第[0-9]+期|第?[0-9]+(?:区画|丁目))"
)
_DENIAL = re.compile(r"ない|ません|なく|無い|無く|違い|違う|扱|多数")   # 「内の物件を扱う」は会社の宣伝文
_ELSEWHERE = re.compile(
    r"(?:ある|あります|建つ|位置する|の|、|,)*(?:別荘|管理|共同|共用|各種|町営)*"
    r"(?:事務所|センター|管理棟|管理所|管理会社|施設|バス停|停留所|ゴルフ|レストラン|ホテル|旅館|クラブハウス|売店"
    r"|スーパー|コンビニ|商店|郵便局|診療所|テニス|プール|公園|浴場|大浴場|会館|温泉(?:が|を|は|大?浴場|施設|会館)"
    r"|当社|弊社|営業所|案内所|モデルハウス|モデルルーム|物件(?:を|情報|一覧))"
    r"|も|他の|別の"
)
_SENTENCE_END = re.compile(r"[。!?]")
_REACH = 30   # 述語の後ろの否定を探す長さ（句点の無い一覧の文で、遠くの否定まで拾わない）


def _denied_after(text: str, end: int) -> bool:
    """述語の後ろが否定・施設・ほかの物件へ続くか。"""
    rest = text[end:]
    return bool(_ELSEWHERE.match(rest) or _DENIAL.search(_SENTENCE_END.split(rest[:_REACH])[0]))


# ---- C 見出し全体が 名前（＋別荘地）（＋丁目・期・区画）＋種別（L8-3・L8-8）
_C_TAIL = re.compile(
    r"(?:別荘地)?(?:第?[0-9]+(?:丁目|期|区画)|区画)*"
    r"(?:中古戸建|売戸建|戸建|中古住宅|中古別荘|別荘|土地|売地|売土地|更地|古家付き土地|空き家)"
)

# ---- A 所在地欄。名前の前は県・郡・市町・大字（＋番地）だけ、後ろは番号・区画と駅の括弧だけ（L8-2・L8-6）
_NUMBER = r"第?[0-9]+(?:期|丁目|区画|番地|番|号地|号|街区)?"
_KANJI = r"[一-龠々ヶケ]"
_STATION = (
    r"(?:JR|" + _KANJI + r"{0,8}鉄道)?(?:" + _KANJI + r"{1,8}線)?" + _KANJI + r"{1,8}駅"
    r"(?:より|から|まで|バス|徒歩|車|タクシー|約|停|下車|歩|分|km|m|ー|[0-9.,、・/])*"
)
_A_TAIL = re.compile(
    r"(?:(?:区画)?(?:番号|No\.?)?" + _NUMBER + r"(?:(?:ー|の|・|,|、)" + _NUMBER + r")*"
    r"|\((?:" + _STATION + r"|[0-9ー]+)\)|\[(?:" + _STATION + r"|[0-9ー]+)\])*"
)
_HEAD = r"(?:静岡県|神奈川県|山梨県)?(?:[一-龠]{1,4}郡)?"
_ANY_TOWN = r"[一-龠]{1,4}?[市町村]"
_NOT_OAZA = re.compile(r"近|隣|周辺|付近|方面|徒歩|最寄|望|管理|物件|別荘|分譲|売")


def _town_pattern(towns) -> str:
    return "(?:" + "|".join([*map(re.escape, sorted(towns, key=len, reverse=True)), _ANY_TOWN]) + ")"


def _is_address_head(prefix: str, towns, known_oaza) -> bool:
    """名前の前が住所の頭か。市町があれば大字は任意の漢字、市町が無ければ辞書に載る大字か何も無い時だけ。"""
    found = re.fullmatch(
        _HEAD + "(" + _town_pattern(towns) + r")?(?:大字|字)?([一-龠々ヶケノ之]{0,6})(?:[0-9ー]+(?:番地?)?の?)?", prefix)
    if not found:
        return False
    town, oaza = found.groups()
    return not _NOT_OAZA.search(oaza) if town else not oaza or oaza in known_oaza


# ---- 名称の無い「別荘地内」等（L7-7）
_UNNAMED = re.compile(r"別荘地(?:内|の中|の一角|に建つ|に佇む|にある(?!よう)|に位置)")


def _has_unnamed(text: str) -> bool:
    return any(
        not (_NEG_BEFORE.search(text[:m.start()]) or _NEG_AFTER.match(text, m.end()) or _denied_after(text, m.end()))
        for m in _UNNAMED.finditer(text)
    )


# ---------------------------------------------------------------- 辞書（L1）

class Dictionary:
    """名称辞書。error があれば areas は空で、判定には使わない。"""

    def __init__(self, areas=None, version="", error=""):
        self.areas = areas or {}
        self.version = version
        self.error = error
        self.towns = {town for area in self.areas.values() for town in area["towns"]}
        self.oaza = {oaza for area in self.areas.values() for oaza in area["oaza"]}
        owners = {}   # 正規化した名前 → それを名乗る id（未確認の名前も、長い方を採る照合には加える）
        for area_id, area in self.areas.items():
            for name in {_norm(n) for n in (area["name"], *area["aliases"])} - {""}:
                owners.setdefault(name, []).append(area_id)
        self.names = sorted(owners.items(), key=lambda item: (-len(item[0]), item[0]))


def _split(value: str) -> list:
    return [part.strip() for part in value.split("；") if part.strip()]


def _parse(text: str) -> dict:
    reader = csv.DictReader(io.StringIO(text), strict=True)
    missing = [c for c in _COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError("列が足りない: " + ",".join(missing))
    areas = {}
    for row in reader:
        if any(row[c] is None for c in _COLUMNS):
            raise ValueError(f"{reader.line_num}行目の列が足りない")
        area_id, name, status = row["id"].strip(), row["name"].strip(), row["status"].strip()
        places = [_norm(place).partition(":") for place in _split(row["towns"])]   # 「市町:大字」
        towns = [town for town, _, _ in places if town]
        if not area_id or area_id in areas:
            raise ValueError(f"id が空か重複: {reader.line_num}行目")
        if not _norm(name):
            raise ValueError(f"名前が空: {area_id}")
        if status not in _STATUSES:
            raise ValueError(f"未知の status: {area_id}")
        if status == _USED and not towns:
            raise ValueError(f"確認済なのに towns が空: {area_id}")
        areas[area_id] = {"name": name, "aliases": _split(row["aliases"]), "status": status,
                          "towns": towns, "oaza": [oaza for _, _, oaza in places if oaza]}
    return areas


def load(path=DEFAULT_PATH) -> Dictionary:
    """辞書を読む。読めない時は例外を出さず、error に理由を入れる。"""
    try:
        text = Path(path).read_bytes().decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        areas = _parse(text)
    except (OSError, ValueError, csv.Error) as exc:   # 文字コードの誤りは ValueError
        return Dictionary(error=f"{type(exc).__name__}: {exc}")
    return Dictionary(areas, hashlib.sha256(text.encode("utf-8")).hexdigest()[:12])


# ---------------------------------------------------------------- 判定（L2）

def _occurrences(dic, text: str):
    """文中の名前の出現。重なる時は長い方を採る。返すのは (始め, 終わり, id の並び)。"""
    taken = []
    for name, ids in dic.names:
        start = text.find(name)
        while start >= 0:
            end = start + len(name)
            if all(end <= s or start >= e for s, e, _ in taken):
                taken.append((start, end, ids))
            start = text.find(name, start + 1)
    return sorted(taken, key=lambda item: item[0])


def _basis(where: str, text: str, start: int, end: int, towns, known_oaza) -> str:
    """名前の1つの出現の根拠。"""
    if _NEG_BEFORE.search(text[:start]) or _NEG_AFTER.match(text, end):
        return "N"
    if where == "所在地":
        return "A" if _A_TAIL.fullmatch(text, end) and _is_address_head(text[:start], towns, known_oaza) else "名前だけ"
    if where == "見出し" and start == 0 and _C_TAIL.fullmatch(text, end):
        return "C"
    predicate = _PREDICATE.match(text, end)
    if not predicate:
        return "名前だけ"
    return "N" if _denied_after(text, predicate.end()) else "B"


def judge(dic, *, machi, location, headline, description="") -> dict:
    """保存する3項目（villa・villa_dict・villa_unnamed）を返す。"""
    if dic.error:
        return {"villa": [], "villa_dict": "", "villa_unnamed": False}
    towns = dic.towns | ({_norm(machi)} - {""})
    best, unnamed = {}, False
    for where, raw in (("所在地", location), ("見出し", headline), ("説明", description)):
        text = _norm(raw)
        unnamed = unnamed or _has_unnamed(text)
        for start, end, ids in _occurrences(dic, text):
            used = [i for i in ids if dic.areas[i]["status"] == _USED]
            if not used:
                continue
            basis = _basis(where, text, start, end, towns, dic.oaza)
            if end - start <= 2 and basis != "A":   # 2文字以下の名前は所在地の住所だけに使う
                continue
            for area_id in used:
                if area_id not in best or _STRENGTH[basis] > _STRENGTH[best[area_id]["basis"]]:
                    best[area_id] = {"id": area_id, "basis": basis, "where": where}
    return {
        "villa": [best[i] for i in sorted(best)],
        "villa_dict": dic.version,
        "villa_unnamed": unnamed and not best,
    }


# ---------------------------------------------------------------- 表示の判定（L3〜L5）

def _state(dic, record):
    """(level, その根拠になった id の並び)。"""
    if dic.error:
        return OFF, []
    machi = _norm(record.get("machi"))
    stale = record.get("villa_dict") != dic.version
    saved = record if not stale else judge(
        dic, machi=machi, location=record.get("location"), headline=record.get("text"))
    items = [v for v in saved.get("villa") or [] if dic.areas.get(v["id"], {}).get("status") == _USED]
    confirmed = sorted(v["id"] for v in items
                       if v["basis"] in ("A", "B", "C") and machi in dic.areas[v["id"]]["towns"])
    if confirmed:
        return CONFIRMED, confirmed
    if stale:
        return STALE, []
    if items or saved.get("villa_unnamed"):
        return UNKNOWN, sorted(v["id"] for v in items)
    return NONE, []


def level(dic, record) -> str:
    return _state(dic, record)[0]


def names(dic, record) -> list:
    """確定・不明の表示に使う正式名（id の順）。"""
    return [dic.areas[i]["name"] for i in _state(dic, record)[1]]


def _can_share(dic, record) -> bool:
    """同じ行のほかの掲載へ確定を広げてよい記録か（市町より後ろの住所・面積・価格がそろう）。"""
    towns = dic.towns | ({_norm(record.get("machi"))} - {""})
    rest = re.match(_HEAD + _town_pattern(towns) + r"(?=[一-龠ぁ-んァ-ヶ])(?!内|周辺|付近)",
                    _norm(record.get("location")))
    return bool(rest and record.get("area_sqm") and record.get("price_man"))


def group_confirmed(dic, records) -> bool:
    """画面で1行にまとまる掲載を、行として確定にするか。records が同じ行である事は呼び出し側が保証する。"""
    confirmed = [level(dic, r) == CONFIRMED for r in records]
    if all(confirmed):
        return bool(confirmed)
    return any(confirmed) and all(_can_share(dic, r) for r in records)
