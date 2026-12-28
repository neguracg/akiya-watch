"""ワンストップ（熱海）の売買一覧の読み取り onestop の独立試験 O1〜O14（AW-20261228-HO10 単位2）。

# @owns ワンストップの一覧の読み取りが、件数の根拠なしに消滅を確定せず、物件を正しく読む事の確認

期待値の根拠は docs/tasks/20261228_ho10_parse_contract.md の単位2と「実物の構造」、「試験と実装の後に確定した事」だけ。
HTMLは構造だけを写した合成物（物件・住所・文章は架空、ドメインは example.test）。通信しない。
"""
import functools
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

import carryover
import fetchstate
import onestop
import watch

ROOT = Path(__file__).resolve().parent.parent
HOST = "https://onestop.example.test"
URL = HOST + "/sales/house?areas=atami"
KEYWORDS = ["熱海市", "清水町"]
FILTERS = {
    "price_max_man": 1000,
    "area_min_sqm": 330,
    "price_ceiling_by_type": {"中古戸建": 3000},
    "exclude_areas": [],
    "interest_keywords": [],
    "caution_keywords": [],
}


@functools.lru_cache(maxsize=None)
def _config():
    return yaml.safe_load((ROOT / "urls.yaml").read_text(encoding="utf-8"))


class NoSession:
    """session のどこに触っても失敗する（1頁だけを読み、session で通信しない）。"""

    def __getattr__(self, name):
        raise AssertionError(f"session を使おうとした: {name}")


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("試験から通信しようとした")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(watch, "fetch", refuse)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    monkeypatch.setattr(watch, "_MACHI_NAMES", watch._build_machi_names(_config()["filters"]))


# ---------------------------------------------------------------- 合成HTMLの部品
def href(i):
    return f"/sales/house/hs{i:06d}"


def detail_url(i):
    return HOST + href(i)


def yen(man="730"):
    return f"<span>{man}</span> <small>万円</small>"


def card(i=1, *, ident=None, kind="中古戸建", title=None, price=yen(), detail="土地 253.17㎡／建物 97.31㎡",
         address=None, badge="", image_inner="", comment="日当たりの良い架空の家です。"):
    """1枚のカード。写真のリンクと題名のリンクは同じ詳細URL（実物の形）。address="" は住所の欄なし。"""
    link = href(i if ident is None else ident)
    if address is None:
        address = f"静岡県熱海市架空町{i}"
    address_html = ("" if not address else
                    f'<p class="sales-card__address"><span>{address}</span></p>')
    return f"""
    <article class="sales-card">
      <a class="sales-card__image-link" href="{link}">{image_inner}<img src="/img/dummy{i}.jpg" alt=""></a>
      <div class="sales-card__body">
        <span class="sales-card__type-label">{kind}</span>{badge}
        <a class="sales-card__title-link" href="{link}">{title or f"架空の家 その{i}"}</a>
        <span class="sales-card__price-content">{price}</span>
        <p class="sales-card__detail-text">{detail}</p>
        <p class="sales-card__detail-text">4DK | 1987年築</p>
        {address_html}
        <p class="sales-card__comment">{comment}</p>
      </div>
    </article>"""


def cards(*ids, **kw):
    return [card(i, **kw) for i in ids]


def html_page(card_list, count="auto", *, title="売買物件一覧（架空）", head="", after=""):
    """count: "auto"＝枚数と同じ左の件数／(A, B)／None＝件数の文なし。"""
    if count == "auto":
        count = (len(card_list), 155)
    count_html = "" if count is None else f"<p>物件数：{count[0]}件／{count[1]}件</p>"
    return f"""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8"><title>{title}</title>{head}</head>
    <body>
    <header><nav><a href="/sales/house?areas=mishima">三島エリア</a><a href="/news">お知らせ（12件）</a>
    <a href="/member">会員限定</a></nav></header>
    <main>{count_html}{"".join(card_list)}{after}</main>
    <footer><a href="/about/site-policy">サイトポリシー</a></footer>
    </body></html>"""


def run(html, keywords=KEYWORDS):
    return onestop.parse_onestop(html, URL, None if keywords is None else list(keywords), FILTERS, NoSession())


