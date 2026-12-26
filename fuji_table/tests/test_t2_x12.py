"""X12: 0の境目(①〜⑨)と、契約T2の settle(左右の線を見る条件・未評価の扱い)。

左右の線の手計算: 観測点(0,-20000)から横 s m の目標へ向かう線は、観測点から d m で x = s*d/20000。
d=10,000 の壁の所では ±250→±125m、±500→±250m。d=16,000 の所では ±250→±200m、±500→±400m。
山は cone(3700, 8000): r<=1000 は3700m、r=8000で0m。山頂の仰角は (3700-24.6-2)/19000 = 0.193。
d=10,000 の2,000mの壁の仰角は (2000-6.8-2)/10000 = 0.199 > 0.193 なので、幅の中の線は何も見えない。
"""
import numpy as np
import pytest

from fuji_table.rows import TownPoints, table_rows
from fuji_table.tests.synth import Box, Ring, Terrain, cone, places
from fuji_table.viewscore import AT_SEA, OK, UNKNOWN, look, points, settle

MOUNT = cone(3700.0, 8000.0)
A = (0, -20000)     # 真南
B = (20000, 0)      # 真東
C_WALL_Y = (-10100, -9900)


def wall(xmin, xmax, height=2000.0):
    return (Box(xmin, xmax, *C_WALL_Y), height)


def run(terrain, *spots):
    lat, lon = places(*spots)
    r = settle(terrain, lat, lon)
    return (np.asarray(r.score).tolist(), np.asarray(r.top).astype(bool).tolist(), np.asarray(r.state).tolist())


def front(terrain, spot=A, side_m=0.0):
    lat, lon = places(spot)
    r = look(terrain, lat, lon, side_m=side_m)
    return float(r.gain[0]), float(r.span[0]), int(r.state[0])


def side_score(terrain, side_m):
    gain, span, state = front(terrain, side_m=side_m)
    assert state == OK
    return int(np.asarray(points(np.array([gain]), np.array([span])))[0])


def shoulder(height):
    """山頂3200m → r=3000で2800m → r=10000で0mの斜面に、r=4400〜4600の切り立った肩(高さ height の平ら)を置く。
    肩の仰角 (height-16-2)/15400 ≒ 0.187〜0.194 は、手前の斜面(0.14以下)より上、山頂 0.167 より上。
    手前の面が垂直なので、肩の最初の標本は必ず見え、見える最高の標高はちょうど height(標本の位置に依らない)。
    肩は5km以内なので山頂と同じ山体(麓0m、span 3200)。"""
    return Terrain(((0, 3200), (1000, 3200), (3000, 2800), (10000, 0)), walls=[(Ring(4400, 4600), height)])


# X12①: 低い山体(2,900m)だけが見え、山頂は隠れる → 1点以上(2900/3200=90.6→91)・山頂部は見えない
def test_x12_1_only_the_low_body():
    assert run(shoulder(2900.0), A) == ([91], [False], [OK])


# T2「標高3,000m以上の山体が見えるか」の境目
@pytest.mark.parametrize("height, top", [(2999.0, False), (3000.0, True)])
def test_top_seen_threshold(height, top):
    score, tops, state = run(shoulder(height), A)
    assert (tops, state) == ([top], [OK]) and score[0] > 0


# X12②: 観測点の15〜45m先の10mの土手(仰角0.18〜0.8)が全部を隠す。見える標高差10m/3700=0.27% → 0でなく1点
def test_x12_2_tiny_visible_height_is_one_point():
    terrain = Terrain(MOUNT, walls=[(Ring(19955, 19985), 10.0)])
    gain, span, state = front(terrain)
    assert state == OK and gain == pytest.approx(10.0, abs=1e-6) and span == pytest.approx(3700.0, abs=0.01)
    assert run(terrain, A) == ([1], [False], [OK])


# X12③: 正面の壁(幅±60m)は、左右±250m(壁の所で±125m)の線が外れる → 0にしない
def test_x12_3_side_lines_rescue_from_zero():
    terrain = Terrain(MOUNT, walls=[wall(-60, 60)])
    assert front(terrain)[0] == 0.0
    assert run(terrain, A) == ([100], [True], [OK])


# X12③: ±250は隠れ(壁±180m)、±500の線だけで見える
def test_x12_3_only_the_500m_lines():
    terrain = Terrain(MOUNT, walls=[wall(-180, 180)])
    assert [side_score(terrain, s) for s in (250.0, -250.0)] == [0, 0]
    assert run(terrain, A) == ([100], [True], [OK])


# X12③: 片側の+500か-500の1本だけで見える(どちら側かに依らない)
def test_x12_3_a_single_side_line_is_enough():
    terrain = Terrain(MOUNT, walls=[wall(-2000, 180)])
    assert sorted(side_score(terrain, s) > 0 for s in (500.0, -500.0)) == [False, True]
    assert run(terrain, A) == ([100], [True], [OK])


