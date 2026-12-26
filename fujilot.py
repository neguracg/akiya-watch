"""所在地の番地・丁目の略を読み、番地の周りの推定の範囲を引く。契約: docs/tasks/20261227_fuji_f5_contract.md の L。

# @owns 所在地の番地の読み取りと、番地の周りの推定の範囲
"""
from dataclasses import dataclass
from pathlib import Path

LOTS_DIR = Path(__file__).resolve().parent / "data" / "fujimap" / "lots"
LOTS_VERSION = 1
RADII = (50, 100, 200)


@dataclass
class Lot:
    oaza: str
    chome: int
    number: str
    said: bool


@dataclass
class Estimate:
    lo: int
    hi: int
    by: str


class Lots:
    """番地の表。市町ごとのファイルは、使う時に初めて読む。"""

    error = ""

    def find(self, city, oaza, chome, number):
        raise NotImplementedError

    def chomes(self, city, oaza):
        raise NotImplementedError

    def guess(self, city, oaza):
        raise NotImplementedError


def read_lot(location, place, lots=None):
    raise NotImplementedError


def read_chome(location, place):
    raise NotImplementedError


def load_lots(folder=None):
    raise NotImplementedError


def radius(area):
    raise NotImplementedError


def estimate(location, machi, place, area, index, lots):
    raise NotImplementedError
