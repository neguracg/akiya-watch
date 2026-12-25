# -*- coding: utf-8 -*-
"""契約N6・N8・N9・O8: 固定試験（59a5315e）で足りなかった所と、後の裁定の分。

# @owns 会員限定カード・除外語の追加・種別欠け・archive の aliases・LIFULL土地の表の独立試験

正本: docs/tasks/20261225_r13_contract.md の N6・N8・N9・O8。合成ページ。通信しない。
"""
import json
from datetime import date

import pytest

import history
import pacing
import synth_pages as sp
import watch
from test_listing_identity import A, B, OLD, X, Site


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    pacing._RESUME.clear()
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    monkeypatch.setattr(watch, "_MACHI_NAMES", watch._MACHI_NAMES)
    monkeypatch.setattr(watch, "robots_allowed", lambda url, session: True)
    monkeypatch.setattr(watch, "fetch", lambda url, s: pytest.fail(f"通信した: {url}"))
    yield
    pacing._RESUME.clear()


def only(props):
    (p,) = list(props)
    return p


# ------------------------------------------------------------------ N8-1・N9-1 日本マウントの見出し
def mount(inner):
    html = sp.doc(f'<div class="bukken-items"><a href="/detail/1"><span class="number">物件No.5510</span>{inner}</a></div>')
    base = "https://resort-estate.com/select/mode:shizuoka"
    return only(watch.parse_resort_estate(html, base, [], sp.FILTERS, object()))


def with_h3(head, desc=""):
    return mount(f'<h3>{head} <span class="price">500万円</span></h3><p>{desc}</p>')


LAND = "静岡県裾野市須山「南の別荘地」"
MEMBER = "こちらの物件は、現在会員様のみ詳細をご覧いただけます。"


# N8-1: 見出しは h3（価格を除く）。説明文は見出しに入れない。間取りがあれば中古戸建は残す
@pytest.mark.parametrize("head,desc,expected", [
    (f"{LAND} 中古別荘", "", "中古戸建"),
    (LAND, "近くに中古住宅があります", "更地"),
    (f"{LAND} 3LDK", "", "中古戸建"),
], ids=["h3の中古別荘", "説明文だけの中古住宅", "間取り"])
def test_mount_heading_is_h3(head, desc, expected):
    assert with_h3(head, desc)["shubetsu"] == expected


# N8-1: h3 の無い会員限定カードは「こちらの物件は」の前までが見出し
@pytest.mark.parametrize("head,rest,expected", [
    ("田方郡函南町 平井 中古別荘", "", "中古戸建"),
    ("田方郡函南町 平井 売地", "周りは中古住宅が並びます。", "更地"),
], ids=["見出しに中古別荘", "説明文の中古住宅"])
def test_mount_member_card_without_h3(head, rest, expected):
    assert mount(f"<p>{head} {MEMBER}{rest}</p>")["shubetsu"] == expected


# N9-1: h3 があれば、説明文に「現在会員様」があっても必ず h3 が見出し
@pytest.mark.parametrize("desc", [f"近くに中古住宅があります。{MEMBER}", "周辺の中古住宅の情報は現在会員様に公開しています"],
                         ids=["こちらの物件は、あり", "こちらの物件は、なし"])
def test_mount_h3_wins_over_member_wording(desc):
    assert with_h3(LAND, desc)["shubetsu"] == "更地"


# ------------------------------------------------------------------ N8-2 いなかもの「戸建て」
FILLER = "〇富士山を望む高台で陽当たりと眺望がよく、静かに暮らせる環境です。駅や商業施設へは車での移動が便利です。"


def inakamo(kind, body=""):
    tail = f" {FILLER} {body}" if body else ""
    html = sp.doc('<div class="serch-result">検索結果1件 1件を表示</div><div class="bukken-items">'
                  f'<a href="/detail/1">☆ 沼津市 西浦 {kind} 500万円{tail}</a></div>')
    return only(watch.parse_resort_bukken(html, "https://resort-bukken.com/izu", [], sp.FILTERS, object()))


# N8-2: 「戸建て」は見出しの種別の位置にある時だけ根拠
@pytest.mark.parametrize("kind,body,expected", [
    ("戸建て", "", "中古戸建"),
    ("売地", "周りは戸建てが並ぶ落ち着いた地域です", "更地"),
], ids=["種別の位置", "説明文だけ"])
def test_inakamo_kodate_word(kind, body, expected):
    assert inakamo(kind, body)["shubetsu"] == expected


# ------------------------------------------------------------------ N8-4 空家バンク
# N8-4: 本文の「空家バンク」は「空き家バンク」と同じ
def test_akiya_bank_written_without_ki():
    card = ('<div class="mod-mergeBuilding--sale"><span class="bukkenName">沼津市大岡</span><p>空家バンク登録物件</p>'
            '<a href="/kodate/b-1/">詳細</a></div>')
    out = watch.parse_lifull(sp.doc(f'<p class="resultNum">1件</p>{card}'),
                             "https://www.homes.co.jp/kodate/shizuoka/numazu-city/list/", [], sp.FILTERS, object())
    assert only(out)["shubetsu"] == "空き家"


# ------------------------------------------------------------------ N9-2 中古住宅・中古別荘を根拠にしない形
# N9-2: 直後が「解体」「付き土地」「の跡地」、直前が「元」
@pytest.mark.parametrize("title", ["中古住宅解体渡しの売地", "中古住宅付き土地", "中古別荘の跡地", "元中古別荘の売地"],
                         ids=["解体", "付き土地", "の跡地", "元"])
