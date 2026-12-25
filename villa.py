"""物件が別荘地の中にあるかを、名称辞書と掲載の文字から判定する。

# @owns 物件が別荘地の中にあるかの判定

契約の正本: docs/tasks/20261225_r13_contract.md の L（後の裁定 L9〜L13 が先の項より優先。L13-8 まで）。設計: 20261225_villa_filter_design.md。
説明欄（カードの説明の要素）と、題名の先頭の名前＋所在地の大字（T）は docs/tasks/20261226_ho06_contract.md の Q・R・V・X・Y。
確定は「許す形」（A=_address_head＋_A_TAIL、B=_affirms、C=_C_TAIL、T=_title_ids）に当てはまる時だけ。打ち消し語の一覧（N の節）は、
確定でない名前を N と「名前だけ」に分けるためにあり、そこに無い言い回しが確定になる事は無い。
保存するのは id・根拠の種類・欄・辞書の版だけで、原文の引用は持たない。
このモジュールは watch を読まない（標準ライブラリと、大字の表を持つ fujiview だけ）。
"""
import csv
import hashlib
import io
import re
import unicodedata
from pathlib import Path

import fujiview

DEFAULT_PATH = Path(__file__).resolve().parent / "data" / "villa" / "villa_areas.csv"
CONFIRMED, UNKNOWN, NONE, STALE, OFF = "確定", "不明", "", "未再判定", "判定なし"

_COLUMNS = ("id", "name", "aliases", "towns", "status", "evidence", "note")
_USED = "確認済"
_STATUSES = (_USED, "未確認", "別荘地でない")
_STRENGTH = {"A": 5, "B": 4, "C": 3, "T": 2, "名前だけ": 1, "N": 0}

# ---- 照合の正規化（L6）。以下の正規表現はすべて正規化した後の文字に当てる（全角の括弧・数字は半角になる）
_DASHES = str.maketrans({c: "ー" for c in "ｰ−－‐‑–—-"})


def _norm(text) -> str:
    return "".join(unicodedata.normalize("NFKC", str(text or "")).split()).translate(_DASHES)


def _lines(text) -> str:
    """本文用の正規化。改行は文の切れ目なので残す（L9-1）。"""
    return "\n".join(_norm(line) for line in str(text or "").splitlines())


def _gaps(text) -> frozenset:
    """_lines(text) の中で、元の空白（改行以外）があった位置。説明文の名前の前だけに使う（L13-1）。"""
    found, offset = set(), 0
    for line in str(text or "").splitlines():
        length = 0
        for word in unicodedata.normalize("NFKC", line).split():
            if length:
                found.add(offset + length)
            length += len(word)
        offset += length + 1
    return frozenset(found)


# 文の切れ目になる記号（。！改行と飾り）。「？」は名前の前の切れ目にはするが、肯定の終わりにはしない
_DECOR = "☆★◆◇■□●○◎▲△▼▽※♪【】"
_MARKS = "。!\n" + _DECOR
_MARK_SET = "[" + re.escape(_MARKS) + "]"
_LEAD_SPLIT = re.compile("[" + re.escape(_MARKS) + r"?]")
_SENTENCE_END = re.compile(r"[。!?\n]")

# ---- 名前の直前（L9-3・L10-1）と、住所・文の頭（L9-1 前）
_NAME_CHAR = re.compile(r"[一-龠々ヶァ-ヺーんA-Za-z0-9]")   # ひらがなは「ん」だけ（ほかは助詞や語尾が多い）
_JOINTS = set("県郡字")   # 漢字でも、これが直前なら別の名前の一部ではない
_PREFECTURE = r"(?:静岡県|神奈川県|山梨県)?(?:[一-龠]{1,3}郡)?"
_LEAD_WORDS = re.compile(r"^(?:本物件は|当物件は|物件は|こちらは)")
_SETTING = re.compile(r"^(?:自然豊かな|緑豊かな|閑静な)")   # 説明欄だけ、住所の前に1つ（契約Q3-b・V4）


def _joins(before: str) -> bool:
    return (not before or not _NAME_CHAR.match(before[-1]) or before[-1] in _JOINTS
            or before.endswith(("別荘地", "分譲地")))   # 「…の咲く別荘地 十里木南富士」は種類の語の後の名前


