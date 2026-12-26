"""契約T2 の look・points・sees。X1(平地・1つの壁・曲率だけ・登り返し・宝永山形・裾野・海の対岸)。

手計算の式(契約T2)
  見かけの高さ h(d) = z - (1-K)d^2/(2R) = z - c*d^2,  c = 0.87/(2*6371000) = 6.828e-8
  目 = 観測点の標高 + 2。見かけの仰角 a(d) = (h(d) - 目) / d
  0mの平地だけなら a(d) = -c*d - 2/d。最大は d = sqrt(2/c) = 5,412m(水平線)で a = -7.39e-4
観測点は剣ヶ峰の真南 D m(座標は (0, -D))。観測点から d m の所は、剣ヶ峰から r = D - d m。
見え始めの標高は a(d) の直線と斜面の交点(2次式。自己検査は selfcheck.py が円の幾何で解き直す)。
許す幅は、製品の標本の位置が決まっていない事による1標本分(30m×傾き)だけ。見え始めの所だけでなく、
頂上や肩の「角」にも掛かる: 角は標本に乗るとは限らず、角の先の平らな面の標本は手前の標本に隠れ得るので、
見える最高の標高は角の値より1標本分まで低くなる(裁定 T-ヲ)。
"""
import numpy as np
import pytest

from fuji_table.tests import synth
from fuji_table.tests.synth import Box, Ring, Terrain, cone, places
from fuji_table.viewscore import AT_SEA, OK, UNKNOWN, look, points, sees


def one(terrain, x, y, **kw):
    lat, lon = places((x, y))
    r = look(terrain, lat, lon, **kw)
    return float(r.gain[0]), float(r.span[0]), bool(r.top_seen[0]), int(r.state[0])


def score(gain, span):
    return int(np.asarray(points(np.array([gain]), np.array([span])))[0])


# ---------- points ----------
# T2 points: 0以下は0。正は 100×gain/span を四捨五入(.5は切り上げ)し、1〜100。正の値は最低1
def test_points_rounding_and_floor():
    cases = [  # gain, span, 期待
        (0.0, 3000.0, 0), (-5.0, 3000.0, 0),
        (0.001, 3000.0, 1), (4.0, 1000.0, 1),            # 0.00003%・0.4% → 最低1
        (5.0, 1000.0, 1), (14.0, 1000.0, 1),             # 0.5→1、1.4→1
        (3.0, 200.0, 2), (5.0, 200.0, 3), (9.0, 200.0, 5),   # 1.5→2、2.5→3、4.5→5(偶数への丸めでない)
        (125.0, 1000.0, 13), (124.0, 1000.0, 12),
        (999.0, 1000.0, 100), (994.0, 1000.0, 99), (1000.0, 1000.0, 100), (1001.0, 1000.0, 100),
    ]
    gain = np.array([c[0] for c in cases])
    span = np.array([c[1] for c in cases])
    got = np.asarray(points(gain, span))
    assert got.dtype.kind in "iu"
    assert got.tolist() == [c[2] for c in cases]


# ---------- X1 ----------
HILL = cone(3700.0, 10000.0)  # r<=1000 は3700mの平ら、r=10000で0m(傾き 3700/9000=0.4111)


# X1 平地: 障害物の無い平地からは麓まで見える。麓=平地0m、頂上=3700m
def test_flat_plain_sees_whole_mountain():
    gain, span, top, state = one(Terrain(HILL), 0, -20000)
    assert state == OK and top is True
    assert span == pytest.approx(3700.0, abs=0.01)
    assert 3686.0 <= gain <= 3700.0 + 1e-6      # 水平線の下の裾1.5m + 頂上の角の1標本分12.4m
    assert score(gain, span) == 100


# X1 曲率だけ: 60km先の400mの山。z=0.08(d-54000) が a(d)=-7.39e-4 の線を越えるのは z=176m
#   → gain 221〜226(頂上の角の1標本分2.4mを含む)、span 400、55〜57点。屈折なし(K=0)なら約48点、曲率なしなら100点になる
def test_curvature_and_refraction_only():
    terrain = Terrain(cone(400.0, 6000.0))
    gain, span, top, state = one(terrain, 0, -60000)
    assert state == OK and top is False          # 3000m未満
    assert span == pytest.approx(400.0, abs=0.01)
    assert 221.4 <= gain <= 226.7
    assert score(gain, span) in (55, 56, 57)


