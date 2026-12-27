"""富士山可視度 F5: 番地の周りの点数の表を作る側(fuji_table/lots.py)の独立試験。FUJI-20261227-HO03

根拠は docs/tasks/20261227_fuji_f5_contract.md の B(と表の形の L3)、設計 docs/tasks/20261226_fuji_f5_design.md の
§4-1・§4-2・§5(Y3)、要件 SPEC §14 AKIYA-FUJI-01・03。
入力のファイルは、公開資料の名前・列の並び・文字コードだけを写し、中身は全部この試験が作る(実物の行は写さない)。
"""
import csv
import gzip
import io
import json
import math
import zipfile

import numpy as np
import pytest
from shapely.geometry import box

from fuji_table.lots import Parcel, chome_lists, eligible, main, parcels, ranges, write_lots
from fuji_table.regions import Region, grid_points
from fuji_table.tests import bcheck, fakemap, synth
from fuji_table.tests.synth import Box, Terrain, box_lonlat, cone
from fuji_table.tests.test_t5_build import fake_world

# ---------------------------------------------------------------- 入力の資料(合成)
PARCEL_HEAD = ("lg_code machiaza_id prc_id city ward oaza_cho chome koaza machiaza_dist prc_num1 prc_num2 prc_num3 "
               "rsdt_addr_flg prc_rec_flg prc_area_code efct_date ablt_date src_code remarks real_prop_num").split()
POS_HEAD = ("lg_code machiaza_id prc_id rep_lon rep_lat rep_srid rep_scale rep_src_code plygn_fname plygn_kcode "
            "plygn_fmt plygn_srid plygn_scale plygn_src_code moj_map_city_code moj_map_oaza_code moj_map_chome_code "
            "moj_map_koaza_code moj_map_spare_code moj_map_brushid").split()
ISJ_HEAD = ("都道府県名 市区町村名 大字・丁目名 小字・通称名 街区符号・地番 座標系番号 Ｘ座標 Ｙ座標 緯度 経度 "
            "住居表示フラグ 代表フラグ 更新前履歴フラグ 更新後履歴フラグ").split()
KANJI = {0: "", 1: "一丁目", 2: "二丁目"}


def zipped(path, member, header, records, encoding, quoting=csv.QUOTE_MINIMAL, date=None):
    text = io.StringIO(newline="")
    writer = csv.writer(text, quoting=quoting, lineterminator="\r\n")
    writer.writerow(header)
    writer.writerows([[r.get(h, "") for h in header] for r in records])
    with zipfile.ZipFile(path, "w") as z:
        name = member if date is None else zipfile.ZipInfo(member, date_time=(*date, 12, 0, 0))
        z.writestr(name, text.getvalue().encode(encoding))


def lot_id(number):
    nums = [int(n) for n in number.split("-")]
    nums += [0] * (3 - len(nums))
    return nums, "".join(f"{n:05d}" for n in nums)


def write_city(folder, code, city, ward, lots, positions=True, listed=None, positioned=None):
    """lots=[dict(oaza, chome, number, rsdt, pos=[(lat, lon, scale), ...])]。
    listed・positioned は、番地の一覧と代表点の zip の中の CSV の日付 (年, 月, 日)。"""
    listing, located = [], []
    towns = {}
    for lot in lots:
        town = towns.setdefault((lot["oaza"], lot.get("chome", 0)), f"{len(towns) + 1:07d}")
        nums, prc = lot_id(lot["number"])
        parts = lot["number"].split("-")
        base = {"lg_code": code, "machiaza_id": town, "prc_id": prc}
        listing.append(dict(base, city=city, ward=ward, oaza_cho=lot["oaza"], chome=KANJI[lot.get("chome", 0)],
                            prc_num1=parts[0], prc_num2=parts[1] if len(parts) > 1 else "",
                            prc_num3=parts[2] if len(parts) > 2 else "",
                            rsdt_addr_flg=str(int(lot.get("rsdt", False))), prc_rec_flg="1", src_code="1",
                            efct_date="2026-01-01"))
        for lat, lon, scale in lot.get("pos", ()):
            located.append(dict(base, rep_lon=f"{lon:.9f}", rep_lat=f"{lat:.9f}", rep_srid="EPSG:6668",
                                rep_scale=scale, rep_src_code="1"))
    name = f"mt_parcel_city{code}"
    zipped(folder / f"{name}.csv.zip", f"{name}.csv", PARCEL_HEAD, listing, "utf-8-sig", date=listed)
    if positions:
        name = f"mt_parcel_pos_city{code}"
        zipped(folder / f"{name}.csv.zip", f"{name}.csv", POS_HEAD, located, "utf-8-sig", date=positioned)


