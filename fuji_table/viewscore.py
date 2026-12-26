"""1点から富士山がどれだけ見えるかの計算。契約 T2。

# @owns 富士山可視度の点数（視線の遮り・山体の範囲・0の決め方）
"""
from dataclasses import dataclass

PEAK = (35.3606, 138.7274)
R = 6371000.0
K = 0.13
EYE = 2.0
RISE = 50.0
CORE = 5000.0
TOP = 3000.0
OK, UNKNOWN, AT_SEA = 0, 1, 2


@dataclass
class Look:
    gain: object
    span: object
    top_seen: object
    state: object


@dataclass
class Settled:
    score: object
    top: object
    state: object


def look(terrain, lat, lon, side_m=0.0):
    raise NotImplementedError


def points(gain, span):
    raise NotImplementedError


def settle(terrain, lat, lon):
    raise NotImplementedError


def sees(terrain, lat, lon, to_lat, to_lon):
    raise NotImplementedError
