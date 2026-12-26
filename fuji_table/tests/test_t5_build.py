"""契約T5・T6: 小地域の計算(collect)、表の書き出し(write_table)、実行入口(main)。X4・X5 の表の段。

最後の試験は、合成の 31_fujimap(タイル・境界)から表のファイルまでを一続きで通す(実物・通信なし)。
"""
import json
from datetime import datetime

import numpy as np
import pytest

from fuji_table.build import collect, main, write_table
from fuji_table.regions import Region, grid_points
from fuji_table.rows import table_rows
from fuji_table.tests import bcheck, fakemap, synth
from fuji_table.tests.synth import MISSING, SEA, Box, Terrain, box_lonlat, cone

MOUNT = cone(3700.0, 8000.0)


def region(name, xmin, xmax, ymin, ymax, city="甲市", oaza=None):
    return Region("静岡県", city, name, name if oaza is None else oaza, box_lonlat(xmin, xmax, ymin, ymax))


def plain(t):
    return (t.city, t.name, t.oaza, float(t.grid_m), [int(s) for s in t.scores], [bool(b) for b in t.tops], int(t.unknown))


def by_name(towns):
    out = {t.name: t for t in towns}
    assert len(out) == len(towns)
    return out


def land_count(terrain, geom, step):
    lat, lon = grid_points(geom, step)
    return int((terrain.sample(lat, lon)[1] != SEA).sum()) if len(lat) else 0


FULL = region("全部", 19900, 20100, -100, 100)   # 東。線は西へ向かい、下の欠損を通らない
HALF = region("半分", -100, 100, -16100, -15900)
OUT = region("範囲外", 30000, 30200, -200, 200)
SEA_TOWN = region("海だけ", -100, 100, -25100, -24900)
WORLD = Terrain(MOUNT, sea=[Box(-500, 500, -26000, -24000)],
                missing=[Box(25000, 50000, -5000, 5000), Box(-100, 0, -16100, -15900)])


def mixed_towns():
    return collect(WORLD, [FULL, HALF, OUT, SEA_TOWN])


# T5: 小地域ごとに50m格子。評価した点+未評価の点=陸の格子点。海の上は数えない
def test_collect_counts_every_land_point_once():
    got = by_name(mixed_towns())
    assert set(got) == {"全部", "半分", "範囲外", "海だけ"}
    for r in (FULL, HALF, OUT):
        t = got[r.name]
        assert (t.city, t.oaza, t.grid_m) == ("甲市", r.name, 50)
        assert len(t.scores) == len(t.tops)
        assert len(t.scores) + t.unknown == land_count(WORLD, r.geom, 50) > 0
    assert set(int(s) for s in got["全部"].scores) == {100} and got["全部"].unknown == 0
    assert len(got["半分"].scores) > 0 and got["半分"].unknown > 0
    assert len(got["範囲外"].scores) == 0 and got["範囲外"].unknown > 0
    assert len(got["海だけ"].scores) == 0 and got["海だけ"].unknown == 0


# X4・要件02: 欠損・範囲外・一部未評価・全部海 が、行で 0点にも「全部評価した」にもならない
def test_x4_gaps_survive_into_rows():
    rows = {(r["kind"], r["name"]): r for r in table_rows(mixed_towns())}
    out, half, sea, city = (rows[("大字", "範囲外")], rows[("大字", "半分")], rows[("大字", "海だけ")], rows[("市町", "")])
    assert out["n"] == 0 and out["na"] > 0 and out["min"] is out["med"] is out["max"] is None
    assert half["n"] > 0 and half["na"] > 0
    assert (sea["n"], sea["na"], sea["max"]) == (0, 1, None)
    assert city["na"] == out["na"] + half["na"] + 1 and city["max"] == 100


# T5・X12: 左右の線の確かめは小地域ごと(隣の小地域が見えていても、最大0の小地域は左右を見る)
def test_side_check_is_per_town():
    terrain = Terrain(MOUNT, walls=[(Box(-60, 60, -10100, -9900), 2000.0)])
    got = by_name(collect(terrain, [region("壁の裏", -40, 40, -20100, -19900),
                                    region("東", 19900, 20100, -100, 100)]))
    for t in got.values():
        assert len(t.scores) > 0 and set(int(s) for s in t.scores) == {100} and t.unknown == 0, t.name


