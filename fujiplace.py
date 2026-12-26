"""所在地の文字から、富士山可視度の範囲（町丁・大字・束ね・市町）を選ぶ。契約: docs/tasks/20261226_fuji_contract.md の P。

# @owns 所在地の文字から、富士山可視度の範囲を選ぶ規則

考え方は1つ: 所在地の中に別の大字が読めたら、どちらとも決めず広げる（裁定 P-ヘ）。
表の行の形（T4）の確かめ check_row もここに置く。束ねの行をここで合成するため。
"""
import math
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

CHOU, OOAZA, CITY, BUNDLE = "町丁", "大字", "市町", "大字（束ね）"

# 名前の直後（空白は飛ばす）にこれが続けば、大字でなく駅・別荘地・分譲地の名前。
# 契約 §P の3の語と、保存記録・別荘地の辞書で大字名の直後に出た語。
END_WORDS = ("駅", "ニュータウン", "グリーンヒル", "別荘地", "分譲地", "ランド", "高原別荘地", "ビレッジ", "自然郷", "リゾート")

# 区切り（§P の2）。空白は別に見る。NFKC の前の字も並べてある。
SEPARATORS = ("・", "、", "，", ",", "/", "／", "と", "〜", "～", "~", "（", "(", "「", "『", "【", "[", "〔",
              "）", ")", "」", "』", "】", "]", "〕", "ほか", "他", "及び", "および", "又は", "または")

# 先頭の語の終わり（§P の4②）: 数字・ハイフン・「字」・区切り
_WORD_END_RE = re.compile(r"[\d\-‐‑‒–—―−字\s]|" + "|".join(map(re.escape, SEPARATORS)))
_KANJI_RE = re.compile(r"[㐀-䶿一-鿿豈-﫿々\U00020000-\U0003ffff]")
_HEAD_PREF_RE = re.compile(r"^\s*(?:(?:[^\s県]{2,3}県|東京都|北海道|(?:京都|大阪)府)\s*)?(?:[^\s郡市県]{1,5}郡)?\s*")
_KANJI_CHOME_RE = re.compile(r"([一二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九])丁目")
_DIGITS = {c: i for i, c in enumerate("一二三四五六七八九", 1)}
_FOLD = str.maketrans({"竃": "竈", "ケ": "ヶ", "ガ": "ヶ", "が": "ヶ"})
_NUMBERS = ("n", "na", "n60", "nt", "g", "parts")


@dataclass
class Place:
    level: str
    name: str
    row: dict | None
    why: str


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def check_row(row) -> None:
    """壊れた行なら ValueError（裁定 V-イ）。null が正常なのは n=0 の min・med・max と、n>0 の med だけ。"""
    for key in _NUMBERS:
        if not _is_number(row.get(key)):
            raise ValueError(f"表の行の {key} が数でない")
    for key in ("min", "med", "max"):
        nullable = row["n"] == 0 or key == "med"
        if key not in row or not (_is_number(row[key]) or (nullable and row[key] is None)):
            raise ValueError(f"表の行の {key} が数でない")


# ---------------------------------------------------------------- 文字の形

def _chome(match) -> str:
    kanji = match.group(1)
    if "十" not in kanji:
        return f"{_DIGITS[kanji]}丁目"
    tens, _, ones = kanji.partition("十")
    return f"{_DIGITS.get(tens, 1) * 10 + _DIGITS.get(ones, 0)}丁目"


def _normalize(text) -> str:
    return _KANJI_CHOME_RE.sub(_chome, unicodedata.normalize("NFKC", text or ""))


@lru_cache(maxsize=None)
def _fold(name: str) -> str:
    """照合の時だけの形（空白なし、表記ゆれを寄せる）。表の名前は変えない。"""
    return "".join(_normalize(name).split()).translate(_FOLD)


@lru_cache(maxsize=None)
def _oaza_of(name: str) -> str:
    """町丁の名前が属する大字の名前（終わりの括弧と「N丁目」を除く。空になるなら残す）。"""
    while True:
        base = re.sub(r"\([^()]*\)$", "", name) or name
        base = re.sub(r"\d+丁目$", "", base) or base
        if base == name:
            return name
        name = base


def _after_separator(text: str, at: int) -> bool:
    """text の at の直前が区切りか。"""
    return at > 0 and (text[at - 1].isspace() or text[:at].endswith(SEPARATORS))