def urls(out):
    return sorted(r["url"] for r in out)


def note(out):
    """行と備考に出る理由（watch が「上限・範囲制限」の行に出す文）。"""
    return out.shortfall or fetchstate.limited_reason(out.ending)


def assert_limited(out):
    assert out.state == fetchstate.LIMITED
    assert fetchstate.saves(out.state) and not fetchstate.vanishes(out.state)


def assert_failed(html, keywords=KEYWORDS):
    with pytest.raises(fetchstate.Incomplete) as e:
        run(html, keywords)
    assert e.value.state == fetchstate.FAILED, e.value


# ================================================================ O1
def test_o1_cards_are_read_with_every_field():
    # O1: 件数・所在地・市町・価格・土地面積・詳細URL（絶対URL）・種別が一致し、状態は「完了」
    out = run(html_page(cards(1, 2, 3)))
    assert out.state == fetchstate.DONE
    assert (len(out), out.raw, out.excluded, out.unreadable) == (3, 3, 0, 0)
    assert urls(out) == [detail_url(1), detail_url(2), detail_url(3)]
    for r in out:
        i = int(r["url"][-6:])
        assert r["location"] == f"静岡県熱海市架空町{i}"
        assert (r["machi"], r["price_man"], r["shubetsu"]) == ("熱海市", 730, "中古戸建")
        assert r["area_sqm"] == pytest.approx(253.17, abs=0.05)


def test_o1_read_returns_one_page():
    # O1・入口: read は fetchstate.Page を返す
    page = onestop.read(html_page(cards(1, 2)), URL, list(KEYWORDS), FILTERS)
    assert isinstance(page, fetchstate.Page)
    assert sorted(p["url"] for p in page.props) == [detail_url(1), detail_url(2)]


# ================================================================ O2
@pytest.mark.parametrize("detail,expected", [
    ("土地 253.17㎡", 253.17),
    ("土地 1,253.17㎡／建物 97.31㎡", 1253.17),
    ("建物 97.31㎡", None),
    ("土地 253.17㎡／建物 97.31㎡／車庫 12.00㎡", None),
    ("土地 100㎡／土地 200㎡／建物 80㎡", None),
    ("", None),
], ids=["land-only", "comma", "building-only", "three", "three-two-lands", "empty"])
def test_o2_land_area(detail, expected):
    # O2: 土地だけ→その値。建物だけ・㎡が3つ以上・空の欄は不明。桁区切りも読む。掲載は残す
    out = run(html_page([card(1, detail=detail)]))
    assert len(out) == 1
    if expected is None:
        assert out[0]["area_sqm"] is None
    else:
        assert out[0]["area_sqm"] == pytest.approx(expected, abs=0.05)


def test_o2_building_area_never_enters_even_if_written_first():
    # O2: 建物の値は入らない
    got = run(html_page([card(1, detail="建物 97.31㎡／土地 253.17㎡")]))[0]["area_sqm"]
    assert got is None or got == pytest.approx(253.17, abs=0.05)


# ================================================================ O3
def test_o3_leading_town_decides_and_every_card_is_accounted_for():
    # O3: 住所の先頭の市町で決める。住所なし・市町が読めない物は「読めない」。枚数＝物件＋対象外＋読めない
    html = html_page([
        card(1, address="静岡県熱海市架空町1"),
        card(2, address="静岡県駿東郡清水町伏見2"),
        card(3, address="静岡県伊東市清水町3"),
        card(4, address="神奈川県足柄下郡湯河原町架空4"),
        card(5, address="神奈川県横浜市西区清水町5"),
        card(6, address=""),
        card(7, address="詳細はお問い合わせください"),
    ])
    out = run(html)
    assert urls(out) == [detail_url(1), detail_url(2)]
    assert (out.raw, out.excluded, out.unreadable) == (7, 3, 2)
    assert_limited(out)


def test_o3_out_of_town_cards_alone_do_not_block_completion():
    # O3: 対象外は「読めない」ではないので「完了」
    out = run(html_page([card(1), card(2, address="静岡県伊東市清水町2")]))
    assert (out.state, len(out), out.excluded, out.unreadable) == (fetchstate.DONE, 1, 1, 0)


