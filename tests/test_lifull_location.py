# -*- coding: utf-8 -*-
"""契約N6: LIFULL売買の所在地は「交通所在地」欄の静岡県以降。見出しと key は1文字も変えない。

# @owns LIFULL売買の所在地の読み先と、key・絞り込みが変わらない事の独立試験

正本: docs/tasks/20261225_r13_contract.md の N6、設計の Q3・QA5。合成カード。通信しない。
"""
import json
import logging

import pytest

import pacing
import synth_pages as sp
import watch

LIST = "https://www.homes.co.jp/{}/shizuoka/susono-city/list/"
NAME = "裾野駅 徒歩28分の家"
CELL = "JR御殿場線 裾野駅 徒歩28分<br/>静岡県裾野市公文名"


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    pacing._RESUME.clear()
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    monkeypatch.setattr(watch, "_MACHI_NAMES", watch._MACHI_NAMES)
    monkeypatch.setattr(watch, "robots_allowed", lambda url, session: True)
    monkeypatch.setattr(watch, "fetch", lambda url, s: pytest.fail(f"通信した: {url}"))
    yield
    pacing._RESUME.clear()


def card(i, name=NAME, cell=CELL, label="交通所在地", kind="kodate", apart=False):
    """apart=True は、欄が価格の表と別の表にある形。cell=None は欄そのものが無い。"""
    row = "" if cell is None else f'<tr><th>{label}</th><td colspan="3">{cell}</td></tr>'
    price = '<tr><th>価格</th><td>1000万円</td></tr><tr><th>土地面積</th><td>200.00m²</td></tr>'
    table = f'<table>{price}</table><table>{row}</table>' if apart else f'<table>{price}{row}</table>'
    return (f'<div class="mod-mergeBuilding--sale"><span class="bukkenName">{name}</span>'
            f'<table class="unitSummary"><tr><td>{table}</td></tr></table>'
            f'<a href="/{kind}/b-{i}/">詳細</a></div>')


def page(*cards):
    return sp.doc(f'<p class="resultNum">{len(cards)}件</p>' + "".join(cards))


def parse(*cards, kind="kodate", keywords=()):
    return watch.parse_lifull(page(*cards), LIST.format(kind), list(keywords), sp.FILTERS, object())


def squeezed(text):
    return "".join(text.split())


def url_of(i, kind="kodate"):
    return f"https://www.homes.co.jp/{kind}/b-{i}/"


# N6・QA5: 欄の静岡県から欄の終わりまでが所在地になり、市町が住所から入る
@pytest.mark.parametrize("kw,expected,machi", [
    ({}, "静岡県裾野市公文名", "裾野市"),
    ({"label": "所在地", "cell": "静岡県沼津市大岡"}, "静岡県沼津市大岡", "沼津市"),
    ({"cell": "JR東海道線 三島駅 徒歩5分<br/>静岡県 三島市 大場"}, "静岡県三島市大場", "三島市"),
    ({"kind": "tochi"}, "静岡県裾野市公文名", "裾野市"),
    ({"apart": True}, "静岡県裾野市公文名", "裾野市"),
], ids=["交通所在地", "見出しが所在地", "住所に空白", "土地", "別の表"])
def test_location_comes_from_address_cell(kw, expected, machi):
    (p,) = parse(card(1, **kw), kind=kw.get("kind", "kodate"))
    assert (squeezed(p["location"]), p["machi"]) == (expected, machi)


# N6・QA5（不変）: 見出し（text）と key は掲載名のまま。価格・面積も同じ
@pytest.mark.parametrize("kind", ["kodate", "tochi"])
def test_heading_and_key_do_not_change(kind):
    (p,) = parse(card(1, kind=kind), kind=kind)
    assert (p["text"], p["key"]) == (NAME, f"{url_of(1, kind)}|{NAME}")
    assert (p["price_man"], p["area_sqm"]) == (1000, 200.0)


# N6（不変）: 欄が無い・県名が無い・その文字から市町が読めない時は、今の値（掲載名）
@pytest.mark.parametrize("cell", [None, "JR御殿場線 裾野駅 徒歩28分", "裾野駅 徒歩28分<br/>静岡県（詳細はお問い合わせ）"],
                         ids=["欄なし", "県名なし", "市町が読めない"])
def test_falls_back_to_listing_name(cell):
    (p,) = parse(card(1, name="沼津市の家", cell=cell))
    assert (p["location"], p["machi"]) == ("沼津市の家", "沼津市")


# N6: 掲載名を所在地にした件数をログに出す
def test_fallback_count_is_logged(caplog):
    cards = [card(i, cell="裾野駅 徒歩28分") for i in range(1, 18)] + [card(18), card(19)]
    with caplog.at_level(logging.DEBUG):
        assert len(parse(*cards)) == 19
    assert any("17" in r.getMessage() for r in caplog.records), [r.getMessage() for r in caplog.records]


# N6（不変）: 絞り込みで残る・落ちるカードは今と同じ
def test_keyword_filter_keeps_the_same_cards():
    kept = parse(card(1),                                                          # 掲載名にも住所にも当たる
                 card(2, name="眺めの良い家", cell="静岡県裾野市須山"),             # 住所だけ当たる
                 card(3, name="眺めの良い家2", cell="静岡県沼津市大岡"),            # どこにも当たらない
                 card(4, name="", cell="静岡県沼津市大岡"),                        # 掲載名が空・対象外の住所
                 card(5, name="裾野の家", cell=None),                              # 掲載名だけ当たる
                 card(6, name="裾野駅前の家", cell="静岡県沼津市大岡"),             # 掲載名は当たるが住所は別の町
                 keywords=["裾野"])
    assert [p["url"] for p in kept] == [url_of(1), url_of(2), url_of(5), url_of(6)]


# N6・QA5: run() の入口。住所と市町が保存に入り、key が同じなので検出日は保たれ新着にならない
def test_run_saves_address_under_the_same_key(monkeypatch, tmp_path):
    sid, base = "lifull_chuko_t", LIST.format("kodate")
    env = sp.setup_run(monkeypatch, tmp_path, [sp.site(sid, base)])
    key = f"{url_of(1)}|{NAME}"
    old = {"first_seen": "2024-01-05", "last_seen": "2024-03-07", "location": NAME, "price_man": 1000,
           "area_sqm": 200.0, "url": url_of(1), "text": NAME, "shubetsu": "中古戸建", "machi": "", "verdict": "適合"}
    path = env["snap"] / f"{sid}.json"
    path.write_text(json.dumps({"keys": {key: old}}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(watch, "fetch", lambda url, s: (200, page(card(1))))
    watch.run(dry_run=False, only="")
    row, keys = env["rows"][0], json.loads(path.read_text(encoding="utf-8"))["keys"]
    assert (list(keys), keys[key]["first_seen"], row["added_cnt"], env["gone"]) == ([key], "2024-01-05", 0, [])
    assert (squeezed(keys[key]["location"]), keys[key]["machi"]) == ("静岡県裾野市公文名", "裾野市")