def _before_separator(text: str, at: int) -> bool:
    """text の at から区切りが始まるか。"""
    return at < len(text) and (text[at].isspace() or text.startswith(SEPARATORS, at))


def _ends_as_name(text: str, at: int) -> bool:
    """名前の直後（空白は飛ばす）が、駅・別荘地などの語でないか。"""
    return not text[at:].lstrip().startswith(END_WORDS)


def _head_word(text: str) -> str:
    found = _WORD_END_RE.search(text)
    return text[:found.start()] if found else text


def _word_as_name(text: str, word: str) -> bool:
    """頭の word が地名の書き出しか（「大岡駅」は、大岡駅前町の書き出しでなく駅の名前）。"""
    return not word.endswith(END_WORDS) and _ends_as_name(text, len(word))


# ---------------------------------------------------------------- 市町と残り

def _other_city(index, text: str, machi: str) -> bool:
    """別の市町の名前が、区切りの隣か県名・郡名の直後に出るか。自分の市町の直後に続く町名は数えない。"""
    own = [m.span() for m in re.finditer(re.escape(machi), text)]
    for city in index:
        if city == machi or city not in text:
            continue
        for found in re.finditer(re.escape(city), text):
            a, b = found.span()
            if any(a < end and start < b or a == end for start, end in own):
                continue
            if _after_separator(text, a) or _before_separator(text, b) or text[:a].endswith(("県", "郡")):
                return True
    return False


def _residual(text: str, machi: str) -> str:
    """市町名の後ろ（無ければ全体から頭の県名・郡名を除く）。頭の空白と「大字」は落とす。"""
    at = text.find(machi)
    rest = text[at + len(machi):] if at >= 0 else _HEAD_PREF_RE.sub("", text, count=1)
    return rest.lstrip().removeprefix("大字").lstrip()


# ---------------------------------------------------------------- 名前の出方

class _Scan:
    """残りの文字の中の、表の名前の出方（§P の3）。名前は空白を無い物として、区切りは空白を残して見る。"""

    def __init__(self, text: str, names: dict):
        self.text = text
        self.names = names                                  # 照合の形 → [(細かさ, 表の名前)]
        self.at = [i for i, c in enumerate(text) if not c.isspace()]
        self.compact = "".join(text[i] for i in self.at).translate(_FOLD)
        self.longest = max(map(len, names), default=0)

    def _matches(self, j: int):
        """詰めた文字の j から始まる名前。(長さ, 大字か, 細かさ, 名前, 開始, 終わり)。"""
        for length in range(1, min(self.longest, len(self.compact) - j) + 1):
            for kind, name in self.names.get(self.compact[j:j + length], ()):
                yield length, kind == OOAZA, kind, name, self.at[j], self.at[j + length - 1] + 1

    def head(self):
        """残りの先頭にある一番長い名前（同じ長さなら大字）。何が続いてもよい。"""
        return max(self._matches(0), default=None) if self.compact else None

    def _counts(self, found) -> bool:
        length, is_oaza, _, _, a, b = found
        text = self.text
        if not _ends_as_name(text, b):
            return False
        if a == 0:
            return True
        if not (_after_separator(text, a) or text[a - 1] == "字" or not text[a - 1].isalpha()):
            return False
        if b >= len(text) or _before_separator(text, b):
            return True
        if length == 1 and is_oaza:                         # 1文字の大字は、直後が区切り・数字・文の終わりの時だけ
            return text[b].isdigit()
        return text[b] == "字" or not _KANJI_RE.match(text[b])

    def all(self) -> list:
        """数える名前の出方を前から。長い名前の中にある名前は数えない。"""
        out, skip = [], 0
        for j in range(len(self.compact)):
            if j < skip:
                continue
            best = max(filter(self._counts, self._matches(j)), default=None)
            if best:
                out.append(best)
                skip = j + best[0]
        return out


# ---------------------------------------------------------------- 選ぶ

def _starting_with(oazas: dict, word: str) -> list:
    head = _fold(word)
    return [name for name in oazas if _fold(name).startswith(head)]


def _bundle(oazas: dict, machi: str, head: str, names: list) -> Place:
    rows = [oazas[name] for name in names]
    for row in rows:
        check_row(row)                                      # 1行でも壊れていれば、残りだけで値を出さない
    total = {key: sum(row[key] for row in rows) for key in ("n", "na", "n60", "nt", "parts")}
    valued = [row for row in rows if row["n"]]
    label = f"{names[0][:len(head)]}〜（{len(rows)}地区）"
    merged = {"kind": OOAZA, "city": machi, "name": label, "med": None,
              "min": min((row["min"] for row in valued), default=None),
              "max": max((row["max"] for row in valued), default=None),
              "g": max(row["g"] for row in rows), **total}
    return Place(BUNDLE, label, merged, "")