def write_isj(folder, blocks=()):
    """blocks=[(市区町村名(郡つき), 大字・丁目名, 街区符号・地番, 住居表示フラグ)]。3県とも置く。"""
    for code, pref in (("14", "神奈川県"), ("19", "山梨県"), ("22", "静岡県")):
        records = [{"都道府県名": pref, "市区町村名": city, "大字・丁目名": town, "街区符号・地番": str(number),
                    "座標系番号": "8", "Ｘ座標": "-90000.0", "Ｙ座標": "30000.0", "緯度": "35.100000",
                    "経度": "138.900000", "住居表示フラグ": str(flag), "代表フラグ": "1", "更新前履歴フラグ": "0",
                    "更新後履歴フラグ": "0"}
                   for city, town, number, flag in blocks if code == "22"]
        zipped(folder / f"{code}000-24.0a.zip", f"{code}_2025.csv", ISJ_HEAD, records, "cp932", csv.QUOTE_ALL)


def by_key(found):
    out = {(p.oaza, p.chome, p.number): p for p in found}
    assert len(out) == len(found), "同じ番地が2件以上ある"
    return out


A, B = (35.101, 138.901, "500"), (35.102, 138.902, "500")


@pytest.fixture(scope="module")
def sources(tmp_path_factory):
    folder, isj = tmp_path_factory.mktemp("parcels"), tmp_path_factory.mktemp("isj")
    write_city(folder, "223255", "函南町", "", [
        dict(oaza="平井", number="100", pos=[A]),
        dict(oaza="平井", number="100-1", pos=[A, B]),             # 違う座標が2つ
        dict(oaza="平井", number="100-1-2", pos=[B, B]),           # 同じ座標が2行
        dict(oaza="平井", number="200"),                           # 座標が無い
        dict(oaza="平井", number="300", pos=[(A[0], A[1], "")]),    # 縮尺が空
        dict(oaza="今泉", chome=1, number="4", rsdt=True, pos=[A]),
        dict(oaza="今泉", chome=1, number="5-2", rsdt=True, pos=[A]),
        dict(oaza="今泉", chome=1, number="6", rsdt=True, pos=[A]),
        dict(oaza="今泉", chome=2, number="4", rsdt=True, pos=[A]),
    ])
    write_city(folder, "221015", "静岡市", "葵区", [dict(oaza="平井", number="100", pos=[B]),
                                                dict(oaza="葵の大字", number="7", pos=[B])])
    write_city(folder, "221031", "静岡市", "清水区", [dict(oaza="清水の大字", number="8", pos=[B])])
    write_city(folder, "143821", "箱根町", "", [dict(oaza="仙石原", number="9")], positions=False)
    write_isj(isj, [("田方郡函南町", "今泉一丁目", 4, 1),       # 住居表示の街区
                    ("田方郡函南町", "今泉一丁目", 5, 0),       # 住居表示でない
                    ("田方郡函南町", "平井", 100, 0),
                    ("静岡市清水区", "今泉一丁目", 6, 1)])      # 別の市町の街区
    return folder, isj


# B: 番地ごとに1件。番号は「A-B-C」、丁目は数
def test_parcels_lists_one_per_lot(sources):
    got = by_key(parcels(*sources, "函南町"))
    assert set(got) == {("平井", 0, "100"), ("平井", 0, "100-1"), ("平井", 0, "100-1-2"), ("平井", 0, "200"),
                        ("平井", 0, "300"), ("今泉", 1, "4"), ("今泉", 1, "5-2"), ("今泉", 1, "6"),
                        ("今泉", 2, "4")}


# B: 違う座標の数・座標の有無・縮尺
def test_parcels_positions_and_scale(sources):
    got = by_key(parcels(*sources, "函南町"))
    one = got["平井", 0, "100"]
    assert (one.count, one.scale) == (1, "500")
    assert (one.lat, one.lon) == (pytest.approx(A[0], abs=1e-7), pytest.approx(A[1], abs=1e-7))
    assert got["平井", 0, "100-1"].count == 2
    assert got["平井", 0, "100-1-2"].count == 1
    none = got["平井", 0, "200"]
    assert (none.count, none.lat, none.lon, none.scale) == (0, None, None, "")
    assert got["平井", 0, "300"].scale == ""


# B: 住居表示フラグ1の街区だけを block に使う
def test_parcels_residence_flags(sources):
    got = by_key(parcels(*sources, "函南町"))
    flags = {key: (bool(p.rsdt), bool(p.block)) for key, p in got.items()}
    assert flags["今泉", 1, "4"] == (True, True)
    assert flags["今泉", 1, "5-2"] == (True, False)     # 街区は在るが住居表示でない
    assert flags["今泉", 1, "6"] == (True, False)       # 別の市町の街区
    assert flags["今泉", 2, "4"] == (True, False)       # 別の丁目の街区
    assert flags["平井", 0, "100"] == (False, False)


