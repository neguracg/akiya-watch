"""単位4: 同型の地場業者アダプタ kodate_result の独立試験（AKIYA-20261225-ERV02）。

期待値の根拠は docs/tasks/20261225_contract.md の「守る物」・B（Page と walk）・E だけ。
HTMLは実ページの構造だけを写した合成物（業者名・物件・URLは架空。ドメインは example.test）。
ここに置くのはHTMLを組む部品と通信の代役だけで、抽出・判定の写しは書かない。
"""
import itertools
import socket
import time
from pathlib import Path

import pytest
import yaml

import fetchstate
import kodate_result
import watch

ROOT = Path(__file__).resolve().parent.parent
HOST = "https://fudosan.example.test"
PATH = "/kodate/shizuoka/result/izunokuni.html"
BASE = HOST + PATH
TOWNS = ["函南", "伊豆の国", "三島", "沼津", "清水町", "長泉", "裾野", "熱海", "伊豆市"]
FILTERS = {
    "price_max_man": 1000,
    "area_min_sqm": 330,
    "price_ceiling_by_type": {"中古戸建": 3000},
    "exclude_areas": ["架空別荘地"],
    "interest_keywords": [],
    "caution_keywords": [],
}
WORDS = ("間取り", "建物面積", "土地面積")
SITE_ID = "kodate_result_sample"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    # 守る物: ネットワークに出ない
    def refuse(*a, **k):
        raise AssertionError("試験からネットワークに出ようとした")

    monkeypatch.setattr(socket.socket, "connect", refuse)


# ---------------------------------------------------------------- 合成HTMLの部品

def card(i=1, *, kind="売戸建住宅", slots=None, building="396.00㎡", land="352.00㎡",
         station="架空鉄道架空線 / 架空駅", address=None, cell1=None,
         price="480", name=None, pre_link=""):
    """1枚のカード。建物面積を土地より大きくして、取り違えが値に出るようにする。"""
    bid = f"T{i:04d}"
    if slots is None:
        slots = ["2LDK", building, land]
    if address is None:
        address = f"伊豆の国市架空{i}"
    if cell1 is None:
        cell1 = f'<span class="bold">{station}</span><br/>{address}'
    price_html = ("" if price is None else
                  f'<span class="price num">{price}</span><span class="price">万円</span>')
    return (
        f'<div class="article-object kodate" data-bukken-no="{bid}">'
        f'<p class="object-name">{pre_link}<a href="/kodate/detail-{bid}/">{name or "架空の家 " + bid}</a></p>'
        '<table class="object-data"><tr>'
        f'<td class="cell1">{cell1}</td>'
        '<td class="cell2">距離1,500m</td>'
        f'<td class="cell3">{price_html}<br/></td>'
        f'<td class="cell4">{"<br/>".join(slots)}</td>'
        f'<td class="cell5">{kind}<br/>1990年4月(築36年)<br/></td>'
        '</tr></table></div>'
    )


def cards(first, last, **kw):
    return [card(i, **kw) for i in range(first, last + 1)]


def header(words):
    """見出し行。データ側より列が1つ多い（写真列）ので、クラス名は1つずれる。"""
    if words is None:
        return ""
    return (
        '<table><tr><th class="cell1">物件写真 //間取図</th><th class="cell2">交通/所在地</th>'
        '<th class="cell3">駅徒歩</th><th class="cell4">価格</th>'
        f'<th class="cell5">{"<br>".join(words)}</th>'
        '<th class="cell6">物件種目<br>築年月</th></tr></table>'
    )


def pager(current, total, *, root=BASE, next_li=True):
    """頁送り。最終頁の pager-next は今の頁自身を指す。"""
    items = ['<li class="pager-prev">前へ</li>']
    for n in range(1, total + 1):
        items.append(f"<li><span>{n}</span></li>" if n == current
                     else f'<li><a href="{root}?page={n}">{n}</a></li>')
    if next_li:
        items.append(f'<li class="pager-next"><a href="{root}?page={min(current + 1, total)}">次へ</a></li>')
    return f'<ul class="article-pager">{"".join(items)}</ul>'


def html_page(card_list, *, words=WORDS, declared=None, pager_html="", note=""):
    count = "" if declared is None else f"<p>{declared} 件中 1〜30件を表示</p>"
    return (f"<html><head><title>架空の一覧</title></head><body>{note}{count}{header(words)}"
            f"{''.join(card_list)}{pager_html}</body></html>")


