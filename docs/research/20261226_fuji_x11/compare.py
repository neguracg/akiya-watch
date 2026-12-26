"""X11. 公開ページのキャンプ場土地タブの全行で、旧い値（ページの埋め込み）と新しい値を比べる。製品コードではない。

使い方: python -X utf8 compare.py <製品のあるリポジトリの根> <表 fuji_scores.json> <ページのコミット> <明細の出力 .tsv>
所在地の生の一覧は明細（リポジトリの外）にだけ書き、画面には件数と、変わり方の大きい行の番号だけを出す。
"""
import collections
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT, TABLE, REV, OUT = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
sys.path.insert(0, str(ROOT))
import fujiview  # noqa: E402

fujiview.SCORES_PATH = TABLE
page = subprocess.run(["git", "-C", str(ROOT), "show", f"{REV}:reports/index.html"], capture_output=True, check=True,
                      creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.decode("utf-8").replace("\r\n", "\n")


def embedded(name):
    return json.JSONDecoder().raw_decode(page[page.index(f"\nconst {name}=") + len(name) + 8:])[0]


data, cfg = embedded("DATA"), embedded("CONFIG")
rows = {}
for i, d in enumerate(data):   # tabstate.inTabBucket・listrows.buildGroups と同じ集め方
    if d["tab"] == "camp" or (d["tab"] == "home" and d["area"] is not None and d["area"] >= cfg["campAmin"]):
        loc = re.sub(r"\s+", "", (d["loc"] or "").replace("静岡県", "", 1))
        rows.setdefault(f"{loc}|{d['area']}|{d['price']}" if d["loc"] else f"u{i}", d)
rows = list(rows.values())
new = [fujiview.embed_fields(d["loc"], d["machi"]) for d in rows]
count = collections.Counter
print("ページ", REV, "行", len(rows), "収集日", re.search(r"<title>(.*?)</title>", page)[1])
print("状態", dict(count(n["fuji_st"] for n in new)))
print("細かさ", dict(count(n["fuji_lv"] or "（決まらない）" for n in new)))
print("不明の理由", dict(count(n["fuji_why"] for n in new if n["fuji_st"] == "none")))
old = [d["fuji"] for d in rows]
print("旧: 値なし", sum(o is None for o in old), "→ 新: 不明", sum(n["fuji"] is None for n in new))
both = [(o, n["fuji"]) for o, n in zip(old, new) if o is not None and n["fuji"] is not None]
print("両方に値", len(both), "旧60未満→新60以上", sum(o < 60 <= n for o, n in both), "旧60以上→新60未満", sum(o >= 60 > n for o, n in both),
      "旧0→新1以上", sum(o == 0 < n for o, n in both), "旧1以上→新0", sum(o > 0 == n for o, n in both))
for low in (30, 60, 80):
    print(f"下限{low}: 旧で残る", sum(o is not None and o >= low for o in old),
          "新で残る（既定）", sum(n["fuji_st"] in ("part", "none") or n["fuji"] >= low for n in new),
          "うち不明・一部未評価", sum(n["fuji_st"] in ("part", "none") for n in new),
          "うち中央が10未満", sum(n["fuji"] is not None and n["fuji"] >= low and (n["fuji_med"] or 0) < 10 and n["fuji_med"] is not None for n in new))
place = [(d, n) for d, n in zip(rows, new) if d.get("fuji_oaza") and n["fuji_oaza"] and
         re.sub(r"〜.*", "", d["fuji_oaza"]) != re.sub(r"〜.*", "", n["fuji_oaza"])]
print("範囲の名前が変わった行", len(place), dict(count(n["fuji_lv"] for _, n in place)))
print("山頂は隠れる（nt=0）", sum(n["fuji_st"] in ("ok", "part") and n["fuji_nt"] == 0 for n in new))
print("埋め込みの増え（1件の文字数の平均）", round(sum(len(json.dumps(n, ensure_ascii=False)) for n in new) / len(new)))
with OUT.open("w", encoding="utf-8", newline="\n") as f:
    f.write("差\t旧\t旧の範囲\t新\t状態\t細かさ\t新の範囲\t理由\t市町\t所在地\n")
    for d, n in sorted(zip(rows, new), key=lambda x: -abs((x[1]["fuji"] or 0) - (x[0]["fuji"] or 0))):
        diff = "" if d["fuji"] is None or n["fuji"] is None else n["fuji"] - d["fuji"]
        f.write("\t".join(str(v) for v in (diff, d["fuji"], d["fuji_oaza"], fujiview.label(n), n["fuji_st"], n["fuji_lv"], n["fuji_oaza"],
                                            n["fuji_why"], d["machi"], repr((d["loc"] or "")[:70]))) + "\n")
