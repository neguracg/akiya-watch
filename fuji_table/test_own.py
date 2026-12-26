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


# F5: 点を使い回した範囲が、1件ずつ F1 の settle で出した値と同じ(左右の線を見る円を含む)
def test_lot_ranges_equal_the_plain_calculation():
    import math

    from fuji_table import lots, viewscore
    from fuji_table.tests import synth

    walls = [(synth.Box(-150, 150, -10100, -9900), 900.0), (synth.Box(-60, 60, -10100, -9900), 2000.0)]
    terrain = synth.Terrain(synth.cone(3700.0, 8000.0), walls=walls)
    rng = np.random.default_rng(1)
    centres = [synth.place(float(x), float(y)) for x, y in zip(rng.uniform(-500, 500, 12), rng.uniform(-20300, -19700, 12))]
    for (lat0, lon0), got in zip(centres, lots.ranges(terrain, centres)):
        i = np.arange(math.floor((lat0 - 0.003) / lots._DLAT), math.ceil((lat0 + 0.003) / lots._DLAT))
        j = np.arange(math.floor((lon0 - 0.003) / lots._DLON), math.ceil((lon0 + 0.003) / lots._DLON))
        lat, lon = (a.ravel() for a in np.meshgrid(i * lots._DLAT, j * lots._DLON, indexing="ij"))
        d, _ = viewscore._distance_bearing(lat0, lon0, lat, lon)
        best = -1
        for radius in lots.RADII:
            pick = d <= radius
            s = viewscore.settle(terrain, np.append(lat[pick], lat0), np.append(lon[pick], lon0))
            assert (s.state == viewscore.OK).all()
            best = max(best, int(s.score.max()))
            assert got[radius] == (int(s.score.min()), best)


# F5: 表を作り直した時に消すのは、前の index.json が指していた表だけ。ほかのファイルは残す
def test_write_lots_removes_only_its_previous_files(tmp_path):
    from fuji_table import lots

    meta = {"generated": "g", "method": {}, "sources": []}
    row = lambda value: {"函南町": [(lots.Parcel("平井", 0, "1", None, None, "", False, False, 1),
                                  {50: value, 100: value, 200: value})]}
    lots.write_lots(tmp_path, row((1, 2)), {}, {}, meta)
    first = {p.name for p in tmp_path.iterdir()}
    (tmp_path / "keep.tsv.gz").write_bytes(b"x")
    lots.write_lots(tmp_path, row((3, 4)), {}, {}, meta)
    second = {p.name for p in tmp_path.iterdir()}
    assert "keep.tsv.gz" in second and len(second) == 3 and not (first - {"index.json"}) & second


# F5: 2回目は途中の結果を使い、同じ表になる。入力が変われば計算し直す
def test_lot_build_resumes_from_the_saved_parts(tmp_path, monkeypatch, capsys):
    import os

    from fuji_table import lots
    from fuji_table.tests import bcheck, synth, test_lots
    from fuji_table.tests.test_t5_build import fake_world

    fake_world(tmp_path / "fujimap")
    ring = list(synth.box_lonlat(-300, 300, -8300, -7700).exterior.coords)
    fakemap.write_boundary(tmp_path / "fujimap", [dict(pref="22", city="函南町", name="平井", rings=[ring])])
    folder, isj = tmp_path / "parcels", tmp_path / "isj"
    folder.mkdir()
    isj.mkdir()
    spot = lambda x: [(*synth.place(x, -8000), "500")]
    test_lots.write_city(folder, "223255", "函南町", "", [dict(oaza="平井", number="10", pos=spot(0)),
                                                      dict(oaza="平井", number="11", pos=spot(30))])
    test_lots.write_isj(isj)
    monkeypatch.chdir(bcheck.REPO)
    args = ["--fujimap", str(tmp_path / "fujimap"), "--parcels", str(folder), "--isj", str(isj),
            "--work", str(tmp_path / "work"), "--out", str(tmp_path / "out"), "--workers", "2", "--cities", "函南町"]

    def run():
        assert lots.main(args) == 0
        tables = {p.name: p.read_bytes() for p in (tmp_path / "out").glob("*.tsv.gz")}
        return capsys.readouterr().out, tables

    (first_out, first), (second_out, second) = run(), run()
    assert "途中の結果を使用" not in first_out and "途中の結果を使用" in second_out and first == second and first
    listing = folder / "mt_parcel_city223255.csv.zip"
    os.utime(listing, ns=(1, 1))
    assert "途中の結果を使用" not in run()[0]
