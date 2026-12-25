"""対象を選んだ更新（公開ページを、選んだ収集先だけ取り直して作る経路）。

# @owns 対象を選んだ更新の、対象の選択と、公開物を書く前の守り

契約の正本: docs/tasks/20261226_ho06_contract.md の T。
"""
UNDECIDED = {"homes.co.jp": "#1355", "resort-estate.com": "#1360"}   # 本人の判断待ち。決まるまでの止め具


class Refused(Exception):
    """始める前の条件、または公開物を書く直前の守りに反した。"""


def choose(spec: str, sites: list) -> list:
    raise NotImplementedError
