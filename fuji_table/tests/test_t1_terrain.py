"""契約T1: 海と陸の欠損の見分け(classify_void)と、標高の口(DemTerrain)の振る舞い(裁定 T-ル を含む)。

DemTerrain は合成の小さなタイルで開く(実物は要らない)。画素の値が画素の中央にあるか角にあるかは
契約に無いので、どちらの読み方でも同じになる点だけを厳密に比べる。
"""
import numpy as np
import pytest

from fuji_table.terrain import classify_void
from fuji_table.tests import fakemap
from fuji_table.tests.conftest import LazyDem
from fuji_table.tests.synth import LAND, MISSING, SEA


def grid(rows):
    """'.'=陸の値あり, 'o'=陸の値なし, ','=境界外の値あり, ' '=境界外の値なし。"""
    a = np.array([list(r) for r in rows])
    return (a == "o") | (a == " "), (a == ".") | (a == "o")


def kinds(rows):
    void, land = grid(rows)
    return np.asarray(classify_void(void, land))


# T1: 値のある画素は、境界の中でも外でも LAND
def test_values_are_land_inside_and_outside():
    k = kinds(["..,,", "..,,"])
    assert k.shape == (2, 4) and k.dtype.kind in "iu"
    assert (k == LAND).all()


# T1: 境界の外の値の無い画素は海。そこへ(値の無い画素をたどって)つながる陸の中の画素も海
def test_void_connected_to_outside_is_sea():
    k = kinds(["    ",
               ".o..",
               ".oo.",
               "...."])
    assert k[0].tolist() == [SEA] * 4
    assert (k[1, 1], k[2, 1], k[2, 2]) == (SEA, SEA, SEA)


# T1 裁定T-イ: 8方向(斜め)だけでつながっても海
def test_void_connected_diagonally_is_sea():
    k = kinds([" ...",
               ".o..",
               "..o.",
               "...."])
    assert (k[0, 0], k[1, 1], k[2, 2]) == (SEA, SEA, SEA)
    assert int((k == LAND).sum()) == 13


# T1・要件02(欠損を0mにしない): 陸の中で閉じた穴は MISSING。境界の外の「値のある」画素に接していても海にしない
def test_enclosed_void_is_missing():
    k = kinds(["o..,, ",
               "...,,,",
               ".oo,,,",
               "......"])
    assert k[0, 0] == MISSING  # 配列の端でも、境界の外の値なしとつながらなければ欠損
    assert (k[2, 1], k[2, 2]) == (MISSING, MISSING)
    assert k[0, 5] == SEA


# ---------- DemTerrain(合成タイル) ----------
TX, TY = 14500, 6480  # どこでもよい3×1枚の範囲
X0, Y0 = TX * 256, TY * 256
HOLE = (10, 12)  # 2枚目の陸の穴(列・行とも)
COAST = 256 * 2  # 1枚目の左端から数えた、海が始まる列


def latlon(u, v):
    """u, v は「画素 i の値が置かれる位置を i」とした座標(範囲の左上の画素が0)。"""
    lat, lon = fakemap.lonlat_of(X0 + np.asarray(u, float) + 0.5, Y0 + np.asarray(v, float) + 0.5)
    return lat, lon


@pytest.fixture(scope="module")
def dem(tmp_path_factory):
    root = tmp_path_factory.mktemp("fakemap")
    cols, rows = np.meshgrid(np.arange(256), np.arange(256))
    fakemap.write_tile(root, TX, TY, 100.0 + cols * 1.0 + rows * 2.0)  # 傾いた平面
    void = np.zeros((256, 256), bool)
    a, b = HOLE
    void[a:b + 1, a:b + 1] = True          # 閉じた陸の穴 → MISSING
    void[100:103, 200:256] = True          # 境界の外の海へ抜ける水路 → SEA
    fakemap.write_tile(root, TX + 1, TY, np.full((256, 256), 100.0), void)
    fakemap.write_tile(root, TX + 2, TY, None)  # 提供の無いタイル(境界の外)= 海
    lat_top, lon_left = fakemap.lonlat_of(X0, Y0)
    lat_bottom, lon_right = fakemap.lonlat_of(X0 + COAST, Y0 + 256)
    ring = [(float(lon_left), float(lat_bottom)), (float(lon_left), float(lat_top)),
            (float(lon_right), float(lat_top)), (float(lon_right), float(lat_bottom))]
    fakemap.write_boundary(root, [dict(pref="22", city="函南町", name="合成", rings=[ring])])
    return LazyDem(root, tmp_path_factory.mktemp("fakework"))


def one(dem, u, v):
    z, kind = dem.sample(*latlon([u], [v]))
    return float(z[0]), int(kind[0])


# T1: sample は引数と同じ形の z(float)と kind(整数)を返す
def test_sample_keeps_shape_and_types(dem):
    u = np.array([[20.0, 30.0, 40.0], [50.0, 60.0, 70.0]])
    z, kind = dem.sample(*latlon(u, np.full(u.shape, 40.0)))
    assert z.shape == kind.shape == (2, 3)
    assert z.dtype.kind == "f" and kind.dtype.kind in "iu"
    assert (kind == LAND).all()


