"""X2(実地形): 製品の正面の線と、別の書き方(b_check.py の independent。10m刻み・楕円体)を同じ点で比べる。

合格の決め方(設計§7 X2): 差は3.5点以内。0と正の食い違いは、正の側が2点未満の点だけを許し、
件数と点を全部書き出す。比べるのは丸める前の 100×gain/span。
点と別の書き方の値は fixtures/x2_points.json(make_x2_points.py。固定の乱数。製品は使わない)。
b_check は海で切らないので、線が値なしの画素に触れる点は、作る時に外して数えてある。
"""
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from fuji_table.viewscore import OK, look

FIXTURE = json.loads((Path(__file__).with_name("fixtures") / "x2_points.json").read_text(encoding="utf-8"))
KINDS = {"裾野", "海岸", "遠方", "境目・小さい正", "境目・0", "一般"}


@pytest.mark.realdem
def test_x2_matches_the_independent_calculation(real_dem, capsys):
    pts = FIXTURE["points"]
    count = Counter(p["kind"] for p in pts)
    assert set(count) == KINDS and min(count.values()) >= 20 and len(pts) >= 180   # 比べる点が痩せていない事
    result = look(real_dem, np.array([p["lat"] for p in pts]), np.array([p["lon"] for p in pts]))
    state = np.asarray(result.state)
    assert (state == OK).all(), [pts[i] for i in np.flatnonzero(state != OK)]
    gain, span = np.asarray(result.gain, float), np.asarray(result.span, float)
    mine = 100 * gain / span
    theirs = np.array([p["part"] for p in pts])
    diff = np.abs(mine - theirs)
    split = [i for i in range(len(pts)) if (gain[i] > 0) != (theirs[i] > 0)]

    def line(i):
        p = pts[i]
        return f"  {p['kind']} ({p['lat']}, {p['lon']}) 製品 {mine[i]:.3f} / 別 {theirs[i]:.3f}"

    with capsys.disabled():
        print(f"\nX2: {len(pts)}点 {dict(count)}")
        print(f"  線が海か欠損に触れて外した数 {FIXTURE['excluded_sea_lines']}")
        print(f"  差 中央 {np.median(diff):.3f} 95% {np.percentile(diff, 95):.3f} 最大 {diff.max():.3f}")
        print(f"  0と正の食い違い {len(split)}件")
        for i in split:
            print(line(i))
    over = [line(i) for i in range(len(pts)) if not diff[i] <= 3.5]
    assert not over, "差3.5点超:\n" + "\n".join(over)
    bad = [line(i) for i in split if max(mine[i], theirs[i]) >= 2]
    assert not bad, "正の側が2点以上の0/正の食い違い:\n" + "\n".join(bad)
