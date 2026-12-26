"""A の集計。a.npz（a_issues.py の出力）から表を作る。0か正かは四捨五入した点数(0.5以上)で見る。"""
import numpy as np

from b_check import POINTS
from fujilib import *

z = np.load(WORK / "a.npz"); old = z["旧"]; D = z["D"]; la, lo = z["la"], z["lo"]; pos = lambda v: v >= .5
vf = np.load(FUJIMAP / "data/viewshed.npy").ravel()[z["idx"]] * 100
print("旧の写し vs viewshed.npy 最大差", abs(vf - old).max(), "点", len(old))
new, low = z["new"].T; near, _ = z["near200"].T; det = z["detail"]; side = z["side"]
def row(n, a, b, m=slice(None)):
    a, b = a[m], b[m]; d = b - a
    print(f"| {n} | {len(d)} | {d.mean():+.1f} | {(abs(d) >= 5).mean():.1%} | {np.percentile(d, 5):+.0f} / {np.percentile(d, 50):+.0f} / {np.percentile(d, 95):+.0f} | {d.min():+.0f} / {d.max():+.0f} | {(pos(a) & ~pos(b)).sum()} | {(~pos(a) & pos(b)).sum()} |")
print("| 直した物 | 点 | 平均の変化 | 5点以上変わる | 5%/中央/95% | 最小/最大 | 正→0 | 0→正 |\n|---|---|---|---|---|---|---|---|")
for k in ("1曲率", "2近傍", "3山体", "5刻み", "7麓", "3+7", "1+2+3+5+7"): row(k, old, z[k])
fix = z["1+2+3+5+7"]
row("式の型だけ（柱→山体の断面）", fix, new); row("新方式（全部）", old, new)
row("新方式で近傍200mだけ外す(逆向き)", new, near)
o15 = D <= 15000
row("旧→新 剣ヶ峰15km以内の点", old, new, o15); row("旧→新 15km超の点", old, new, ~o15)
row("論点3 15km超の点", old, z["3山体"], ~o15); row("論点3 15km以内の点", old, z["3山体"], o15)
out = det[:, 1] > 0
bk = det[:, 0] - det[:, 3]                # 遮る地形の、剣ヶ峰からの距離
print("新で山体の外の点", out.sum(), "中の点", (~out).sum(), "うち15km超で山体の中", (~out & ~o15).sum(), "15km以内で山体の外", (out & o15).sum())
print("15km超の点で、手前の最も高い地形が剣ヶ峰から15km以内にある物", (out & ~o15 & (bk < 15000)).sum(), "うち点数が100未満", (out & ~o15 & (bk < 15000) & (new < 99.5)).sum())
print("旧=100（15km以内）の新の分布", np.percentile(new[o15], [0, 5, 25, 50, 75, 100]).round(), "0の点", (~pos(new[o15])).sum())
print("山体の中の点で、指示書の式(low)と割合(part)の差: 平均", (low - new)[~out].mean().round(1), "low−partが30以上", ((low - new)[~out] >= 30).sum(), "low=100でpart<50", ((low >= 99.5) & (new < 50) & ~out).sum(), "low=100でpart=0相当", ((low >= 99.5) & ~pos(new)).sum())
print("山体の外の点での差: 平均", (low - new)[out].mean().round(2), "95%", np.percentile(abs(low - new)[out], 95).round(1), "最大", abs(low - new)[out].max().round(1), "食い違い", (pos(low) != pos(new))[out].sum())
print("点数は正だが剣ヶ峰の付近(400m)が見えない点", (pos(new) & (det[:, 8] == 0)).sum())
print("無効値(海)に触れる線の点", int(det[:, 7].sum()))
zero = ~pos(new); s = side[:, 1:]
for h in (0, 2500, 3000, 3300): print(f"論点6: 新=0 の {zero.sum()}点のうち、左右0.5〜2kmで標高{h}m超が見える", (zero & (s.max(1) > h)).sum(), " 左右1km以内", (zero & (s[:, :4].max(1) > h)).sum())
for r in ("rise30", "rise100", "rise200"): row(f"鞍部のしきい値 50m→{r[4:]}m", new, z[r][:, 0])
for r in ("rise30", "rise100", "rise200"): row(f" 同 10点未満の麓5km..の点を除く {r[4:]}m", new, z[r][:, 0], D > 15000)
q = det[out, 2] / 1000; print("山体の端(鞍部)の剣ヶ峰からの距離km 5/50/95%", np.percentile(q, [5, 50, 95]).round(1), "麓の標高", np.percentile(det[:, 5], [5, 25, 50, 75, 95]).round())
print("代表地点（最も近い格子点）"); print("| 地点 | 距離km | 旧 | 曲率 | 近傍 | 山体 | 刻み | 麓 | 柱で全部 | 新 |\n|---|---|---|---|---|---|---|---|---|---|")
for n, (a, b) in POINTS.items():
    i = np.hypot((la - a) * 111, (lo - b) * 91).argmin()
    if np.hypot((la[i] - a) * 111, (lo[i] - b) * 91) < .2:
        print(f"| {n} | {D[i] / 1000:.0f} | " + " | ".join(f"{z[k][i]:.0f}" for k in ("旧", "1曲率", "2近傍", "3山体", "5刻み", "7麓", "1+2+3+5+7")) + f" | {new[i]:.0f} |")
for k in ("1曲率", "2近傍", "3山体", "5刻み"):
    i = abs(z[k] - old).argmax(); print(f"最大の変化 {k}: {la[i]:.4f},{lo[i]:.4f} {D[i] / 1000:.1f}km {old[i]:.0f}→{z[k][i]:.0f}")