# X5・要件03: 範囲の一部の点だけが高い(壁の隙間から見える)時、行の max に出る
def test_x5_a_few_good_points_show_in_max():
    terrain = Terrain(MOUNT, walls=[(Box(-2000, -20, -10100, -9900), 2000.0), (Box(20, 2000, -10100, -9900), 2000.0)])
    towns = collect(terrain, [region("隙間", -200, 200, -20100, -19900)])
    scores = [int(s) for s in towns[0].scores]
    assert set(scores) == {0, 100} and scores.count(0) > scores.count(100)
    row = next(r for r in table_rows(towns) if r["kind"] == "大字")
    assert (row["min"], row["med"], row["max"]) == (0, 0, 100)


def a_grid_point(step):
    lat, lon = grid_points(box_lonlat(-200, 200, -20200, -19800), step)
    x, y = synth.xy(lat, lon)
    i = int(np.argmin(np.hypot(x, y + 20000)))
    return float(x[i]), float(y[i])


# T5: 50m格子で OK・未評価の点が無い(全部海の上)時は12.5m格子で取り直す
def test_retry_with_fine_grid_when_coarse_points_are_all_sea():
    px, py = a_grid_point(50)
    town = region("小島", px - 30, px + 30, py - 30, py + 30)
    terrain = Terrain(MOUNT, sea=[Box(px - 8, px + 8, py - 8, py + 8)])
    assert len(grid_points(town.geom, 50)[0]) == 1
    t = collect(terrain, [town])[0]
    assert t.grid_m == 12.5 and t.unknown == 0
    assert len(t.scores) == land_count(terrain, town.geom, 12.5) > 0


# T5: 境界の中に50mの格子点が無い小地域は12.5m格子。12.5mでも無ければ、点0・未評価0(行で n=0・na=1)
def test_tiny_towns():
    px, py = a_grid_point(50)
    small = region("細い", px + 10, px + 40, py + 10, py + 40)
    qx, qy = a_grid_point(12.5)
    none = region("点なし", qx + 4, qx + 8, qy + 4, qy + 8)
    assert len(grid_points(small.geom, 50)[0]) == 0 and len(grid_points(none.geom, 12.5)[0]) == 0
    got = by_name(collect(Terrain(MOUNT), [small, none]))
    assert got["細い"].grid_m == 12.5 and len(got["細い"].scores) == len(grid_points(small.geom, 12.5)[0]) > 0
    assert len(got["点なし"].scores) == 0 and got["点なし"].unknown == 0
    row = next(r for r in table_rows([got["点なし"]]) if r["kind"] == "大字")
    assert (row["n"], row["na"], row["max"]) == (0, 1, None)


# T5: workers を増やしても同じ結果
def test_workers_do_not_change_the_result():
    one = sorted(plain(t) for t in collect(WORLD, [FULL, HALF, OUT, SEA_TOWN], workers=1))
    two = sorted(plain(t) for t in collect(WORLD, [FULL, HALF, OUT, SEA_TOWN], workers=2))
    assert one == two


# ---------- write_table ----------
META = {"version": 1, "generated": "2026-12-26T12:00:00+09:00", "grid_m": 50,
        "method": {"R": 6371000.0, "K": 0.13},
        "sources": [{"name": "国土地理院 標高タイル", "url": "https://maps.gsi.go.jp/development/ichiran.html",
                     "date": "2026-12-26"}]}
ROW = {"kind": "市町", "city": "函南町", "name": "", "n": 2, "na": 0, "min": 0, "med": 0, "max": 80,
       "n60": 1, "nt": 1, "g": 50, "parts": 1}


# T5・T6: JSON・UTF-8・改行LF。行はそのまま
def test_write_table_shape(tmp_path):
    out = tmp_path / "scores.json"
    write_table(out, [ROW, dict(ROW, city="伊豆の国市")], META)
    raw = out.read_bytes()
    assert b"\r" not in raw
    data = json.loads(raw.decode("utf-8"))
    assert set(data) == {"version", "generated", "grid_m", "method", "sources", "rows"}
    assert data["version"] == 1 and data["grid_m"] == 50
    assert data["rows"] == [ROW, dict(ROW, city="伊豆の国市")]


