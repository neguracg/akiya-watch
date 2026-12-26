"""契約T3: 町丁・大字の名前、境界の読込、対象市町、共通の格子。"""
import numpy as np
import pytest
import yaml
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from fuji_table.regions import camp_cities, grid_points, load_regions, oaza_name, town_name
from fuji_table.tests import bcheck, fakemap, synth


# T3 town_name: NFKC・空白を除く・頭の「大字」を除く・「○丁目」の漢数字を数字に。括弧の中は残す
@pytest.mark.parametrize("raw, expected", [
    ("大字上多賀", "上多賀"),
    ("丸の内一丁目", "丸の内1丁目"),
    ("本町十丁目", "本町10丁目"),
    ("本町十二丁目", "本町12丁目"),
    ("緑町二十丁目", "緑町20丁目"),
    ("緑町二十一丁目", "緑町21丁目"),
    ("一丁目", "1丁目"),
    (" 丸の内　三丁目 ", "丸の内3丁目"),
    ("本町１丁目", "本町1丁目"),
    ("牛妻（笹子）", "牛妻(笹子)"),
    ("一色", "一色"),
    ("三ツ沢", "三ツ沢"),
    ("四日町", "四日町"),
])
def test_town_name(raw, expected):
    assert town_name(raw) == expected


# T3 oaza_name: town_name から終わりの括弧と「N丁目」を除く。除くと空になる時は town_name のまま(下田市)
@pytest.mark.parametrize("raw, expected", [
    ("丸の内一丁目", "丸の内"),
    ("大字上多賀", "上多賀"),
    ("牛妻（笹子）", "牛妻"),
    ("西山町（無番地）", "西山町"),
    ("本町二丁目（旧村）", "本町"),
    ("一丁目", "1丁目"),
    ("六丁目", "6丁目"),
    ("三島", "三島"),
])
def test_oaza_name(raw, expected):
    assert oaza_name(raw) == expected


def square(x, y, size=0.01):
    return fakemap.square(x, y, size)


# T3 load_regions: 対象の市町だけ。水面調査区(HCODE 8154)は除く。名前の空の小地域は name・oaza とも空で残す
def test_load_regions(tmp_path):
    fakemap.write_boundary(tmp_path, [
        dict(pref="22", city="下田市", name="一丁目", rings=[square(138.94, 34.67)]),
        dict(pref="22", city="下田市", name="大字白浜", rings=[square(138.96, 34.69)]),
        dict(pref="22", city="下田市", name="", rings=[square(138.98, 34.71)]),
        dict(pref="22", city="下田市", name="港", rings=[square(138.99, 34.65)], hcode=8154),
        dict(pref="22", city="島田市", name="対象でない", rings=[square(138.20, 34.80)]),
        dict(pref="14", city="湯河原町", name="宮上", rings=[square(139.08, 35.15)]),
        dict(pref="19", city="忍野村", name="忍草", rings=[square(138.84, 35.45)]),
    ])
    got = load_regions(tmp_path / "data" / "boundary", ["下田市", "湯河原町", "忍野村"])
    rows = sorted((r.pref, r.city, r.name, r.oaza) for r in got)
    assert rows == sorted([
        ("静岡県", "下田市", "1丁目", "1丁目"),
        ("静岡県", "下田市", "白浜", "白浜"),
        ("静岡県", "下田市", "", ""),
        ("神奈川県", "湯河原町", "宮上", "宮上"),
        ("山梨県", "忍野村", "忍草", "忍草"),
    ])
    geom = next(r.geom for r in got if r.name == "白浜")
    assert geom.contains(Point(138.965, 34.695))
    assert geom.area == pytest.approx(0.0001, rel=1e-6)


# T3 camp_cities: filters.camp.tiers の全市町(tier の名前に依らない)
def test_camp_cities_reads_every_tier(tmp_path):
    path = tmp_path / "urls.yaml"
    path.write_text(yaml.safe_dump({"filters": {"camp": {"tiers": {
        "tier1": ["甲市", "乙町"], "tier2": ["丙市"], "tobichi": ["丁町"]}}}}, allow_unicode=True), encoding="utf-8")
    assert sorted(camp_cities(path)) == sorted(["甲市", "乙町", "丙市", "丁町"])


# 要件01「最新のキャンプ場監視範囲を対象」: 今の urls.yaml の全市町(45)
def test_camp_cities_covers_the_current_watch_area():
    path = bcheck.REPO / "urls.yaml"
    tiers = yaml.safe_load(path.read_text(encoding="utf-8"))["filters"]["camp"]["tiers"]
    expected = {city for tier in tiers.values() for city in tier}
    got = camp_cities(path)
    assert set(got) == expected and len(got) == len(expected)
    assert {"函南町", "静岡市葵区", "下田市", "南伊豆町"} <= expected


def keys(geom, step):
    lat, lon = grid_points(geom, step)
    assert len(lat) == len(lon)
    return set(zip(np.round(lat, 7).tolist(), np.round(lon, 7).tolist()))


# T3 grid_points: 境界の中の点だけ。間隔は step_m(点の数=面積/step²、隣の点まで step_m)
@pytest.mark.parametrize("step", [50.0, 12.5])
def test_grid_spacing_and_containment(step):
    geom = synth.box_lonlat(-2000, 2000, -21500, -18500)   # 4km×3km
    lat, lon = grid_points(geom, step)
    assert len(lat) == pytest.approx(4000 * 3000 / step ** 2, rel=0.04)
    assert all(geom.intersects(Point(o, a)) for a, o in zip(lat, lon))
    x, y = synth.xy(lat, lon)
    for i in range(0, len(x), max(1, len(x) // 40)):
        dist = np.hypot(x - x[i], y - y[i])
        dist[i] = np.inf
        assert dist.min() == pytest.approx(step, rel=0.03)


# T3「共通の格子」: 隣り合う範囲の点は重ならず、合わせると全体の点になる。穴の中には置かない
def test_grid_is_shared_between_neighbours():
    left = box(138.700013, 35.100017, 138.705371, 35.104029)
    right = box(138.705371, 35.100017, 138.711807, 35.104029)
    a, b = keys(left, 50), keys(right, 50)
    assert a and b and not (a & b)
    assert a | b == keys(unary_union([left, right]), 50)
    hole = box(138.701001, 35.101003, 138.703007, 35.103009)
    holed = Polygon(left.exterior.coords, [hole.exterior.coords])
    assert keys(holed, 50) == a - keys(hole, 50)
