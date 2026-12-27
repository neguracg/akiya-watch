"""番地の周りの表を作る道具(fuji_table/lots.py)の、実装担当の自己試験(独立試験 tests/test_lots.py とは別。独立判定には数えない)。

    python -m pytest fuji_table/test_own_lots.py
"""
import numpy as np

from fuji_table.tests import fakemap


# 点を使い回した範囲が、1件ずつ F1 の settle で出した値と同じ(左右の線を見る円を含む)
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
        d, _ = viewscore.distance_bearing(lat0, lon0, lat, lon)
        best = -1
        for radius in lots.RADII:
            pick = d <= radius
            s = viewscore.settle(terrain, np.append(lat[pick], lat0), np.append(lon[pick], lon0))
            assert (s.state == viewscore.OK).all()
            best = max(best, int(s.score.max()))
            assert got[radius] == (int(s.score.min()), best)


# 表を作り直した時に消すのは、前の index.json が指していた表だけ。ほかのファイルは残す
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


# 2回目は途中の結果を使い、同じ表になる。入力が変われば計算し直す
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


# 代表点のファイルが1つも無い時の出典の日付は、地番マスターの幅と同じ(裁定B-ニ)
def test_source_dates_without_positions(tmp_path, monkeypatch):
    import zipfile

    from fuji_table import build, lots

    monkeypatch.setattr(build, "table_meta", lambda dem: {"generated": "g", "method": {}, "sources": []})
    monkeypatch.setattr(lots, "_isj_date", lambda path: "2025-01-01")
    files = []
    for name, date in (("a", (2026, 2, 25)), ("b", (2024, 4, 27))):
        with zipfile.ZipFile(tmp_path / f"{name}.zip", "w") as z:
            z.writestr(zipfile.ZipInfo(f"{name}.csv", date_time=(*date, 0, 0, 0)), "")
        files.append((tmp_path / f"{name}.zip", tmp_path / f"{name}_pos.zip"))
    dates = [s["date"] for s in lots._meta(None, files, [tmp_path])["sources"][:3]]
    assert dates == ["2024-04-27〜2026-02-25"] * 3