# X1 1つの壁: 手前2,000〜2,100mの高さ202mの壁(最大の仰角0.0989〜0.0999)。斜面 z=0.4111(d-10000) は
#   d=13,210〜13,253m(z=1,320〜1,337m)から上が見える。頂上の角の1標本分12.4mを含め gain 2,349〜2,392、63〜65点。壁は山体に数えない
def test_one_wall_hides_the_lower_part():
    terrain = Terrain(HILL, walls=[(Box(-500, 500, -18000, -17900), 202.0)])
    gain, span, top, state = one(terrain, 0, -20000)
    assert state == OK and top is True
    assert span == pytest.approx(3700.0, abs=0.01)
    assert 2349.0 <= gain <= 2393.0
    assert score(gain, span) in (63, 64, 65)


# X1 1つの壁: 450mの壁(仰角0.222)は山頂(0.193)より高い → 何も見えない
def test_one_wall_hides_everything():
    terrain = Terrain(HILL, walls=[(Box(-500, 500, -18000, -17900), 450.0)])
    gain, span, top, state = one(terrain, 0, -20000)
    assert (gain, top, state) == (0.0, False, OK)
    assert score(gain, span) == 0


def col_terrain(col, ridge):
    """山頂3700m → r=7900〜8100で col m の鞍部 → r=9800〜10200で ridge m の尾根 → r=14000で0m。"""
    return Terrain(((0, 3700), (1000, 3700), (7900, col), (8100, col), (9800, ridge), (10200, ridge), (14000, 0)))


# X1 登り返し: 5kmより外で400m登り返すので山体は鞍部500mまで(span 3,200)。尾根900m(仰角0.0910)の
#   上に見えるのは z=0.4638d-5111.6 の d>=13,751m(z>=1,266m) → 頂上の角の1標本分13.9mを含め gain 2,420〜2,451、76〜77点
def test_rise_beyond_5km_ends_the_mountain_at_the_saddle():
    gain, span, top, state = one(col_terrain(500, 900), 0, -20000)
    assert state == OK and top is True
    assert span == pytest.approx(3200.0, abs=0.01)
    assert 2420.0 <= gain <= 2452.0
    assert score(gain, span) in (76, 77)


# T2「50m以上の登り返し」: 40mの尾根では切らない(麓0m)。尾根の面(0→540m)と z>=691m より上が見える。
#   尾根の角(2.8m)と頂上の角(13.9m)の1標本分を含め gain 3,528〜3,564 → 95〜96点
def test_small_rise_does_not_cut():
    gain, span, top, state = one(col_terrain(500, 540), 0, -20000)
    assert state == OK
    assert span == pytest.approx(3700.0, abs=0.01)
    assert 3528.0 <= gain <= 3566.0
    assert score(gain, span) in (95, 96)


# T2「50m以上」の境目: ちょうど50mは切る、49mは切らない
@pytest.mark.parametrize("ridge, span_expected", [(550.0, 3200.0), (549.0, 3700.0)])
def test_rise_threshold_is_inclusive(ridge, span_expected):
    span = one(col_terrain(500, ridge), 0, -20000)[1]
    assert span == pytest.approx(span_expected, abs=0.01)


# X1 宝永山形・T2「5km以内は登り返しがあっても山体」: r=3000で2500m→r=4000で2700mのこぶ。麓は0mのまま。
#   こぶ(仰角0.1686)の上に見えるのは z=0.6316d-8300 の d>=17,979m(z>=3,055m)。
#   こぶの最初の標本(d=15,900〜15,930)で見え始めが約7m下がり得る → こぶの角13.7mと頂上の角18.9mの1標本分を含め gain 3,307〜3,371、89〜91点。こぶの手前で切ってしまうと span は1,200になる
def test_bump_within_5km_stays_in_the_mountain():
    terrain = Terrain(((0, 3700), (1000, 3700), (2900, 2500), (3100, 2500), (3900, 2700), (4100, 2700), (10000, 0)))
    gain, span, top, state = one(terrain, 0, -20000)
    assert state == OK and top is True
    assert span == pytest.approx(3700.0, abs=0.01)
    assert 3307.0 <= gain <= 3373.0
    assert score(gain, span) in (89, 90, 91)


