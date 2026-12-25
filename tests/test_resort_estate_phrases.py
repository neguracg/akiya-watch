# -*- coding: utf-8 -*-
"""日本マウント: 「静岡県」で始まる宣伝文を所在地と読まない（独立判定 db00a1a1 の指摘）。

# @owns 日本マウントの所在地を宣伝文より後ろの住所から読む事の試験
"""
import pytest

import fetchstate as fs
import synth_pages as sp
import watch


def _read(text, keywords):
    html = sp.doc(f'<div class="bukken-items"><a href="/detail/1"><h3>{text}</h3><span class="price">500万円</span></a></div>')
    page = fs.Page()
    rows = watch._resort_estate_cards(watch.BeautifulSoup(html, "html.parser"), "https://resort-estate.com/x", keywords, sp.FILTERS, page)
    return [r["location"] for r in rows], page.excluded, page.unreadable


@pytest.mark.parametrize("text,keywords,want", [
    ("静岡県内屈指の眺望 静岡県沼津市西浦1 土地", ["沼津"], (["静岡県沼津市西浦1"], 0, 0)),
    ("静岡県 沼津市西浦1 土地", ["沼津"], (["静岡県 沼津市西浦1"], 0, 0)),
    ("山梨県南都留郡山中湖村平野1 静岡県東部へ好アクセス 土地", ["山中湖"], ([""], 0, 0)),
    ("静岡県「架空高原別荘地」 3LDK", ["裾野"], ([], 0, 1)),
    ("静岡県伊東市富戸「架空高原」 土地", ["裾野"], ([], 1, 0)),
])
def test_only_an_address_after_the_prefecture_is_the_location(text, keywords, want):
    assert _read(text, keywords) == want