def test_o3_keywords_match_the_leading_town_exactly():
    # 確定（O3の filter_keywords は先頭の市町と完全一致）: 短縮形「熱海」は熱海市に当たらない
    out = run(html_page([card(1), card(2, address="静岡県駿東郡清水町伏見2")]), ["熱海", "清水町"])
    assert urls(out) == [detail_url(2)]
    assert (out.excluded, out.unreadable) == (1, 0)


# ================================================================ O4
@pytest.mark.parametrize("count,n", [
    ((5, 155), 3),
    (None, 3),
    ((5, 3), 5),
    ((3, 2), 3),
], ids=["a-over-cards", "no-count", "a-over-b", "a-over-b-equal-cards"])
def test_o4_count_that_does_not_support_the_list_is_a_failure(count, n):
    # O4: A＞枚数・件数の文が無い・A＞B は失敗
    assert_failed(html_page(cards(*range(1, n + 1)), count))


def test_o4_fewer_than_cards_keeps_what_was_read_and_does_not_confirm_removal():
    # O4: A＜枚数は「上限・範囲制限」。備考で件数の食い違いと分かる
    out = run(html_page(cards(1, 2, 3), (2, 155)))
    assert urls(out) == [detail_url(1), detail_url(2), detail_url(3)]
    assert_limited(out)
    assert "件" in note(out) and note(out) != fetchstate.limited_reason("cap")


# ================================================================ O5
PAGING = {
    "link-rel-next": dict(head='<link rel="next" href="/sales/house?areas=atami&amp;page=2">'),
    "a-rel-next": dict(after='<a rel="next" href="/sales/house?areas=atami&amp;page=2">次へ</a>'),
    "next-link": dict(after='<nav class="pagination"><a href="/sales/house?areas=atami&amp;page=2">次へ</a></nav>'),
    "numbered": dict(after='<ul class="pagination"><li><span>1</span></li>'
                           '<li><a href="/sales/house?areas=atami&amp;page=2">2</a></li></ul>'),
}


@pytest.mark.parametrize("kind", list(PAGING))
def test_o5_paging_blocks_removal(kind):
    # O5: link[rel=next] か頁送りの実リンクがあれば「上限・範囲制限」。続きは取りに行かない
    out = run(html_page(cards(1, 2, 3), **PAGING[kind]))
    assert urls(out) == [detail_url(1), detail_url(2), detail_url(3)]
    assert_limited(out)
    assert re.search("頁|ページ|続き", note(out))


@pytest.mark.parametrize("kind", list(PAGING))
def test_o4_o5_paging_wins_over_more_declared_than_cards(kind):
    # 確定（O4とO5が重なる形はO5）: A＞枚数でも「上限・範囲制限」。読めた物は残し、消滅は確定しない
    out = run(html_page(cards(1, 2, 3), (6, 155), **PAGING[kind]))
    assert urls(out) == [detail_url(1), detail_url(2), detail_url(3)]
    assert_limited(out)


# ================================================================ O6
NO_EVIDENCE = {
    "empty-string": "",
    "empty-body": "<html><head></head><body></body></html>",
    "not-found-with-zero": html_page([], (0, 155), title="ページが見つかりません"),
    "not-found": html_page([], None, title="404 Not Found"),
    "blocked-200": "<html><head><title>アクセス制限</title></head><body>"
                   "アクセスが集中しています。しばらくしてからお試しください。</body></html>",
    "zero-of-zero": html_page([], (0, 0)),
    "declared-but-no-card": html_page([], (3, 155)),
    "large-without-count": html_page([], None, after="<p>架空の案内文です。</p>" * 1500),
}


@pytest.mark.parametrize("kind", list(NO_EVIDENCE))
def test_o6_no_card_without_evidence_of_zero_is_a_failure(kind):
    # O6: 空・見つかりません・遮断・0件／0件・A≧1でカード0枚は失敗
    assert_failed(NO_EVIDENCE[kind])


# ================================================================ O7・O8
def _order(sites):
    """巡回の並べ替えの後の、行の固定の順（本番と同じ2段）。"""
    sites = watch._disperse_by_domain([dict(s) for s in sites])
    return [r["id"] for r in carryover._fixed_order([{"id": s["id"]} for s in sites], sites)]


