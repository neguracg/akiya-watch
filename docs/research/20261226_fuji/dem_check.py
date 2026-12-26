"""論点4の下調べ: 標高の無い画素がどこにあるか（海か、陸か）。"""
import numpy as np
from fujilib import *

d = load()
t = np.array(d).reshape(Y1 - Y0 + 1, 256, X1 - X0 + 1, 256).transpose(0, 2, 1, 3)
kind = np.where((t == NODATA_404).all((2, 3)), 2, np.where((t == NODATA_E).any((2, 3)), 1, 0))
print("凡例 #=全画素あり e=一部無効 .=404 ／ 上が北、左が西")
for r in range(kind.shape[0]):
    print(Y0 + r, "".join("#e."[k] for k in kind[r]))
# 無効な塊が、標高の高い画素と隣り合っているか（海岸なら低い）
valid = d[:] < OUTSIDE
bad = ~valid
z = np.where(valid, d[:] / 10.0 - 100, np.nan).astype(np.float32)
hits = []
for dy, dx in ((0, 1), (1, 0)):
    a = bad[:bad.shape[0] - dy, :bad.shape[1] - dx]; b = z[dy:, dx:]
    m = a & (b > 20); hits.append(np.argwhere(m) + [dy, dx])
    a = bad[dy:, dx:]; b = z[:z.shape[0] - dy, :z.shape[1] - dx]
    m = a & (b > 20); hits.append(np.argwhere(m))
h = np.unique(np.concatenate(hits), axis=0)
print("無効値と接する標高20m超の画素", len(h))
from collections import Counter
c = Counter((int(r) // 256 + Y0, int(q) // 256 + X0) for r, q in h)
for (ty, tx), n in c.most_common(25):
    s = z[(ty - Y0) * 256:(ty - Y0 + 1) * 256, (tx - X0) * 256:(tx - X0 + 1) * 256]
    lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (ty + .5) / 2 ** 14)))); lon = (tx + .5) / 2 ** 14 * 360 - 180
    print(ty, tx, "接する画素", n, "タイル内の無効率", round(float(np.isnan(s).mean()), 3), "最低標高", np.nanmin(s), f"{lat:.4f},{lon:.4f}")
r, c = ll2px(KLAT, KLON); r = int(r); c = int(c)
w = z[r - 60:r + 60, c - 60:c + 60]; i = np.unravel_index(np.nanargmax(w), w.shape)
print("剣ヶ峰の画素の標高", z[r, c], "周辺の最高", np.nanmax(w), "ずれ(画素)", i[0] - 60, i[1] - 60, "負の標高の画素", int((z < 0).sum()), np.nanmin(z))
