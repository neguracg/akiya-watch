"""X3(実地形): 出典で見える/見えないと分かっている実在の地点。

座標は docs/research/20261226_fuji/c_known.py(出典は同フォルダ README の C)。山頂は c_known と同じに
半径500m(10m刻み)の最高点へ寄せる。寄せるのに使う標高は b_check.py の height(製品ではない)。
期待: 可視7は点数が1以上、不可視4は0(左右の線まで見る settle の結果。利用者に出る値)。
宝永山(環境省の資料): 沼津市からは愛鷹山に隠れ、富士市・函南町からは分かる。
"""
import numpy as np
import pytest

from fuji_table.viewscore import OK, sees, settle

VISIBLE = [  # 名前, 緯度, 経度, 山頂へ寄せる
    ("達磨山 山頂", 34.9556, 138.8389, True),
    ("十国峠(日金山)", 35.127667, 139.0390, True),
    ("大観山 山頂", 35.1850, 139.0480, True),
    ("日本平(有度山)", 34.973773, 138.465740, True),
    ("大室山(伊東市)", 34.9030, 139.0945, True),
    ("薩埵峠", 35.071694, 138.541167, False),
    ("道の駅 朝霧高原", 35.41331, 138.59119, False),
]
HIDDEN = [
    ("熱海駅", 35.1036083, 139.0774444, False),
    ("箱根湯本駅", 35.233333, 139.103528, False),
    ("湯河原温泉", 35.145278, 139.074444, False),
    ("伊豆急下田駅", 34.6791250, 138.9442222, False),
]
HOEI = (35.34389, 138.75222)  # 出典の座標(2,693m)


def highest_near(oracle, lat, lon, radius):
    steps = np.arange(-radius // 10, radius // 10 + 1) * 10.0
    cells = [(lat + dy / 111000, lon + dx / 91000) for dy in steps for dx in steps]
    return max(cells, key=lambda p: oracle.height(*p))


@pytest.mark.realdem
@pytest.mark.parametrize("name, lat, lon, peak, visible",
                         [(*p, True) for p in VISIBLE] + [(*p, False) for p in HIDDEN],
                         ids=[p[0] for p in VISIBLE + HIDDEN])
def test_x3_known_places(real_dem, oracle, name, lat, lon, peak, visible):
    if peak:
        lat, lon = highest_near(oracle, lat, lon, 500)
    result = settle(real_dem, np.array([lat]), np.array([lon]))
    assert int(result.state[0]) == OK
    score = int(result.score[0])
    assert (score >= 1) if visible else (score == 0), f"{name}: {score}点"


@pytest.mark.realdem
@pytest.mark.parametrize("name, lat, lon, visible", [
    ("沼津駅", 35.1031, 138.8597, False),
    ("富士駅", 35.1514, 138.6510, True),
    ("函南町平井の高台", 35.1020, 138.9900, True),
])
def test_x3_hoei(real_dem, oracle, name, lat, lon, visible):
    top_lat, top_lon = highest_near(oracle, *HOEI, 200)
    assert 2670 <= oracle.height(top_lat, top_lon) <= 2700   # 出典の山頂を指している事
    # 「宝永山が見える」は山頂の1画素でなく山頂部(最高点から100m以内の地表のどこか)が見える事
    around = [(top_lat + dy / 111000, top_lon + dx / 91000)
              for dy in range(-100, 101, 25) for dx in range(-100, 101, 25) if dx * dx + dy * dy <= 10000]
    assert any(sees(real_dem, lat, lon, a, o) for a, o in around) is visible
