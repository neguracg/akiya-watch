# -*- coding: utf-8 -*-
"""契約の追記J（2026-12-25 04:25 の裁定）の再現試験。

# @owns 真野の築年つきの中古と、所在地の行の取り違えの再発防止
"""
import pytest

import municipality
import test_erv02_independent_additions as base


def _mano(monkeypatch, built, note):
    card = base.mano_card(1, note=note).replace("</table>", f"<tr><th>築年月</th><td>{built}</td></tr></table>")
    return base.mano(monkeypatch, card, base.mano_card(2))


# J1: 築年月に建った年がある物件は、本文に「新築」「工事中」があっても中古として残す
@pytest.mark.parametrize("built", ["平成10年4月", "1996年4月", "平成8年4月建築"])
@pytest.mark.parametrize("note", ["平成10年新築", "新築そっくり", "新築同様", "リフォーム工事中"])
def test_used_house_with_a_built_year_stays(monkeypatch, built, note):
    out = _mano(monkeypatch, built, note)
    assert (len(out), out.excluded) == (2, 0)


# J1: 築年月が空・予定なら、今までどおり建築中の新築として対象外
@pytest.mark.parametrize("built", ["", "2027年3月予定", "令和9年3月完成予定"])
def test_house_not_built_yet_is_excluded(monkeypatch, built):
    out = _mano(monkeypatch, built, "只今工事中")
    assert (len(out), out.excluded) == (1, 1)


# J2: 住所の後の宣伝・施設の行を住所と取り違えない（対象外の市町の物件を対象へ入れない・逆に落とさない）
def test_outside_town_is_not_pulled_in_by_an_advertising_line():
    p = base.kodate(cell1=base.ST + "富士市今泉1<br/>三島市街も近い好立地")
    assert ([r["location"] for r in p.props], p.excluded, p.unreadable) == ([], 1, 0)


@pytest.mark.parametrize("after", ["バス「御殿場市役所」下車", "御殿場市役所まで車10分", "御殿場市方面へ便利", "富士市にも近い"])
def test_target_town_is_not_dropped_by_a_facility_line(after):
    p = base.kodate(cell1=base.ST + f"田方郡函南町架空1<br/>{after}")
    assert ([r["location"] for r in p.props], p.excluded, p.unreadable) == (["田方郡函南町架空1"], 0, 0)


# J2: 違う市町村の住所の形の行が並べば、決めない
def test_two_different_towns_are_unreadable():
    p = base.kodate(cell1=base.ST + "函南町架空1<br/>三島市架空2")
    assert (p.props, p.excluded, p.unreadable) == ([], 0, 1)


@pytest.mark.parametrize("text, town", [
    ("静岡県伊豆の国市韮山多田", "伊豆の国市"), ("駿東郡清水町徳倉", "清水町"), ("伊豆市冷川", "伊豆市"),
    ("三島市まで車10分 函南の家", ""), ("海の見える町の家", ""), ("神奈川県足柄下郡湯河原町宮上", "湯河原町"),
    # 「内」で始まる実在の大字と、県・郡の後の空白（保存済みの所在地で落ちた形）
    ("沼津市内浦重須", "沼津市"), ("富士宮市内野1625-30", "富士宮市"), ("山梨県南都留郡忍野村内野", "忍野村"),
    ("静岡県 伊豆の国市韮山", "伊豆の国市"), ("駿東郡 清水町徳倉", "清水町"),
    ("三島市内の好立地", ""), ("沼津市内", ""), ("沼津市内全域に対応", ""),
])
def test_leading_town(text, town):
    assert municipality.leading(text) == town
