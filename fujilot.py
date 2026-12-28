"""所在地の番地・丁目の略を読み、番地の周りの推定の範囲を引く。契約: docs/tasks/20261227_fuji_f5_contract.md の L。

# @owns 所在地の番地の読み取りと、番地の周りの推定の範囲

一番の決まり: 推定は横に添えるだけ。読み方に迷いがあれば出さない。標準ライブラリだけ。
番地の表は data/fujimap/lots/(fuji_table/lots.py が作る)。無くても壊れていても、推定が出ないだけ。
名前の表記ゆれと、市町名の後ろを取り出す規則は fujiplace の物を使う。
"""
import gzip
import json
import math
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import fujiplace

LOTS_DIR = Path(__file__).resolve().parent / "data" / "fujimap" / "lots"
LOTS_VERSION = 1
RADII = (50, 100, 200)
_REACH = 2.24   # 面積Aの筆の9割が、代表点から 2.24×√A の円に収まる(F4の実測)

_CHOME_NAME = re.compile(r"(.*[^0-9])([0-9]+)丁目")
# 番地の形: A・A番地・A番・A番B・A番地B・A番地のB・A-B・A-B-C・A番B-C
_NUMBER = re.compile(r"(?P<a>[0-9]+)(?:(?P<ji>番地)(?:の?(?P<b1>[0-9]+))?|(?P<ban>番)(?:(?P<b2>[0-9]+)(?:-(?P<c1>[0-9]+))?)?"
                     r"|-(?P<b3>[0-9]+)(?:-(?P<c2>[0-9]+))?)?")
_HEAD = re.compile(r"(?:字[^0-9\s、,・/()]+\s*)?(?:地番\s*:?\s*)?")
_IN_PARENS = re.compile(r"[0-9]+番(?:[0-9]+号)?\s*\(([^()]*)\)")
# 「地番」の文字は、番号に結び付いた時だけ番地の明示と数える(裁定L-ヘ): 直前(間は空白とコロン)か、直後の「地番」だけのかっこ
_SAID_BEFORE = re.compile(r"地番\s*:?\s*\Z")
_SAID_AFTER = re.compile(r"\s*(?:\(\s*地番\s*\)|\[\s*地番\s*\]|「\s*地番\s*」|【\s*地番\s*】)")
# 番地の後ろのどこかに在れば、番地が1つと決まらないので読まない
_UNCLEAR = re.compile(r"[0-9]|他|外|ほか|一部|の内|付近|周辺|近く|近隣|隣|及び|および|号")
# 番地の直後に続いてよいのは、終わり・空白と、このかっこ・区切りだけ(裁定L-ニ。NFKC の後の形)
_BREAKS = frozenset("()[]「」【】、。,・/")
# 空白の後ろがこれで始まれば、番地ではなく数量(「123番地 坪」)
_UNIT = re.compile(r"丁|坪|区画|筆|棟|[kK]?[mM]|平米|平方|メートル|万|億|円|先")
_SHORTHAND = re.compile(r"(?<![0-9０-９])[０-９]{1,2}$")

_noticed = False
_default = None


@dataclass
class Lot:
    oaza: str
    chome: int
    number: str
    said: bool   # その番号に結び付いた書き方で、番地だと書いてある


@dataclass
class Estimate:
    lo: int
    hi: int
    by: str


@dataclass
class Row:
    block: bool          # 住居表示の町で、同じ数の街区が在る
    ranges: dict         # {半径: (lo, hi) | None}


def _notice(text: str) -> None:
    """標準出力へ、実行につき1回だけ。"""
    global _noticed
    if not _noticed:
        _noticed = True
        print(f"[fujilot] {text}", flush=True)


# ---------------------------------------------------------------- 表

def _numbers_by_name(by_city) -> dict:
    """{市町: {大字: [数…]}} を {市町: {照合の形: {数}}} に。形の違う所は、その所だけ無い物にする。"""
    out = {}
    for city, names in by_city.items():
        if not isinstance(names, dict):
            continue
        for name, numbers in names.items():
            if isinstance(numbers, list):
                out.setdefault(city, {}).setdefault(fujiplace.fold(name), set()).update(
                    n for n in numbers if type(n) is int)
    return out


def _parse_row(rest: str) -> Row:
    """1行の番地より後ろ(街区と、半径3つの lo・hi)。壊れていれば ValueError。"""
    block, *values = rest.split("\t")
    if block not in ("0", "1") or len(values) != 2 * len(RADII):
        raise ValueError("項目が違う")
    ranges = {}
    for radius_m, lo, hi in zip(RADII, values[::2], values[1::2]):
        if lo == "" and hi == "":
            ranges[radius_m] = None
            continue
        low, high = int(lo), int(hi)
        if not 0 <= low <= high <= 100:
            raise ValueError("値が範囲の外")
        ranges[radius_m] = (low, high)
    return Row(block == "1", ranges)


