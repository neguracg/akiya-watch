"""実装担当の自己試験(独立試験 fuji_table/tests とは別。独立判定には数えない)。

    python -m pytest fuji_table/test_own.py
"""
import numpy as np
import pytest

from fuji_table import regions
from fuji_table.terrain import LAND, MISSING, SEA, DemTerrain
from fuji_table.tests import fakemap

TX, TY = 14500, 6480


def dem_with_holes(root, around, holes):
    """平らな陸(100m)に値の無い画素 holes を作り、最初の穴の斜め上の画素だけを around m にする。"""
    z, void = np.full((256, 256), 100.0), np.zeros((256, 256), bool)
    for r, c in holes:
        void[r, c] = True
    z[holes[0][0] - 1, holes[0][1] - 1] = around
    fakemap.write_tile(root, TX, TY, z, void)
    north, west = fakemap.lonlat_of(TX * 256, TY * 256)
    south, east = fakemap.lonlat_of(TX * 256 + 256, TY * 256 + 256)
    ring = [(float(west), float(south)), (float(west), float(north)),
            (float(east), float(north)), (float(east), float(south))]
    fakemap.write_boundary(root, [dict(pref="22", city="函南町", name="合成", rings=[ring])])
    dem = DemTerrain.open(root, root / "work")
    lat, lon = fakemap.lonlat_of([TX * 256 + c + 0.5 for _, c in holes], [TY * 256 + r + 0.5 for r, _ in holes])
    return dem.sample(lat, lon)


# T-ル: 囲む画素の最低が5m未満の穴は海(0m)、5m以上は欠損のまま
@pytest.mark.parametrize("around, expected", [(0.0, SEA), (4.99, SEA), (5.0, MISSING), (100.0, MISSING)])
def test_shore_hole_threshold(tmp_path, around, expected):
    z, kind = dem_with_holes(tmp_path, around, [(100, 100)])
    assert kind.tolist() == [expected]
    assert z[0] == 0.0 if expected == SEA else np.isnan(z[0])


# T-ル: 穴は8方向の一かたまりで決める(低い画素に接していない側の画素も海)
def test_shore_hole_is_judged_as_one_blob(tmp_path):
    z, kind = dem_with_holes(tmp_path, 1.0, [(100, 100), (101, 101)])
    assert kind.tolist() == [SEA, SEA]


def rows_of(records, tmp_path):
    """records=[(市町, 名前, KIHON1, KIHON2)] を load_regions に通して {名前: oaza}。"""
    class Area:
        bounds = (0, 0, 1, 1)

    def areas(_):
        for city, name, code, sub in records:
            yield {"PREF_NAME": "静岡県", "CITY_NAME": city, "S_NAME": name, "KIHON1": code, "KIHON2": sub}, Area()

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(regions, "iter_areas", areas)
        got = regions.load_regions(tmp_path, sorted({r[0] for r in records}))
    return {r.name: r.oaza for r in got}


# T-ワ: 枝番00の名前で始まる物はその名前。00が無ければ共通の頭2文字以上。コードが違う別の町はまとめない
def test_oaza_follows_the_town_code(tmp_path):
    got = rows_of([("甲市", "帯金", "0100", "00"), ("甲市", "帯金塩之沢", "0100", "10"), ("甲市", "原田", "0100", "20"),
                   ("甲市", "中之郷宮町", "1470", "10"), ("甲市", "中之郷小池", "1470", "20"),
                   ("甲市", "増川新町", "0700", "00"), ("甲市", "平垣町", "1130", "00"), ("甲市", "平垣本町", "1140", "00"),
                   ("甲市", "境境原", "0130", "10"), ("甲市", "境本境", "0130", "20"),
                   ("乙市", "中之郷川坂", "1470", "10")], tmp_path)
    assert got == {"帯金": "帯金", "帯金塩之沢": "帯金", "原田": "原田", "中之郷宮町": "中之郷", "中之郷小池": "中之郷",
                   "増川新町": "増川新町", "平垣町": "平垣町", "平垣本町": "平垣本町", "境境原": "境境原", "境本境": "境本境",
                   "中之郷川坂": "中之郷川坂"}


# T-カ: 誤字の訂正は load_regions だけ。訂正の後の名前で同じ大字にそろう
def test_typo_is_corrected_only_when_loading(tmp_path):
    got = rows_of([("西伊豆町", "宇久須浜", "0060", "10"), ("西伊豆町", "宇九須月原", "0060", "20")], tmp_path)
    assert got == {"宇久須浜": "宇久須", "宇久須月原": "宇久須"}
    assert regions.town_name("宇九須月原") == "宇九須月原"


# T-カ: その市町は在るのに元の名前が無ければ止める。市町が無い境界(合成の試験)では止めない
def test_typo_list_must_match_the_data(tmp_path):
    with pytest.raises(ValueError, match="TYPOS"):
        rows_of([("西伊豆町", "宇久須浜", "0060", "10")], tmp_path)
    assert rows_of([("甲市", "浜", "0010", "00")], tmp_path) == {"浜": "浜"}


# 裁定 T-ナ: 町名の終わりの漢数字を丁目の数に取り込まない(静岡市葵区「与一一丁目」)
@pytest.mark.parametrize("raw,town,oaza", [
    ("与一一丁目", "与一1丁目", "与一"), ("与一二丁目", "与一2丁目", "与一"), ("与一六丁目", "与一6丁目", "与一"),
    ("与一十丁目", "与一10丁目", "与一"),
    ("今泉十丁目", "今泉10丁目", "今泉"), ("今泉十二丁目", "今泉12丁目", "今泉"),
    ("今泉二十丁目", "今泉20丁目", "今泉"), ("今泉二十一丁目", "今泉21丁目", "今泉"),
    ("一丁目", "1丁目", "1丁目"),
])
def test_chome_number_is_only_a_proper_numeral_at_the_end(raw, town, oaza):
    assert (regions.town_name(raw), regions.oaza_name(raw)) == (town, oaza)