def read(html, keywords=TOWNS, filters=FILTERS, url=BASE):
    return kodate_result.read(html, url, list(keywords), filters)


def one(*, words=WORDS, **kw):
    """カード1枚の頁を読み、物件1件を返す。"""
    p = read(html_page([card(**kw)], words=words, declared=1))
    assert len(p.props) == 1, p
    return p.props[0]


# ================================================================ E1 登録・組み立て

def test_e1_adapter_registered_by_prefix():
    # E1: id の接頭辞 kodate_result_ で登録する
    fn = watch.get_adapter(SITE_ID)
    assert fn is not None
    assert fn is not watch.parse_fudosoken


# 第1〜3便は本人承認、第4便以降はテオの採用裁定（SPEC §13 の継続委任。docs/research/20261227_batch4_5_adoption.md）。ここに無いURLは足さない
APPROVED = {
    "kodate_result_ozaki_atami": "https://www.ozakiland.co.jp/sp-kodate/shizuoka/result/atami-city.html",
    "kodate_result_room_izunokuni": "https://www.room-assist.co.jp/kodate/shizuoka/result/izunokuni-city.html",
    "kodate_result_room_mishima": "https://www.room-assist.co.jp/kodate/shizuoka/result/mishima-city.html",
    "kodate_result_room_shimizu": "https://www.room-assist.co.jp/kodate/shizuoka/result/sunto_shimizu-city.html",
    "kodate_result_nirafu_izunokuni": "https://www.nirafu.co.jp/kodate/shizuoka/result/izunokuni-city.html",
    "kodate_result_coconest_susono": "https://www.suruga-coconest.jp/kodate/shizuoka/result/susono-city.html?page=1",
    "kodate_result_very_susono": "https://www.very-e.jp/kodate/shizuoka/result/susono-city.html",
    "kodate_result_kubota_susono": "https://www.office-kubota.jp/kodate/shizuoka/result/susono-city.html",
    "kodate_result_fstyle_mishima": "https://www.fudousanstyle.jp/kodate/shizuoka/result/mishima-city.html?page=1",
    "kodate_result_homepartners_shimizu": "https://www.homepartners-shizuoka.co.jp/kodate/shizuoka/result/sunto_shimizu-city.html",
    "kodate_result_sanyo_shizuoka": "https://www.sanyo-34.co.jp/kodate/shizuoka/result/",
    "kodate_result_asunarokan_mishima": "https://www.asunarokan.com/kodate/shizuoka/result/mishima-city.html",
    "kodate_result_turukame_shizuoka": "https://www.turukame-fudosan.com/kodate/shizuoka/result/",
    "kodate_result_fp_kannami": "https://www.fp-housing.com/kodate/shizuoka/result/tagata_kannami-city.html",
    "kodate_result_homepartners_izu": "https://www.homepartners-shizuoka.co.jp/kodate/shizuoka/result/izu-city.html",
}


def test_e1_only_approved_urls_are_registered():
    # E1・守る物: urls.yaml にあるのは承認された15件だけ（承認前の「足さない」を置き換え）
    sites = yaml.safe_load((ROOT / "urls.yaml").read_text(encoding="utf-8"))["sites"]
    assert {s["id"]: s["url"] for s in sites if s["id"].startswith("kodate_result_")} == APPROVED
    hosts = {u.split("/")[2] for u in APPROVED.values()}
    assert {s["id"] for s in sites if s["url"].split("/")[2] in hosts} == set(APPROVED)


def test_e1_record_is_built_by_make_record():
    # E1: 物件の組み立ては watch._make_record（同じ項目・同じ判定）
    r = one(address="伊豆の国市架空別荘地5")
    ref = watch._make_record("u", "t", 1, 1.0, False, "", FILTERS)
    assert set(r) == set(ref)
    assert r["shubetsu"] == "中古戸建"
    assert r["ceiling_man"] == 3000
    assert r["verdict"] == "適合"
    assert r["tsubo_man"] == watch.tsubo_unit_man(480, 352.0)
    assert r["ng_areas"] == ["架空別荘地"]
    assert r["key"].startswith(r["url"] + "|")
    assert r["first_seen"] is None and r["last_seen"] is None


