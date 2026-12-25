# -*- coding: utf-8 -*-
"""契約N（N1〜N5・N7）: 種別は決めた欄だけから判定し、地目は「地目」の欄だけから採る。

# @owns 空き家・中古戸建の種別の根拠と地目の根拠を、アダプタの入口から確かめる独立試験

正本: docs/tasks/20261225_r13_contract.md の N、設計 20261225_code_quality_design.md の QA6・QA9。
ページは合成（他社の実HTMLは入れない）。通信しない。
"""
import json

import pytest

import fetchstate as fs
import pacing
import synth_pages as sp
import watch


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    pacing._RESUME.clear()
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    monkeypatch.setattr(watch, "_MACHI_NAMES", watch._MACHI_NAMES)

    def no_fetch(url, session):
        raise AssertionError(f"取得しない試験が通信した: {url}")

    monkeypatch.setattr(watch, "fetch", no_fetch)
    yield
    pacing._RESUME.clear()


def parse(fn, html, base):
    return list(getattr(watch, fn)(html, base, [], sp.FILTERS, object()))


def only(props):
    assert len(props) == 1, props
    return props[0]


# ------------------------------------------------------------------ 合成カード
def tokai(title, body=""):
    """東海ヤジマ。掲載名は「【」の前。説明は掲載名の外。"""
    card = (f'<article class="hentry"><a href="https://tokaiyajima.com/fudo/1/">{title}</a> 【1】 価格 500万円 '
            f'坪単価 1万円 {body} 所在地:静岡県下田市白浜 交通:バス</article>')
    html = sp.doc(f'<div class="navigation"><div class="nav-next">1件</div></div>{card}')
    return only(parse("parse_tokaiyajima", html, "https://tokaiyajima.com/bukken/os2"))


FILLER = "〇富士山を望む高台で陽当たりと眺望がよく、静かに暮らせる環境です。駅や商業施設へは車での移動が便利です。"


def inakamo(kind, body=""):
    """いなかも。「☆ 市町 大字 種別 価格 説明」。説明は掲載名（先頭60字）より後ろに置く。"""
    tail = f" {FILLER} {body}" if body else ""
    html = sp.doc('<div class="serch-result">検索結果1件 1件を表示</div><div class="bukken-items">'
                  f'<a href="/detail/1">☆ 沼津市 西浦 {kind} 500万円{tail}</a></div>')
    return only(parse("parse_resort_bukken", html, "https://resort-bukken.com/izu"))


def mount(kind, body=""):
    """日本マウント。間取りの表記が無いカード（今は土地の扱い）。"""
    html = sp.doc(f'<div class="bukken-items"><a href="/detail/1"><span class="price">500万円</span> <span>{kind}</span> '
                  f'静岡県裾野市須山「南の別荘地」 {body}</a></div>')
    return only(parse("parse_resort_estate", html, "https://resort-estate.com/select/mode:shizuoka"))


def lifull(kind, body="", name="沼津市大岡"):
    """LIFULL売買。kind は URL の区分（kodate / tochi）。"""
    card = (f'<div class="mod-mergeBuilding--sale"><span class="bukkenName">{name}</span>'
            f'<table><tr><th>価格</th><td>1000万円</td></tr><tr><th>土地面積</th><td>200.00m²</td></tr></table>'
            f'<p>{body}</p><a href="/{kind}/b-1/">詳細</a></div>')
    base = f"https://www.homes.co.jp/{kind}/shizuoka/numazu-city/list/"
    return only(parse("parse_lifull", sp.doc(f'<p class="resultNum">1件</p>{card}'), base))


def suumo(path, title, extra=""):
    card = (f'<div class="property_unit"><h2 class="property_unit-title"><a href="/{path}/shizuoka/nc_1/">{title}</a></h2>'
            f'<div class="dottable-line"><dl><dt>販売価格</dt><dd>1000万円</dd></dl><dl><dt>土地面積</dt><dd>200m2</dd></dl>'
            f'<dl><dt>所在地</dt><dd>静岡県沼津市大岡</dd></dl>{extra}</div></div>')
    html = sp.doc(f'<div class="pagination_set-hit">1<span>件</span></div>{card}')
    return only(parse("parse_suumo", html, f"https://suumo.jp/{path}/shizuoka/sc_numazu/"))