def _own_name(before: str, dic, machi: str, towns) -> bool:
    """名前の直前が市町・大字・区切りのどれかか（違えば「東〇〇」のような別の名前の一部）。"""
    if _joins(before) or before.endswith(towns):
        return True
    for oaza in dic.dict_oaza.union(*dic.oaza.values()):
        if not before.endswith(oaza):
            continue
        head = re.sub(r"(?:大字|字)$", "", before[:-len(oaza)])
        town = next((t for t in towns if head.endswith(t)), "")
        if (town or _joins(head)) and oaza in dic.dict_oaza | dic.oaza.get(town or machi, set()):
            return True
    return False


def _address_head(before: str, dic, machi: str, towns) -> bool:
    """before が住所の頭（県・郡・市町・大字）だけか。空でもよい。大字はその市町の実在の物か辞書の物。"""
    rest = re.sub("^" + _PREFECTURE, "", before)
    town = next((t for t in towns if rest.startswith(t)), "")
    if town and machi and town != machi:   # 書いてある市町と掲載の市町が食い違う
        return False
    rest = re.sub(r"^(?:大字|字)|字$", "", rest[len(town):])
    place = town or machi
    return not rest or rest in (dic.oaza.get(place, set()) if place else dic.dict_oaza)


# ---- A 所在地欄。名前の後ろは「内」か、番号・区画と駅の括弧だけ（L8-2・L8-6・L9-6）
_NUMBER = r"第?[0-9]+(?:期|丁目|区画|番地|番|号地|号|街区)?"
_KANJI = r"[一-龠々ヶケ]"
_STATION = (
    r"(?:JR|" + _KANJI + r"{0,8}鉄道)?(?:" + _KANJI + r"{1,8}線)?" + _KANJI + r"{1,8}駅"
    r"(?:より|から|まで|バス|徒歩|車|タクシー|約|停|下車|歩|分|km|m|ー|[0-9.,、・/])*"
)
_A_TAIL = re.compile(
    r"内|(?:(?:区画)?(?:番号|No\.?)?" + _NUMBER + r"(?:(?:ー|の|・|,|、)" + _NUMBER + r")*"
    r"|\((?:" + _STATION + r"|[0-9ー]+)\)|\[(?:" + _STATION + r"|[0-9ー]+)\])*"
)

# ---- C 見出し全体が 名前（＋別荘地）（＋丁目・期・区画）＋種別（L8-3・L8-8）
_C_KINDS = r"(?:中古戸建|売戸建|戸建|中古住宅|中古別荘|別荘|土地|売地|売土地|更地|古家付き土地|空き家)"
_C_TAIL = re.compile(r"(?:別荘地)?(?:第?[0-9]+(?:丁目|期|区画)|区画)*" + _C_KINDS)

# ---- B 許す形（L9-1・L9-6・L10〜L12）。前は住所の頭（その前は「、」で終わる飾りの句まで）。後ろは 名前の付け足し＋述語＋(物件の名詞 | 文の終わり)
_SUFFIX = re.compile(r"(?:別荘分譲地|別荘地|分譲地|第?[0-9]+(?:期|丁目|区画)|の一角)*")
_VERB = r"(?:に建つ|に建ちます|に佇む|に佇みます|にある|にあります|に位置する|に位置します)"
# 述語で文が終わる形。「内☆」だけで終わる形は肯定にしない（飾りの後ろに言葉が続けばよい。L11-4）
_CLOSED = re.compile(
    r"内(?=[。!\n]|[" + _DECOR + r"]+[^。!\n" + _DECOR + r"])|内?" + _VERB + r"(?=" + _MARK_SET + r"|$)")
_HEADLINE_NAI = re.compile(r"内$")   # 見出しが「名前＋内」で終わる（L10-4。説明文はこの形を肯定にしない）
# 述語と名詞の間に短い修飾を置く形
_TO_NOUN = tuple(map(re.compile, (
    r"内(?:の|、|,)", "内?" + _VERB, r"(?:(?<=期)|(?<=丁目)|(?<=区画)|(?<=一角))の")))
# 名詞の後ろは、文の終わり・記号・「です」・価格・間取り。「、」「で」は種別のはっきりした名詞だけ（L11-1）。
# 「では」「でない」は否定なので「で」に数えない
_END = (r"$|" + _MARK_SET + r"|[()\[\]~〜…]|\.\.|です(?!か)|[0-9][0-9,.]*(?:万|億|円)|[0-9]+S?L?D?K|ワンルーム")
# 種別のはっきりした名詞。「別荘」は建物の形が直前に付く時だけ（L11-1・L12-3）
_KIND_NOUN = (r"(?:中古戸建て|中古戸建|売戸建|中古住宅|中古別荘|一戸建て|一戸建|戸建て|戸建|平屋|ログハウス|売地|更地|古家"
              r"|(?:(?:平[家屋]|[0-9一二三]階|戸)建て?の)別荘)")