def test_e1_read_returns_page_with_normal_values():
    # E1・B: read は fetchstate.Page を返す。正常な頁の error は空、0件の文は無い
    p = read(html_page(cards(1, 3), declared=39, pager_html=pager(1, 2)))
    assert isinstance(p, fetchstate.Page)
    assert len(p.props) == 3
    assert len(p.card_keys) == 3 and len(set(p.card_keys)) == 3
    assert (p.excluded, p.unreadable) == (0, 0)
    assert p.error == ""
    assert p.zero_text is False


def test_e1_card_keys_keep_duplicates():
    # B: card_keys は絞り込み前の全カード（重複もそのまま）
    p = read(html_page([card(1), card(1), card(2)], declared=3))
    assert len(p.card_keys) == 3 and len(set(p.card_keys)) == 2


# ================================================================ E2 種別

@pytest.mark.parametrize("kind", ["新築売戸建住宅", "新築建物"])
def test_e2_new_build_excluded(kind):
    # E2: 種別欄が「新築」で始まる行だけ外し excluded に数える
    p = read(html_page([card(1, kind=kind), card(2)], declared=2))
    assert (p.excluded, p.unreadable) == (1, 0)
    assert [r["url"] for r in p.props] == [HOST + "/kodate/detail-T0002/"]
    assert len(p.card_keys) == 2


@pytest.mark.parametrize("kind", ["売戸建住宅", "", "売その他建物", "中古戸建（新築同様）"])
def test_e2_used_blank_and_unknown_kind_kept(kind):
    # E2: 「新築」で始まらない種別欄（空欄・未知を含む）は残す。種別ヒントは中古戸建（更地に化けない）
    p = read(html_page([card(kind=kind)], declared=1))
    assert (p.excluded, p.unreadable, len(p.props)) == (0, 0, 1)
    assert p.props[0]["shubetsu"] == "中古戸建"


@pytest.mark.parametrize("name", ["新築そっくりの家", "内装は新築同様 リフォーム済", "リフォーム済の平屋"])
def test_e2_word_in_body_does_not_exclude(name):
    # E2: 本文の「新築」では判定しない
    r = one(name=name)
    assert r["shubetsu"] == "中古戸建"


@pytest.mark.parametrize("kind", ["売戸建住宅", ""])
def test_e2_furuya_kept_and_stays_house_type(kind):
    # E2: 古家の語がある中古は残る。種別の細目は classify_shubetsu 任せで、更地にはしない
    r = one(kind=kind, name="古家のある家")
    assert r["shubetsu"] in ("中古戸建", "古家付き土地")


# ================================================================ E3 土地面積

def _assert_unknown_area(r):
    assert r["area_sqm"] is None
    assert r["area_estimated"] is False


def test_e3_land_slot_only():
    # E3: 「土地面積」の枠だけを読む（建物の方が大きくても土地を採る）
    r = one()
    assert r["area_sqm"] == 352.0
    assert r["area_estimated"] is False


def test_e3_thousands_separator():
    # E3: 桁区切りのある土地面積
    assert one(land="1,352.00㎡")["area_sqm"] == 1352.0


def test_e3_building_missing_keeps_empty_slot():
    # E3: 空の枠も1枠。建物だけ欠落しても土地は読める
    assert one(building="")["area_sqm"] == 352.0


@pytest.mark.parametrize("building,land", [("396.00㎡", ""), ("", "")], ids=["土地欠落", "両方欠落"])
def test_e3_land_missing_is_unknown(building, land):
    # E3: 土地の枠が空なら None。建物面積で代用しない
    _assert_unknown_area(one(building=building, land=land))


@pytest.mark.parametrize("slots", [
    ["2LDK", "396.00㎡", "352.00㎡ 41.00㎡"],
    ["2LDK", "396.00㎡"],
    ["2LDK", "352.00㎡"],
    ["396.00㎡"],
    ["2LDK", "396.00㎡", "352.00㎡", "41.00㎡"],
], ids=["土地枠に面積2つ", "枠2つA", "枠2つB", "枠1つ", "枠4つ"])
def test_e3_broken_slots_are_unknown(slots):
    # E3: 枠数の不一致・1枠に面積が2つは None
    _assert_unknown_area(one(slots=slots))