# T1: 周りの4画素で線形に補う(最近傍でない)。平面では半画素ずらすと傾きの半分だけ変わる
def test_linear_interpolation(dem):
    base = one(dem, 50.2, 60.3)[0]
    assert one(dem, 50.7, 60.3)[0] - base == pytest.approx(0.5, abs=0.02)
    assert one(dem, 50.2, 60.8)[0] - base == pytest.approx(1.0, abs=0.02)
    # 値そのものは、中央/角のどちらの置き方でも 平面の値±半画素ぶん(1.5m)に入る
    assert one(dem, 50.0, 60.0)[0] == pytest.approx(100 + 50 + 120, abs=1.6)


# T1: 4画素のどれかが MISSING なら MISSING(z は nan)。穴の外は陸のまま
def test_any_missing_neighbour_makes_missing(dem):
    hole_row = 256 + 11.0
    for u in (9.4, 11.0, 12.2):   # 9.4 は一番近い画素(9)は値ありだが、4画素に穴(10)が入る
        z, kind = one(dem, 256 + u, 11.0)
        assert kind == MISSING and np.isnan(z), u
    for u in (7.0, 14.5):
        assert one(dem, 256 + u, 11.0) == (pytest.approx(100.0, abs=0.01), LAND), u
    assert one(dem, hole_row, 9.4)[1] == MISSING and one(dem, hole_row, 14.5)[1] == LAND


# T1: 沖(4画素とも海)は 0m で SEA。提供の無いタイルは、範囲の中なら海
def test_open_sea_is_zero(dem):
    z, kind = dem.sample(*latlon([COAST + 30.0, COAST + 200.0], [50.0, 200.0]))
    assert kind.tolist() == [SEA, SEA]
    assert z.tolist() == [0.0, 0.0]


# T1: 海岸は海の画素を0mとして補い、種類は最も近い画素で決める(欠損にしない)
def test_coast_interpolates_with_zero_and_nearest_kind(dem):
    u = COAST - 3 + np.arange(0, 121) * 0.05
    z, kind = dem.sample(*latlon(u, np.full(u.shape, 180.0)))
    assert not (kind == MISSING).any()
    assert z[0] == pytest.approx(100.0, abs=0.01) and z[-1] == pytest.approx(0.0, abs=0.01)
    assert (np.diff(z) <= 1e-6).all()
    assert ((z > 55) & (z < 95)).any()          # 海の0mと陸の100mの間を補っている
    assert (kind[z > 52] == LAND).all()         # 重みが半分より陸側 = 一番近い画素は陸
    assert (kind[z < 48] == SEA).all()


# T1 裁定T-イ: 陸の中でも、境界の外の値の無い画素へつながる水路は海(0m)
def test_channel_connected_to_sea_is_sea(dem):
    z, kind = dem.sample(*latlon([256 + 230.0], [101.0]))
    assert int(kind[0]) == SEA and float(z[0]) == 0.0


# T1・要件02: 用意してあるタイルの範囲の外は MISSING(0mの海にしない)。海の側の外も同じ
def test_outside_prepared_tiles_is_missing(dem):
    u = [-300.0, 256 * 3 + 100.0, 100.0, 100.0]
    v = [100.0, 100.0, -300.0, 600.0]
    z, kind = dem.sample(*latlon(u, v))
    assert kind.tolist() == [MISSING] * 4
    assert np.isnan(z).all()


# ---------- 裁定 T-ル: 低い所に囲まれた陸の穴は海 ----------
# 背景は標高100m(全部、境界の中)。穴ごとに、囲む画素の一部だけを低くする。3枚目は提供の無いタイル(本当の海)。
LOW_X, LOW_Y = 14510 * 256, 6480 * 256
SEA_HOLES = {          # 名前: 穴の画素(列, 行)の並び
    "斜め隣が4.99m": [(40, 40)],
    "隣が0m": [(80, 40)],
    "斜めにつながる3画素・低いのは片端の隣だけ(2.9m)": [(120, 40), (121, 41), (122, 42)],
    "1画素おいた隣の穴とは別(こちらは低い)": [(160, 40)],
    "2枚のタイルにまたがる4画素・低いのは右端の隣だけ(3m)": [(254, 80), (255, 80), (256, 80), (257, 80)],
}
MISSING_HOLES = {
    "隣がちょうど5m": [(60, 40)],
    "0mの画素は2つ先(囲んでいない)": [(100, 40)],
    "3×3の穴で、囲む最低は7m": [(u, v) for u in (140, 141, 142) for v in (40, 41, 42)],
    "1画素おいた隣の穴とは別(こちらは100mに囲まれる)": [(162, 40)],
}
LOW_PIXELS = {(41, 41): 4.99, (61, 40): 5.0, (80, 41): 0.0, (102, 40): 0.0, (119, 39): 2.9,
              (139, 40): 7.0, (159, 40): 1.0, (258, 80): 3.0}


