"""所在地の文字から、富士山可視度の範囲（町丁・大字・束ね・市町）を選ぶ。契約: docs/tasks/20261226_fuji_contract.md の P。

# @owns 所在地の文字から、富士山可視度の範囲を選ぶ規則
"""
from dataclasses import dataclass


@dataclass
class Place:
    level: str
    name: str
    row: dict | None
    why: str


def choose(index, location, machi):
    raise NotImplementedError
