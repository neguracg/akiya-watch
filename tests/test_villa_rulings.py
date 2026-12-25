"""villa.py の追補試験（docs/tasks/20261225_r13_contract.md の L8-1〜4）。

tests/test_villa.py（固定 6187aa05）は変えず、裁定で決まった分だけを足す。
L8-5（除外エリア）は画面側の P4 の担当。
"""
import pytest

from test_villa import (  # noqa: F401  (villa・syn・seed は fixture)
    OLD_VERSION, assert_confirmed, make, saved_record, seed, syn, villa, write_dict,
)

# ---------------------------------------------------------------- L8-1

BLANKS = [
    {"price_man": 0}, {"price_man": ""},
    {"area_sqm": 0}, {"area_sqm": ""},
    {"price_man": "__無し__"}, {"area_sqm": "__無し__"},
]
BLANK_IDS = ["価格0", "価格空文字", "面積0", "面積空文字", "価格キー無し", "面積キー無し"]


def _member(villa, dic, confirmed, blank):
    record = make(villa, dic,
                  description="星見台高原内の温泉付き中古戸建" if confirmed else "",
                  area_sqm=500.0, price_man=1000)
    for key, value in blank.items():
        if value == "__無し__":
            del record[key]
        else:
            record[key] = value
    return record


# L8-1（L5）: 0・空文字・キー無しも「無い」。欠ける行で混ざれば、ほかの掲載へ広げない。
@pytest.mark.parametrize("blank", BLANKS, ids=BLANK_IDS)
def test_blank_values_do_not_widen(villa, syn, blank):
    rows = [_member(villa, syn, True, blank), _member(villa, syn, False, blank)]
    assert villa.group_confirmed(syn, rows) is False
    assert villa.group_confirmed(syn, rows[::-1]) is False


# L8-1（L5）: 欠けていても、その1件だけなら自分の確定で真。
@pytest.mark.parametrize("blank", BLANKS, ids=BLANK_IDS)
def test_blank_values_keep_own_confirmation(villa, syn, blank):
    assert villa.group_confirmed(syn, [_member(villa, syn, True, blank)]) is True


# L8-1: machi が None の巡回は、市町が空と同じ（不明）。
def test_judge_with_machi_none(villa, syn):
    record = make(villa, syn, machi=None, location="函南町星見台高原")
    assert villa.level(syn, record) == "不明"


# L8-1: 記録の machi が None・キー無しは、市町が空と同じ。
@pytest.mark.parametrize("missing", [False, True], ids=["None", "キー無し"])
@pytest.mark.parametrize("stale,expected", [(False, "不明"), (True, "未再判定")],
                         ids=["同じ版", "版違い"])
def test_level_without_machi(villa, syn, missing, stale, expected):
    record = saved_record(OLD_VERSION if stale else syn.version,
                          [{"id": "T001", "basis": "A", "where": "所在地"}], machi=None)
    record["location"] = "函南町平井星見台高原"
    if missing:
        del record["machi"]
    assert villa.level(syn, record) == expected


# L8-1（L4）: names は文中の出現順でなく id の順。
@pytest.mark.parametrize("description,level", [
    ("月影ニュータウン内の住宅。星見台高原内の住宅", "確定"),
    ("月影ニュータウンまで車5分。星見台高原まで車5分", "不明"),
])
def test_names_in_id_order(villa, syn, description, level):
    record = make(villa, syn, description=description)
    assert villa.level(syn, record) == level
    assert villa.names(syn, record) == ["星見台高原", "月影ニュータウン"]


# L8-1（L1）: BOM の有無で版は変わらない。
def test_version_ignores_bom(villa, tmp_path):
    plain = villa.load(write_dict(tmp_path / "plain.csv", encoding="utf-8"))
    bom = villa.load(write_dict(tmp_path / "bom.csv", encoding="utf-8-sig"))
    assert plain.version
    assert plain.version == bom.version


# ---------------------------------------------------------------- L8-2 駅・交通の括弧

# L8-2: 名前の後ろが駅・交通の括弧だけなら A。
@pytest.mark.parametrize("note", [
    "（函南駅）",
    " (熱海駅)",
    "（JR東海道本線函南駅 バス15分）",
    "（伊豆箱根鉄道駿豆線韮山駅徒歩40分）",
])
def test_station_note_after_name_is_a(villa, syn, note):
    record = make(villa, syn, location="函南町平井星見台高原" + note)
    assert_confirmed(villa, syn, record, "T001", "A")