def low_latlon(u, v):
    """画素の値は画素の中央の高さ(裁定 T-ニ)。u, v は範囲の左上の画素の中央が0。"""
    return fakemap.lonlat_of(LOW_X + np.asarray(u, float) + 0.5, LOW_Y + np.asarray(v, float) + 0.5)


@pytest.fixture(scope="module")
def low_dem(tmp_path_factory):
    root = tmp_path_factory.mktemp("lowmap")
    z = np.full((256, 512), 100.0)
    void = np.zeros((256, 512), bool)
    z[100:106, 30:36] = 2.0               # 穴の無い低い陸(海にしない)
    for (u, v), height in LOW_PIXELS.items():
        z[v, u] = height
    for cells in list(SEA_HOLES.values()) + list(MISSING_HOLES.values()):
        for u, v in cells:
            void[v, u] = True
    for n in (0, 1):
        part = slice(256 * n, 256 * (n + 1))
        fakemap.write_tile(root, LOW_X // 256 + n, LOW_Y // 256, z[:, part], void[:, part])
    fakemap.write_tile(root, LOW_X // 256 + 2, LOW_Y // 256, None)
    lat_top, lon_left = fakemap.lonlat_of(LOW_X, LOW_Y)
    lat_bottom, lon_right = fakemap.lonlat_of(LOW_X + 512, LOW_Y + 256)
    ring = [(float(lon_left), float(lat_bottom)), (float(lon_left), float(lat_top)),
            (float(lon_right), float(lat_top)), (float(lon_right), float(lat_bottom))]
    fakemap.write_boundary(root, [dict(pref="22", city="函南町", name="合成", rings=[ring])])
    return LazyDem(root, tmp_path_factory.mktemp("lowwork"))


def at_pixels(dem, cells):
    z, kind = dem.sample(*low_latlon([u for u, _ in cells], [v for _, v in cells]))
    return z, kind


# T1・T-ル: 囲む画素(8方向)の最低が5m未満の穴は、かたまり全部が SEA で z は 0.0
@pytest.mark.parametrize("name", list(SEA_HOLES))
def test_low_rimmed_hole_is_sea(low_dem, name):
    z, kind = at_pixels(low_dem, SEA_HOLES[name])
    assert kind.tolist() == [SEA] * len(SEA_HOLES[name])
    assert z.tolist() == [0.0] * len(SEA_HOLES[name])


# T1・T-ル・要件02: 囲む最低が5m以上の穴は、今までどおり MISSING(0mにしない)
@pytest.mark.parametrize("name", list(MISSING_HOLES))
def test_high_rimmed_hole_stays_missing(low_dem, name):
    z, kind = at_pixels(low_dem, MISSING_HOLES[name])
    assert kind.tolist() == [MISSING] * len(MISSING_HOLES[name])
    assert np.isnan(z).all()


# T-ル・T-ニ: 海になった穴は、隣の陸を補う時に0mとして使う。種類は最も近い画素
def test_sea_hole_is_interpolated_as_zero(low_dem):
    z, kind = low_dem.sample(*low_latlon([39.0, 39.25, 39.75], [40.0, 40.0, 40.0]))
    assert z.tolist() == pytest.approx([100.0, 75.0, 0.0], abs=0.01)
    assert kind.tolist() == [LAND, LAND, SEA]


# T-ル: 値のある画素は、5m未満でも陸のまま値も同じ。本当の海は、隣が高くても海のまま
def test_low_rim_rule_changes_nothing_else(low_dem):
    # 欠損のまま残る穴の隣の2画素(7m・5m)は、中央ちょうどを読むと丸めの向きで穴が「周りの4画素」に入る。
    # この2点だけ穴と反対側へ1/4画素ずらして読む(値は 3/4×その画素+1/4×向こう隣の100m)。
    away = {(139, 40): (-0.25, 30.25), (61, 40): (0.25, 28.75)}
    cells = list(LOW_PIXELS) + [(32, 102), (200, 200)]
    values = list(LOW_PIXELS.values()) + [2.0, 100.0]
    points = [(u + away[u, v][0], v) if (u, v) in away else (u, v) for u, v in cells]
    expected = [away[c][1] if c in away else value for c, value in zip(cells, values)]
    # 読む点は、どれも欠損の画素の中央から(縦横の大きい方で)1.25画素以上。丸めがどちらへ倒れても4画素に欠損は入らない
    holes = [p for pixels in MISSING_HOLES.values() for p in pixels]
    assert min(max(abs(u - a), abs(v - b)) for u, v in points for a, b in holes) >= 1.25
    z, kind = at_pixels(low_dem, points)
    assert z.tolist() == pytest.approx(expected, abs=0.01)
    assert (kind == LAND).all()
    z, kind = low_dem.sample(*low_latlon([511.0, 511.25, 511.75, 600.0], [180.0] * 4))
    assert z.tolist() == pytest.approx([100.0, 75.0, 0.0, 0.0], abs=0.01)
    assert kind.tolist() == [LAND, LAND, SEA, SEA]