class Lots:
    """番地の表。市町ごとのファイルは、使う時に初めて読む。"""

    def __init__(self, folder=None, index=None, error: str = ""):
        self.error = error
        self._folder = folder
        index = index or {"cities": {}, "chomes": {}, "guess": {}}
        self._files = index["cities"]
        self._chomes = _numbers_by_name(index["chomes"])
        self._guess = _numbers_by_name(index["guess"])
        self._cities = {}   # 市町 -> {(照合の形, 丁目, 番地): 行の残り}

    def chomes(self, city, oaza) -> set:
        return set(self._chomes.get(city, {}).get(fujiplace.fold(oaza), ()))

    def guess(self, city, oaza) -> set:
        return set(self._guess.get(city, {}).get(fujiplace.fold(oaza), ()))

    def _read_city(self, city) -> dict:
        entry = self._files.get(city)
        if entry is None:
            return {}
        rows, bad = {}, 0
        try:
            name = entry["file"]
            if Path(name).name != name:
                raise ValueError("ファイル名が違う")
            lines = gzip.decompress((self._folder / name).read_bytes()).decode("utf-8").splitlines()
            if len(lines) != entry["rows"]:
                raise ValueError("行の数が違う")
        except Exception as e:  # noqa: BLE001 1つの市町の表の障害は、その市町の番地の推定が出ないだけ(L3)
            _notice(f"番地の表の {city} を読めません（{type(e).__name__}）。その市町の番地の推定は出しません")
            return {}
        for line in lines:
            try:
                oaza, chome, number, rest = line.split("\t", 3)
                key = fujiplace.fold(oaza), int(chome), number
            except ValueError:
                bad += 1
                continue
            rows[key] = None if key in rows else rest   # 同じ番地が2行あれば、どちらとも決めない
        if bad:
            _notice(f"番地の表の {city} に壊れた行があります。その行は使いません")
        return rows

    def find(self, city, oaza, chome, number):
        if city not in self._cities:
            self._cities[city] = self._read_city(city)
        rest = self._cities[city].get((fujiplace.fold(oaza), chome, number))
        if rest is None:
            return None
        try:
            return _parse_row(rest)
        except ValueError:
            _notice(f"番地の表の {city} に壊れた行があります。その行は使いません")
            return None


def _read_lots(folder: Path) -> Lots:
    """理由の文には端末の絶対パスを入れない。"""
    try:
        index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
        if not isinstance(index, dict) or type(index.get("version")) is not int or index["version"] != LOTS_VERSION:
            return Lots(error="番地の表の版が違います")
        if not all(isinstance(index.get(key), dict) for key in ("cities", "chomes", "guess")):
            return Lots(error="番地の表の形が違います")
        return Lots(folder, index)
    except FileNotFoundError:
        return Lots(error="番地の表がありません")
    except Exception as e:  # noqa: BLE001 表の障害を巡回へ波及させない(L3)
        return Lots(error=f"番地の表を読めません（{type(e).__name__}）")


def load_lots(folder=None) -> Lots:
    """folder 省略時は LOTS_DIR を1回だけ読む。"""
    global _default
    if folder is None and _default is not None:
        return _default
    lots = _read_lots(Path(LOTS_DIR if folder is None else folder))
    if lots.error:
        _notice(f"{lots.error}。番地・丁目の推定は出さずに続けます")
    if folder is None:
        _default = lots
    return lots


# ---------------------------------------------------------------- 読み取り

def _range_of(place):
    """番地を読んでよい範囲の (大字, 丁目)。それ以外は None。"""
    if place.level == fujiplace.OOAZA:
        return place.name, 0
    if place.level == fujiplace.BUNDLE:
        return place.name.split("〜")[0], 0
    if place.level == fujiplace.CHOU:
        matched = _CHOME_NAME.fullmatch(place.name)
        if matched:
            return matched[1], int(matched[2])
    return None


def _after_name(text: str, machi: str, name: str):
    """選ばれた名前が所在地の先頭(市町名の直後)に在れば、名前の後ろの文字。無ければ None。"""
    rest = fujiplace.residual(text, machi)
    while machi and rest.startswith(machi):   # 市町名の繰り返し
        rest = fujiplace.residual(rest, machi)
    target = fujiplace.fold(name)
    for end in range(1, min(len(rest), len(name) + 8) + 1):
        if not rest[end - 1].isspace() and fujiplace.fold(rest[:end]) == target:
            return rest[end:]
    return None