# B parcels（裁定 B-ハ）: block は、同じ市町・大字・丁目の、住居表示フラグ1の、本番と同じ数の街区で決まる。
# 番地の一覧の rsdt は見ない
@pytest.fixture(scope="module")
def block_sources(tmp_path_factory):
    folder, isj = tmp_path_factory.mktemp("block-parcels"), tmp_path_factory.mktemp("block-isj")
    write_city(folder, "223255", "函南町", "", [
        dict(oaza="今泉", chome=1, number="4", pos=[A]),               # rsdt 偽・街区在り
        dict(oaza="今泉", chome=1, number="4-1", pos=[A]),             # 枝番。本番4の街区
        dict(oaza="今泉", chome=1, number="7-4", pos=[A]),             # 枝番だけが街区の数と同じ
        dict(oaza="今泉", chome=1, number="8", rsdt=True, pos=[A]),    # rsdt 真・街区無し
        dict(oaza="今泉", chome=1, number="9", pos=[A]),               # フラグ0の街区
        dict(oaza="今泉", number="4", pos=[A]),                        # 丁目の無い番地。街区は一丁目
        dict(oaza="今泉", chome=2, number="4", pos=[A]),               # 別の丁目
        dict(oaza="原", number="3", pos=[A]),                          # 丁目の無い大字の街区
        dict(oaza="原", chome=1, number="3", pos=[A]),                 # 丁目の在る番地。街区は丁目なし
        dict(oaza="丹那", number="3", pos=[A]),                        # 別の大字の同じ数
        dict(oaza="平井", number="100", pos=[A]),                      # 別の市町の同じ大字・数
    ])
    write_city(folder, "221015", "静岡市", "葵区", [dict(oaza="平井", number="100", pos=[B]),
                                                dict(oaza="平井", number="200", pos=[B])])
    write_isj(isj, [("田方郡函南町", "今泉一丁目", 4, 1),
                    ("田方郡函南町", "今泉一丁目", 9, 0),
                    ("田方郡函南町", "原", 3, 1),
                    ("静岡市葵区", "平井", 100, 1),
                    ("静岡市清水区", "平井", 200, 1)])      # 同じ市の別の区の街区
    return folder, isj


def test_parcels_block_does_not_look_at_rsdt(block_sources):
    got = by_key(parcels(*block_sources, "函南町"))
    assert {key: (bool(p.rsdt), bool(p.block)) for key, p in got.items()} == {
        ("今泉", 1, "4"): (False, True),
        ("今泉", 1, "4-1"): (False, True),
        ("今泉", 1, "7-4"): (False, False),
        ("今泉", 1, "8"): (True, False),
        ("今泉", 1, "9"): (False, False),
        ("今泉", 0, "4"): (False, False),
        ("今泉", 2, "4"): (False, False),
        ("原", 0, "3"): (False, True),
        ("原", 1, "3"): (False, False),
        ("丹那", 0, "3"): (False, False),
        ("平井", 0, "100"): (False, False),
    }
    ward = by_key(parcels(*block_sources, "静岡市葵区"))
    assert {key: bool(p.block) for key, p in ward.items()} == {("平井", 0, "100"): True, ("平井", 0, "200"): False}


# B parcels（裁定 B-ハ）: 街区と番地の一覧の大字名は、eligible と同じゆれ（竈／竃、ヶ／ケ／ガ／が、空白）を同じとみなす
def test_parcels_block_matches_name_variants(tmp_path):
    folder, isj = tmp_path / "parcels", tmp_path / "isj"
    folder.mkdir()
    isj.mkdir()
    pairs = [  # (番地の一覧の大字, 丁目, 番地, 街区の大字・丁目名, 印)
        ("原ヶ山", 0, "1", "原ケ山", True),
        ("原ケ原", 0, "2", "原ヶ原", True),
        ("千福が丘", 0, "3", "千福ヶ丘", True),
        ("富士ヶ嶺", 0, "4", "富士ガ嶺", True),
        ("竈", 0, "5", "竃", True),
        ("中里", 0, "6", "中 里", True),
        ("富士ヶ丘", 1, "7", "富士ケ丘一丁目", True),
        ("神山", 0, "8", "神ヶ山", False),                 # 字の有無はゆれでない（対照）
    ]
    write_city(folder, "223255", "函南町", "",
               [dict(oaza=oaza, chome=chome, number=number, pos=[A]) for oaza, chome, number, _, _ in pairs])
    write_isj(isj, [("田方郡函南町", town, int(number), 1) for _, _, number, town, _ in pairs])
    got = {p.number: bool(p.block) for p in parcels(folder, isj, "函南町")}
    assert got == {number: flag for _, _, number, _, flag in pairs}