@pytest.mark.parametrize("at", ["head", "tail"])
def test_o7_adding_a_onestop_site_keeps_the_order_of_existing_rows(at):
    # O7: 仮の onestop_atami を足しても、既存どうしの行の順が変わらない
    before = [s for s in _config()["sites"] if s["id"] != "onestop_atami"]
    new = {"id": "onestop_atami", "name": "仮", "url": "https://www.one-s-top.co.jp/sales/house?areas=atami"}
    after = _order([new, *before] if at == "head" else [*before, new])
    assert after.count("onestop_atami") == 1
    assert [i for i in after if i != "onestop_atami"] == _order(before)


def test_o8_onestop_prefix_uses_parse_onestop():
    # O8: onestop_ は parse_onestop
    for sid in ("onestop_atami", "onestop_x"):
        assert watch.get_adapter(sid) is onestop.parse_onestop


# 変更前（577cf6d3）の urls.yaml の全 id と割り当て
BEFORE = {
    "parse_suumo": """
        suumo_izunokuni suumo_mishima suumo_numazu suumo_susono suumo_suntogun suumo_tagatagun
        suumo_chuko_izunokuni suumo_chuko_mishima suumo_chuko_numazu suumo_chuko_susono
        suumo_chuko_suntogun suumo_chuko_tagatagun suumo_chuko_atami suumo_chuko_izu suumo_camp_izu
        suumo_camp_atami suumo_camp_ito suumo_camp_gotemba suumo_camp_shimoda suumo_camp_fuji
        suumo_camp_kamogun suumo_camp_oyama suumo_camp_fujinomiya suumo_camp_shizuokashishimizu
        suumo_camp_shizuokashiaoi suumo_camp_yaizu suumo_camp_fujieda suumo_camp_odawara
        suumo_camp_minamiashigara suumo_camp_hadano suumo_camp_ashigarakamigun
        suumo_camp_ashigarashimogun suumo_camp_fujiyoshida suumo_camp_minamitsurugun
        suumo_camp_minamikomagun
    """,
    "parse_lifull": """
        lifull_izunokuni lifull_mishima lifull_numazu lifull_kannami lifull_shimizu lifull_nagaizumi
        lifull_susono lifull_chuko_izunokuni lifull_chuko_mishima lifull_chuko_numazu
        lifull_chuko_kannami lifull_chuko_shimizu lifull_chuko_nagaizumi lifull_chuko_susono
        lifull_chuko_atami lifull_chuko_izu
    """,
    "parse_takken": """
        takken_kannami takken_izunokuni takken_mishima takken_numazu takken_shimizu takken_nagaizumi
        takken_susono takken_gotemba takken_oyama
    """,
    None: """
        lifull_akiyabank akiyaathome_shizuoka mishima_chuko nagaizumi_bank bit_numazu ksi nta_koubai
        kenyuchi_uriharai kenyuchi_senchaku mof_tokai_kanzai
    """,
    "parse_jmty": """
        jmty_land jmty_land_camp jmty_land_gotemba
    """,
    "parse_ieichiba": """
        ieichiba_shizuoka ieichiba_sanrin ieichiba_shizuoka_camp
    """,
    "parse_mano": """
        mano_shizuoka
    """,
    "parse_fudosoken": """
        fudosoken_shizuoka
    """,
    "parse_snjhkk": """
        snjhkk_kannami snjhkk_izunokuni snjhkk_mishima snjhkk_numazu snjhkk_shimizu snjhkk_nagaizumi
    """,
    "parse_u2": """
        u2_land
    """,
    "parse_yamaichiba": """
        yamaichiba_shizuoka
    """,
    "parse_sanrinbank": """
        sanrinbank_zenkoku
    """,
    "parse_resort_estate": """
        resort_estate_shizuoka resort_estate_yamanashi
    """,
    "parse_izuhighland": """
        izuhighland_yochi
    """,
    "parse_tokaiyajima": """
        tokaiyajima_izu
    """,
    "parse_resort_bukken": """
        resortbukken_izu resortbukken_fuji resortbukken_kawaguchiko
    """,
    "parse_sanrin_net": """
        sanrin_net_zenkoku
    """,
    "parse_furusato": """
        furusato_shizuoka
    """,
    "parse_shinrin": """
        shinrin_tokai
    """,
    "parse_ez": """
        ez_fujisan ez_land
    """,
    "parse_sumaimy_land": """
        sumaimy_land_gotemba sumaimy_land_kannami sumaimy_land_izu sumaimy_land_fujinomiya
        sumaimy_land_susono sumaimy_land_izunokuni sumaimy_land_oyama sumaimy_land_atami
        sumaimy_land_fuji
    """,
    "parse_sest": """
        sest_fujinomiyashi sest_susonoshi sest_gotenbashi sest_tagatagun sest_izushi sest_izunokunishi
        sest_fujishi sest_shuntogun_oyamacho
    """,
    "parse_foreste": """
        foreste_zenkoku
    """,
    "parse_asagiri": """
        asagiri_betusou
    """,
    "parse_tokyu_resort": """
        tokyu_resort_yamanakako_kawaguchiko
    """,
    "parse_kankocho_ksi": """
        kankocho_ksi_zenkoku
    """,
    "parse_takane": """
        takane_gotemba_sanrin takane_gotemba_tochi takane_oyama_tochi
    """,
    "parse_juwa": """
        juwa_gotemba_tochi juwa_oyama_tochi
    """,
    "parse_housedo": """
        housedo_gotemba
    """,
    "parse_athouse": """
        athouse_land_gotemba athouse_land_oyama
    """,
    "parse_suumo_rent": """
        suumo_rent_tagatagun suumo_rent_izunokuni suumo_rent_mishima suumo_rent_numazu suumo_rent_atami
        suumo_rent_susono suumo_rent_izu suumo_rent_suntogun
    """,
    "parse_chintai_net": """
        chintai_net_izunokuni
    """,
    "parse_eheya": """
        eheya_kannami eheya_mishima
    """,
    "parse_lifull_rent": """
        lifull_rent_kannami lifull_rent_izunokuni lifull_rent_atami lifull_rent_izu lifull_rent_mishima
    """,
    "parse_kodate_result": """
        kodate_result_ozaki_atami kodate_result_room_izunokuni kodate_result_room_mishima
        kodate_result_room_shimizu kodate_result_nirafu_izunokuni kodate_result_coconest_susono
        kodate_result_very_susono kodate_result_kubota_susono kodate_result_fstyle_mishima
        kodate_result_homepartners_shimizu kodate_result_sanyo_shizuoka kodate_result_asunarokan_mishima
        kodate_result_turukame_shizuoka
    """,
}


