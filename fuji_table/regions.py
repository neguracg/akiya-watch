"""町丁の境界と名前。契約 T3。

# @owns 町丁・大字の名前のそろえ方と、範囲の中の格子点
"""
from dataclasses import dataclass


@dataclass
class Region:
    pref: str
    city: str
    name: str
    oaza: str
    geom: object


def town_name(raw):
    raise NotImplementedError


def oaza_name(raw):
    raise NotImplementedError


def load_regions(boundary_dir, cities):
    raise NotImplementedError


def camp_cities(urls_yaml):
    raise NotImplementedError


def grid_points(geom, step_m):
    raise NotImplementedError