_LAND_NOUN = r"土地|住宅|別荘|平坦地|区画"
_PLAIN_NOUN = r"(?:物件|家|" + _LAND_NOUN + ")"
_NOUN = re.compile(
    _KIND_NOUN + r"(?=" + _END + r"|[、,]|で(?![はもなす]))"
    r"|" + _PLAIN_NOUN + r"(?=" + _END + r")"
)
# 修飾に「、」がある時は、種別のはっきりした名詞で文が終わる形だけ（L12-1）
_CLOSING_NOUN = re.compile(_KIND_NOUN + r"(?=(?:です)?(?:$|" + _MARK_SET + r"))")
_MODIFIER_MAX = 20
# 修飾の「、」の前の句は、続きの形（ひらがな・付・可・済・好で終わる）だけ。名詞で切れる句は施設などの列挙でありうる（L9-2）
_NOUN_CLAUSE = re.compile(r"[^ぁ-ん付可済好、,][、,]")
# 「、」のある修飾では、施設の語も受けない（L12-6）
_FACILITY = re.compile(r"事務所|センター|管理棟|管理所|施設|バス停|停留所|ゴルフ|レストラン|カフェ|ホテル|旅館|クラブハウス"
                       r"|売店|スーパー|コンビニ|テニス|プール|公園|浴場|会館|ドッグラン")
# 修飾の中の物件の名詞に助詞が付けば、後ろの名詞はその物件との比較・眺め・持ち主の話（L9-1「を・も・より・と」）
_OTHER_PROPERTY = (r"(?:戸建て|戸建|住宅|別荘|売地|土地|更地|古家|平屋|ログハウス|物件|平坦地|区画|家)地?"
                   r"(?:を|と|も|が|や|の|々|群)")
_POSITION = r"向か|向こう|裏|手前|正面|並び|先|奥|外れ|入口|横|そば|傍|至近"   # 位置をずらす語（L11-3）
# 名詞の前の短い修飾に入ってはいけない物。3行目から後は、名詞が「名前の中のこの物件」でなくなる形
_BAD_MODIFIER = re.compile(
    r"[.?「」]|" + _MARK_SET + r"|まで|から|へ|は|より"     # L9-1（「、」は _affirms で見る）
    r"|^(?:も|な[いく]|無)|でな[いく]|じゃな"               # 述語に掛かる否定と「内にも…」（L10-5）
    r"|ような|ように|みたい|並み|同様|似た|似の|比べ|匹敵"  # 「〇〇にあるような」は例え（L12-6）
    r"|" + _POSITION +
    r"|隣|近く|近隣|近接|近所|対面|周辺|付近|外の|以外"
    r"|他の|別の|会社|業者|扱|仲介|売却|紹介"
    r"|友人|知人|親戚|管理人|住人|住民|居住者|大家(?!族)|家主|地主|売主|買主|貸主|施主|所有者|持ち?主|オーナー(?!チェンジ)"   # 人（L12-4）
    r"|家族の|両親|[父母兄弟姉妹親]の|息子|娘|祖父|祖母|(?<![一-龠])方の|(?<!たく)さん"
    r"|" + _OTHER_PROPERTY
)
# 名前の前の飾りの句（「〜、」）に入ってはいけない語（L12-3。後ろの行は、名前の中の物件でなくなる語）
_BAD_PHRASE = re.compile(
    r"は|が|も|から|まで|へ|分|徒歩|車|近|隣|弊社|当社"
    r"|対面|以外|でな|物件|参考|目の前|姉妹|比べ|匹敵|ような|" + _POSITION   # L12-6・L11-3
)
# 「〇〇に佇む本物件は」（L12-2）
_THIS_PROPERTY = re.compile("内?" + _VERB + r"(?:本|当)物件は")
# 同じ文のどこにあっても確定にしない物: 疑い（L10-5）と、会社の宣伝の語（L11-2）
_DOUBT = re.compile(r"と思われ|かは|区域外|買取|取り?揃え|取り?扱|多数|お探し|お悩み|募集|ご紹介|弊社|当社")


