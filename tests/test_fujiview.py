# -*- coding: utf-8 -*-
"""fujiview.py・fujiplace.py（富士山可視度の読込・所在地の照合・表示の文字）の基本の試験。

元は指示書 docs/tasks/20260919_fujimap_link.md D の lookup()・summarize() の試験。FUJI-20261226-HO02 で
契約（docs/tasks/20261226_fuji_contract.md の P・V）の関数へ置き換えた。同じ事（郡つき・空白・大字の接頭・
神山/神山平の境目・細分のある大字・空の市町・表示の文字）を確かめる。細かい反例は test_fuji_place.py・test_fuji_state.py。

実行方法: プロジェクトルート(.venv)で `python -m pytest tests/test_fujiview.py -v`
"""
from pathlib import Path

import pytest

import fujiview
from fuji_harness import CITY, OOAZA, chou, city_row, oaza, reset, use_table, write_table

MISSING_PATH = Path(__file__).resolve().parent / "fixtures" / "does_not_exist_oaza_scores.json"

ROWS = [
    oaza("函南町", "平井", mn=0, med=40, mx=95), oaza("函南町", "丹那", mn=60, med=63, mx=70),
    oaza("函南町", "畑毛", mn=0, med=0, mx=0, n60=0, nt=0), city_row("函南町", mx=96),
    oaza("御殿場市", "神山", mx=51), oaza("御殿場市", "神山平", mx=52), city_row("御殿場市", mx=97),
    oaza("伊豆市", "冷川", mx=53), city_row("伊豆市", mx=98),
    oaza("富士市", "中之郷", n=40, mn=0, med=25, mx=90),          # 町丁コードから作る大字の行（T-ワ）
    chou("富士市", "中之郷かぎあな", n=10, mn=0, med=10, mx=90), chou("富士市", "中之郷宮町", n=30, mn=2, med=30, mx=60),
    oaza("富士市", "中里", mx=54), city_row("富士市", mx=99),
]


@pytest.fixture(autouse=True)
def _table(tmp_path, monkeypatch):
    """表の場所を試験用へ差し替える（実物の表の有無で結果を変えない）。"""
    use_table(monkeypatch, write_table(tmp_path / "fuji_scores.json", ROWS))
    yield
    reset()


def _got(location, machi):
    f = fujiview.embed_fields(location, machi)
    return f["fuji_lv"], f["fuji_oaza"], f["fuji"]


# ---------------------------------------------------------------- 所在地から大字（旧 lookup の試験の置き換え）
@pytest.mark.parametrize("location,machi,expected", [
    ("静岡県田方郡函南町平井1689-55", "函南町", (OOAZA, "平井", 95)),      # 郡つき
    ("函南町 丹那", "函南町", (OOAZA, "丹那", 70)),                       # 空白
    ("伊豆市大字冷川", "伊豆市", (OOAZA, "冷川", 53)),                    # 「大字」の接頭
    ("御殿場市神山平２丁目2-2", "御殿場市", (OOAZA, "神山平", 52)),        # 神山と神山平の境目
    ("御殿場市XX神山荘", "御殿場市", (CITY, "御殿場市", 97)),             # 途中の語の一部は採らない
    ("静岡県富士市中之郷1234-5", "富士市", (OOAZA, "中之郷", 90)),        # 細分のある大字
    ("富士市中里99", "富士市", (OOAZA, "中里", 54)),                      # 単独の行は束ねない
    ("富士市中1", "富士市", (CITY, "富士市", 99)),                        # 似た名前で代用しない
])
def test_location_is_matched(location, machi, expected):
    assert _got(location, machi) == expected


@pytest.mark.parametrize("location,machi,why", [
    ("函南町平井1689-55", "", "場所が読めない"),
    ("沼津市大手町1-1", "沼津市", "対象の市町でない"),
])
def test_unknown_city_is_not_zero(location, machi, why):
    got = fujiview.embed_fields(location, machi)
    assert (got["fuji_st"], got["fuji"], got["fuji_why"]) == ("none", None, why)


def test_load_table_returns_empty_when_file_missing():
    """旧い表の読込（villa・net_gain が使う）は今のまま。"""
    fujiview._index_cache = None
    assert fujiview.load_table(path=MISSING_PATH) == {}


# ---------------------------------------------------------------- 表示の文字（旧 summarize の試験の置き換え）
@pytest.mark.parametrize("location,label,main", [
    ("函南町畑毛", "0", ("0", 0)),                  # 最大が0
    ("函南町丹那", "60〜70", ("60〜70", 70)),        # 差が小さくても最小〜最大
    ("函南町平井1689-55", "0〜95", ("0〜95", 95)),
])
def test_label_and_csv(location, label, main):
    assert fujiview.label(fujiview.embed_fields(location, "函南町")) == label
    assert tuple(map(str, fujiview.csv_fields(location, "函南町"))) == tuple(map(str, main))


# ---------------------------------------------------------------------------
# help_html(): 参考情報detailsの直後に足す説明ブロック（DOC_BASE_URL未設定/設定の
# 出し分けと、campタブ限定の出し分けフック class='fujihelp' の存在を回帰させる）
# ---------------------------------------------------------------------------

def test_help_html_without_doc_base_url_has_no_link_but_has_guidance_text(monkeypatch):
    monkeypatch.setattr(fujiview, "DOC_BASE_URL", None)
    html = fujiview.help_html()
    assert "<a href" not in html
    assert "score.html" in html and "index.html" in html  # 案内テキストとしては触れる


def test_help_html_with_doc_base_url_has_two_links(monkeypatch):
    monkeypatch.setattr(fujiview, "DOC_BASE_URL", "https://example.negura.website/fujimap")
    html = fujiview.help_html()
    assert html.count("<a href") == 2
    assert "<a href='https://example.negura.website/fujimap/index.html'" in html
    assert "<a href='https://example.negura.website/fujimap/score.html'" in html


def test_help_html_has_fujihelp_class_for_camp_tab_only_toggle():
    # campタブ以外では出さないCSS出し分け(body[data-tab=camp] .fujihelp{display:block})の
    # フックとなるクラス名が消えていないことの回帰
    html = fujiview.help_html()
    assert "fujihelp" in html
    assert "<details class='refbox cond fujihelp'>" in html
