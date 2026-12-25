"""文字列が、市町村名で始まる住所の形かどうか。

# @owns 掲載の文字列の中の市町村名の判定（所在地の行・見出しを住所とみなしてよいか）

契約の正本: docs/tasks/20261225_contract.md（I2・I4・J）。
「町」「市」の字で終わる語を拾う形にはしない（「海の見える町」のような宣伝文を住所にしないため）。
名前は静岡県の35市町と、呼び出し側が渡す市町村（本番は urls.yaml の filters.camp.tiers から
組み立てた watch._MACHI_NAMES）。どちらにも無い市町村は、都県名が前に付く住所の形だけを読む。
このモジュールは watch を読まない。
"""
import re

_SHIZUOKA = (
    "静岡市", "浜松市", "沼津市", "熱海市", "三島市", "富士宮市", "伊東市", "島田市", "富士市", "磐田市",
    "焼津市", "掛川市", "藤枝市", "御殿場市", "袋井市", "下田市", "裾野市", "湖西市", "伊豆市", "御前崎市",
    "菊川市", "伊豆の国市", "牧之原市",
    "東伊豆町", "河津町", "南伊豆町", "松崎町", "西伊豆町", "函南町", "清水町", "長泉町", "小山町",
    "吉田町", "川根本町", "森町",
)
_PREFIX_RE = re.compile(r"^\s*(?:静岡県|神奈川県|山梨県)?\s*(?:[一-龠]{1,4}郡)?\s*")   # 名前の前に付く県・郡
_ADDRESS_RE = re.compile(r"\s*(?:東京都|[一-龠]{2,3}県)\s*(?:[一-龠]{1,4}郡)?\s*([一-龠ァ-ヶ]{1,6}[市町村])")
# 名前の直後にあれば住所でない語。「内」は大字の頭にもある（沼津市内浦・富士宮市内野）ので、後ろが切れる時だけ
_NOT_ADDRESS_RE = re.compile(r"街|内(?=$|[\sのにでへは全各、。・！!])|役所|役場|中心|まで|から|より|方面|近く|にも|も近|へ")   # 名前の直後にあれば住所でない


def leading(text: str, more: tuple = ()) -> str:
    """住所の先頭の市町村名（県・郡が前に付く形を含む）。住所の形でなければ空文字。"""
    rest = _PREFIX_RE.sub("", text)
    name = max((n for n in (*_SHIZUOKA, *more) if n and rest.startswith(n)), key=len, default="")
    if not name:
        address = _ADDRESS_RE.match(text)
        if not address:
            return ""
        name, rest = address.group(1), text[address.start(1):]
    return "" if _NOT_ADDRESS_RE.match(rest[len(name):]) else name


def starts(text: str, more: tuple = ()) -> bool:
    return bool(leading(text, more))