# ---- 説明欄（契約Q3・Q4・V4・V8）。ここの形は説明欄にだけ足す。所在地・見出し・説明（カード全文）には使わない
_COMMENT = "説明欄"
_LOCATED = re.compile(r"に所在(?=する|します)")   # 「に位置する」と同じ。同じ字数で置き換えるので空白の位置はずれない
_AREA_END = re.compile(   # 名前＋内の＋20字以内の修飾＋別荘地（です）で文が終わる
    r"内の(?P<modifier>[^、,]{0,20}?)別荘地(?:です)?(?=$|" + _MARK_SET + r")")
_QUOTE_OPEN = re.compile(r"[〇○]?[「『]")
_PARTICLE_HEAD = r"(?:の|に|は|が|で|と|へ|を|も|や|か|まで|から|より|など|だけ)"
# 欄の先頭の札「名前内」。丸（〇○）は後ろが助詞でない時だけ。○は飾りでもあるので、丸を先に分ける
_QUOTE_CLOSE = re.compile(
    r"(?:別荘地|分譲地)?内[」』](?:$|[〇○](?!" + _PARTICLE_HEAD + r")|(?![〇○])" + _MARK_SET + r")")
# 欄のどこかにあれば、欄の全体を使わない（_DOUBT のほか）
_OTHER_TALK = re.compile(
    r"成約|売約|姉妹|(?:近隣|関連|類似)物件|(?:他の?|別の?|ほかの)物件|(?:最寄り|周辺)施設|事例|こちらも")


def _lead_is_address(before: str, dic, machi: str, towns, rich=False) -> bool:
    """名前より前が、許す形（住所の頭・決まった言い方・「、」で終わる飾りの句）だけか。"""
    lead = _LEAD_SPLIT.split(before)[-1]
    cut = max(lead.rfind("、"), lead.rfind(","))
    if cut >= 0 and _BAD_PHRASE.search(lead[:cut]):
        return False
    head = _LEAD_WORDS.sub("", lead[cut + 1:])
    return _address_head(_SETTING.sub("", head) if rich else head, dic, machi, towns)


# ---- 説明文の元の空白（L13）
_EDGES = re.compile(r"^\W+|\W+$")   # 語の端の記号
_LONE_KANJI = re.compile(r"[一-龠]")   # 「東 〇〇」の「東」
# 空白を文の頭とみなす時、その前にあってよい語（市町・大字だけの語のほか。L13-8）
_ALLOWED_WORD = re.compile("|".join((
    _C_KINDS, _KIND_NOUN, _LAND_NOUN,                        # 種別の語（「物件」「家」は除く）
    r"[0-9][0-9,.]*(?:万円|億(?:[0-9][0-9,.]*万)?円|坪)",   # 価格・面積
    r"価格|土地面積|建物面積|間取り|所在地",                 # ラベル
    r"(?:[A-Za-z0-9_ー]|\W)+",                              # 英数字と記号だけ（㎡・4LDK はここ）
)))


def _words(text: str, pos: int, gaps) -> list:
    """pos より前の、同じ文の中の語（元の空白で区切る）。文は句点・！・？・改行だけで切る（L13-9）。"""
    begin = max((m.end() for m in _SENTENCE_END.finditer(text, 0, pos)), default=0)
    cuts = [begin, *sorted(g for g in gaps if begin < g < pos), pos]
    return [text[a:b] for a, b in zip(cuts, cuts[1:]) if a < b]


def _spaced(text: str, start: int, gaps) -> bool:
    """名前の直前が元の空白で、その前が漢字1字の語でない（L13-2）。"""
    return start in gaps and not _LONE_KANJI.fullmatch(_EDGES.sub("", "".join(_words(text, start, gaps)[-1:])))


def _opens(text: str, gap: int, gaps, dic, machi: str, towns) -> bool:
    """元の空白 gap を文の頭とみなせるか。前の同じ文の語が1つ残らず許す語の時だけ（L13-8）。"""
    return all(
        _ALLOWED_WORD.fullmatch(word) or _address_head(word, dic, machi, towns)
        for word in _words(text, gap, gaps))


def _front(text: str, start: int, gaps, dic, machi: str, towns, rich=False) -> bool:
    """名前の前の条件（L9-1）。説明文は、元の空白から名前までがその条件に当てはまってもよい（L13-3）。"""
    return _lead_is_address(text[:start], dic, machi, towns, rich) or any(
        gap <= start and _lead_is_address(text[gap:start], dic, machi, towns, rich)
        and _opens(text, gap, gaps, dic, machi, towns) for gap in gaps)


