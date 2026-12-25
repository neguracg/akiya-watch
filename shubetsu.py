"""掲載の種別（更地・古家付き土地・中古戸建・空き家）を決める。

# @owns 掲載の種別（更地・古家付き土地・中古戸建・空き家）の判定

契約の正本: docs/tasks/20261225_r13_contract.md の N。賃貸はここを通らない。
本文（カード全文）の語は種別の根拠にしない物が多いので、根拠ごとに見る欄を分ける。
"""
import re

HOUSE_SHUBETSU = ("空き家", "古家付き土地", "中古戸建")   # 家の種別（これ以外の売買は土地）
_FURUYA_TOKENS = ("古家", "古屋", "古家付", "上物あり", "現況古家", "建物あり", "要解体")
# 掲載名・種別欄の「空き家」。直後が解体などなら建物の話で、種別ではない
_VACANT_RE = re.compile(r"空き?家(?!\s*(?:解体|撤去|渡し|対策))")
_VACANCY_BANK_RE = re.compile(r"空き?家バンク")
# 掲載名・種別欄の「中古住宅」「中古別荘」。直前が「元」か、直後がこれらなら物件の種類ではない
_USED_HOUSE_RE = re.compile(r"(?<!元)中古(?:住宅|別荘)(?!\s*(?:向き|用地|建築|可|にも|として|跡|解体|付き土地|の跡地))")
_NOT_A_HOUSE_AD = ("事業譲渡", "営業中", "宿泊施設", "賃貸", "貸家")
_PRICE_IN_CARD_RE = re.compile(r"[\d,.]+\s*(?:億|万円)")


def classify_shubetsu(text: str, default_type: str, *, headline: str = "", listed: str = "",
                      vacancy_source: bool = False):
    """物件種別を 更地/古家付き土地/中古戸建/空き家 に分類。戻り値 (種別, 判定根拠)。

    text はカード全文。default_type は adapter が URL/カテゴリから渡すヒント（更地は汎用の既定）。
    headline は掲載名、listed はアダプタが売買の種別欄・掲載区分から読んだ値、
    vacancy_source は空き家バンクの収集先（本文の「空き家」をそのまま根拠にする）。
    """
    if (default_type == "空き家" or _VACANT_RE.search(headline) or _VACANT_RE.search(listed)
            or _VACANCY_BANK_RE.search(text) or (vacancy_source and ("空き家" in text or "空家" in text))):
        return "空き家", "掲載に空き家表記"
    furuya = any(t in text for t in _FURUYA_TOKENS)
    used = (bool(_USED_HOUSE_RE.search(headline) or _USED_HOUSE_RE.search(listed))
            and not any(t in headline or t in listed for t in _NOT_A_HOUSE_AD))
    # 土地系。家系ヒント(中古戸建)の時は本文の「土地」(土地面積等)だけでは入らず、古家表記がある時のみ（#954）
    land = "土地" in text and "戸建" not in text and (default_type != "中古戸建" or furuya)
    if default_type in ("更地", "古家付き土地") or land:
        if furuya:
            return "古家付き土地", "土地＋古家/上物の表記"
        if used:
            return "中古戸建", "掲載名・種別欄に中古住宅/中古別荘"
        return "更地", "土地カテゴリ（建物表記なし）"
    # 戸建系
    if default_type == "中古戸建" or any(t in text for t in ("中古", "戸建", "一戸建", "住宅")):
        return "中古戸建", "中古戸建/住宅カテゴリ"
    return default_type, "既定（URL種別）"


def card_headline(card, card_text: str) -> str:
    """日本マウント系のカードの掲載名（h3 から価格の欄を除いた文字）。説明文は入れない。

    h3 があれば必ず h3。無い時だけ、会員限定のカード（説明文が無い）は案内より前、ほかは価格より前。どちらも無ければ空。
    """
    h3 = card.find("h3")
    if h3 is not None:
        head = " ".join(s.strip() for s in h3.find_all(string=True)
                        if s.strip() and not s.find_parent(class_="price"))
    elif "現在会員様" in card_text:
        head = card_text
    else:
        end = _PRICE_IN_CARD_RE.search(card_text)
        head = card_text[:end.start()] if end else ""
    return head.split("こちらの物件は")[0].strip()
