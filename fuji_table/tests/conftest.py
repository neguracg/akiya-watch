"""F1(富士山可視度の計算と表)の独立試験の共通部品。契約: docs/tasks/20261226_fuji_contract.md の T。"""
import pytest

from fuji_table.tests import bcheck


def pytest_configure(config):
    config.addinivalue_line("markers", "realdem: 31_fujimap の標高と境界の実物が要る(無ければ失敗。skip にしない)")


def open_dem(fujimap_dir, work_dir):
    """統括の補い: 実物を開く入口は DemTerrain.open(fujimap_dir, work_dir)。骨組みには無い。"""
    from fuji_table.terrain import DemTerrain

    if not hasattr(DemTerrain, "open"):
        raise NotImplementedError("DemTerrain.open(fujimap_dir, work_dir) がまだ無い")
    return DemTerrain.open(fujimap_dir, work_dir)


class LazyDem:
    """最初の sample で開く(開けない時は、準備の誤りでなく各試験の失敗にする)。一度開いたら使い回す。"""

    def __init__(self, fujimap_dir, work_dir):
        self.args, self.inner = (fujimap_dir, work_dir), None

    def sample(self, lat, lon):
        if self.inner is None:
            self.inner = open_dem(*self.args)
        return self.inner.sample(lat, lon)


@pytest.fixture(scope="session")
def real_dem():
    bcheck.require_real()
    bcheck.WORK.mkdir(parents=True, exist_ok=True)
    return LazyDem(bcheck.FUJIMAP, bcheck.WORK)


@pytest.fixture(scope="session")
def oracle():
    """検証Fの別の書き方(b_check.py)。engine は読まない。"""
    return bcheck.load()