# T5: 途中で落ちても半端なファイルを残さない(前の表はそのまま。一時ファイルも残さない)
def test_write_table_failure_leaves_nothing_half_written(tmp_path):
    out = tmp_path / "scores.json"
    out.write_bytes(b"previous table")
    rows = [dict(ROW) for _ in range(3000)] + [dict(ROW, n=object())]
    with pytest.raises((TypeError, ValueError)):
        write_table(out, rows, META)
    assert out.read_bytes() == b"previous table"
    assert [p.name for p in tmp_path.iterdir()] == ["scores.json"]
    with pytest.raises((TypeError, ValueError)):
        write_table(tmp_path / "new.json", rows, META)
    assert not (tmp_path / "new.json").exists()


# ---------- main ----------
# T5: --out は必須で、既定の場所を持たない
def test_main_requires_out(tmp_path):
    with pytest.raises(SystemExit) as stop:
        main(["--fujimap", str(tmp_path), "--work", str(tmp_path)])
    assert stop.value.code not in (0, None)


def fake_world(root):
    """剣ヶ峰から南8kmまでの合成タイル。(875,-7000)の周り±100mは値が無い(境界の中=陸の欠損)。
    平地は20m(穴を囲む標高が5m未満だと海とみなすので、内陸の欠損は5m以上の地面に置く。裁定 T-ル)。"""
    profile = ((0.0, 3700.0), (1000.0, 3700.0), (6000.0, 20.0))
    west, north = fakemap.pixel_of(*synth.place(-1500, 800))
    east, south = fakemap.pixel_of(*synth.place(1600, -8600))
    terrain = Terrain(profile)
    for tx in range(int(west // 256), int(east // 256) + 1):
        for ty in range(int(north // 256), int(south // 256) + 1):
            lat, lon = fakemap.tile_latlon(tx, ty)
            z = terrain.sample(lat, lon)[0]
            x, y = synth.xy(lat, lon)
            void = (np.abs(x - 875) <= 100) & (np.abs(y + 7000) <= 100)
            fakemap.write_tile(root, tx, ty, z, void)

    def ring(xmin, xmax, ymin, ymax):
        return list(box_lonlat(xmin, xmax, ymin, ymax).exterior.coords)

    fakemap.write_boundary(root, [
        dict(pref="22", city="函南町", name="甲", rings=[ring(-100, 100, -8100, -7900)]),
        dict(pref="22", city="函南町", name="乙", rings=[ring(750, 1050, -8100, -6850)]),
        dict(pref="22", city="函南町", name="丙", rings=[ring(19900, 20100, -8100, -7900)]),  # タイルの外
    ])


# X4・T5・T6: 一続き。陸の穴とタイルの範囲外は未評価として表に残り、0点や全部評価にならない
def test_main_end_to_end_keeps_gaps_as_unevaluated(tmp_path, monkeypatch, capsys):
    fake_world(tmp_path / "fujimap")
    monkeypatch.chdir(bcheck.REPO)
    out = tmp_path / "out" / "fuji_scores.json"
    out.parent.mkdir()
    code = main(["--fujimap", str(tmp_path / "fujimap"), "--work", str(tmp_path / "work"), "--out", str(out)])
    assert code in (0, None)
    assert capsys.readouterr().out.strip()          # 終わりに件数と所要を出す
    data = json.loads(out.read_bytes().decode("utf-8"))
    assert data["version"] == 1 and data["grid_m"] == 50 and data["method"]
    datetime.fromisoformat(data["generated"])
    assert all(set(s) == {"name", "url", "date"} for s in data["sources"])
    names = " ".join(s["name"] for s in data["sources"])
    assert "国土地理院" in names and "e-Stat" in names
    rows = {(r["kind"], r["city"], r["name"]): r for r in data["rows"]}
    assert set(rows) == {("大字", "函南町", "甲"), ("大字", "函南町", "乙"), ("大字", "函南町", "丙"), ("市町", "函南町", "")}
    a, b, c, city = (rows[("大字", "函南町", "甲")], rows[("大字", "函南町", "乙")],
                     rows[("大字", "函南町", "丙")], rows[("市町", "函南町", "")])
    assert a["n"] > 0 and a["na"] == 0 and a["max"] == 100
    assert b["n"] > 0 and b["na"] > 0                # 穴に触れる線は未評価
    assert c["n"] == 0 and c["na"] > 0 and c["max"] is None
    assert city["n"] == a["n"] + b["n"] and city["na"] == b["na"] + c["na"]
    assert city["max"] == max(a["max"], b["max"])
    assert not (bcheck.REPO / "data" / "fujimap" / "fuji_scores.json").exists()