SLOPE = ((0, 3700), (1000, 3700), (8000, 900), (30000, 20))  # 下の斜面は傾き0.04


# X1 裾野の観測点: r=12000の斜面上(標高740m)。下の斜面も上の斜面も仰角が増え続け、全部見える → 100点。
#   麓は観測点側の足元(740〜740.4m)で、固定の200mではない。d=11,000の台地の角は標本に乗らないと
#   1標本分(30m×0.4=12m)まで低く止まる(裁定 T-ヲ。10,990m の3,696mが 11,020m の3,700mを隠す)
def test_observer_on_the_skirt_counts_its_own_slope():
    gain, span, top, state = one(Terrain(SLOPE), 0, -12000)
    assert state == OK and top is True
    assert 2959.5 <= span <= 2960.01
    assert span - 12.5 <= gain <= span + 0.01
    assert score(gain, span) == 100


def shore_terrain(wall=False, coast=0.0, gap=True):
    """剣ヶ峰側の岸(r=10000〜12000、標高 coast)→ 海(r=12000〜18000)→ 観測点側の岸(0m)。"""
    profile = ((0, 3700), (1000, 3700), (10000, coast), (12000, coast), (12001, 0), (60000, 0))
    walls = [(Ring(19800, 19900), 45.0)] if wall else []
    return Terrain(profile, walls=walls, sea=[Ring(12000, 18000)] if gap else [])


# X1 海の対岸・T2「先に海に出たら手前まで。麓は0m」: 対岸が標高100mの台地でも麓は海面(span 3700)。
#   台地の手前の端(d=8,000、仰角0.0117)が斜面の下(z=100〜127)を隠す → 頂上の角の1標本分12mを含め gain 3,661〜3,685
def test_across_the_sea_foot_is_sea_level():
    gain, span, top, state = one(shore_terrain(coast=100.0), 0, -20000)
    assert state == OK and top is True
    assert span == pytest.approx(3700.0, abs=0.01)
    assert 3661.0 <= gain <= 3688.0
    assert score(gain, span) in (99, 100)


# X12⑦: 足元の岸の45mの土手(仰角0.215以上)が山(0.193)を隠す。見えるのは自分の岸だけ → 0
def test_only_own_shore_visible_across_sea_is_zero():
    gain, span, top, state = one(shore_terrain(wall=True), 0, -20000)
    assert (gain, top, state) == (0.0, False, OK)
    assert score(gain, span) == 0


# X12⑦の対: 海が無ければ同じ土手は山体の一部(登り返し45m<50m)。45/3700=1.2% → 1点
def test_same_bank_without_sea_is_part_of_the_mountain():
    gain, span, top, state = one(shore_terrain(wall=True, gap=False), 0, -20000)
    assert state == OK and top is False
    assert gain == pytest.approx(45.0, abs=0.5)
    assert score(gain, span) == 1


# ---------- 状態 ----------
# T2: 観測点が海 → AT_SEA。欠損(観測点だけ・線の途中・壁の後ろ・目標の近く) → UNKNOWN。gain は nan、top は偽
@pytest.mark.parametrize("terrain, expected", [
    (Terrain(HILL, sea=[Box(-30, 30, -20030, -19970)]), AT_SEA),
    (Terrain(HILL, missing=[Box(-3, 3, -20003, -19997)]), UNKNOWN),
    (Terrain(HILL, missing=[Box(-60, 60, -15100, -15000)]), UNKNOWN),
    (Terrain(HILL, walls=[(Box(-500, 500, -18000, -17900), 450.0)], missing=[Box(-60, 60, -3100, -3000)]), UNKNOWN),
    (Terrain(HILL, missing=[Box(-60, 60, -400, -300)]), UNKNOWN),
], ids=["海の上の観測点", "観測点の欠損", "途中の欠損", "隠れた先の欠損", "目標の近くの欠損"])
def test_states_without_a_value(terrain, expected):
    gain, _, top, state = one(terrain, 0, -20000)
    assert state == expected
    assert np.isnan(gain) and top is False