def test_used_house_word_about_land(title):
    html = sp.doc('<div class="navigation"><div class="nav-next">1件</div></div><article class="hentry">'
                  f'<a href="https://tokaiyajima.com/fudo/1/">{title}</a> 【1】 価格 500万円 坪単価 1万円 '
                  '所在地:静岡県下田市白浜 交通:バス</article>')
    out = watch.parse_tokaiyajima(html, "https://tokaiyajima.com/bukken/os2", [], sp.FILTERS, object())
    assert only(out)["shubetsu"] == "更地"


# ------------------------------------------------------------------ O8 種別の欠けと archive
# O8: 前回か今回の shubetsu が無ければ引き継がない（両方あれば引き継ぐ）。引き継がない時 aliases は省く
@pytest.mark.parametrize("missing,carried", [(None, True), ("前回", False), ("今回", False)],
                         ids=["両方あり", "前回に無い", "今回に無い"])
def test_merge_needs_shubetsu_on_both_sides(missing, carried):
    url = "https://suumo.jp/tochi/shizuoka/nc_1/"
    record = {"first_seen": OLD, "last_seen": OLD, "location": "静岡県沼津市大岡1", "machi": "沼津市", "area_sqm": 200.0,
              "shubetsu": "更地", "price_man": 1000, "url": url, "text": "旧"}
    new = watch._make_record(url, "新", 1000, 200.0, False, "土地", sp.FILTERS, location="静岡県沼津市大岡1")
    if missing == "前回":
        del record["shubetsu"]
    if missing == "今回":
        del new["shubetsu"]
    archive = {}
    keys, _, added = history.merge({"keys": {url + "|旧": record}}, archive, [new], "2026-01-02", "名前", True,
                                   detail_id=lambda u: "1" if u == url else "")
    saved = keys[url + "|新"]
    if carried:
        assert (saved["first_seen"], saved["aliases"], added, archive) == (OLD, [url + "|旧"], [], {})
    else:
        assert (saved["first_seen"], added, list(archive)) == ("2026-01-02", [new], [url + "|旧"])
        assert "aliases" not in saved


# O8: 引き継いだ掲載が消滅しても、archive に aliases を残さない。引き継ぎの無い保存は項目を省く
@pytest.mark.parametrize("via_unseen", [False, True], ids=["一覧から消滅", "unseenから消滅"])
def test_archive_does_not_keep_aliases(monkeypatch, tmp_path, via_unseen):
    site = Site(monkeypatch, tmp_path).seeded(A, X)
    site.done(B, X)
    site.carried(B, [A])
    assert "aliases" not in site.saved(X)
    if via_unseen:
        site.limited(X)
    site.done(X)
    archive = json.loads((site.env["arch"] / f"{site.sid}.json").read_text(encoding="utf-8"))
    assert list(archive) == [site.key(B)] and "aliases" not in archive[site.key(B)]


# ------------------------------------------------------------------ N9-3 unseen に入った掲載
# N9-3: unseen から見出しを変えて戻った掲載は引き継がない。旧い key は次の完了の回で消滅に入る
def test_return_from_unseen_under_a_new_title_is_not_carried(monkeypatch, tmp_path):
    site = Site(monkeypatch, tmp_path).seeded(A, X)
    site.limited(X)
    assert site.limited(B, X)["added_cnt"] == 1
    site.brand_new(B)
    assert site.key(A) in site.snap()["unseen"] and site.archive() == set()
    site.done(B, X)
    assert site.saved(B)["first_seen"] == date.today().isoformat() and not site.saved(B).get("aliases")
    assert site.archive() == {site.key(A)}


# ------------------------------------------------------------------ N6 LIFULL土地の見出し行と値の行が分かれた表
COMMENT = '<tr class="memberDataRow"><td colspan="4">静岡県沼津市の当社へご相談ください（サンプル建設）</td></tr>'


# N6: 見出し行の「交通所在地」「所在地」と同じ列の値から所在地を読む（会社の欄の住所は読まない）。key は不変
@pytest.mark.parametrize("label,comment", [("交通所在地", ""), ("交通所在地", COMMENT), ("所在地", COMMENT)],
                         ids=["値の行だけ", "会社の行あり", "見出しが所在地"])
def test_lifull_land_address_in_column_table(label, comment):
    name = "裾野駅 徒歩28分の土地"
    card = (f'<div class="mod-mergeBuilding--sale"><span class="bukkenName">{name}</span><table class="unitSummary">'
            f'<thead><tr><th class="price">価格</th><th>{label}</th><th class="space">土地面積</th>'
            f'<th class="detail">詳細</th></tr></thead><tbody><tr class="raSpecRow">'
            '<td class="price"><span class="priceLabel"><span class="num">1,500</span>万円</span></td>'
            '<td>JR御殿場線 裾野駅 徒歩28分<br/>静岡県裾野市公文名</td><td class="space">299.09m²</td>'
            f'<td class="detail"><a href="/tochi/b-1/">詳細を見る</a></td></tr>{comment}</tbody></table></div>')
    out = watch.parse_lifull(sp.doc(f'<p class="resultNum">1件</p>{card}'),
                             "https://www.homes.co.jp/tochi/shizuoka/susono-city/list/", [], sp.FILTERS, object())
    p = only(out)
    assert ("".join(p["location"].split()), p["machi"]) == ("静岡県裾野市公文名", "裾野市")
    assert (p["text"], p["key"]) == (name, f"https://www.homes.co.jp/tochi/b-1/|{name}")
    assert (p["price_man"], p["area_sqm"]) == (1500, 299.1)