def test_e3_three_areas_never_takes_building():
    # E3: 面積が3つある欄でも、建物側の値を土地にしない（値は正しいか不明）
    r = one(slots=["2LDK", "396.00㎡ 41.00㎡", "352.00㎡"])
    assert r["area_sqm"] in (None, 352.0)


@pytest.mark.parametrize("words", [
    None,
    ("間取り", "土地面積"),
    ("間取り", "建物面積"),
    ("間取り", "建物面積", "敷地面積"),
    ("間取り", "建物面積", "土地面積", "専有面積"),
], ids=["見出しなし", "建物の語なし", "土地の語なし", "別の語", "語が多い"])
def test_e3_header_missing_or_wrong_is_unknown(words):
    # E3: 見出しなし・語の過不足は None。物件自体は残る
    r = one(words=words)
    _assert_unknown_area(r)
    assert r["price_man"] == 480


@pytest.mark.parametrize("order", list(itertools.permutations(range(3))),
                         ids=lambda o: "-".join(WORDS[i] for i in o))
def test_e3_header_order_is_followed(order):
    # E3: 見出しの語の順が違えば、その順に従う
    values = ("2LDK", "396.00㎡", "352.00㎡")
    r = one(words=[WORDS[i] for i in order], slots=[values[i] for i in order])
    assert r["area_sqm"] == 352.0


def test_e3_swapped_header_with_empty_land():
    # E3: 順を入れ替えた見出しでも、土地の枠が空なら None
    r = one(words=("間取り", "土地面積", "建物面積"), slots=["2LDK", "", "396.00㎡"])
    _assert_unknown_area(r)


@pytest.mark.parametrize("kw", [{"words": None}, {"land": ""}], ids=["見出しなし", "土地欠落"])
def test_e3_no_guess_from_free_text(kw):
    # E3: parse_area_sqm の推定（物件名の「土地○㎡」や最大値）で補わない
    _assert_unknown_area(one(name="土地999.00㎡の家", **kw))


# ================================================================ E4 所在地

def test_e4_location_is_last_line_after_station():
    # E4: 沿線・駅の行を除いた最後の行
    r = one(station="架空鉄道架空線 / 韮山駅", address="伊豆の国市架空町7")
    assert r["location"] == "伊豆の国市架空町7"


def test_e4_location_without_station_line():
    # E4: 駅の行が無い物件も住所を読む
    assert one(cell1="函南町架空2")["location"] == "函南町架空2"


def test_e4_station_name_of_other_town_is_not_location(monkeypatch):
    # E4: 清水町の物件に「三島田町駅」が出ても、住所の市町にする
    monkeypatch.setattr(watch, "_MACHI_NAMES", watch._MACHI_BASE7)
    r = one(station="架空鉄道架空線 / 三島田町駅", address="駿東郡清水町架空1")
    assert r["location"] == "駿東郡清水町架空1"
    assert r["machi"] == "清水町"


@pytest.mark.parametrize("station,address", [
    ("架空線 / 三島駅", "御殿場市架空1"),
    ("架空線 / 熱海駅", "神奈川県足柄下郡湯河原町架空1"),
    ("架空線 / 沼津駅", "富士市架空1"),
])
def test_e4_station_name_does_not_pull_in_outside_property(station, address):
    # E4: 駅名が対象の市町でも、住所が対象外なら excluded
    p = read(html_page([card(station=station, address=address)], declared=1))
    assert (p.props, p.excluded, p.unreadable) == ([], 1, 0)


@pytest.mark.parametrize("address", [
    "田方郡函南町架空1", "伊豆の国市架空1", "三島市架空1", "沼津市架空1", "駿東郡清水町架空1",
    "駿東郡長泉町架空1", "裾野市架空1", "熱海市架空1", "伊豆市架空1",
])
def test_e4_nine_towns_kept_even_if_list_town_differs(address):
    # E4: 一覧（伊豆の国）と違う市町でも、対象9市町に当たれば残す
    p = read(html_page([card(address=address)], declared=1))
    assert (p.excluded, p.unreadable) == (0, 0)
    assert [r["location"] for r in p.props] == [address]


