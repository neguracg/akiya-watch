"""実装担当の自己試験(独立試験 test_fujilot.py とは別。独立判定には数えない)。fujilot の、迷う形は読まない側の確かめ。"""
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
