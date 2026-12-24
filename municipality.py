"""文字列が市町村名を含むか・市町村名で始まるか。

# @owns 掲載の文字列の中の市町村名の判定（所在地の行・見出しを住所とみなしてよいか）

契約の正本: docs/tasks/20261225_contract.md（I2・I4）。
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
_PREFIX_RE = re.compile(r"^\s*(?:静岡県|神奈川県|山梨県)?(?:[一-龠]{1,4}郡)?")   # 名前の前に付く県・郡


_ADDRESS_RE = re.compile(r"(?:東京都|[一-龠]{2,3}県)(?:[一-龠]{1,4}郡)?[一-龠ァ-ヶ]{1,6}[市町村](?![街場内])")


def contains(text: str, more: tuple = ()) -> bool:
    return any(name in text for name in (*_SHIZUOKA, *more)) or bool(_ADDRESS_RE.search(text))


def starts(text: str, more: tuple = ()) -> bool:
    """市町村名（県・郡が前に付く形を含む）で始まるか。"""
    return _PREFIX_RE.sub("", text).startswith((*_SHIZUOKA, *more)) or bool(_ADDRESS_RE.match(text.strip()))
