"""WebFetch が保存した ZIP を、中の CSV の名前で並べ直す（FUJI-20261226-AKIYA F4）。

使い方: python -I collect.py <WebFetchの保存先> <置き場>
WebFetch の保存名は時刻なので、中身の CSV 名（mt_parcel_pos_city222194.csv 等）で見分ける。通信はしない。
"""
import shutil
import sys
import zipfile
from pathlib import Path

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
dst.mkdir(parents=True, exist_ok=True)
for p in sorted(src.glob("*.bin")):
    if not zipfile.is_zipfile(p):
        print("ZIPでない", p.name, p.stat().st_size)
        continue
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
        assert len(names) == 1 and names[0].endswith(".csv") and "/" not in names[0], names
        assert z.testzip() is None, p
        n = sum(1 for _ in z.open(names[0])) - 1
    out = dst / (names[0] + ".zip")
    if not out.exists():
        shutil.copyfile(p, out)
    print(names[0], p.stat().st_size, "bytes", n, "行")