def _name(sid):
    fn = watch.get_adapter(sid)
    return None if fn is None else fn.__name__


def test_o8_every_existing_id_keeps_its_adapter():
    # O8: 既存の全 id の割り当てが1件も変わらない（後で足した id はここでは見ない）
    expected = {sid: name for name, ids in BEFORE.items() for sid in ids.split()}
    assert len(expected) == 157
    present = {s["id"] for s in _config()["sites"]} & set(expected)
    assert {sid: _name(sid) for sid in present} == {sid: expected[sid] for sid in present}


@pytest.mark.parametrize("sid,name", [
    ("suumo_rent_x", "parse_suumo_rent"), ("suumo_x", "parse_suumo"), ("takken_x", "parse_takken"),
    ("sumaimy_land_x", "parse_sumaimy_land"), ("sumaimy_x", "parse_sumaimy_rent"),
    ("lifull_rent_x", "parse_lifull_rent"), ("kodate_result_x", "parse_kodate_result"),
    ("lifull_x", "parse_lifull"), ("lifull_akiyabank", None), ("ieichiba_x", "parse_ieichiba"),
    ("mano_x", "parse_mano"), ("fudosoken_x", "parse_fudosoken"), ("izu_sougou_x", "parse_izu_sougou"),
    ("snjhkk_x", "parse_snjhkk"), ("u2_x", "parse_u2"), ("yamaichiba_x", "parse_yamaichiba"),
    ("sanrinbank_x", "parse_sanrinbank"), ("resort_estate_x", "parse_resort_estate"),
    ("izuhighland_x", "parse_izuhighland"), ("tokaiyajima_x", "parse_tokaiyajima"),
    ("resortbukken_x", "parse_resort_bukken"), ("sanrin_net_x", "parse_sanrin_net"),
    ("furusato_x", "parse_furusato"), ("shinrin_x", "parse_shinrin"), ("ez_x", "parse_ez"),
    ("sest_x", "parse_sest"), ("kankocho_ksi_x", "parse_kankocho_ksi"), ("foreste_x", "parse_foreste"),
    ("asagiri_x", "parse_asagiri"), ("tokyu_resort_x", "parse_tokyu_resort"), ("takane_x", "parse_takane"),
    ("juwa_x", "parse_juwa"), ("housedo_x", "parse_housedo"), ("athouse_x", "parse_athouse"),
    ("akiya_athome_rent_x", "parse_akiya_athome_rent"), ("chintai_net_x", "parse_chintai_net"),
    ("eheya_x", "parse_eheya"), ("jmty_x", "parse_jmty"), ("sjkk_x", "parse_sjkk"),
    ("vhouse_x", "parse_vhouse"), ("unknown_x", None),
])
def test_o8_every_existing_prefix_keeps_its_adapter(sid, name):
    # O8: 収集先が今無い接頭辞も割り当てが変わらない
    assert _name(sid) == name