# B「1つの市町の」: 同じ市の別の区・別の市町を混ぜない
def test_parcels_takes_one_city_only(sources):
    got = by_key(parcels(*sources, "静岡市葵区"))
    assert set(got) == {("平井", 0, "100"), ("葵の大字", 0, "7")}
    assert got["平井", 0, "100"].lat == pytest.approx(B[0], abs=1e-7)


# B: 位置の資料が無い市町(実物にある)は、座標の無い番地として返す
def test_parcels_without_position_file(sources):
    got = by_key(parcels(*sources, "箱根町"))
    assert set(got) == {("仙石原", 0, "9")}
    p = got["仙石原", 0, "9"]
    assert (p.lat, p.lon, p.count) == (None, None, 0)


# ---------------------------------------------------------------- eligible(設計§4-2の点で決まる4条件)
LAT0, LON0 = 35.10, 138.90


def at(east, north):
    return LAT0 + north / 111320.0, LON0 + east / (111320.0 * math.cos(math.radians(LAT0)))


def area(name, oaza, north0, north1):
    lat0, lon0 = at(-500, north0)
    lat1, lon1 = at(30000, north1)
    return Region("静岡県", "函南町", name, oaza, box(lon0, lat0, lon1, lat1))


REGIONS = [area("平井", "平井", -500, 500), area("丹那", "丹那", 500, 1500),
           area("今泉1丁目", "今泉", 1500, 2500), area("今泉2丁目", "今泉", 2500, 3500)]


def parcel(number, east, north=0.0, oaza="平井", chome=0, count=1, scale="500", located=True):
    lat, lon = at(east, north) if located else (None, None)
    return Parcel(oaza, chome, str(number), lat, lon, scale, False, False, count if located else 0)


def kept(*found):
    return {p.number for p in eligible(list(found), REGIONS)}


# B eligible④: 同じ大字・丁目に、本番の差が1〜5の別の番地が100m以内にある
@pytest.mark.parametrize("neighbour,east,expected", [
    ("11", 30, True),      # 差1
    ("9", 30, True),       # 差1(小さい方)
    ("15", 30, True),      # 差5
    ("11-3", 30, True),    # 枝番つきでも本番の差で数える
    ("16", 30, False),     # 差6
    ("4", 30, False),      # 差6(小さい方)
    ("10-1", 30, False),   # 本番が同じで枝番だけ違う
    ("11", 95, True),
    ("11", 105, False),
])
def test_eligible_needs_a_neighbouring_lot(neighbour, east, expected):
    assert ("10" in kept(parcel(10, 0), parcel(neighbour, east))) is expected


def test_eligible_alone_is_dropped():
    assert kept(parcel(10, 0)) == set()


@pytest.mark.parametrize("other", [
    parcel(11, 30, oaza="丹那"),                        # 別の大字
    parcel(11, 30, oaza="平井", chome=1),                # 別の丁目
])
def test_eligible_neighbour_must_be_in_the_same_oaza_and_chome(other):
    assert "10" not in kept(parcel(10, 0), other)


# B eligible①②③: 1つずつ欠いた番地は載らない(対照: 欠けていなければ載る)
@pytest.mark.parametrize("target,neighbour_at", [
    (dict(count=2), (30, 0)),                                  # ① 違う座標が2つ
    (dict(located=False), (30, 0)),                            # ① 座標が無い
    (dict(scale=""), (30, 0)),                                 # ② 縮尺が空
    (dict(north=-800), (30, -800)),                            # ③ どの境界にも無い
    (dict(north=1000), (30, 1000)),                            # ③ 別の大字の境界の中
])
def test_eligible_drops_a_lot_missing_one_condition(target, neighbour_at):
    assert "10" in kept(parcel(10, 0), parcel(11, 30))         # 対照
    place = {"east": 0, **target}
    assert "10" not in kept(parcel(10, **place), parcel(11, *neighbour_at))


# B eligible③: 丁目が在れば、境界の名前の丁目も一致する
@pytest.mark.parametrize("north,expected", [(2000, True), (3000, False), (0, False)])
def test_eligible_chome_must_match_the_boundary(north, expected):
    got = kept(parcel(10, 0, north, "今泉", 1), parcel(11, 30, north, "今泉", 1))
    assert ("10" in got) is expected and ("11" in got) is expected


# B eligible④(裁定): 相手は代表点が1つに決まっていれば、ほかの条件は問わない
@pytest.mark.parametrize("north,neighbour", [
    (0, parcel(11, 30, scale="")),               # 相手の縮尺が空
    (-480, parcel(11, 0, north=-520)),           # 相手がどの境界にも無い
])
def test_eligible_partner_only_needs_one_point(north, neighbour):
    assert "10" in kept(parcel(10, 0, north), neighbour)