# T2: まとめて計算しても1点ずつと同じ(線の長さが違う点を混ぜる)
def test_many_points_equal_one_by_one():
    terrain = Terrain(HILL, walls=[(Box(-500, 500, -18000, -17900), 202.0)], missing=[Box(900, 1100, -31000, -30000)])
    spots = [(0, -20000), (0, -12000), (1500, -45000), (20000, 0)]
    lat, lon = places(*spots)
    together = look(terrain, lat, lon)
    for i, (x, y) in enumerate(spots):
        gain, span, top, state = one(terrain, x, y)
        assert int(together.state[i]) == state and bool(together.top_seen[i]) == top
        if state == OK:
            assert float(together.gain[i]) == pytest.approx(gain, abs=0.5)
            assert float(together.span[i]) == pytest.approx(span, abs=0.5)


# ---------- 線の引き方と標本 ----------
# T2: 標本は2kmまで10m・10kmまで20m・以遠30mおき以下。近くを飛ばさない。目標の30m以内まで
def test_sample_spacing():
    rec = synth.Recorder()
    D = 25000.0
    lat, lon = places((0, -D))
    look(rec, lat, lon)
    plat, plon = rec.points()
    x, y = synth.xy(plat, plon)
    d = y + D
    on_line = (np.abs(x) < 2.0) & (d > 0.5) & (d < D + 1.0)
    ds = np.unique(np.round(d[on_line], 2))
    previous = np.concatenate(([0.0], ds[:-1]))
    allowed = np.where(ds <= 2000.5, 10.0, np.where(ds <= 10000.5, 20.0, 30.0))
    assert (ds - previous <= allowed + 0.5).all()
    assert D - ds[-1] <= 30.0 + 0.5


# T2 side_m: 目標は剣ヶ峰から視線に直角に side_m。正と負は反対側(どちらが左かは契約に無いので決めない)
@pytest.mark.parametrize("offset", [250.0, 500.0])
def test_side_lines_aim_beside_the_summit(offset):
    hit = []
    for side in (offset, -offset):
        rec = synth.Recorder()
        lat, lon = places((0, -20000))
        look(rec, lat, lon, side_m=side)
        x, y = synth.xy(*rec.points())
        east, west = np.hypot(x - offset, y).min(), np.hypot(x + offset, y).min()
        assert min(east, west) <= 31.0
        hit.append("east" if east < west else "west")
    assert sorted(hit) == ["east", "west"]


# ---------- sees ----------
def seen(terrain, target_xy, observer=(0, -20000)):
    a, b = synth.place(*observer), synth.place(*target_xy)
    return sees(terrain, a[0], a[1], b[0], b[1])


# T2 sees: 平地では水平線(5,412m)の先の地表は隠れる。K=0(水平線5,048m)なら5,200mは見えない
def test_sees_on_flat_ground_stops_at_the_horizon():
    flat = Terrain()
    assert seen(flat, (0, -15500)) is True      # 4,500m先
    assert seen(flat, (0, -14800)) is True      # 5,200m先
    assert seen(flat, (0, -13500)) is False     # 6,500m先


# T2 sees: 100mの壁(4km先、仰角0.024)は、8km先の平地を隠すが、8km先の標高500mの斜面の点(仰角0.062)は隠さない
def test_sees_over_and_behind_a_wall():
    wall = (Box(-200, 200, -16000, -15900), 100.0)
    assert seen(Terrain(walls=[wall]), (0, -12000)) is False
    # r=13000(観測点から7km)で0m → r=12000(目標)で500m。手前から仰角が増え続けるので目標は見える
    hill = Terrain(((0, 500), (12000, 500), (13000, 0)), walls=[wall])
    assert seen(hill, (0, -12000)) is True
