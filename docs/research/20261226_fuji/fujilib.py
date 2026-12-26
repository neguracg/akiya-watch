"""富士山可視度の技術検証: 標高モザイクの読み込みと座標（FUJI-20261226-AKIYA）。

入力は C:/Claude/31_fujimap（読み取りだけ）。中間データは C:/Claude/tmp/akiya-fuji-verify に置く。
製品コードではない。
"""
import json
import math
import subprocess
from pathlib import Path

import numpy as np

FUJIMAP = Path("C:/Claude/31_fujimap")
DEM = FUJIMAP / "data/dem/14"
WORK = Path("C:/Claude/tmp/akiya-fuji-verify")
REPO = Path(__file__).resolve().parents[3]
X0, X1, Y0, Y1 = 14479, 14533, 6455, 6514      # 手元にあるタイルの範囲（z14）
KLAT, KLON, KELEV = 35.3606, 138.7274, 3776.0  # 旧実装と同じ剣ヶ峰
R = 6371000.0
K = 0.13
OBS_H = 2.0
# 標高の無い画素の区別（旧実装は3つとも0m）
NODATA_E, NODATA_404, OUTSIDE = 65535, 65534, 65533


def curv(d):
    """地球の丸みと大気の屈折で、距離dの物が見かけ上下がる量(m)。"""
    return (1 - K) * d * d / (2 * R)


def build():
    """タイルを間引かずに1枚へ。0.1m単位の uint16（+100mの下駄。低地の負の標高のため）。"""
    out = np.lib.format.open_memmap(WORK / "dem.npy", mode="w+", dtype=np.uint16,
                                    shape=((Y1 - Y0 + 1) * 256, (X1 - X0 + 1) * 256))
    stat = {"txt": 0, "404": 0, "absent": 0, "e_px": 0}
    for x in range(X0, X1 + 1):
        for y in range(Y0, Y1 + 1):
            f = DEM / str(x) / f"{y}.txt"
            s = (slice((y - Y0) * 256, (y - Y0 + 1) * 256), slice((x - X0) * 256, (x - X0 + 1) * 256))
            if f.exists():
                t = f.read_text(encoding="utf-8").replace("e", "nan").replace("\n", ",").strip(",")
                a = np.array(t.split(","), dtype=np.float64)
                assert a.size == 65536, f
                a = a.reshape(256, 256)
                bad = np.isnan(a)
                assert np.nanmin(a, initial=0) > -100, f
                v = np.where(bad, 0, np.round((np.nan_to_num(a) + 100) * 10)).astype(np.uint16)
                v[bad] = NODATA_E
                stat["txt"] += 1
                stat["e_px"] += int(bad.sum())
                out[s] = v
            elif (DEM / str(x) / f"{y}.404").exists():
                stat["404"] += 1
                out[s] = NODATA_404
            else:
                stat["absent"] += 1
                out[s] = OUTSIDE
    out.flush()
    return stat


def load():
    return np.load(WORK / "dem.npy", mmap_mode="r")


def ll2px(lat, lon):
    """緯度経度 → モザイク上の連続座標(行, 列)。画素の中心が +0.5。"""
    n = 2.0 ** 14
    col = ((lon + 180) / 360 * n - X0) * 256
    row = ((1 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2 * n - Y0) * 256
    return row, col


def git_json(path, rev="b9dbeb82"):
    raw = subprocess.run(["git", "-C", str(FUJIMAP), "show", f"{rev}:{path}"], capture_output=True,
                         check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    return json.loads(raw.decode("utf-8"))


if __name__ == "__main__":
    print(build())