def _city(entry: dict, machi: str) -> Place:
    row = entry.get(CITY)
    return Place(CITY, machi, row, "") if row is not None else Place("", "", None, "対象の市町でない")


def _other_chome(scan: _Scan, found: list, chou: str) -> bool:
    """町丁を選んだ後ろに、ほかの丁目か、大字の名前だけが区切りの後に出るか（大字に広げる）。"""
    text, oaza = scan.text, _oaza_of(chou)
    if any(name != chou and _oaza_of(name) == oaza and _after_separator(text, a)
           for _, _, _, name, a, _ in found):
        return True
    number = re.search(r"(\d+)丁目", chou)
    pattern = re.compile(rf"(?:大字)?(?:{re.escape(oaza)})?\s*(\d+)\s*丁目")
    for at in range(1, len(text)):
        other = pattern.match(text, at) if _after_separator(text, at) else None
        if other and (not number or int(other.group(1)) != int(number.group(1))):
            return True
    return False


def _unlisted_oaza(scan: _Scan, found: list, oazas: dict, allowed: set) -> bool:
    """区切りの後の語が表の名前そのものでなくても、それで始まる別の大字があるか（細分しか無い大字）。"""
    text = scan.text
    inside = [(a, b) for *_, a, b in found]
    for at in range(1, len(text)):
        if not _after_separator(text, at) or text[at].isspace() or any(a < at < b for a, b in inside):
            continue
        rest = text[at:].removeprefix("大字")
        word = _head_word(rest)
        if len(word) < 2 or _fold(word) in scan.names or not _word_as_name(rest, word):
            continue
        if not set(_starting_with(oazas, word)) <= allowed:
            return True
    return False


def choose(index, location, machi) -> Place:
    """所在地と市町から、使う範囲を1つ選ぶ。決まらなければ why に理由。"""
    if not machi:
        return Place("", "", None, "場所が読めない")
    entry = index.get(machi)
    if not entry:
        return Place("", "", None, "対象の市町でない")
    text = _normalize(location)
    if _other_city(index, text, machi):
        return Place("", "", None, "市町が決まらない")
    oazas, chous = entry.get(OOAZA, {}), entry.get(CHOU, {})
    names = {}
    for kind, table in ((OOAZA, oazas), (CHOU, chous)):
        for name in table:
            names.setdefault(_fold(name), []).append((kind, name))
    scan = _Scan(_residual(text, machi), names)

    # 選ぶ順: ①先頭の名前 ②先頭の語で始まる大字の束ね ③途中の大字 ④市町
    kind, name, group, group_head = None, "", [], ""
    head, word = scan.head(), _head_word(scan.text)
    if head:
        if not _ends_as_name(scan.text, head[5]):
            return _city(entry, machi)                      # 短い名前へ戻って探さない
        kind, name = head[2], head[3]
    elif len(word) >= 2 and (group := _starting_with(oazas, word)):
        if not _word_as_name(scan.text, word):
            return _city(entry, machi)
        group_head = word
    found = scan.all()
    if not head and not group:
        if not found:
            return _city(entry, machi)
        kind, name = OOAZA, found[0][3] if found[0][2] == OOAZA else _oaza_of(found[0][3])
    if kind == CHOU and _other_chome(scan, found, name):
        kind, name = OOAZA, _oaza_of(name)
    if kind == OOAZA:
        if name not in oazas:
            return _city(entry, machi)
        same = _starting_with(oazas, name) if len(_fold(name)) >= 2 else []
        if len(same) > 1:
            group, group_head = same, name

    # ほかの大字が読めたら市町へ広げる
    allowed = set(group) if group else {name if kind == OOAZA else _oaza_of(name)}
    others = {n if k == OOAZA else _oaza_of(n) for _, _, k, n, _, _ in found}
    if others - allowed or _unlisted_oaza(scan, found, oazas, allowed):
        return _city(entry, machi)
    if group:
        return _bundle(oazas, machi, group_head, sorted(group))
    return Place(kind, name, (oazas if kind == OOAZA else chous)[name], "")
