"""C. 実在の地点での確かめ。位置は公開の座標。山頂は近く(500m)の最高点へ寄せ、標高を出典と比べる。"""
import engine as E
from a_issues import pole, init, lateral
from fujilib import *

# 名前, 緯度, 経度, 出典の標高(None=記載なし), 山頂へ寄せる, 期待
P = [
    ("達磨山 山頂", 34.9556, 138.8389, 982, 1, "見える"),
    ("十国峠（日金山）", 35.127667, 139.0390, 766, 1, "見える"),
    ("大観山 山頂", 35.1850, 139.0480, 1012, 1, "見える"),
    ("日本平（有度山）", 34.973773, 138.465740, 307, 1, "見える"),
    ("大室山（伊東市）", 34.9030, 139.0945, 580, 1, "見える"),
    ("薩埵峠", 35.071694, 138.541167, 93, 0, "見える"),
    ("道の駅 朝霧高原", 35.41331, 138.59119, None, 0, "見える"),
    ("沼津駅", 35.1031, 138.8597, None, 0, "見えるが宝永山は隠れる"),
    ("熱海駅", 35.1036083, 139.0774444, None, 0, "見えない"),
    ("箱根湯本駅", 35.233333, 139.103528, 96, 0, "見えない"),
    ("湯河原温泉", 35.145278, 139.074444, None, 0, "見えない"),
    ("伊豆急下田駅", 34.6791250, 138.9442222, None, 0, "見えない"),
    ("寝姿山（下田市）", 34.6810, 138.9525, 200, 1, "出典が割れる"),
    ("湯ヶ島の谷底（天城の谷）", 34.8880, 138.9250, None, -1, "見えない（出典なし・推測）"),
    ("愛鷹の南側の谷", 35.1810, 138.8060, None, 0, "見えない（出典なし・推測）"),
]
if __name__ == "__main__":
    init(); dem = load()
    print("地点 | 出典の標高 | タイルの標高 | 新 part | 半径100m内の最小〜最大 | 旧 | 遮る地形(距離km, 標高m) | 期待")
    for n, la, lo, ele, peak, want in P:
        g = np.arange(-50, 51) * 10.0                 # peak: 1=近くの最高点へ、-1=近くの谷底へ
        if peak:
            Y, X = np.meshgrid(g, g); a = la + Y.ravel() / 111000; b = lo + X.ravel() / 91000
            z = E.sample(dem, *ll2px(a, b))[0]; i = (z * peak).argmax(); la, lo = a[i], b[i]
        g = np.arange(-10, 11) * 10.0; Y, X = np.meshgrid(g, g); k = np.hypot(X, Y).ravel() <= 100
        a = la + Y.ravel()[k] / 111000; b = lo + X.ravel()[k] / 91000
        r = E.score(dem, [la], [lo], detail=True, sched=((200000, 10),), top_min=3000.0); s, _ = E.score(dem, a, b, top_min=3000.0)
        o = pole(np.array([la]), np.array([lo]), ())[0]; side = lateral(np.array([la]), np.array([lo]))[0]
        print(f"{n} ({la:.4f},{lo:.4f}) | {ele} | {r['ground'][0]:.0f} | {r['part'][0]:.1f} | {s.min():.0f}〜{s.max():.0f} | {o:.0f} | "
              f"{r['block_d'][0] / 1000:.1f}km {r['block_z'][0]:.0f}m | {want} | 左右2kmまでで見える最高標高 {side.max():.0f}")
    # 環境省の資料「沼津市からは宝永山が愛鷹山に隠れて見えない／函南町・富士市からはわかる」
    HO = (35.34389, 138.75222)                        # 宝永山（出典の座標。2693m）
    for n, la, lo in (("沼津駅", 35.1031, 138.8597), ("函南町 平井付近の高台", 35.1020, 138.9900), ("富士駅", 35.1514, 138.6510)):
        d, D, z, _ = E.profiles(dem, np.array([la]), np.array([lo]), dest=HO)
        obs = E.sample(dem, *ll2px(np.array([la]), np.array([lo])))[0] + 2
        live = d <= D[0]; an = np.where(live, (z[0] - curv(d) - obs[0]) / d, -9)
        far = live & (d > D[0] - 150); front = live & (d < D[0] - 1500)
        i = np.where(front, an, -9).argmax()
        print(n, "→ 宝永山", "見える" if an[far].max() >= an[front].max() else "隠れる", f"目標の標高{z[0][far].max():.0f}m 手前で最も高い角 {d[i]/1000:.1f}km先の{z[0][i]:.0f}m")