@pytest.mark.parametrize("address", [
    "富士市架空1", "御殿場市架空1", "伊東市架空1", "賀茂郡東伊豆町架空1", "静岡市清水区架空1",
    "神奈川県小田原市架空1",
])
def test_e4_outside_nine_towns_excluded(address):
    # E4: 対象9市町の外へは広げない（物件名に対象の市町があっても外す）
    p = read(html_page([card(address=address, name="三島市へ車10分の家")], declared=1))
    assert (p.props, p.excluded, p.unreadable) == ([], 1, 0)
    assert len(p.card_keys) == 1


def test_e4_uses_given_keywords():
    # E4: 絞り込みは渡された filter_keywords による
    p = read(html_page([card(1), card(2, address="熱海市架空1")], declared=2), keywords=["熱海"])
    assert [r["location"] for r in p.props] == ["熱海市架空1"]
    assert p.excluded == 1


@pytest.mark.parametrize("cell1", [
    "",
    '<span class="bold">架空線 / 三島駅</span><br/>',
    '<span class="bold">架空線 / 三島駅</span><br/>   ',
], ids=["欄が空", "駅の行だけ", "住所が空白"])
def test_e4_empty_location_is_unreadable(cell1):
    # E4: 所在地が空なら unreadable（明示的な対象外と混同しない）
    p = read(html_page([card(cell1=cell1)], declared=1))
    assert (p.props, p.excluded, p.unreadable) == ([], 0, 1)
    assert len(p.card_keys) == 1


# ================================================================ E5 価格・URL・頁送り・件数

@pytest.mark.parametrize("shown,expected", [("480", 480), ("1,280", 1280)])
def test_e5_price_from_cell3(shown, expected):
    # E5: 価格は td.cell3（物件名の金額は使わない）
    assert one(price=shown, name="300万円値下げの家")["price_man"] == expected


def test_e5_no_price_in_cell3_is_unknown():
    # E5: td.cell3 に価格が無ければ、他の欄から拾わない
    r = one(price=None, name="300万円値下げの家")
    assert r["price_man"] is None
    assert r["verdict"] == "数値不明"


def test_e5_detail_url_is_kodate_detail_link():
    # E5: 詳細URLは a[href*="/kodate/detail-"]（先にある別のリンクは使わない）
    r = one(pre_link='<a href="/contact/?no=T0001">お問合せ</a>')
    assert r["url"] == HOST + "/kodate/detail-T0001/"


@pytest.mark.parametrize("shown,expected", [("39", 39), ("1,039", 1039), ("0", 0), (None, None)])
def test_e5_declared_count(shown, expected):
    # E5: 宣言件数は「N件中」。読めなければ None
    assert read(html_page(cards(1, 2), declared=shown)).declared == expected


def test_e5_next_link_and_pager():
    # E5・B: 次頁は li.pager-next a の実リンク。頁送りの有無と最大の頁番号
    p = read(html_page(cards(1, 30), declared=61, pager_html=pager(1, 3)))
    assert p.next_url == BASE + "?page=2"
    assert p.pager is True
    assert p.last_page == 3


def test_e5_no_pager():
    # E5・B: 頁送りが無ければ次頁なし
    p = read(html_page(cards(1, 2), declared=2))
    assert (p.next_url, p.pager, p.last_page) == (None, False, None)


# ================================================================ E6 既存アダプタは不変

