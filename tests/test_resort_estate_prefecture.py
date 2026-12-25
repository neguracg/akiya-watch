# -*- coding: utf-8 -*-
"""契約L8の1つ目: 日本マウントの県名の扱い（AKIYA-20261225-ERV02）。

# @owns 静岡・山梨以外の県の掲載と、県境の文がある掲載の扱いを守る独立試験

正本: docs/tasks/20261225_contract.md の L8（県名の所在地そのものが無いカードだけ、今までどおり本文の
市町村名で決める）。合成HTMLだけ。ネットワーク・実時間は使わない。run() の入口から確かめる。
"""
import pytest

import fetchstate as fs
import pacing
import watch
from test_uncounted_cards import MOUNT, Kind, Site


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    pacing._RESUME.clear()
    monkeypatch.setattr(watch, "robots_allowed", lambda url, session: True)
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    yield
    pacing._RESUME.clear()


def _card(n, form):
    body = f"静岡県沼津市西浦{n} 土地" if form == "ok" else form
    return f'<a href="/detail/{n}"><span class="price">1000万円</span> {body}</a>'


KIND = Kind(MOUNT.sid, MOUNT.base, MOUNT.url, _card, MOUNT.page,
            ["沼津", "小山町", "山中湖", "箱根", "軽井沢"], price=None)


def _listed(monkeypatch, tmp_path, body):
    """対象の掲載 body と普通の掲載1件の回。どちらも一覧に残り、読めないカードは無い。"""
    site = Site(KIND, monkeypatch, tmp_path)
    row = site.run((1, body), 2)
    assert set(site.records("keys")) == site.urls(1, 2)
    assert (row["state"], row["fetched"]) == (fs.DONE, 2) and "読めないカード" not in row["note"]


# L8: 静岡・山梨以外の県でも、市町村名が対象なら今までどおり残る
@pytest.mark.parametrize("body", ["長野県北佐久郡軽井沢町追分1 土地", "神奈川県足柄下郡箱根町仙石原1 土地"],
                         ids=["長野", "神奈川"])
def test_other_prefecture_in_area_is_listed(monkeypatch, tmp_path, body):
    _listed(monkeypatch, tmp_path, body)


# L8: 静岡・山梨以外の県の対象外の市町は、今までどおり対象外（読めないにしない）＝完了で消滅
@pytest.mark.parametrize("body", ["長野県松本市安曇1 土地", "神奈川県小田原市根府川1 土地"], ids=["長野", "神奈川"])
def test_other_prefecture_out_of_area_is_excluded(monkeypatch, tmp_path, body):
    site = Site(KIND, monkeypatch, tmp_path)
    site.run(1, 2)
    row = site.run((1, body), 2)
    assert (row["state"], row["fetched"]) == (fs.DONE, 2) and "読めないカード" not in row["note"]
    assert set(site.records("keys")) == site.urls(2) and set(site.records("archive")) == site.urls(1)


# L8: 本文の「山梨県境まで」は所在地でない。掲載は一覧から落ちない
@pytest.mark.parametrize("body", [
    "静岡県駿東郡小山町須走1 土地 山梨県境まで5分",
    "山梨県境まで5分 静岡県駿東郡小山町須走1 土地",
    "山梨県南都留郡山中湖村平野1 土地 山梨県境まで5分",
    "山中湖村平野1 土地 山梨県境まで5分",
    "小山町須走1 土地 山梨県境すぐ",
], ids=["静岡の住所の後", "静岡の住所の前", "山梨の住所の後", "県名の住所なし・山中湖", "県名の住所なし・小山町"])
def test_yamanashi_border_phrase_does_not_drop_the_listing(monkeypatch, tmp_path, body):
    _listed(monkeypatch, tmp_path, body)


# L8: 「静岡県境まで」も同じく所在地でない。県名の所在地が静岡でない掲載は一覧から落ちない
@pytest.mark.parametrize("body", [
    "山梨県南都留郡山中湖村平野1 土地 静岡県境まで5分",
    "神奈川県足柄下郡箱根町仙石原1 土地 静岡県境まで5分",
    "小山町須走1 土地 静岡県境すぐ",
], ids=["山梨の住所", "神奈川の住所", "県名の住所なし"])
def test_shizuoka_border_phrase_does_not_drop_the_listing(monkeypatch, tmp_path, body):
    _listed(monkeypatch, tmp_path, body)
