"""期待値の自己検査(試験では実行しない)。製品の計算を写さず、別の経路=円の幾何の逆算で解き直す。

    python -m fuji_table.tests.selfcheck

試験の手計算は「放物線の見かけの高さ」の2次式。ここでは半径 Re=R/(1-K) の球の断面に点を直交座標で置き、
「隠す物の上端を通る視線」と「斜面」の交点の標高を二分法で求める。標本は扱わない(交点だけ)。
各行: 見え始めの標高と、1標本(30m)ぶんの幅を持たせた gain の範囲が、試験の許す範囲に入る事。
"""
import math

RE = 6371000.0 / (1 - 0.13)
EYE = 2.0


def elevation(d, z, z0=0.0, re=RE):
    """観測点(標高z0+目の高さ)の水平から見た、道のり d・標高 z の点の仰角(rad)。"""
    t = d / re
    return math.atan2((re + z) * math.cos(t) - (re + z0 + EYE), (re + z) * math.sin(t))


def crossing(slope_z, lo, hi, angle, re=RE):
    """lo〜hi の斜面 z=slope_z(d) で、仰角が angle になる標高。"""
    assert elevation(lo, slope_z(lo), re=re) < angle < elevation(hi, slope_z(hi), re=re)
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if elevation(mid, slope_z(mid), re=re) < angle else (lo, mid)
    return slope_z(lo)


def horizon(until, re=RE):
    """0mの平地だけで見える仰角の最大。"""
    return max(elevation(d, 0.0, re=re) for d in range(10, until, 10))


def check(name, lo, hi, allowed_lo, allowed_hi):
    ok = allowed_lo <= lo and hi <= allowed_hi
    print(f"{'OK ' if ok else 'NG '} {name}: gain {lo:.1f}〜{hi:.1f} (試験の範囲 {allowed_lo}〜{allowed_hi})")
    return ok


def main():
    good = []
    # 曲率だけ: z=0.08(d-54000)、頂上400
    z = crossing(lambda d: 0.08 * (d - 54000), 54000, 59000, horizon(54000))
    good.append(check(f"曲率だけ(見え始め {z:.1f}m)", 400 - z, 400 - z + 0.08 * 30, 223.5, 226.7))
    flat_re = 6371000.0
    z0 = crossing(lambda d: 0.08 * (d - 54000), 54000, 59000, horizon(54000, flat_re), flat_re)
    print(f"    屈折なしなら {100 * (400 - z0) / 400:.1f}点(曲率と屈折を入れると {100 * (400 - z) / 400:.1f}点)")
    # 1つの壁: 202m の壁の手前の面は d=2000〜2020 のどこかで標本になる
    slope = lambda d: 3700 / 9000 * (d - 10000)
    za, zb = sorted(crossing(slope, 10000, 19000, elevation(d, 202.0)) for d in (2000, 2020))
    good.append(check(f"1つの壁(見え始め {za:.1f}〜{zb:.1f}m)", 3700 - zb, 3700 - za + 3700 / 9000 * 30, 2362.0, 2393.0))
    # 鞍部500m+尾根
    upper = lambda d: 500 + 3200 / 6900 * (d - 12100)
    # 尾根・こぶの上面も、最初の標本の位置(手前の端から1標本ぶん)で仰角が少し下がる
    za, zb = sorted(crossing(upper, 12100, 19000, elevation(d, 900.0)) for d in (9800, 9820))
    good.append(check(f"鞍部500・尾根900(見え始め {za:.1f}〜{zb:.1f}m)", 3700 - zb, 3700 - za + 3200 / 6900 * 30, 2433.0, 2452.0))
    za, zb = sorted(crossing(upper, 12100, 19000, elevation(d, 540.0)) for d in (9800, 9820))
    good.append(check(f"鞍部500・尾根540(見え始め {za:.1f}〜{zb:.1f}m)", 540 + 3700 - zb - 4, 540 + 3700 - za + 3200 / 6900 * 30, 3544.0, 3566.0))
    # 宝永山形: こぶ2700(d=15900)の上
    top = lambda d: 2500 + 1200 / 1900 * (d - 17100)
    za, zb = sorted(crossing(top, 17100, 19000, elevation(d, 2700.0)) for d in (15900, 15930))
    good.append(check(f"宝永山形(見え始め {za:.1f}〜{zb:.1f}m)", 2700 + 3700 - zb - 4, 2700 + 3700 - za + 1200 / 1900 * 30, 3338.0, 3373.0))
    # 海の対岸の台地100m: 手前の端(d=8000〜8020)が斜面の下を隠す
    face = lambda d: 100 + 3600 / 9000 * (d - 10000)
    za, zb = sorted(crossing(face, 10000, 19000, elevation(d, 100.0)) for d in (8000, 8020))
    good.append(check(f"対岸の台地(見え始め {za:.1f}〜{zb:.1f}m)", 100 + 3700 - zb, 100 + 3700 - za + 3600 / 9000 * 30, 3671.0, 3688.0))
    # 隠す/隠さないの余裕(rad)。どれも正なら、試験の「見える/見えない」の前提が成り立つ
    summit = elevation(19000, 3700.0)
    margins = {
        "450mの壁が山頂を隠す": elevation(2100, 450.0) - summit,
        "d=10,000の2,000mの壁が山頂を隠す": elevation(10100, 2000.0) - summit,
        "対岸: 45mの土手が山頂を隠す": elevation(200, 45.0) - summit,
        "10mの土手(遠い端)は山頂より少し下。近い標本が隠す": elevation(25, 10.0) - summit,
        "肩2900が山頂3200を隠す": elevation(15400, 2900.0) - elevation(19000, 3200.0),
        "裾野の土手(50〜150m)が山頂を隠す。50〜60mに必ず標本がある": elevation(60, 780.0, 740.0) - elevation(11000, 3700.0, 740.0),
        "平地: 水平線は4,500mの先5,200mまで": elevation(5200, 0.0) - horizon(5180),
        "平地: 6,500mは水平線の下": horizon(5500) - elevation(6500, 0.0),
    }
    for name, m in margins.items():
        print(f"{'OK ' if m > 0 else 'NG '} {name}: 余裕 {m:.2e}")
        good.append(m > 0)
    # 側線の一部だけ見える壁(1,200m)の点数
    cone8 = lambda d: 3700 / 7000 * (d - 12000)
    z = crossing(cone8, 12000, 19000, elevation(9900, 1200.0))
    print(f"    ±250の線の一部だけ見える点数 約 {100 * (3700 - z) / 3700:.1f}(試験は40〜60)")
    good.append(40 <= 100 * (3700 - z) / 3700 <= 60)
    print("全部OK" if all(good) else f"NG {good.count(False)}件")
    return 0 if all(good) else 1


if __name__ == "__main__":
    raise SystemExit(main())
