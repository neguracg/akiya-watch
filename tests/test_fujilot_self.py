"""実装担当の自己試験(独立試験 test_fujilot.py とは別。独立判定には数えない)。fujilot の、迷う形は読まない側の確かめ。"""
import json
import re

import pytest

import fujilot
import fujiplace

OOAZA = fujiplace.Place(fujiplace.OOAZA, "平井", {"city": "函南町"}, "")


# 数の直後が丁目・数量なら番地と読まない(「1丁目」「100坪」「2筆」)
@pytest.mark.parametrize("location", ["函南町平井1丁目", "函南町平井100坪", "函南町平井2筆", "函南町平井3区画",
                                      "函南町平井5棟", "函南町平井500m先"])
def test_counts_are_not_lot_numbers(location):
    assert fujilot.read_lot(location, OOAZA) is None


# 丁目の略は、名前に数が続く形だけ(空白を挟む物は出さない)
def test_shorthand_needs_the_number_right_after_the_name():
    assert fujilot.read_chome("函南町平井１", OOAZA) == 1
    assert fujilot.read_chome("函南町平井 １", OOAZA) is None
    assert fujilot.read_chome("函南町平井　１", OOAZA) is None


# 同じ番地が2行ある表は、どちらとも決めない
def test_duplicated_row_is_not_used(tmp_path):
    from fuji_lot_harness import line, write_lots

    rows = [line("平井", "1", r100=(1, 2)), line("平井", "1", r100=(90, 95)), line("平井", "2", r100=(3, 4))]
    lots = fujilot.load_lots(write_lots(tmp_path, cities={"函南町": rows}))
    assert lots.find("函南町", "平井", 0, "1") is None and lots.find("函南町", "平井", 0, "2") is not None


# 裁定L-ロ: 字の枝番が直後に続く番地は、別の筆かもしれないので読まない
@pytest.mark.parametrize("location", ["函南町平井123番地乙", "函南町平井123-ロ", "函南町平井123甲", "函南町平井123番地の丙",
                                      "函南町平井123‐イ", "函南町平井123-ﾊ", "函南町平井123㎡"])
def test_branch_letters_are_not_dropped(location):
    assert fujilot.read_lot(location, OOAZA) is None


# 裁定V-ホ: 賃貸は専有面積なので番地の推定に渡さない
def test_rent_listing_gives_no_land_area():
    import fujiview

    assert fujiview.land_area({"tab": "rent", "area_sqm": 50}) is None
    assert fujiview.land_area({"tab": "camp", "area_sqm": 1500}) == 1500
    assert fujiview.land_area({"area_sqm": 200}) == 200


# 推定の欄が、狭い画面で列を広げない。word-break:keep-all で折り返せないかたまりは、全角4字(36px。「（推定）」)まで。
# Chrome は <wbr> と空白のほか、「（」の前と「・」の後ろでは折り返す(2026-12-27 の実測)
def test_estimate_text_does_not_widen_the_column():
    import shutil
    import subprocess

    import fujiview

    node = shutil.which("node")
    if node is None:
        pytest.skip("node が無い")
    script = "const window={addEventListener(){}},document={},S={cf:{}},esc=s=>s;\n" + fujiview.JS + r"""
const rows=[[90,91,'100m','part'],[0,95,'50m','ok'],[100,100,'200m','ok'],[0,20,'12丁目','ok'],[0,0,'1丁目','zero']];
console.log(JSON.stringify(rows.map(([lo,hi,by,st])=>fujiWrap(fujiSub({fuji_st:st,fuji_lv:'大字（束ね）',fuji_nt:0,fuji_p_lo:lo,fuji_p_hi:hi,fuji_p_by:by})))));
"""
    out = subprocess.run([node, "-e", script], capture_output=True, check=True, encoding="utf-8").stdout
    for text in json.loads(out):
        chunks = [c for c in re.split(r"<[^>]+>| |(?<=・)|(?=（)", text) if c]
        widths = [sum(0.55 if ord(ch) < 128 else 1 for ch in c) for c in chunks]
        assert max(widths) <= 4, (text, chunks)


# 裁定L-ニ・L-ホ: 番地の直後に続いてよい物の方で決める。空白の後ろの単位は Km・kM も同じ
@pytest.mark.parametrize("location", ["函南町平井500万円", "函南町平井123番地先", "函南町平井123 ha", "函南町平井123 番地",
                                      "函南町平井123番地 Km", "函南町平井123番地 kM", "函南町平井123番地 及び山林"])
def test_only_breaks_may_follow_the_number(location):
    assert fujilot.read_lot(location, OOAZA) is None


# 裁定L-ヘの細かい形: ③のかっこは ()[]「」【】 の1組だけ。〔〕『』と二重のかっこは数えない
@pytest.mark.parametrize("location", ["函南町平井123番 〔地番〕", "函南町平井123番 『地番』", "函南町平井123((地番))"])
def test_other_brackets_do_not_say_it_is_a_lot(location):
    assert fujilot.read_lot(location, OOAZA).said is False