# B eligible③(裁定): 丁目の無い番地は、同じ大字の丁目の境界の中に在ってもよい
def test_eligible_lot_without_chome_may_sit_in_a_chome_boundary():
    assert kept(parcel(10, 0, 2000, "今泉"), parcel(11, 30, 2000, "今泉")) == {"10", "11"}


# B eligible: 大字の一致は fujiplace と同じゆれ(ヶ／ケ)を同じとみなし、残した物の oaza は Region の文字
def test_eligible_keeps_the_region_spelling():
    lat0, lon0 = at(-500, -500)
    lat1, lon1 = at(500, 500)
    regions = [Region("静岡県", "函南町", "原ケ山", "原ケ山", box(lon0, lat0, lon1, lat1))]
    got = eligible([parcel(10, 0, oaza="原ヶ山"), parcel(11, 30, oaza="原ヶ山")], regions)
    assert sorted(p.number for p in got) == ["10", "11"] and {p.oaza for p in got} == {"原ケ山"}
    exact = eligible([parcel(10, 0, oaza="原ケ山"), parcel(11, 30, oaza="原ケ山")], regions)
    assert sorted(p.number for p in exact) == ["10", "11"] and {p.oaza for p in exact} == {"原ケ山"}


# ---------------------------------------------------------------- ranges(Y3。手計算の合成地形)
MOUNT = cone(3700.0, 8000.0)     # 半径1000mの平らな山頂(3700m)、8000mで0m。先は平地
CENTER = (0.0, -20000.0)         # 剣ヶ峰の南20km。正面の線は北へ進み、y=-10000 で x は観測点の約半分


def wall(half, height):
    """視線の途中(剣ヶ峰から10km)の壁。|x|<=half。"""
    return Box(-half, half, -10100, -9900), height


def run(terrain, *centres):
    got = ranges(terrain, [synth.place(x, y) for x, y in centres])
    assert len(got) == len(centres)
    return [{r: (None if v is None else (int(v[0]), int(v[1]))) for r, v in one.items()} for one in got]


ALL_CLEAR = {50: (100, 100), 100: (100, 100), 200: (100, 100)}


def test_ranges_open_view():
    """遮る物が無ければ、どの半径も全部の点が100。"""
    assert run(Terrain(MOUNT), CENTER) == [ALL_CLEAR]


def test_ranges_hidden_everywhere():
    """高さ2000mの幅4kmの壁: 正面も左右の線も隠れる。"""
    assert run(Terrain(MOUNT, walls=[wall(2000, 2000.0)]), CENTER) == [{50: (0, 0), 100: (0, 0), 200: (0, 0)}]


def test_ranges_side_lines_are_decided_for_each_circle():
    """幅120mの壁。50m・100mの円は正面が全部隠れ、左右の線で見える(100)。200mの円は端の点が正面で見えるので
    左右の線を見ず、隠れた点は0のまま。"""
    got = run(Terrain(MOUNT, walls=[wall(60, 2000.0)]), CENTER)
    assert got == [{50: (100, 100), 100: (100, 100), 200: (0, 100)}]


# 高い壁(|x|<=60)の外に低い壁(|x|<=150、山の上の方だけ見える)。後の壁が上書きする
STEPPED = Terrain(MOUNT, walls=[wall(150, 900.0), wall(60, 2000.0)])


def test_ranges_larger_circle_is_not_below_the_smaller_one():
    """200mの円は端の点が一部だけ見える(約64)ので左右の線を見ないが、最大は100mの円の100にそろえる。"""
    assert run(STEPPED, CENTER) == [{50: (100, 100), 100: (100, 100), 200: (0, 100)}]


def test_ranges_batch_gives_the_same_answer_as_one_by_one():
    """点を使い回しても、答えは1件ずつと同じ。並びは入力の順。"""
    beside, east = (150.0, -20000.0), (20000.0, 0.0)
    together = run(STEPPED, beside, east, CENTER)
    assert together == [run(STEPPED, c)[0] for c in (beside, east, CENTER)]
    assert together[1] == ALL_CLEAR
    near = together[0]
    for radius in (50, 100):
        assert near[radius][0] == 0 and 1 <= near[radius][1] <= 99, near
    assert near[200] == (0, 100)


def test_ranges_edge_of_circle_with_an_unevaluated_point():
    """半径50mの少し外(南53〜75m)の欠損: 50mは出る。100m・200mは未評価の点が混ざるので出さない。"""
    terrain = Terrain(MOUNT, missing=[Box(-400, 400, -20075, -20053)])
    assert run(terrain, CENTER) == [{50: (100, 100), 100: None, 200: None}]