# ================================================================ O9
def test_o9_declared_zero_is_a_normal_zero():
    # O9: 「0件／155件」・カード0枚・エラーの題名なしは「正常0」
    out = run(html_page([], (0, 155)))
    assert (out.state, len(out)) == (fetchstate.ZERO, 0)


@pytest.mark.parametrize("kind", list(PAGING))
def test_o9_declared_zero_with_paging_is_a_failure(kind):
    # 確定（O9は頁送りの無い時だけ）: 「0件／155件」でもカード0枚で頁送りがあれば失敗
    assert_failed(html_page([], (0, 155), **PAGING[kind]))


# ================================================================ O10
def test_o10_two_cards_with_the_same_detail_url_block_removal():
    # O10: 別々のカードが同じ詳細URL → 読めた物は残し、消滅は確定しない。備考で重複と分かる
    out = run(html_page([card(1), card(2), card(3, ident=2)]))
    assert sorted(set(urls(out))) == [detail_url(1), detail_url(2)]
    assert_limited(out)
    assert re.search("重複|同じ", note(out))


def test_o10_duplicate_with_an_out_of_town_card_also_blocks_removal():
    # O10: 片方が対象外のカードでも同じ
    out = run(html_page([card(1), card(2), card(3, ident=2, address="静岡県伊東市架空3")]))
    assert urls(out) == [detail_url(1), detail_url(2)]
    assert_limited(out)


def test_o4_o5_o10_each_limited_reason_is_told_apart():
    # 受入の後の段: 理由は備考で実際の理由（件数より多い・重複・頁送り）が分かる（文言は問わない）
    over = note(run(html_page(cards(1, 2, 3), (2, 155))))
    duplicate = note(run(html_page([card(1), card(2), card(3, ident=2)])))
    paging = note(run(html_page(cards(1, 2, 3), **PAGING["numbered"])))
    assert len({over, duplicate, paging}) == 3


# ================================================================ O11
LABELS = ["成約済", "ご成約済み", "売約済", "会員限定", "非公開",
          "成約御礼", "会員様限定", "非公開物件", "SOLD", "SOLD OUT", "【成約済】", "【SOLD OUT】"]
PLACES = {
    "badge": lambda w: dict(badge=f'<span class="sales-card__badge">{w}</span>'),
    "block-with-newlines": lambda w: dict(badge=f'<div class="status">\n  <p>\n    {w}\n  </p>\n</div>'),
    "on-photo": lambda w: dict(image_inner=f'<span class="overlay">{w}</span>'),
    "type-label": lambda w: dict(kind=w),
}