def _affirms(where: str, text: str, start: int, end: int, dic, machi: str, towns, gaps=frozenset()) -> bool:
    """見出し・説明・説明欄の名前の出現が、B の許す形に当てはまるか。"""
    sentence = _SENTENCE_END.split(text[:start])[-1] + _SENTENCE_END.split(text[start:])[0]
    if _DOUBT.search(sentence):
        return False
    if where == _COMMENT and _QUOTE_OPEN.fullmatch(text, 0, start) and _QUOTE_CLOSE.match(text, end):
        return True   # 欄の先頭の札（Q3-d）。前は丸とかぎ括弧だけなので、住所の頭の条件は見ない
    if not _front(text, start, gaps, dic, machi, towns, where == _COMMENT):
        return False
    pos = _SUFFIX.match(text, end).end()
    if (_CLOSED.match(text, pos) or _THIS_PROPERTY.match(text, pos)
            or (where == "見出し" and _HEADLINE_NAI.match(text, pos))):
        return True
    area = _AREA_END.match(text, pos) if where == _COMMENT else None
    if area and not (_BAD_MODIFIER.search(area["modifier"]) or _FACILITY.search(area["modifier"])):
        return True
    for predicate in _TO_NOUN:
        found = predicate.match(text, pos)
        if not found:
            continue
        head = found.end()
        for i in range(head, min(len(text), head + _MODIFIER_MAX + 1)):
            modifier = text[head:i]
            listed = "、" in modifier or "," in modifier
            if listed and (_NOUN_CLAUSE.search(modifier) or _FACILITY.search(modifier)):
                continue
            if (_CLOSING_NOUN if listed else _NOUN).match(text, i) and not _BAD_MODIFIER.search(modifier):
                return True
    return False


# ---- N 打ち消し（確定でない名前の記録を「名前だけ」と分けるためだけに使う）
_OPEN = r"[「『【(\[]*"
_CLOSE = r"[」』】)\]]*"
_KIND = r"(?:別荘地|分譲地)?"
_PARTICLE = r"(?:の|を|が|に|へ|は)?"
_NOT = r"(?:で(?:は)?(?:ない|なく|無い|ありません|ございません)|じゃ(?:ない|ありません))"   # 「ではない」の類
_PHASE = r"(?:第?[0-9]+(?:期|丁目|区画)|の一角)*"
_NEG_WORDS = (
    r"(?:外(?![観壁構装灯])|以外|区域外|エリア外|" + _NOT +
    r"|近く|近隣|近接|隣|まで|から|より|方面|入口|入り口|手前|望[むめみま]|見え|見下ろ|見渡|にも|他の|別の"
    r"|管理事務所|管理センター|管理棟|事務所|センター|バス停|停留所|そば|傍|周辺|付近|向かい|麓|行き|経由)"
)
_NEG_AFTER = re.compile(_CLOSE + _KIND + _CLOSE + _PHASE + _CLOSE + _PARTICLE + _NEG_WORDS)
_NEG_BEFORE = re.compile(
    r"(?:近くの|近くに(?:は)?|近所の|近隣の?|隣の|隣に(?:は)?|隣接(?:する|した|の)|周辺の|付近の|向かいの|対岸の"
    r"|そばの|麓の|以外の|他の|別の|(?:他の?|別の)物件(?:は|も|では|の|:)?)" + _KIND + _OPEN + r"$"
)
_PREDICATE = re.compile(
    _KIND + r"(?:内(?:の|に|、|,|☆|★)|に建つ|に佇む|にある|に位置する|の一角|第[0-9]+期|第?[0-9]+(?:区画|丁目))"
)
_DENIAL = re.compile(r"ない|ません|なく|無い|無く")
_ELSEWHERE = re.compile(
    r"(?:ある|あります|建つ|位置する|の|、|,)*(?:別荘|管理|共同|共用|各種|町営)*"
    r"(?:事務所|センター|管理棟|管理所|管理会社|施設|バス停|停留所|ゴルフ|レストラン|ホテル|旅館|クラブハウス|売店"
    r"|テニス|プール|公園|浴場|大浴場|会館|温泉(?:が|を|は|大?浴場|施設|会館))"
    r"|も|他の|別の"
)


def _denied_after(text: str, end: int) -> bool:
    """述語の後ろが否定・施設・ほかの物件へ続くか。"""
    rest = text[end:]
    return bool(_ELSEWHERE.match(rest) or _DENIAL.search(_SENTENCE_END.split(rest)[0]))