def test_e6_parse_fudosoken_unchanged():
    # E6: 既存の parse_fudosoken の結果は不変（値は変更前コードの出力を固定）
    def fcard(no, kind, address, seg):
        return (
            '<div class="article-object">'
            f'<div class="cell1"><span class="bold">架空線</span> {address}</div>'
            '<div class="cell3"><span class="price num">480</span><span class="price">万円</span></div>'
            '<div class="cell5">3DK<br/>96.00㎡<br/>352.00㎡</div>'
            f'<div class="cell6">{kind}</div>'
            f'<a href="/{seg}/detail-{no}/">詳細</a></div>'
        )

    html = ("<html><body><p>4件中 1〜4件を表示</p>"
            + fcard("F1", "中古戸建", "函南町架空1", "kodate")
            + fcard("F2", "売地", "三島市架空2", "tochi")
            + fcard("F3", "新築戸建", "富士市架空3", "kodate")
            + fcard("F4", "新築戸建", "長泉町架空4", "kodate")
            + "</body></html>")
    out = watch.parse_fudosoken(html, HOST + "/sp-allbukken/", TOWNS, FILTERS, None)

    got = [{k: r[k] for k in ("url", "text", "key", "price_man", "area_sqm", "area_estimated",
                              "shubetsu", "location", "machi", "verdict")} for r in out]
    assert got == [
        {"url": HOST + "/kodate/detail-F1/", "text": "函南町架空1",
         "key": HOST + "/kodate/detail-F1/|函南町架空1", "price_man": 480, "area_sqm": 352.0,
         "area_estimated": False, "shubetsu": "中古戸建", "location": "函南町架空1",
         "machi": "函南町", "verdict": "適合"},
        {"url": HOST + "/tochi/detail-F2/", "text": "三島市架空2",
         "key": HOST + "/tochi/detail-F2/|三島市架空2", "price_man": 480, "area_sqm": 352.0,
         "area_estimated": False, "shubetsu": "更地", "location": "三島市架空2",
         "machi": "三島市", "verdict": "適合"},
        {"url": HOST + "/kodate/detail-F4/", "text": "長泉町架空4",
         "key": HOST + "/kodate/detail-F4/|長泉町架空4", "price_man": 480, "area_sqm": 352.0,
         "area_estimated": False, "shubetsu": "中古戸建", "location": "長泉町架空4",
         "machi": "長泉町", "verdict": "適合"},
    ]
    assert watch.get_adapter("fudosoken_shizuoka") not in (None, watch.get_adapter(SITE_ID))


# ================================================================ walk と組んだ時

class Resp:
    def __init__(self, status, text):
        self.status_code, self.text = status, text
        self.encoding = self.apparent_encoding = "utf-8"


class Site:
    """requests.Session の代役。robots.txt は 404（制限なし）。"""

    def __init__(self, pages=None):
        self.pages = dict(pages or {})   # URL → [(status, html), ...]（最後の値を繰り返す）
        self.calls = []

    def get(self, url, **kw):
        if url.endswith("/robots.txt"):
            return Resp(404, "")
        self.calls.append(url)
        queue = self.pages.get(url)
        if not queue:
            return Resp(404, "<html>Not Found</html>")
        return Resp(*(queue.pop(0) if len(queue) > 1 else queue[0]))


def url_of(n):
    return f"{BASE}?page={n}"


def ok(html):
    return [(200, html)]


@pytest.fixture(params=["walk直接", "登録アダプタ"])
def run(request, monkeypatch):
    """1頁目のHTMLと2頁目以降の代役を渡して一覧を最後まで読む。(戻り値を返す関数)。

    walk直接: E1 の値（上限10頁・1頁30件・宣言件数必須・根拠確認済み）で walk を呼ぶ。
    登録アダプタ: watch に登録された関数を通し、その登録値で walk される事を見る。
    """
    sleeps = []
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    monkeypatch.setattr(time, "sleep", sleeps.append)

    def go(first_html, pages=None):
        site = Site(pages)
        go.site, go.sleeps = site, sleeps
        if request.param == "walk直接":
            source = fetchstate.Source("kodate_result", cap=10, page_size=30,
                                       has_declared=True, verified=True)
            return fetchstate.walk(
                first_html, BASE, site, lambda h, u: read(h, url=u), source,
                fetch=watch.fetch, sleep=sleeps.append, time_left=lambda: True)
        fn = watch.get_adapter(SITE_ID)
        assert fn is not None, "kodate_result_ のアダプタが未登録"
        return fn(first_html, BASE, list(TOWNS), FILTERS, site)

    return go


def first_of_two(n=30, declared=39):
    return html_page(cards(1, n), declared=declared, pager_html=pager(1, 2))


def second_of_two(first=31, last=39, declared=39):
    return html_page(cards(first, last), declared=declared, pager_html=pager(2, 2))


def expect_incomplete(run, state, page, first_html, pages=None):
    with pytest.raises(fetchstate.Incomplete) as e:
        run(first_html, pages)
    assert (e.value.state, e.value.page) == (state, page), str(e.value)
    assert fetchstate.saves(e.value.state) is False
    return e.value