@pytest.mark.parametrize("place", list(PLACES))
@pytest.mark.parametrize("label", LABELS)
def test_o11_closed_display_makes_the_card_unreadable(label, place):
    # O11: 成約・売約・会員限定・非公開だけが書かれた部品のあるカードは「読めない」。消滅を確定しない
    out = run(html_page([card(1), card(2), card(3, **PLACES[place](label))]))
    assert urls(out) == [detail_url(1), detail_url(2)]
    assert (out.unreadable, out.excluded) == (1, 0)
    assert_limited(out)


def test_o11_words_inside_titles_and_descriptions_do_not_drop_cards():
    # O11: 題名や説明の文の中の語では落とさない。「商談中」は残す
    out = run(html_page([
        card(1, title="ご成約特典あり　架空の家"),
        card(2, comment="近隣の成約事例が多数あります。"),
        card(3, title="会員限定の特典がある架空の家", comment="非公開物件も多数ご紹介します。"),
        card(4, badge='<span class="sales-card__badge">商談中</span>'),
    ]))
    assert urls(out) == [detail_url(i) for i in (1, 2, 3, 4)]
    assert (out.state, out.unreadable) == (fetchstate.DONE, 0)


def test_o11_sold_inside_a_title_does_not_drop_the_card():
    # O11: 題名の文の中の「SOLD」では落とさない
    out = run(html_page([card(1, title="SOLD表記の多い地区の架空の家"),
                         card(2, title="【SOLD OUT続出の地区】架空の家")]))
    assert urls(out) == [detail_url(1), detail_url(2)]
    assert (out.state, out.unreadable) == (fetchstate.DONE, 0)


# ================================================================ O12
@pytest.mark.parametrize("price,expected", [
    (yen("730"), 730),
    (yen("1,280"), 1280),
    (yen("1億2,000"), 12000),
    (yen("730〜830"), None),
    (yen("730万円～830"), None),
    (yen("730") + " " + yen("770"), None),
    ("<span>要相談</span>", None),
    ("<span></span> <small>万円</small>", None),
    ("", None),
], ids=["plain", "comma", "oku", "range", "range-two-units", "two-amounts", "ask", "blank", "empty"])
def test_o12_price_is_read_only_when_there_is_one_amount(price, expected):
    # O12: 金額が1つの時だけ読む。範囲・複数・要相談・空は None で掲載は残す
    out = run(html_page([card(1, price=price)]))
    assert urls(out) == [detail_url(1)]
    assert out[0]["price_man"] == expected
    assert out.state == fetchstate.DONE


def as_shown(text):
    """金額の表記を実物の形（数の span と単位の small）に分ける。"""
    unit = "万円" if text.endswith("万円") else "円"
    return f"<span>{text[:-len(unit)]}</span> <small>{unit}</small>"


@pytest.mark.parametrize("text", [
    "9,800万円-1億円", "480万円-1億円", "1億-2億円", "480-580万円",
    "9,800万円 - 1億円", "480－580万円", "1億~2億円",
])
def test_o12_a_range_is_none_however_it_is_written(text):
    # 確定（O12の範囲は書き方によらず None）。掲載は残す
    out = run(html_page([card(1, price=as_shown(text))]))
    assert urls(out) == [detail_url(1)]
    assert out[0]["price_man"] is None
    assert out.state == fetchstate.DONE


@pytest.mark.parametrize("text,expected", [("1億2,000万円", 12000), ("1億円", 10000)])
def test_o12_an_oku_amount_is_one_amount(text, expected):
    # 確定（O12）: 億を含む1つの金額は値を読む
    out = run(html_page([card(1, price=as_shown(text))]))
    assert out[0]["price_man"] == expected


# ================================================================ O13
def test_o13_new_builds_are_out_of_scope():
    # O13: 種別が「新築」で始まれば対象外
    out = run(html_page([card(1), card(2, kind="新築"), card(3, kind="新築戸建"), card(4, kind="新築一戸建て")]))
    assert urls(out) == [detail_url(1)]
    assert (out.state, out.excluded, out.unreadable) == (fetchstate.DONE, 3, 0)