# ---- 名称の無い「別荘地内」等（L7-7）
_UNNAMED = re.compile(r"別荘地(?:内|の中|の一角|に建つ|に佇む|にある(?!よう)|に位置)")


def _has_unnamed(text: str) -> bool:
    return any(
        not (_NEG_BEFORE.search(text[:m.start()]) or _NEG_AFTER.match(text, m.end()) or _denied_after(text, m.end()))
        for m in _UNNAMED.finditer(text)
    )


# ---- T 題名の先頭の名前＋所在地の大字（契約ho06 R・V1・V2・V6・V9）。迷う形は T にしない
_OPENER = re.compile(r"[【\[「『(〔《]?")
_TITLE_SUFFIX = re.compile(r"(?:[」』】)\]〕》]|別荘分譲地|別荘地|分譲地|第?[0-9]+(?:期|丁目|区画)|区画)*")
_TITLE_NEXT = re.compile(   # 名前（と付け足し）の直後にあれば T にしない
    r"[ぁ-ゖ内外]|風|並み|月極|駐車|大浴場|管理会社|温泉(?:大?浴場|施設|会館)|" + _FACILITY.pattern
)
_TITLE_NEXT_WORD = re.compile(   # 同じ位置から空白・記号を飛ばした最初の語にあれば T にしない（X1〜X3・Y3）
    r"(?:[^\w]|[_ー〇])*(?:" + _NEG_WORDS + r"|" + _POSITION + r"|前の|下の|対面"
    r"|徒歩|車|バス|タクシー|約?[0-9][0-9.,]*(?:分|km|m(?!2)|キロ|メートル)"   # 交通・距離（m2 は面積）
    r"|[東西南北]{1,3}(?:隣|側の))"   # 「東隣の家」「南側の一般住宅」。「南側道路の土地」は落とさない
)
_TITLE_WORDS = re.compile(   # 題名のどこかにあれば T にしない
    _DOUBT.pattern +
    r"|近く|近隣|近接|隣接|付近|至近|以外|エリア外|別荘地外|分譲地外|姉妹|成約|売約|(?:他|別)の物件"
)
# 名前の後ろの否定。今の判定が N にしない形（敷地・区域などの語を挟む）もある（V2・Y2）。「外観」「外壁」の外は否定でない
_NOT_INSIDE = re.compile(
    r"(?:[」』】)\]〕》]|の?(?:別荘分譲地|別荘地|分譲地|管理区域|区域|敷地|エリア)|内|の中)*"
    r"(?:" + _NOT + r"|の?外(?![観壁構装灯])|に?は含まれ(?:ない|ません))"
)
# どの欄にあっても T にしない。名前と離れた「別荘地」にも同じ否定を当てる（Y1・Y6）。「区域外」は都市計画区域外などがあるので本文では見ない
_OUTSIDE = re.compile(r"(?:別荘地|分譲地)" + _NOT_INSIDE.pattern)


def _full_name(area, name: str) -> bool:
    """短縮名（正式名より短い一部。ヶ/ケ・が/ガは同じ）でも地区名でもないか。正式名は使える。"""
    def fold(value):
        return value.replace("ケ", "ヶ").replace("ガ", "が")
    formal = _norm(area["name"])
    short = len(name) < len(formal) and fold(name) in fold(formal)
    return name == formal or not (short or name.endswith("地区"))


def _oaza_matches(dic, area, machi: str, location) -> bool:
    """所在地欄が、掲載の市町＋辞書のその id の大字で始まるか。より長い実在の大字に当たる時は長い方で見る。"""
    rest = re.sub("^" + _PREFECTURE, "", _norm(location))
    if not rest.startswith(machi):
        return False
    rest = re.sub(r"^(?:大字|字)", "", rest[len(machi):])
    oaza = max((o for o in dic.oaza.get(machi, ()) if rest.startswith(o)), key=len, default="")
    return (machi, oaza) in area["places"] and bool(oaza) and not re.match(r"付近|周辺|近く|他|外", rest[len(oaza):])