def _number_of(matched) -> str:
    parts = (matched["a"], matched["b1"] or matched["b2"] or matched["b3"], matched["c1"] or matched["c2"])
    return "-".join(str(int(p)) for p in parts if p is not None)


def _ends_here(suffix: str, bare: bool) -> bool:
    """番号の後ろの文字 suffix が、番地の終わり方として読める形か。bare は、番地らしい印の無い数だけの形。"""
    rest = suffix.lstrip()
    if not rest or rest[0] in _BREAKS:
        return True
    if rest == suffix or bare:   # 空白なしで文字が続く。数だけの形は、空白の後ろに文字が続いても読まない(裁定L-ホ)
        return False
    return not _UNIT.match(rest)


def read_lot(location, place, lots=None):
    where = _range_of(place)
    if where is None:
        return None
    oaza, chome = where
    city = place.row["city"]
    text = unicodedata.normalize("NFKC", location or "")
    after = _after_name(text, city, place.name if chome else oaza)
    if after is None:
        return None
    after = after.lstrip()

    in_parens = _IN_PARENS.match(after) if chome else None
    if in_parens:   # 「N丁目A番（B-C）」はかっこの中が番地
        inner = in_parens[1].strip()
        matched = _NUMBER.fullmatch(inner, _HEAD.match(inner).end())
        if matched:
            if _UNCLEAR.search(after[in_parens.end():]):
                return None
            return Lot(oaza, chome, _number_of(matched), True)

    matched = _NUMBER.match(after, _HEAD.match(after).end())
    if not matched:
        return None
    suffix = after[matched.end():]
    said = bool(matched["ji"] or _SAID_BEFORE.search(after[:matched.start()]) or _SAID_AFTER.match(suffix))
    bare = not said and matched[0] == matched["a"]   # 番地・番・枝番・番号に結び付いた「地番」のどれも無い
    if _UNCLEAR.search(suffix) or not _ends_here(suffix, bare):
        return None
    # 「今泉2」「今泉2-232」は、2丁目が在る大字では丁目の番号かもしれない
    if (not chome and not said and not matched["ban"] and int(matched["a"]) < 100
            and (lots is None or int(matched["a"]) in lots.chomes(city, oaza))):
        return None
    return Lot(oaza, chome, _number_of(matched), said)


def read_chome(location, place):
    """「今泉１」(大字名＋全角の数字1〜2字で終わる)の数。丁目の略とは限らない。"""
    where = _range_of(place)
    if where is None or place.level == fujiplace.CHOU:
        return None
    text = (location or "").rstrip()
    matched = _SHORTHAND.search(text)
    if not matched or not int(matched[0]):
        return None
    after = _after_name(unicodedata.normalize("NFKC", text[:matched.start()]), place.row["city"], where[0])
    return int(matched[0]) if after == "" and not text[:matched.start()].endswith((" ", "　")) else None


# ---------------------------------------------------------------- 推定

def radius(area):
    """掲載の土地面積を収める半径。200mを超える広さ・面積の無い物は None。"""
    if isinstance(area, bool) or not isinstance(area, (int, float)) or not math.isfinite(area) or area <= 0:
        return None
    need = _REACH * math.sqrt(area)
    return next((r for r in RADII if need <= r), None)


def _chome_estimate(number, machi, place, index, lots):
    oaza = _range_of(place)[0]
    if number not in lots.guess(machi, oaza):
        return None
    town = index.get(machi, {}).get(fujiplace.CHOU, {}).get(f"{oaza}{number}丁目")
    if town is None:
        return None
    try:
        fujiplace.check_row(town)
    except ValueError:
        return None
    if not town["n"] or town["na"]:   # 全部を評価できた町丁だけ
        return None
    return Estimate(town["min"], town["max"], f"{number}丁目")


def estimate(location, machi, place, area, index, lots):
    number = read_chome(location, place)
    if number is not None:   # 丁目の略と読める所在地は、番地とは読まない
        return _chome_estimate(number, machi, place, index, lots)
    lot, reach = read_lot(location, place, lots), radius(area)
    if lot is None or reach is None:
        return None
    row = lots.find(machi, lot.oaza, lot.chome, lot.number)
    if row is None or row.ranges[reach] is None or (row.block and not lot.said):
        return None
    return Estimate(*row.ranges[reach], f"{reach}m")