# L8-2: 実データの形（種辞書）。
@pytest.mark.parametrize("machi,location,area_id", [
    ("函南町", "田方郡函南町平井南箱根ダイヤランド (熱海駅)", "V001"),
    ("伊豆の国市", "伊豆の国市奈古谷エメラルドタウン(韮山駅)", "V002"),
])
def test_station_note_seed_shapes(villa, seed, machi, location, area_id):
    record = make(villa, seed, machi=machi, location=location)
    assert_confirmed(villa, seed, record, area_id, "A")


# L8-2・L3: 版違いの保存も、所在地の駅の括弧つきの形から確定に判定し直す。
def test_station_note_in_stale_record(villa, syn):
    record = saved_record(OLD_VERSION, [])
    record["location"] = "函南町平井星見台高原（函南駅）"
    assert villa.level(syn, record) == "確定"


# L8-2: 駅・交通の括弧「だけ」でなければ A にしない。
@pytest.mark.parametrize("tail", [
    "（函南駅）そば",
    "（函南駅）入口",
    "（管理事務所）",
    "（入口）",
])
def test_other_tail_is_not_a(villa, syn, tail):
    record = make(villa, syn, location="函南町平井星見台高原" + tail)
    assert villa.level(syn, record) == "不明"


# L8-2: 名前そのものが括弧の中にある時は不明（駅の括弧が後ろに付いても同じ）。
@pytest.mark.parametrize("location", [
    "函南町平井「星見台高原」",
    "函南町平井（星見台高原）",
    "函南町平井【星見台高原】",
    "函南町平井「星見台高原」（函南駅）",
])
def test_bracketed_name_in_location_is_unknown(villa, syn, location):
    assert villa.level(syn, make(villa, syn, location=location)) == "不明"


# ---------------------------------------------------------------- L8-3 C の種別の語

# L8-3: 裁定の種別の語はどれも C（中古戸建は test_villa.py で試験済み）。
@pytest.mark.parametrize("word", [
    "売戸建", "戸建", "中古住宅", "中古別荘", "別荘", "土地", "売地", "売土地", "更地",
    "古家付き土地", "空き家",
])
@pytest.mark.parametrize("infix", ["", "別荘地"], ids=["名前", "別荘地つき"])
def test_c_type_words(villa, syn, infix, word):
    record = make(villa, syn, headline=f"星見台高原{infix}{word}")
    assert_confirmed(villa, syn, record, "T001", "C")


# L8-3: 実データで多い「名前＋全角空白＋売戸建」。
def test_c_seed_real_shape(villa, seed):
    record = make(villa, seed, location="", headline="南箱根ダイヤランド\u3000売戸建")
    assert_confirmed(villa, seed, record, "V001", "C")


# L8-3・L7-6: 名前だけ・「別荘地」だけ・一覧に無い語は C にしない。
@pytest.mark.parametrize("headline", [
    "星見台高原",
    "星見台高原別荘地",
    "星見台高原売保養所",
    "星見台高原事業用地",
    "星見台高原　眺望良好の売地",
])
def test_not_c(villa, syn, headline):
    # HO06 V3: 大字が一致しない所在地では、今も不明
    assert villa.level(syn, make(villa, syn, location="函南町丹那", headline=headline)) == "不明"


# ---------------------------------------------------------------- L8-4 未確認の名前と「別荘地内」

# L8-4・L7-7: 確認済の名前が無ければ、未確認の名前があっても unnamed は真で不明。
@pytest.mark.parametrize("machi,description", [
    ("熱海市", "海原の森別荘地内に建つ家"),
    ("熱海市", "別荘地内の静かな家。海原の森の一角"),
    ("函南町", "若葉台グリーンテラス別荘地内に建つ家"),  # 別荘地でない（L7-7は確認済だけが打ち消す）
])
def test_unused_name_with_villa_phrase(villa, syn, machi, description):
    record = make(villa, syn, machi=machi, location=machi, description=description)
    assert (record["villa"], record["villa_unnamed"]) == ([], True)
    assert villa.level(syn, record) == "不明"
    assert villa.names(syn, record) == []


# L8-4: 種辞書の未確認の別名でも同じ。
def test_seed_unconfirmed_alias_with_villa_phrase(villa, seed):
    record = make(villa, seed, machi="伊豆市", location="伊豆市",
                  description="ふれあいの郷別荘地内の中古戸建")
    assert (record["villa"], record["villa_unnamed"]) == ([], True)
    assert villa.level(seed, record) == "不明"