# ------------------------------------------------------------------ N2 「現況 空家」は空き家の根拠にしない
# N2・QA6: 現況欄・説明の「空家」「空き家」は使わず、掲載区分（URL）の中古戸建のまま
@pytest.mark.parametrize("body", ["現況 空家", "現況：空き家"])
def test_lifull_vacant_now_stays_kodate(body):
    assert lifull("kodate", body)["shubetsu"] == "中古戸建"


# N2・QA6: SUUMOの現況欄も同じ
def test_suumo_vacant_now_stays_kodate():
    p = suumo("chukoikkodate", "庭の広い家", "<dl><dt>現況</dt><dd>空家</dd></dl>")
    assert p["shubetsu"] == "中古戸建"


# N2: 土地の区分では、古家の表記がある土地は古家付き土地（空き家にしない）
def test_land_with_old_house_and_vacant_note_stays_furuya_land():
    assert lifull("tochi", "古家あり 現況 空家")["shubetsu"] == "古家付き土地"


# N2・N4: 見出しを渡す収集先でも、掲載名の外の「空家」は使わない
def test_vacancy_in_description_is_not_used():
    assert tokai("高台の売地", "隣地は空家です")["shubetsu"] == "更地"
    assert inakamo("売地", "隣は空き家")["shubetsu"] == "更地"


# N2・QA6: 掲載名の「空家」「空き家」の直後が 解体・撤去・渡し・対策 なら根拠にしない（土地は土地のまま）
@pytest.mark.parametrize("title", ["売地 空家解体渡し", "売地（空き家撤去予定）", "売地 空家渡し", "空き家対策の相談ができる売地"])
def test_headline_vacancy_followed_by_removal_words(title):
    assert tokai(title)["shubetsu"] == "更地"


# N2（不変の分）: 掲載名が物件の種類として「空き家」「空家」なら空き家
@pytest.mark.parametrize("title", ["空き家の古民家", "海の近くの空家"])
def test_headline_naming_a_vacant_house(title):
    assert tokai(title)["shubetsu"] == "空き家"


# N2（不変の分）: 本文の「空き家バンク」は、どの収集先でも空き家
def test_akiya_bank_in_body_is_vacant_house():
    assert lifull("kodate", "空き家バンク登録物件")["shubetsu"] == "空き家"


# N2（全件不変）: takken_（空き家バンクの収集先）は本文の「空家」「空き家」で今までどおり空き家
@pytest.mark.parametrize("cat,body", [("中古売住宅", "現況 空家"), ("売土地", "敷地内に空き家あり")])
def test_takken_vacancy_bank_results_unchanged(monkeypatch, cat, body):
    made, real = [], watch._make_record

    def spy(*args, **kwargs):
        made.append(real(*args, **kwargs))
        return made[-1]

    monkeypatch.setattr(watch, "_make_record", spy)
    html = sp.doc(f'<ul><li class="item-block"><a href="/物件/1/">詳細</a><span class="cat">{cat}</span>'
                  f'<p class="title">静岡県沼津市大岡</p><p class="price">500万円</p><p>{body}</p></li></ul>')
    with pytest.raises(fs.Incomplete):   # takken は終端の根拠が未登録で失敗扱い（契約F2）。組んだ物件で確かめる
        parse("parse_takken", html, "https://akiya-bank.shizuoka.fudohsan.jp/list/")
    assert [p["shubetsu"] for p in made] == ["空き家"]


# ------------------------------------------------------------------ N3 中古住宅・中古別荘
# N3・QA6: 掲載名の「中古住宅」「中古別荘」は、土地面積の表記があっても中古戸建
@pytest.mark.parametrize("build,args", [
    (tokai, ("平屋建ての中古別荘",)), (tokai, ("富士を望む中古住宅",)),
    (mount, ("中古別荘", "土地面積 330㎡")), (mount, ("中古住宅", "土地面積 330㎡")),
], ids=["東海ヤジマ-中古別荘", "東海ヤジマ-中古住宅", "日本マウント-中古別荘", "日本マウント-中古住宅"])
def test_used_house_in_listing_is_chuko_kodate(build, args):
    assert build(*args)["shubetsu"] == "中古戸建"