def test_walk_two_pages_done_and_last_page_stops(run):
    # E1・E5・B5/6: 2頁目まで取り、最終頁の自分を指す「次へ」は追わない
    out = run(first_of_two(), {url_of(2): ok(second_of_two())})
    assert (out.state, out.ending, out.pages) == (fetchstate.DONE, "end", 2)
    assert (len(out), out.raw, out.declared, out.excluded, out.unreadable) == (39, 39, 39, 0, 0)
    assert run.site.calls == [url_of(2)]


def test_walk_relative_next_link(run):
    # E5: 次頁の実リンクが相対でも2頁目を取れる
    first = html_page(cards(1, 30), declared=39, pager_html=pager(1, 2, root=PATH))
    second = html_page(cards(31, 39), declared=39, pager_html=pager(2, 2, root=PATH))
    out = run(first, {url_of(2): ok(second)})
    assert len(out) == 39
    assert run.site.calls == [url_of(2)]


def test_walk_single_page_without_pager(run):
    # B6: 1頁で宣言件数に届けば完了。余分な取得をしない
    out = run(html_page(cards(1, 5), declared=5))
    assert (out.state, out.pages, len(out)) == (fetchstate.DONE, 1, 5)
    assert run.site.calls == []


@pytest.mark.parametrize("status,tries", [(404, 1), (403, 1), (500, 2)])
def test_walk_second_page_http_error_is_partial(run, status, tries):
    # B1: 2頁目の失敗は部分。5xxだけ10秒後に1回取り直す。不完全な物件を返さない
    e = expect_incomplete(run, fetchstate.PARTIAL, 2, first_of_two(),
                          {url_of(2): [(status, "error")]})
    assert e.http == status
    assert run.site.calls == [url_of(2)] * tries
    assert run.sleeps.count(10) == tries - 1


def test_walk_second_page_recovers_after_retry(run):
    # B1: 500→200なら完了
    out = run(first_of_two(), {url_of(2): [(500, "error"), (200, second_of_two())]})
    assert (out.state, len(out)) == (fetchstate.DONE, 39)
    assert run.sleeps.count(10) == 1


@pytest.mark.parametrize("body", [
    html_page([], declared=39, pager_html=pager(2, 2)),
    "<html><head><title>ページが見つかりません</title></head><body>Not Found</body></html>",
], ids=["カード0枚", "エラーページ"])
def test_walk_second_page_without_cards_is_partial(run, body):
    # B2/3: 200のまま壊れた2頁目は部分
    expect_incomplete(run, fetchstate.PARTIAL, 2, first_of_two(), {url_of(2): ok(body)})


def test_walk_cap_at_ten_pages(run):
    # E1・B5: 11頁ある一覧は10頁で「上限・範囲制限」。11頁目は取らず、消滅にしない
    pages = {url_of(n): ok(html_page(cards(30 * n - 29, min(30 * n, 320)), declared=320,
                                     pager_html=pager(n, 11)))
             for n in range(2, 12)}
    out = run(html_page(cards(1, 30), declared=320, pager_html=pager(1, 11)), pages)
    assert (out.state, out.ending, out.pages) == (fetchstate.LIMITED, "cap", 10)
    assert (len(out), out.raw, out.declared) == (300, 300, 320)
    assert run.site.calls == [url_of(n) for n in range(2, 11)]
    assert fetchstate.saves(out.state) is True
    assert fetchstate.vanishes(out.state) is False


def test_walk_exactly_ten_pages_is_done(run):
    # E1・B5: ちょうど10頁で終わる一覧は完了（上限の境界）
    pages = {url_of(n): ok(html_page(cards(30 * n - 29, 30 * n), declared=300,
                                     pager_html=pager(n, 10)))
             for n in range(2, 11)}
    out = run(html_page(cards(1, 30), declared=300, pager_html=pager(1, 10)), pages)
    assert (out.state, out.ending, out.pages, len(out)) == (fetchstate.DONE, "end", 10, 300)


def test_walk_small_shortfall_on_last_page_is_done(run):
    # E1・B6: 1頁30件で宣言39の2頁を取り切れば、1件の差は残して完了
    out = run(first_of_two(), {url_of(2): ok(second_of_two(31, 38))})
    assert (out.state, len(out), out.declared, out.raw) == (fetchstate.LIMITED, 38, 39, 38)   # 契約M1