def beside_grid():
    """CENTER の近くで、20m格子のどの列・行からも約10m離れた所。"""
    lat, lon = grid_points(box_lonlat(-100, 100, -20100, -19900), 20.0)
    x, y = synth.xy(lat, lon)
    i = int(np.argmin(np.hypot(x, y - CENTER[1])))
    return float(x[i]) + 10.0, float(y[i]) + 10.0


def test_ranges_includes_the_representative_point_itself():
    """代表点の足元(2m四方)だけが欠損。格子の点は掛からないが、代表点が未評価なのでどの半径も出さない。"""
    cx, cy = beside_grid()
    lat, lon = grid_points(box_lonlat(cx - 5, cx + 5, cy - 5, cy + 5), 20.0)
    assert len(lat) == 0                                   # 前提: 近くに格子の点は無い
    assert run(Terrain(MOUNT), (cx, cy)) == [ALL_CLEAR]     # 対照
    terrain = Terrain(MOUNT, missing=[Box(cx - 2, cx + 2, cy - 2, cy + 2)])
    assert run(terrain, (cx, cy)) == [{50: None, 100: None, 200: None}]


def test_ranges_do_not_count_points_on_the_sea():
    """南半分が海: 海の上の点は数えず、陸の点だけで値を出す。"""
    terrain = Terrain(MOUNT, sea=[Box(-500, 500, -20600, -20010)])
    assert run(terrain, CENTER) == [ALL_CLEAR]


def test_ranges_without_any_evaluated_point():
    terrain = Terrain(MOUNT, sea=[Box(-500, 500, -20500, -19500)])
    assert run(terrain, CENTER) == [{50: None, 100: None, 200: None}]


# ---------------------------------------------------------------- chome_lists(設計§4-1の①〜③)
def of_city(found):
    """市町ごとに分けて返す形でも、大字ごとの形でも読む。"""
    return found.get("函南町", found)


def nums(found, oaza):
    return set(of_city(found).get(oaza, ()))


# B chome_lists: chomes は資料と境界のどちらかに在る丁目。guess は①境界に丁目・②同じ数の本番が無い・③資料に丁目
def test_chome_lists():
    regions = [area(f"今泉{n}丁目", "今泉", 0, 100) for n in (1, 2, 3, 4)]
    regions += [area("原", "原", 0, 100), area("中里1丁目", "中里", 0, 100)]
    found = [parcel(f"{n}0", 0, oaza="今泉", chome=n) for n in (1, 2, 3, 5)]
    found += [parcel("2-3", 0, oaza="今泉", located=False),    # 丁目の無い同じ大字に本番2(座標が無くても数える)
              parcel("30", 0, oaza="今泉"),
              parcel("1", 0, oaza="原")]                      # 別の大字の本番1は関係ない
    chomes, guess = chome_lists(found, regions)
    assert nums(chomes, "今泉") == {1, 2, 3, 4, 5}
    assert nums(chomes, "中里") == {1}
    assert nums(chomes, "原") == set()
    assert nums(guess, "今泉") == {1, 3}                     # 2は本番が在る・4は資料に無い・5は境界に無い
    assert nums(guess, "中里") == set() and nums(guess, "原") == set()


# ---------------------------------------------------------------- write_lots(L3 の形)
def row_parcel(oaza, number, chome=0, rsdt=False, block=False):
    return Parcel(oaza, chome, number, 35.10, 138.90, "500", rsdt, block, 1)


NONE_ALL = {50: None, 100: None, 200: None}
CITY_ROWS = {
    "函南町": [
        (row_parcel("平井", "10"), {50: (0, 3), 100: (0, 5), 200: None}),
        (row_parcel("今泉", "4", chome=1, rsdt=True, block=True), {50: (88, 92), 100: (80, 92), 200: (80, 100)}),
        (row_parcel("平井", "11", rsdt=True), {50: None, 100: (7, 9), 200: None}),
        (row_parcel("平井", "12-1"), NONE_ALL),
        (row_parcel("平井", "13", block=True), {50: (1, 2), 100: (1, 2), 200: (1, 2)}),
    ],
    "静岡市葵区": [(row_parcel("平井", "10"), {50: (100, 100), 100: (100, 100), 200: (100, 100)})],
}
CHOMES = {"函南町": {"今泉": [1, 2]}}
GUESSES = {"函南町": {"今泉": [1]}}


def meta(generated="2026-12-27T10:00:00+09:00", method=None):
    return {"generated": generated, "method": method or {"grid_m": 20},
            "sources": [{"name": "試験の出典", "url": "https://example.invalid/", "date": "2026-12-27"}]}


def read_table(out):
    index = json.loads((out / "index.json").read_text(encoding="utf-8"))
    rows = {}
    for city, entry in index["cities"].items():
        lines = gzip.decompress((out / entry["file"]).read_bytes()).decode("utf-8").splitlines()
        assert entry["rows"] == len(lines), city
        for text in lines:
            fields = text.split("\t")
            assert len(fields) == 10, text
            key = (city, fields[0], fields[1], fields[2])
            assert key not in rows
            rows[key] = fields[3:]
    return index, rows


