"""契約T3: 町丁・大字の名前、境界の読込、対象市町、共通の格子。"""
import numpy as np
import pytest
import yaml
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from fuji_table.regions import camp_cities, grid_points, load_regions, oaza_name, town_name
from fuji_table.rows import TownPoints, table_rows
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


# T3 oaza_name: town_name から終わりの括弧と「N丁目」を除く。「N丁目」を除くと空になる時は「N丁目」を残す(下田市)
@pytest.mark.parametrize("raw, expected", [
    ("丸の内一丁目", "丸の内"),
    ("大字上多賀", "上多賀"),
    ("牛妻（笹子）", "牛妻"),
    ("西山町（無番地）", "西山町"),
    ("本町二丁目（旧村）", "本町"),
    ("一丁目", "1丁目"),
    ("六丁目", "6丁目"),
    ("六丁目（旧岡方村）", "6丁目"),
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


# ---------- 裁定 T-ワ: 町丁コード(KIHON1)が同じ組は、大字名をそろえる ----------
def load_coded(root, records, codes=True):
    """records=[(市, 町丁名, KIHON1, KIHON2)] を合成の境界にして読み、{(市, name): oaza} と Region を返す。"""
    made = [dict(pref="22", city=city, name=name, kihon1=k1, kihon2=k2,
                 rings=[fakemap.square(138.50 + 0.02 * i, 35.00, 0.01)])
            for i, (city, name, k1, k2) in enumerate(records)]
    fakemap.write_boundary(root, made, codes=codes)
    regions = load_regions(root / "data" / "boundary", sorted({r[0] for r in records}))
    assert len(regions) == len(records)
    return {(r.city, r.name): r.oaza for r in regions}, regions


def oaza_of(root, records, codes=True):
    return {name: oaza for (_, name), oaza in load_coded(root, records, codes)[0].items()}


# T-ワ: 00 の無い組は、違う名前が2つ以上あり、全部に共通の頭が2文字以上なら、その頭。name は変えない
def test_shared_head_without_00(tmp_path):
    assert oaza_of(tmp_path, [
        ("富士市", "中之郷かぎあな", "1470", "27"), ("富士市", "中之郷宮町", "1470", "14"),
        ("富士市", "大岡", "0300", "21"), ("富士市", "大岡駅前町", "0300", "02"),   # 素の名前が 00 でない組
    ]) == {"中之郷かぎあな": "中之郷", "中之郷宮町": "中之郷", "大岡": "大岡", "大岡駅前町": "大岡"}


# T-ワ: 00 の小地域があり、ほかの名前がその名前で始まるなら、始まる物をその名前にする(始まらない物はそのまま)
def test_names_starting_with_the_00_name(tmp_path):
    assert oaza_of(tmp_path, [
        ("富士宮市", "上柚野", "9070", "00"), ("富士宮市", "上柚野上条", "9070", "01"),
        ("富士宮市", "別の町", "9070", "02"),                       # 組全体の共通の頭は無い
        ("富士宮市", "今泉", "0530", "00"), ("富士宮市", "原田", "0530", "01"),
        ("下田市", "六丁目", "0160", "00"), ("下田市", "六丁目（旧岡方村）", "0160", "01"),
    ]) == {"上柚野": "上柚野", "上柚野上条": "上柚野", "別の町": "別の町", "今泉": "今泉", "原田": "原田",
           "6丁目": "6丁目", "6丁目(旧岡方村)": "6丁目"}


# T-ワ: KIHON1 が違えば、名前の頭が同じでもまとめない
def test_different_codes_are_not_merged(tmp_path):
    assert oaza_of(tmp_path, [
        ("富士市", "平垣町", "0100", "00"), ("富士市", "平垣本町", "0110", "00"),
        ("富士市", "増川新町", "0120", "00"),
        ("富士市", "北松野八幡町", "1490", "28"), ("富士市", "北松野清水町", "1491", "30"),
    ]) == {"平垣町": "平垣町", "平垣本町": "平垣本町", "増川新町": "増川新町",
           "北松野八幡町": "北松野八幡町", "北松野清水町": "北松野清水町"}


# T-ワ: 共通の頭が1文字なら、まとめない
def test_one_character_head_is_not_merged(tmp_path):
    assert oaza_of(tmp_path, [
        ("沼津市", "本字出口町", "0092", "01"), ("沼津市", "本白銀町", "0092", "05"),
    ]) == {"本字出口町": "本字出口町", "本白銀町": "本白銀町"}


# T-ワ: 違う名前が1つだけの組は、今までの oaza_name のまま(丁目や括弧の付いた名前を大字名にしない)
def test_a_single_distinct_name_is_unchanged(tmp_path):
    made, regions = load_coded(tmp_path, [
        ("沼津市", "大宮町一丁目", "0200", "01"), ("沼津市", "西山町（無番地）", "0210", "01"),
    ])
    assert made == {("沼津市", "大宮町1丁目"): "大宮町", ("沼津市", "西山町(無番地)"): "西山町"}
    # 同じ名前の区画が2つある組
    fakemap.write_boundary(tmp_path / "twice", [
        dict(pref="22", city="沼津市", name="大宮町一丁目", kihon1="0200", kihon2="01",
             rings=[fakemap.square(138.80 + 0.02 * i, 35.00, 0.01)]) for i in range(2)])
    got = load_regions(tmp_path / "twice" / "data" / "boundary", ["沼津市"])
    assert got and {(r.name, r.oaza) for r in got} == {("大宮町1丁目", "大宮町")}


# T-ワ: 丁目の組は今までと同じ(00 が1丁目でも、00 が無くても)
def test_chome_groups_are_unchanged(tmp_path):
    assert oaza_of(tmp_path, [
        ("富士市", "今泉一丁目", "0431", "01"), ("富士市", "今泉二丁目", "0431", "02"),
        ("富士市", "千本緑町一丁目", "0130", "00"), ("富士市", "千本緑町二丁目", "0130", "02"),
    ]) == {"今泉1丁目": "今泉", "今泉2丁目": "今泉", "千本緑町1丁目": "千本緑町", "千本緑町2丁目": "千本緑町"}


# T-ワ: コードの項目が無い・空の小地域は組にしない
@pytest.mark.parametrize("codes", [True, False], ids=["項目が空", "項目が無い"])
def test_missing_codes_are_not_grouped(tmp_path, codes):
    assert oaza_of(tmp_path, [
        ("富士市", "中之郷かぎあな", "", ""), ("富士市", "中之郷宮町", "", ""),
        ("富士市", "今泉一丁目", "", ""),
    ], codes=codes) == {"中之郷かぎあな": "中之郷かぎあな", "中之郷宮町": "中之郷宮町", "今泉1丁目": "今泉"}


# T-ワ: 市町が違えば、同じコードでもまとめない
def test_same_code_in_another_city_is_not_merged(tmp_path):
    assert oaza_of(tmp_path, [
        # 南伊豆町にする理由: 西伊豆町は T-カ の訂正の一覧にあり、誤字の町丁が無い合成データでは読込が止まる(T-ヨ)
        ("南伊豆町", "田子大田子", "0010", "01"), ("下田市", "田子道西", "0010", "02"),
    ]) == {"田子大田子": "田子大田子", "田子道西": "田子道西"}


# T-ワ・T4・X4: そろえた大字の行は、細分の全部の点から n・na・min・max・med を出す。町丁の行は残る
def test_grouped_oaza_reaches_the_rows(tmp_path):
    _, regions = load_coded(tmp_path, [
        ("富士市", "中之郷かぎあな", "1470", "27"), ("富士市", "中之郷宮町", "1470", "14"),
        ("富士市", "中之郷小池", "1470", "15"),
    ])
    values = {"中之郷かぎあな": ([0, 0, 0], 0), "中之郷宮町": ([90, 70], 2), "中之郷小池": ([], 0)}
    towns = [TownPoints(r.city, r.name, r.oaza, 50, values[r.name][0], [s > 0 for s in values[r.name][0]],
                        values[r.name][1]) for r in regions]
    rows = {(r["kind"], r["name"]): r for r in table_rows(towns)}
    assert set(rows) == {("町丁", "中之郷かぎあな"), ("町丁", "中之郷宮町"), ("町丁", "中之郷小池"),
                         ("大字", "中之郷"), ("市町", "")}
    top = rows[("大字", "中之郷")]
    # 点は 0,0,0,70,90(中央は0)。未評価は 宮町の2 + 点の無い小池の1
    assert (top["n"], top["na"], top["min"], top["med"], top["max"], top["n60"], top["parts"]) == (5, 3, 0, 0, 90, 2, 3)
    assert rows[("町丁", "中之郷宮町")]["max"] == 90 and rows[("町丁", "中之郷かぎあな")]["max"] == 0


# ---------- 裁定 T-カ: 境界データの誤字の訂正(西伊豆町「宇九須月原」→「宇久須月原」)。止める条件は T-ヨ ----------
# T-カ: load_regions で正しい名前になり、同じ町丁コードの宇久須の細分と同じ大字になる。town_name・oaza_name の答えは変えない
def test_typo_in_boundary_is_corrected_by_load_regions_only(tmp_path):
    made, _ = load_coded(tmp_path, [
        ("西伊豆町", "宇九須月原", "0060", "01"), ("西伊豆町", "宇久須浜", "0060", "02"),
        ("西伊豆町", "宇久須神田", "0060", "03"),
        ("下田市", "宇九須月原", "0060", "01"),   # 訂正の一覧は市町つき。ほかの市町の同じ名前は直さない
    ])
    assert made == {("西伊豆町", "宇久須月原"): "宇久須", ("西伊豆町", "宇久須浜"): "宇久須",
                    ("西伊豆町", "宇久須神田"): "宇久須", ("下田市", "宇九須月原"): "宇九須月原"}
    assert town_name("宇九須月原") == "宇九須月原" and oaza_name("宇九須月原") == "宇九須月原"


# T-カ・T-ヨ: 西伊豆町が境界データに在るのに元の名前が無い(配布元で直された場合を含む)時は、例外で止まる
def test_missing_typo_name_stops_when_the_city_is_present(tmp_path):
    fakemap.write_boundary(tmp_path, [
        dict(pref="22", city="西伊豆町", name=name, kihon1="0060", kihon2=k2,
             rings=[fakemap.square(138.78 + 0.02 * i, 34.80, 0.01)])
        for i, (name, k2) in enumerate([("宇久須月原", "01"), ("宇久須浜", "02")])])
    with pytest.raises(Exception) as stop:
        load_regions(tmp_path / "data" / "boundary", ["西伊豆町"])
    if isinstance(stop.value, NotImplementedError):   # 未実装を「止まった」に数えない
        raise stop.value


# T-カ・T-ヨ: 西伊豆町が境界データに無ければ止まらない(対象の一覧に西伊豆町が在っても)
def test_missing_typo_name_does_not_stop_without_the_city(tmp_path):
    fakemap.write_boundary(tmp_path, [
        dict(pref="22", city="下田市", name="白浜", rings=[fakemap.square(138.96, 34.69, 0.01)])])
    got = load_regions(tmp_path / "data" / "boundary", ["下田市", "西伊豆町"])
    assert [(r.city, r.name, r.oaza) for r in got] == [("下田市", "白浜", "白浜")]


# ---------- 裁定 T-ナ: 町名の終わりの漢数字は丁目の数に取り込まない(丁目の数は正しい漢数字の形 1〜99 の一番後ろだけ) ----------
@pytest.mark.parametrize("raw, name, oaza", [
    *[(f"与一{kanji}丁目", f"与一{n}丁目", "与一") for n, kanji in enumerate("一二三四五六", 1)],
    ("与一十二丁目", "与一12丁目", "与一"),       # 丁目が2桁
    *[(f"本町{kanji}丁目", f"本町{n}丁目", "本町") for n, kanji in enumerate("一二三四五六七八九", 1)],
    ("本町十丁目", "本町10丁目", "本町"),
    ("本町十一丁目", "本町11丁目", "本町"),
    ("本町二十丁目", "本町20丁目", "本町"),
    ("本町二十一丁目", "本町21丁目", "本町"),
    ("本町九十九丁目", "本町99丁目", "本町"),
])
def test_chome_number_is_only_a_valid_kanji_number(raw, name, oaza):
    assert (town_name(raw), oaza_name(raw)) == (name, oaza)


# T-ナ: load_regions を通しても大字は「与一」
def test_load_regions_keeps_a_town_name_ending_in_a_numeral(tmp_path):
    made, _ = load_coded(tmp_path, [
        ("静岡市葵区", "与一一丁目", "0100", "01"), ("静岡市葵区", "与一六丁目", "0100", "06"),
    ])
    assert made == {("静岡市葵区", "与一1丁目"): "与一", ("静岡市葵区", "与一6丁目"): "与一"}