def test_walk_missing_whole_page_is_partial(run):
    # E1・B6: 宣言61は3頁必要。2頁で終われば部分
    expect_incomplete(run, fetchstate.PARTIAL, 2, first_of_two(declared=61),
                      {url_of(2): ok(second_of_two(31, 60, declared=61))})


def test_walk_repeated_cards_do_not_inflate(run):
    # B4/6: 2頁目が1頁目と同じ中身なら足さない。宣言に遠く届かないので部分
    repeat = html_page(cards(1, 30), declared=61, pager_html=pager(2, 2))
    expect_incomplete(run, fetchstate.PARTIAL, 2, first_of_two(declared=61), {url_of(2): ok(repeat)})


def test_walk_overlapping_card_counted_once(run):
    # B: 頁をまたいで重複した物件は1件（raw も重複を除く）
    second = html_page(cards(30, 38), declared=39, pager_html=pager(2, 2))
    out = run(first_of_two(), {url_of(2): ok(second)})
    assert (len(out), out.raw) == (38, 38)
    assert len({r["url"] for r in out}) == 38


def test_walk_page_numbers_without_next_link_is_partial(run):
    # B5: 2頁目があるはずなのに次のリンクが無ければ部分（件数が足りていても）
    first = html_page(cards(1, 30), declared=30, pager_html=pager(1, 2, next_li=False))
    expect_incomplete(run, fetchstate.PARTIAL, 1, first)
    assert run.site.calls == []


@pytest.mark.parametrize("first", [
    html_page(cards(1, 5)),
    html_page(cards(1, 30), declared=58),
], ids=["件数表示なし", "頁送りが消えた"])
def test_walk_first_page_without_evidence_is_failed(run, first):
    # E1・B6: 宣言件数が必ず出るサイト。終端の根拠が無い1頁目は失敗（保存しない）
    expect_incomplete(run, fetchstate.FAILED, 1, first)


@pytest.mark.parametrize("first", [
    html_page([], declared=39),
    html_page([]),
    "<html><body>Access Denied</body></html>",
], ids=["宣言ありカード0", "根拠なしの0件", "遮断頁"])
def test_walk_first_page_without_cards_is_failed(run, first):
    # B3・C1: 根拠の無いカード0枚は正常0にしない（失敗。遮断の検出 BotBlocked も可）
    with pytest.raises((fetchstate.Incomplete, watch.BotBlocked)) as e:
        run(first)
    if isinstance(e.value, fetchstate.Incomplete):
        assert (e.value.state, e.value.page) == (fetchstate.FAILED, 1), str(e.value)


def test_walk_declared_zero_is_zero(run):
    # E5・B3: 「0件中」でカード0枚は正常0
    out = run(html_page([], declared=0))
    assert (out.state, len(out)) == (fetchstate.ZERO, 0)


@pytest.mark.parametrize("kw", [{"kind": "新築売戸建住宅"}, {"address": "富士市架空1"}],
                         ids=["全部新築", "全部対象外"])
def test_walk_all_excluded_is_out_of_scope(run, kw):
    # E2/E4・B: 全カードが明示的な対象外なら「対象0件」
    out = run(html_page(cards(1, 3, **kw), declared=3))
    assert (out.state, len(out), out.excluded, out.unreadable, out.raw) == (
        fetchstate.OUT_OF_SCOPE, 0, 3, 0, 3)


def test_walk_unreadable_without_props_is_failed(run):
    # E4・B: 物件0件で所在地が読めないカードが1枚でもあれば失敗
    first = html_page([card(1, address="富士市架空1"), card(2, cell1="")], declared=2)
    with pytest.raises(fetchstate.Incomplete) as e:
        run(first)
    assert e.value.state == fetchstate.FAILED


def test_walk_counts_across_pages(run):
    # E2/E4・B・K1: 除外数と読めない数を頁をまたいで残し、読めないカードがあれば上限・範囲制限
    first = html_page(cards(1, 28) + [card(29, kind="新築売戸建住宅"), card(30, cell1="")],
                      declared=33, pager_html=pager(1, 2))
    second = html_page(cards(31, 32) + [card(33, address="富士市架空1")],
                       declared=33, pager_html=pager(2, 2))
    out = run(first, {url_of(2): ok(second)})
    assert (out.state, len(out), out.excluded, out.unreadable, out.raw) == (
        fetchstate.LIMITED, 30, 2, 1, 33)