def files(out):
    return {p.name: p.read_bytes() for p in sorted(out.iterdir()) if p.is_file()}


# B write_lots・L3: index.json と市町ごとの gzip。3つの半径とも値の無い番地は書かない
def test_write_lots_shape(tmp_path):
    write_lots(tmp_path, CITY_ROWS, CHOMES, GUESSES, meta())
    index, rows = read_table(tmp_path)
    assert index["version"] == 1 and index["generated"] == "2026-12-27T10:00:00+09:00"
    assert (index["method"], index["sources"]) == (meta()["method"], meta()["sources"])
    assert {c: {o: sorted(v) for o, v in d.items()} for c, d in index["chomes"].items()} == CHOMES
    assert {c: {o: sorted(v) for o, v in d.items()} for c, d in index["guess"].items()} == GUESSES
    assert rows == {
        ("函南町", "平井", "0", "10"): ["0", "0", "3", "0", "5", "", ""],
        ("函南町", "今泉", "1", "4"): ["1", "88", "92", "80", "92", "80", "100"],
        ("函南町", "平井", "0", "11"): ["0", "", "", "7", "9", "", ""],
        ("静岡市葵区", "平井", "0", "10"): ["0", "100", "100", "100", "100", "100", "100"],
        ("函南町", "平井", "0", "13"): ["1", "1", "2", "1", "2", "1", "2"],      # 街区の印は rsdt に依らない
    }


# B: 同じ入力なら generated のほかは同じバイト(gzip の時刻は0)
def test_write_lots_is_reproducible(tmp_path):
    first, second = "2026-12-27T10:00:00+09:00", "2027-01-02T03:04:05+09:00"
    write_lots(tmp_path / "a", CITY_ROWS, CHOMES, GUESSES, meta(first))
    write_lots(tmp_path / "b", CITY_ROWS, CHOMES, GUESSES, meta(second))
    a, b = files(tmp_path / "a"), files(tmp_path / "b")
    assert set(a) == set(b)
    for name in a:
        if name == "index.json":
            assert a[name] == b[name].replace(second.encode(), first.encode())
        else:
            assert a[name] == b[name], name
            assert a[name][:2] == b"\x1f\x8b" and a[name][4:8] == b"\0\0\0\0", name


# B: 書いた表は fujilot が読める(作る側と引く側の受渡し)
def test_written_table_is_readable_by_fujilot(tmp_path):
    import importlib

    import fujilot

    write_lots(tmp_path, CITY_ROWS, CHOMES, GUESSES, meta())
    importlib.reload(fujilot)
    lots = fujilot.load_lots(tmp_path)
    assert lots.error == ""
    assert lots.find("函南町", "平井", 0, "10") is not None and lots.find("函南町", "今泉", 1, "4") is not None
    assert lots.find("函南町", "平井", 0, "12-1") is None
    assert set(lots.guess("函南町", "今泉")) == {1} and set(lots.chomes("函南町", "今泉")) == {1, 2}


# B: 途中で落ちても、前の出力を半端に壊さない
def test_write_lots_failure_keeps_the_previous_table(tmp_path):
    write_lots(tmp_path, CITY_ROWS, CHOMES, GUESSES, meta())
    before = files(tmp_path)
    changed = {"函南町": [(row_parcel("丹那", "1"), {50: (1, 2), 100: (1, 2), 200: (1, 2)})]}
    with pytest.raises((TypeError, ValueError)):
        write_lots(tmp_path, changed, {}, {}, meta("2027-01-02T00:00:00+09:00", method={"bad": object()}))
    after = files(tmp_path)
    assert {name: after.get(name) for name in before} == before


# ---------------------------------------------------------------- main
# B: --out は必須で、既定の場所を持たない
def test_main_requires_out(tmp_path):
    with pytest.raises(SystemExit) as stop:
        main(["--fujimap", str(tmp_path), "--parcels", str(tmp_path), "--isj", str(tmp_path),
              "--work", str(tmp_path)])
    assert stop.value.code not in (0, None)