# N3・N4（不変の分）: いなかもの種別欄の中古住宅・中古別荘は中古戸建のまま
@pytest.mark.parametrize("kind", ["中古住宅 3LDK", "中古別荘 2LDK"])
def test_inakamo_used_house_stays_chuko_kodate(kind):
    assert inakamo(kind, "土地面積 330㎡")["shubetsu"] == "中古戸建"


# N4: いなかもの本文全体の「中古住宅」による判定は、掲載名・種別欄の規則に置き換える
@pytest.mark.parametrize("kind,body", [("売地", "周りは中古住宅が並ぶ落ち着いた地域です"), ("中古住宅用地", "")],
                         ids=["説明文だけ", "直後が用地"])
def test_inakamo_body_word_no_longer_makes_a_house(kind, body):
    assert inakamo(kind, body)["shubetsu"] == "更地"


# N3・QA6: 直後が 向き・用地・建築・可・にも・として・跡、同じ見出しに 事業譲渡・営業中・宿泊施設・賃貸・貸家、
# 貸別荘・中古貸別荘は、家にしない
@pytest.mark.parametrize("title", [
    "中古住宅向きの売地", "中古別荘用地", "中古住宅建築に最適な売地", "中古別荘可の売地", "中古住宅にも使える売地",
    "中古別荘として使える売地", "中古住宅跡の売地",
    "中古住宅の事業譲渡", "中古別荘 営業中", "中古住宅を使った宿泊施設", "中古別荘 賃貸中", "中古住宅 貸家",
    "貸別荘建築向きの土地", "中古貸別荘の売地",
])
def test_used_house_word_that_is_not_a_property_type(title):
    assert tokai(title)["shubetsu"] == "更地"


# N3: 土地＋古家の表記は、中古住宅の語があっても古家付き土地のまま
def test_old_house_on_land_stays_furuya_land():
    assert tokai("古家付き土地（中古住宅あり）")["shubetsu"] == "古家付き土地"


# ------------------------------------------------------------------ N4 ほかの収集先は変えない
# N4・QA6: LIFULL・SUUMOはURLの区分のまま。見出しを渡さない収集先の土地は、掲載名の中古住宅で家にならない
def test_land_listings_of_other_sources_stay_land():
    assert lifull("tochi", name="沼津市の中古住宅")["shubetsu"] == "更地"
    assert suumo("tochi", "中古別荘の隣の区画")["shubetsu"] == "更地"


# N4: 賃貸の掲載は種別の規則を通らない
def test_rent_is_not_reclassified():
    p = watch._make_record("https://r.example/1", "中古住宅の貸家", 8, 80.0, False, "中古住宅 現況 空家", sp.FILTERS,
                           shubetsu_override="賃貸戸建")
    assert p["shubetsu"] == "賃貸戸建"


# ------------------------------------------------------------------ N1・N2・N3 契約が名前を決めた入口
# N1: shubetsu.classify_shubetsu の listed・headline・vacancy_source。戻り値は (種別, 根拠の文)
@pytest.mark.parametrize("text,hint,kwargs,expected", [
    ("現況 空家", "中古戸建", {}, "中古戸建"),
    ("現況 空家", "中古戸建", {"vacancy_source": True}, "空き家"),
    ("静岡県沼津市", "更地", {"listed": "空き家"}, "空き家"),
    ("静岡県沼津市", "中古戸建", {"headline": "空き家"}, "空き家"),
    ("静岡県沼津市 土地面積 300㎡", "更地", {"listed": "中古住宅"}, "中古戸建"),
    ("静岡県沼津市 土地面積 300㎡", "更地", {"listed": "中古別荘"}, "中古戸建"),
    ("静岡県沼津市 土地 古家付き", "更地", {"listed": "中古住宅"}, "古家付き土地"),
], ids=["現況は使わない", "空き家の収集先", "区分が空き家", "掲載名が空き家", "区分が中古住宅", "区分が中古別荘", "土地と古家"])
def test_classify_with_listing_fields(text, hint, kwargs, expected):
    import shubetsu

    kind, reason = shubetsu.classify_shubetsu(text, hint, **kwargs)
    assert kind == expected and reason


