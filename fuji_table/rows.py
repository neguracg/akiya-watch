"""点の値から表の行（町丁・大字・市町）を作る。契約 T4。標準ライブラリだけ。

# @owns 富士山可視度の表の行の集計（最小・中央・最大と、未評価の数え方）
"""
from dataclasses import dataclass


@dataclass
class TownPoints:
    city: str
    name: str
    oaza: str
    grid_m: float
    scores: list
    tops: list
    unknown: int


def table_rows(towns):
    raise NotImplementedError
