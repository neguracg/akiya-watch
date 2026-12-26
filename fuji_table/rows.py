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


def _row(kind, city, name, members):
    values = sorted(s for t in members for s in t.scores)
    # 点も未評価も無い小地域(境界の中に点が無い・全部海の上)は、未評価1と数える。
    # 0のままだと、それを含む大字・市町が「全部評価した」に見える。
    na = sum(t.unknown if (t.scores or t.unknown) else 1 for t in members)
    g = max(t.grid_m for t in members)
    return {
        "kind": kind, "city": city, "name": name,
        "n": len(values), "na": na,
        "min": values[0] if values else None,
        "med": values[(len(values) - 1) // 2] if values else None,  # 偶数個なら小さい方の実在の値
        "max": values[-1] if values else None,
        "n60": sum(s >= 60 for s in values),
        "nt": sum(sum(1 for top in t.tops if top) for t in members),
        "g": int(g) if g == int(g) else g,
        "parts": len(members),
    }


def table_rows(towns):
    groups = {}
    for t in towns:
        keys = [(2, t.city, "")]
        if t.oaza:
            keys.append((1, t.city, t.oaza))
        if t.name and t.name != t.oaza:
            keys.append((0, t.city, t.name))
        for key in keys:
            groups.setdefault(key, []).append(t)
    kinds = ("町丁", "大字", "市町")
    # 市町名 → 行の種類 → 名前 の順(入力の順に依らない)
    return [_row(kinds[k], city, name, groups[k, city, name])
            for k, city, name in sorted(groups, key=lambda key: (key[1], key[0], key[2]))]