def _title_ids(dic, machi: str, location, headline) -> set:
    """題名の先頭の名前と所在地の大字がそろう id（契約R1の4を除く条件）。打ち消しは呼び出し側で引く。"""
    text = _lines(headline)
    found = _occurrences(dic, text)
    if not found or _TITLE_WORDS.search(text):
        return set()
    start, end, ids = found[0]
    after = _TITLE_SUFFIX.match(text, end).end()
    if (not _OPENER.fullmatch(text, 0, start) or end - start <= 2
            or _TITLE_NEXT.match(text, after) or _TITLE_NEXT_WORD.match(text, after)):
        return set()
    return {i for i in ids
            if dic.areas[i]["status"] == _USED
            and all(i in others for _, _, others in found)   # 別の名前が題名に無い
            and _full_name(dic.areas[i], text[start:end])
            and _oaza_matches(dic, dic.areas[i], machi, location)}


def _denied_ids(dic, fields, machi: str, towns) -> set:
    """どれかの欄で名前が打ち消されている id。T を止めるためだけに使い、記録には足さない。"""
    denied = set()
    for where, raw in fields:
        text = _lines(raw)
        gaps = _gaps(raw) if where in ("説明", _COMMENT) else frozenset()
        for start, end, ids in _occurrences(dic, text):
            if (_NOT_INSIDE.match(text, end)
                    or _basis(where, text, start, end, dic, machi, towns, gaps) == "N"):
                denied.update(ids)
    return denied


# ---------------------------------------------------------------- 辞書（L1）

def _oaza_table() -> dict:
    """市町ごとの実在の大字（L10-1）。表が無い・読めない時は空（辞書の大字だけを使う）。"""
    try:
        return {town: {_norm(oaza) for oaza in rows} for town, rows in fujiview.load_table().items()}
    except (OSError, ValueError, AttributeError):
        return {}


class Dictionary:
    """名称辞書。error があれば areas は空で、判定には使わない。"""

    def __init__(self, areas=None, version="", error=""):
        self.areas = areas or {}
        self.version = version
        self.error = error
        self.oaza = _oaza_table() if self.areas else {}   # 市町 → 大字（表と辞書）
        self.dict_oaza = set()
        for area in self.areas.values():
            for town, oaza in area["places"]:
                if oaza:
                    self.oaza.setdefault(town, set()).add(oaza)
                    self.dict_oaza.add(oaza)
        self.towns = set(self.oaza) | {town for area in self.areas.values() for town in area["towns"]}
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
        places = [_norm(place).partition(":")[::2] for place in _split(row["towns"])]   # 「市町:大字」
        places = [place for place in places if place[0]]
        towns = [town for town, _ in places]
        if not area_id or area_id in areas:
            raise ValueError(f"id が空か重複: {reader.line_num}行目")
        if not _norm(name):
            raise ValueError(f"名前が空: {area_id}")
        if status not in _STATUSES:
            raise ValueError(f"未知の status: {area_id}")
        if status == _USED and not towns:
            raise ValueError(f"確認済なのに towns が空: {area_id}")
        areas[area_id] = {"name": name, "aliases": _split(row["aliases"]), "status": status,
                          "towns": towns, "places": places}
    if not any(area["status"] == _USED for area in areas.values()):   # 除外エリアを任せて何も隠れなくなるのを防ぐ
        raise ValueError("確認済の別荘地が1件も無い")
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


def _basis(where: str, text: str, start: int, end: int, dic, machi: str, towns, gaps=frozenset()) -> str:
    """名前の1つの出現の根拠。"""
    if _NEG_BEFORE.search(text[:start]) or _NEG_AFTER.match(text, end):
        return "N"
    if where == "所在地":
        found = _A_TAIL.fullmatch(text, end) and _address_head(text[:start], dic, machi, towns)
        return "A" if found else "名前だけ"
    if where == "見出し" and start == 0 and _C_TAIL.fullmatch(text, end):
        return "C"
    if _affirms(where, text, start, end, dic, machi, towns, gaps):
        return "B"
    predicate = _PREDICATE.match(text, end)
    return "N" if predicate and _denied_after(text, predicate.end()) else "名前だけ"


def _town_names(dic, machi: str) -> tuple:
    return tuple(sorted(dic.towns | ({machi} - {""}), key=len, reverse=True))


def _comment_confirmed(dic, comment, machi: str, towns) -> set:
    """説明欄の文だけで確定になる id（契約Q2〜Q4）。市町が合わない id は含めない（不明を足さないため）。"""
    text = _LOCATED.sub("に位置", _lines(comment))
    if _DOUBT.search(text) or _OTHER_TALK.search(text):
        return set()
    gaps = _gaps(comment)
    found = set()
    for start, end, ids in _occurrences(dic, text):
        if end - start <= 2 or not (_spaced(text, start, gaps) or _own_name(text[:start], dic, machi, towns)):
            continue
        if _basis(_COMMENT, text, start, end, dic, machi, towns, gaps) == "B":
            found.update(i for i in ids if dic.areas[i]["status"] == _USED and machi in dic.areas[i]["towns"])
    return found