# B・Y3: 合成の標高・境界・番地の資料から表まで一続き(実物・通信なし)
def test_main_end_to_end(tmp_path, monkeypatch, capsys):
    fake_world(tmp_path / "fujimap")          # 剣ヶ峰の南8kmは開けた平地(F1 の一続きの試験と同じ地形)
    ring = list(box_lonlat(-300, 300, -8300, -7700).exterior.coords)
    fakemap.write_boundary(tmp_path / "fujimap", [dict(pref="22", city="函南町", name="平井", rings=[ring])])
    folder, isj = tmp_path / "parcels", tmp_path / "isj"
    folder.mkdir()
    isj.mkdir()
    spot = lambda x, y: [(*synth.place(x, y), "500")]
    write_city(folder, "223255", "函南町", "", [
        dict(oaza="平井", number="10", pos=spot(0, -8000)),
        dict(oaza="平井", number="11", rsdt=True, pos=spot(30, -8000)),
        dict(oaza="平井", number="500", pos=spot(0, -7900)),       # 前後の番号が近くに無い
        dict(oaza="平井", number="12", pos=[]),                    # 座標が無い
    ])
    write_isj(isj, [("田方郡函南町", "平井", 10, 1)])      # 裁定 B-ハ: 10 は rsdt 偽・街区在り。11 は rsdt 真・街区無し
    monkeypatch.chdir(bcheck.REPO)
    out = tmp_path / "out"
    code = main(["--fujimap", str(tmp_path / "fujimap"), "--parcels", str(folder), "--isj", str(isj),
                 "--work", str(tmp_path / "work"), "--out", str(out), "--workers", "1", "--cities", "函南町"])
    assert code in (0, None)
    assert capsys.readouterr().out.strip()                       # 終わりに件数と所要を出す
    index, rows = read_table(out)
    values = ["100", "100", "100", "100", "100", "100"]
    assert rows == {("函南町", "平井", "0", "10"): ["1", *values], ("函南町", "平井", "0", "11"): ["0", *values]}
    names = " ".join(s["name"] for s in index["sources"])
    for word in ("地番マスター", "位置参照拡張", "登記所備付地図", "街区レベル位置参照情報", "標高タイル", "e-Stat"):
        assert word in names, word
    assert all(s.get("date") for s in index["sources"])
    assert not (bcheck.REPO / "data" / "fujimap" / "lots").exists()


# B sources の版の日付（裁定 B-ニ）: 対象の市町の zip の中の CSV の日付（zip の記録の日付）。地番マスターは番地の一覧、
# 位置参照拡張と登記所備付地図は代表点のファイルから取り、市町で違う時は「古い日付〜新しい日付」。
# 2つ目の市町には載る番地が無い。CSV の efct_date とファイルの更新時刻は、期待と違う日付のまま
@pytest.mark.parametrize("listed,positioned,listed_date,positioned_date", [
    (((2026, 2, 25), (2024, 4, 27)), ((2025, 3, 10), (2026, 6, 23)),
     "2024-04-27〜2026-02-25", "2025-03-10〜2026-06-23"),
    (((2026, 2, 25), (2026, 2, 25)), ((2026, 6, 23), (2026, 6, 23)), "2026-02-25", "2026-06-23"),
], ids=["市町で違う", "市町で同じ"])
def test_main_source_dates(tmp_path, monkeypatch, listed, positioned, listed_date, positioned_date):
    fake_world(tmp_path / "fujimap")
    ring = lambda x0, x1: [list(box_lonlat(x0, x1, -8300, -7700).exterior.coords)]
    fakemap.write_boundary(tmp_path / "fujimap", [dict(pref="22", city="函南町", name="平井", rings=ring(-300, 300)),
                                                  dict(pref="22", city="清水町", name="堂庭", rings=ring(400, 900))])
    folder, isj = tmp_path / "parcels", tmp_path / "isj"
    folder.mkdir()
    isj.mkdir()
    spot = lambda x, y: [(*synth.place(x, y), "500")]
    write_city(folder, "223255", "函南町", "", [
        dict(oaza="平井", number="10", pos=spot(0, -8000)),
        dict(oaza="平井", number="11", pos=spot(30, -8000)),
    ], listed=listed[0], positioned=positioned[0])
    write_city(folder, "223417", "清水町", "", [dict(oaza="堂庭", number="1", pos=spot(600, -8000))],
               listed=listed[1], positioned=positioned[1])
    write_isj(isj)
    monkeypatch.chdir(bcheck.REPO)
    out = tmp_path / "out"
    code = main(["--fujimap", str(tmp_path / "fujimap"), "--parcels", str(folder), "--isj", str(isj),
                 "--work", str(tmp_path / "work"), "--out", str(out), "--workers", "1", "--cities", "函南町,清水町"])
    assert code in (0, None)
    index, rows = read_table(out)
    assert {key[0] for key in rows} == {"函南町"}            # 前提: 2つ目の市町は載る番地が無い

    def dates(word, without=None):
        found = {s["date"] for s in index["sources"]
                 if word in s["name"] and (without is None or without not in s["name"])}
        assert found, word
        return found

    assert dates("地番マスター", without="位置参照拡張") == {listed_date}
    assert dates("位置参照拡張") == {positioned_date}
    assert dates("登記所備付地図") == {positioned_date}