# ------------------------------------------------------------------ N5 地目
def record(flag_text, **kwargs):
    return watch._make_record("https://c.example/1", "土地", 500, 300.0, False, flag_text, sp.FILTERS, **kwargs)


# N5・QA9: ラベルの無い地名の字・語は地目にしない
@pytest.mark.parametrize("text", ["静岡県田方郡函南町", "函南町畑毛", "閑静な住宅地", "小田原市へ車で30分"])
def test_chimoku_is_not_picked_from_place_names(text):
    assert record(text)["chimoku"] == "—"


# N5・QA9（読み方は不変）: 「地目」のラベルの値は採る
@pytest.mark.parametrize("text,value", [("田方郡 地目：宅地", "宅地"), ("地目 田", "田"), ("地目:雑種地", "雑種地")])
def test_chimoku_from_label(text, value):
    assert record(text)["chimoku"] == value


# N5: アダプタが地目の欄として読んだ値（_make_record の chimoku）は、ラベルが本文に無くても採る
@pytest.mark.parametrize("value", ["畑", "山林"])
def test_chimoku_passed_by_adapter(value):
    assert record("静岡県田方郡函南町", chimoku=value)["chimoku"] == value


# N5（不変）: 山林売買.net の「地　目:」欄（ラベルに全角空白があり、本文の「地目」に当たらない）
def test_sanrin_net_chimoku_field_is_kept():
    html = sp.doc('<div class="floatleft"><a href="/forest_detail.php?id=1">詳細</a><dl><dt>所在地:</dt>'
                  '<dd>静岡県沼津市大岡</dd><dt>地　目:</dt><dd>山林</dd><dt>価格:</dt><dd>100万円</dd></dl></div>')
    assert only(parse("parse_sanrin_net", html, "https://sanrin.example/"))["chimoku"] == "山林"


# N5（不変）: 住和の「地目/用途地域」の列（見出し行は本文に入らない）
def test_juwa_chimoku_column_is_kept():
    html = sp.doc('<table class="station-table"><tr><td><a href="syousai/1.html">1</a></td>'
                  '<td><span class="yachin">500万円</span></td><td>御殿場市東田中</td><td>253.00㎡</td>'
                  '<td>畑 / 無指定</td><td>更地</td><td>詳細</td></tr></table>')
    assert only(parse("parse_juwa", html, "http://10wa.example/uri/"))["chimoku"] == "畑"


# ------------------------------------------------------------------ N7 保存済みの記録は書き直さない
# N7: --rebuild は保存した種別・地目をそのまま使い、保存を書き換えない
def test_saved_records_are_not_rewritten(monkeypatch, tmp_path):
    env = sp.setup_run(monkeypatch, tmp_path, [sp.site("lifull_chuko_t", "https://www.homes.co.jp/kodate/list/")])
    saved = {"url": "https://www.homes.co.jp/kodate/b-1/", "text": "沼津駅の家 現況 空家", "location": "沼津駅の家",
             "price_man": 1000, "area_sqm": 200.0, "verdict": "適合", "shubetsu": "空き家", "chimoku": "田",
             "first_seen": "2024-01-05", "last_seen": "2024-03-07"}
    path = env["snap"] / "lifull_chuko_t.json"
    path.write_text(json.dumps({"keys": {"k": saved}}, ensure_ascii=False), encoding="utf-8")
    before = path.read_bytes()
    watch.rebuild()
    p = only(env["rows"][0]["props"])
    assert (p["shubetsu"], p["chimoku"], p["location"]) == ("空き家", "田", "沼津駅の家")
    assert path.read_bytes() == before