def judge(dic, *, machi, location, headline, description="", comment="") -> dict:
    """保存する3項目（villa・villa_dict・villa_unnamed）を返す。"""
    if dic.error:
        return {"villa": [], "villa_dict": "", "villa_unnamed": False}
    machi = _norm(machi)
    towns = _town_names(dic, machi)
    best, unnamed = {}, False
    fields = (("所在地", location), ("見出し", headline), ("説明", description))
    for where, raw in fields:
        text = _lines(raw)
        gaps = _gaps(raw) if where == "説明" else frozenset()   # 所在地・見出しの判定は変えない（L13-1）
        unnamed = unnamed or _has_unnamed(text)
        for start, end, ids in _occurrences(dic, text):
            used = [i for i in ids if dic.areas[i]["status"] == _USED]
            if not used or not (_spaced(text, start, gaps) or _own_name(text[:start], dic, machi, towns)):
                continue
            basis = _basis(where, text, start, end, dic, machi, towns, gaps)
            if end - start <= 2 and basis != "A":   # 2文字以下の名前は所在地の住所だけに使う
                continue
            for area_id in used:
                if area_id not in best or _STRENGTH[basis] > _STRENGTH[best[area_id]["basis"]]:
                    best[area_id] = {"id": area_id, "basis": basis, "where": where}
    # 説明欄から足すのは確定（B）だけ。A・B・C の付いた id は変えない（契約Q2）
    for area_id in _comment_confirmed(dic, comment, machi, towns):
        if best.get(area_id, {}).get("basis") not in ("A", "B", "C"):
            best[area_id] = {"id": area_id, "basis": "B", "where": "説明"}
    titled = _title_ids(dic, machi, location, headline)
    if titled:   # 打ち消しは、説明欄を使わなかった時（契約Q4）でも見る
        every = (*fields, (_COMMENT, comment))
        outside = any(_OUTSIDE.search(_lines(raw)) for _, raw in every)
        titled = set() if outside else titled - _denied_ids(dic, every, machi, towns)
    for area_id in titled:   # 題名の先頭の名前は、上の見出しの判定で必ず best にある
        if _STRENGTH[best[area_id]["basis"]] < _STRENGTH["T"]:
            best[area_id] = {"id": area_id, "basis": "T", "where": "見出し"}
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
    stale = record.get("villa_dict") != dic.version or "villa" not in record
    saved = record if not stale else judge(
        dic, machi=machi, location=record.get("location"), headline=record.get("text"))
    items = [v for v in saved.get("villa") or [] if dic.areas.get(v["id"], {}).get("status") == _USED]
    usable = ("A", "B", "C") if stale else ("A", "B", "C", "T")   # 判定し直しは説明を見られないので T を使わない
    confirmed = sorted(v["id"] for v in items
                       if v["basis"] in usable and machi in dic.areas[v["id"]]["towns"])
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


# 市町の後ろがこれで始まる所在地は、大字ではなく種別・状態の語（L9-4）
_NOT_PLACE = (r"(?:中古|売|土地|戸建|一戸|新築|更地|詳細|未定|以下|価格|物件|住宅|別荘|分譲|賃貸|貸|古家|空き?家|平屋|値下"
              r"|応相談|非公開|不明|その他|周辺|付近|内(?=$|[のにで]))")


def _can_share(dic, record) -> bool:
    """同じ行のほかの掲載へ確定を広げてよい記録か（市町より後ろの住所・面積・価格がそろう）。"""
    towns = "|".join([*map(re.escape, _town_names(dic, _norm(record.get("machi")))), r"[一-龠]{1,4}?[市町村]"])
    address = re.match(_PREFECTURE + "(?:" + towns + ")(?!" + _NOT_PLACE + r")(?=[一-龠ぁ-んァ-ヶ])",
                       _norm(record.get("location")))
    return bool(address and record.get("area_sqm") and record.get("price_man"))


def group_confirmed(dic, records) -> bool:
    """画面で1行にまとまる掲載を、行として確定にするか。records が同じ行である事は呼び出し側が保証する。"""
    confirmed = [level(dic, r) == CONFIRMED for r in records]
    if all(confirmed):
        return bool(confirmed)
    return any(confirmed) and all(_can_share(dic, r) for r in records)
