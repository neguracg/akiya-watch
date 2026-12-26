"""検証Fの「別の書き方」(docs/research/20261226_fuji/b_check.py) を、engine を読まずに呼ぶための読み込み。

b_check は先頭で engine と fujilib を import するが、independent() と height() が使うのは
fujilib の DEM・KLAT・KLON だけ。ここでは空の engine と、その3つだけを持つ fujilib を
差し込んでから読み込み、読み込んだら差し込みを外す(研究の engine.py・fujilib.py は実行しない)。
"""
import importlib.util
import sys
import types
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
B_CHECK = REPO / "docs" / "research" / "20261226_fuji" / "b_check.py"
FUJIMAP = Path(r"C:\Claude\31_fujimap")
WORK = Path(r"C:\Claude\tmp\akiya-fuji-work")
PEAK = (35.3606, 138.7274)  # 契約T2の剣ヶ峰


def require_real():
    """実物の標高が無い時は skip でなく失敗にする(契約「試験の実行」)。"""
    dem, boundary = FUJIMAP / "data" / "dem" / "14", FUJIMAP / "data" / "boundary"
    if not dem.is_dir() or not list(boundary.glob("estat_*.zip")):
        raise AssertionError(f"標高と境界の実物が無い: {FUJIMAP}")


def load():
    require_real()
    stubs = {"engine": types.ModuleType("engine"), "fujilib": types.ModuleType("fujilib")}
    stubs["fujilib"].DEM = FUJIMAP / "data" / "dem" / "14"
    stubs["fujilib"].KLAT, stubs["fujilib"].KLON = PEAK
    keep = {name: sys.modules.get(name) for name in stubs}
    sys.modules.update(stubs)
    try:
        spec = importlib.util.spec_from_file_location("fuji_bcheck", B_CHECK)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        for name, old in keep.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old
    return module


def trim(module, limit=400):
    """b_check はタイルを文字の表のまま持ち続けるので、増えすぎたら捨てる(次に使う時に読み直す)。"""
    if len(module._tiles) > limit:
        module._tiles.clear()
