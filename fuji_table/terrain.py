"""標高の口（陸・海・欠損の区別を含む）。契約 T1。

# @owns 標高の読み方と、値の無い画素が海か陸の欠損かの見分け
"""
LAND, SEA, MISSING = 0, 1, 2


def classify_void(void, land):
    raise NotImplementedError


class DemTerrain:
    def sample(self, lat, lon):
        raise NotImplementedError