def test_o13_unknown_kinds_are_kept_and_counted_in_the_log(caplog):
    # O13: 「中古戸建」以外の知らない種別は残し、件数をログに出す
    kinds = ["土地", "中古マンション", "その他", "店舗", "別荘", "倉庫", "収益物件"]
    html = html_page([card(1)] + [card(i, kind=k) for i, k in enumerate(kinds, start=2)])
    with caplog.at_level(logging.INFO):
        out = run(html)
    assert (len(out), out.excluded, out.unreadable) == (8, 0, 0)
    messages = [r.getMessage() for r in caplog.records]
    assert any("種別" in m and re.search(r"(?<!\d)7(?!\d)", m) for m in messages), messages


# ================================================================ O14
@pytest.mark.parametrize("keywords", [[], None], ids=["empty", "none"])
def test_o14_without_keywords_is_a_failure(keywords):
    # O14: filter_keywords が無ければ失敗（全件対象外にして保存分を消さない）
    assert_failed(html_page(cards(1, 2)), keywords)
    assert_failed(html_page([], (0, 155)), keywords)


# ================================================================ 保存と消滅までの一貫（O1・O4・O5・O11）
_FAKE = """
import socket, requests


class _Response:
    def __init__(self, status, text):
        self.status_code, self.text, self.headers = status, text, {{}}
        self.encoding = self.apparent_encoding = "utf-8"


def _request(self, method, url, *args, **kwargs):
    if url.endswith("/robots.txt"):
        return _Response(404, "")
    return _Response(200, open(r"{page}", encoding="utf-8").read())


def _refuse(*args, **kwargs):
    raise AssertionError("network")


requests.sessions.Session.request = _request
socket.socket.connect = _refuse
"""


def test_saved_listings_survive_until_a_complete_list_drops_them(tmp_path):
    # 守る物: 根拠の無い一覧では保存分を消滅にしない。正常な次の一覧では消滅を確定する（本体を実際に起動）
    for module in ROOT.glob("*.py"):
        shutil.copy(module, tmp_path / module.name)
    page = tmp_path / "page.html"
    site = {"id": "onestop_t", "name": "試験", "url": URL, "tab": "home", "status": "verified",
            "filter_keywords": ["熱海市"]}
    (tmp_path / "urls.yaml").write_text(
        yaml.safe_dump({"filters": _config()["filters"], "sites": [site]}, allow_unicode=True), encoding="utf-8")
    (tmp_path / "sitecustomize.py").write_text(_FAKE.format(page=page), encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(tmp_path), "PYTHONUTF8": "1"}

    def crawl(html):
        page.write_text(html, encoding="utf-8")
        done = subprocess.run([sys.executable, "watch.py"], cwd=tmp_path, env=env, capture_output=True,
                              encoding="utf-8", errors="replace", timeout=120)
        saved = json.loads((tmp_path / "data" / "snapshots" / "onestop_t.json").read_text(encoding="utf-8"))
        gone = tmp_path / "data" / "archive" / "onestop_t.json"
        removed = json.loads(gone.read_text(encoding="utf-8")) if gone.exists() else {}
        return (sorted(v["url"] for v in saved["keys"].values()),
                sorted(v["url"] for v in saved.get("unseen", {}).values()),
                sorted(v["url"] for v in removed.values()), done)

    one, two, three = detail_url(1), detail_url(2), detail_url(3)
    keys, unseen, removed, done = crawl(html_page(cards(1, 2, 3)))
    assert (keys, unseen, removed) == ([one, two, three], [], []), done.stderr[-2000:]
    closed = card(3, badge='<span class="sales-card__badge">成約済</span>')
    keys, unseen, removed, done = crawl(html_page(cards(1, 2) + [closed]))
    assert (keys, unseen, removed) == ([one, two], [three], []), done.stderr[-2000:]
    keys, unseen, removed, done = crawl(html_page(cards(1, 2), (5, 155)))          # 失敗
    assert (keys, unseen, removed) == ([one, two], [three], []), done.stderr[-2000:]
    keys, unseen, removed, done = crawl(html_page(cards(1, 2), **PAGING["numbered"]))   # 頁送りあり
    assert (keys, unseen, removed) == ([one, two], [three], []), done.stderr[-2000:]
    keys, unseen, removed, done = crawl(html_page(cards(1, 2)))                    # 正常な一覧
    assert (keys, unseen, removed) == ([one, two], [], [three]), done.stderr[-2000:]