# T2 settle「点ごとに5本の最大」: ±250は1,200mの壁で一部だけ(約49点)、±500は全部(100点)
def test_side_score_is_the_maximum_of_the_lines():
    terrain = Terrain(MOUNT, walls=[wall(-180, -61, 1200.0), wall(61, 180, 1200.0), wall(-60, 60)])
    assert all(40 <= side_score(terrain, s) <= 60 for s in (250.0, -250.0))
    assert run(terrain, A)[0] == [100]


# X12④: 5本とも隠れる → 0(評価済み)
def test_x12_4_all_five_hidden_is_zero():
    assert run(Terrain(MOUNT, walls=[wall(-2000, 2000)]), A) == ([0], [False], [OK])


# X12⑤・裁定T-ハ: 正面は隠れ、左右の線の途中(d=16,000、片側だけ)に陸の欠損 → ほかの線で見えても未評価
@pytest.mark.parametrize("xs", [(180, 220), (-220, -180)], ids=["東側", "西側"])
def test_x12_5_missing_on_a_side_line_is_unknown(xs):
    terrain = Terrain(MOUNT, walls=[wall(-60, 60)], missing=[Box(*xs, -4100, -3900)])
    assert front(terrain)[2] == OK
    assert run(terrain, A) == ([-1], [False], [UNKNOWN])


# T2 settle 3: 最大が正の時は左右の線を見ない。0の点は0のまま、左右の線の先の欠損で未評価にもしない
def test_side_lines_are_skipped_when_something_is_visible():
    terrain = Terrain(MOUNT, walls=[(Box(9900, 10100, -60, 60), 2000.0)], missing=[Box(180, 220, -4100, -3900)])
    assert run(terrain, A, B) == ([100, 0], [True, False], [OK, OK])
    assert run(terrain, B) == ([100], [True], [OK])   # Bだけなら最大0なので左右を見る


# X12⑥・T2 settle 2: 正面の欠損は未評価。未評価の点は「OKの最大が0か」に入れず、残りのOKの点は左右を見る
def test_x12_6_missing_is_unknown_and_does_not_block_the_check():
    terrain = Terrain(MOUNT, walls=[(Box(9900, 10100, -60, 60), 2000.0)], missing=[Box(-3, 3, -20003, -19997)])
    assert run(terrain, A, B) == ([-1, 100], [False, True], [UNKNOWN, OK])
    mid = Terrain(MOUNT, missing=[Box(-60, 60, -15100, -15000)])
    assert run(mid, A) == ([-1], [False], [UNKNOWN])


# X12⑦: 海の対岸で足元の岸だけが見える → 左右の線まで見ても0
def test_x12_7_own_shore_across_sea_is_zero():
    terrain = Terrain(((0, 3700), (1000, 3700), (10000, 0)), walls=[(Ring(19800, 19900), 45.0)],
                      sea=[Ring(12000, 18000)])
    assert run(terrain, A) == ([0], [False], [OK])


# X12⑧: 裾野(r=12000の斜面、740m)で、50〜150m先の780mの土手に隠れ、足元の斜面だけが見える
#   → (780-約740)/約2960 = 1.3% → 1点・山頂部は見えない
def test_x12_8_only_the_foreground_slope_on_the_skirt():
    terrain = Terrain(((0, 3700), (1000, 3700), (8000, 900), (30000, 20)), walls=[(Ring(11850, 11950), 780.0)])
    assert run(terrain, (0, -12000)) == ([1], [False], [OK])


# X12⑨: 範囲の1点だけが1点で残りは0 → 行は 0〜1(zero にならない)
def test_x12_9_one_point_of_one_keeps_range_zero_to_one():
    terrain = Terrain(MOUNT, walls=[(Ring(19955, 19985), 10.0), (Box(-20100, -19900, -500, 500), 2000.0)])
    score, top, state = run(terrain, A, (-30000, 0))
    assert (score, state) == ([1, 0], [OK, OK])
    row = table_rows([TownPoints("市", "町", "町", 50, score, top, 0)])
    assert {(r["kind"], r["n"], r["na"], r["min"], r["max"], r["nt"]) for r in row} == {
        ("大字", 2, 0, 0, 1, 0), ("市町", 2, 0, 0, 1, 0)}


# T1・T2: 海の上の点は AT_SEA(点数なし)。全部が欠損・海でも落ちない
def test_no_ok_point_at_all():
    terrain = Terrain(MOUNT, sea=[Box(-50, 50, -20050, -19950)], missing=[Box(19950, 20050, -50, 50)])
    assert run(terrain, A, B) == ([-1, -1], [False, False], [AT_SEA, UNKNOWN])
