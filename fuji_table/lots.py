"""番地の周りの点数の表を作る実行入口。契約: docs/tasks/20261227_fuji_f5_contract.md の B。

# @owns 番地の周りの点数の表の作成手順と書き出し
"""
from dataclasses import dataclass


@dataclass
class Parcel:
    oaza: str
    chome: int
    number: str
    lat: float | None
    lon: float | None
    scale: str
    rsdt: bool
    block: bool
    count: int


def parcels(folder, isj_folder, city):
    raise NotImplementedError


def eligible(parcels, regions):
    raise NotImplementedError


def ranges(terrain, points):
    raise NotImplementedError


def chome_lists(parcels, regions):
    raise NotImplementedError


def write_lots(out, city_rows, chomes, guess, meta):
    raise NotImplementedError


def main(argv=None):
    raise NotImplementedError
