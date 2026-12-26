"""692行（地番・番地まで書かれた行）を、地番マスター・位置参照拡張・街区レベルに当てる（F4）。

使い方: python -X utf8 -I match.py <作業フォルダ> <検証Fの作業フォルダ>
  検証Fの作業フォルダ: page_53afd87d.html（公開ページの保存）と f_rows_53afd87d.tsv（細かさの分類。efg_listings.py の出力）
所在地の生の一覧と結果の明細は 作業フォルダ/match.json にだけ書く。画面には件数だけを出す。

誤って当てる事を、当て漏らす事より重く見る。読み方が2通りある行は「決まらない」にする。
"""
import collections
import json
import math
import pickle
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from prep import norm, num                                                    # noqa: E402


def load_rows(ref):
    """公開ページの埋め込みから、efg_listings.py と同じ束ね方で行を作り、分類の表と突き合わせる。"""
    s = (ref / "page_53afd87d.html").read_text(encoding="utf-8").replace("\r\n", "\n")
    emb = lambda n: json.JSONDecoder().raw_decode(s[s.index(f"\nconst {n}=") + len(n) + 8:])[0]
    data, cfg = emb("DATA"), emb("CONFIG")
    camp = [d for d in data if d["tab"] == "camp" or (d["tab"] == "home" and d["area"] is not None and d["area"] >= cfg["campAmin"])]
    grp = {}
    for i, d in enumerate(camp):
        k = re.sub(r"\s+", "", (d["loc"] or "").replace("静岡県", "", 1)) + f"|{d['area']}|{d['price']}" if d["loc"] else f"u{i}"
        grp.setdefault(k, d)
    level = {}
    for line in (ref / "f_rows_53afd87d.tsv").read_text(encoding="utf-8").splitlines():
        lv, _, town, loc, _ = line.split("\t")
        level[(town, loc)] = lv
    return [d for d in grp.values() if level[(str(d["machi"]), repr((d["loc"] or "")[:60]))] == "地番・番地まで"]


NUMS = re.compile(r"(\d+)(?:(?:番地の|番地|番の|番|[-ー－‐―の])(\d+))?(?:[-ー－‐―の](\d+))?")
MORE = re.compile(r"他|外|ほか|一部|の内|付近|[、,，・.]")


def interpret(raw, town, names):
    """所在地 → [(大字, 丁目, 本番, 枝番, 枝番2, 読み方)] と、丁目だけかの印。"""
    text = "".join(unicodedata.normalize("NFKC", c) if c not in "　" else " " for c in raw)
    i = text.find(town)
    rest = text[i + len(town):].lstrip()
    if rest.startswith(town):                                                 # 「下田市下田市六丁目」
        rest = rest[len(town):]
    rest = re.sub(r"(?<=\d)\s+(?=\d)", "、", rest)                              # 「738-1　739-3」は2筆
    rest = re.sub(r"丁目\d+番\((\d+-\d+)\)", r"丁目\1番", rest)                 # 「５丁目３７番（808-2）」のかっこの中が地番
    flat = re.sub(r"\s+", "", rest)
    wide = bool(re.search(r"[０-９](?=$|[-ー－‐―\d])", raw)) and not re.search(r"[０-９]{2,}|番", raw.split("-")[0])   # 「今泉２-232」の２＝丁目の略
    key = norm(flat)                                                          # norm は字数を変えない（大字の接頭を除く）
    flat = flat[2:] if flat.startswith("大字") else flat
    if key.startswith("字") and any(o and key[1:].startswith(o) for o, _ in names):
        key, flat = key[1:], flat[1:]
    oaza = max((o for o, _ in names if key.startswith(o)), key=len, default=None)
    if oaza is None:
        return [], "大字が合わない", rest
    tail = flat[len(oaza):]
    chomes = {c for o, c in names if o == oaza}
    out = []
    m = re.match(r"([〇一二三四五六七八九十]+|\d+)丁目", tail)
    if m:
        c = num(m[1])
        if c not in chomes:
            return [], "丁目が合わない", rest
        parts = [(c, tail[m.end():])]
    else:
        parts = [(0, tail)] if 0 in chomes else []
        m = re.match(r"(\d{1,2})(?:$|[-ー－‐―(「])(.*)", tail)
        if m and int(m[1]) in chomes - {0}:
            one = (int(m[1]), tail[m.end(1):].lstrip("-ー－‐―"))
            if not one[1] or not re.search(r"\d", one[1]):
                return [], "丁目まで（番地が無い）", rest
            parts = [one] if wide or not parts else parts + [one]
    if not parts:
        return [], "丁目が合わない", rest
    for c, t in parts:
        aza = ""
        m = re.match(r"\D+", t)
        if m:
            aza = m[0].strip("(「")
            if not re.match(r"字|\(?地番|「", m[0]):
                continue                                                      # 「字」と書かれていない余りの文字は、大字の取り違えのおそれ
            t = t[m.end():]
        m = NUMS.match(t)
        if m:
            out.append((oaza, c, *(int(x) if x else 0 for x in m.groups()), aza, t[m.end():], t))
    return out, "" if out else "番地が読めない", rest


def dist(a, b):
    return math.hypot((a[0] - b[0]) * 110940, (a[1] - b[1]) * 111320 * math.cos(math.radians(a[0])))


def spread(ps):
    return max((dist(a, b) for i, a in enumerate(ps) for b in ps[:i]), default=0.0)


def look(cand, db):
    """1つの読み方で、地番マスターと位置に当てる。"""
    o, c, a, b, b2, *_ = cand
    pid = f"{a:05d}{b:05d}{b2:05d}"
    hit = [m for m, _, _ in db["names"][(o, c)] if pid in db["ids"][m]]
    pts = sorted({p[:3] for m in hit for p in db["pos"].get((m, pid), [])})
    return hit, pts, pid


def main(work, ref):
    dbs = {}
    for p in (work / "prep").glob("*.pkl"):
        d = pickle.loads(p.read_bytes())
        dbs[d["place"]] = d
    res = []
    for d in load_rows(ref):
        r = {"machi": d["machi"], "loc": d["loc"], "area": d["area"], "site": d["site"], "url": d["url"]}
        res.append(r)
        db = dbs[d["machi"]]
        cands, why, rest = interpret(d["loc"], d["machi"], db["names"])
        if not cands:
            r["class"] = why
            n = re.search(r"(\d+)\D*$", unicodedata.normalize("NFKC", d["loc"]))
            o = max((o for o, _ in db["names"] if norm(rest).startswith(o)), key=len, default=None)
            if why.startswith("丁目まで") and (o, 0) in db["names"] and any(i.startswith(f"{int(n[1]):05d}") for m, _, _ in db["names"][(o, 0)] for i in db["ids"][m]):
                r["class"] = "丁目か地番か決まらない"                                # 丁目の無い同名の大字に、同じ数の本番がある
            continue
        looked = [(c, *look(c, db)) for c in cands]
        good = [x for x in looked if x[1]] or looked[:1]                       # 地番マスターに在る読み方だけを残す
        c, hit, pts, pid = good[0]
        rsdt = any(f for _, f, _ in db["names"][(c[0], c[1])])
        # 「番地」「地番」と書いてあれば地番。住居表示の町で「4-9」「2番5」とだけあれば、街区・住居番号かもしれない
        said = bool(re.match(r"\d+番地", c[7])) or "地番" in d["loc"]
        blocks = db["isj"].get((c[0], c[1], str(c[2])), [])
        block_no = any(f for *_, f, _ in blocks)                               # その町に、同じ数字の街区符号がある
        r.update(oaza=c[0], chome=c[1], lot=[c[2], c[3], c[4]], aza=c[5], rsdt=rsdt, more=bool(MORE.search(re.sub(r"\(.*?\)|「.*", "", rest[rest.find(str(c[2])):]))),
                 pts=pts, isj=[(la, lo, f, k) for la, lo, f, k in blocks])
        if len(good) > 1:
            r["class"] = "読み方が2通り（丁目か番地か）"
        elif rsdt and not said and block_no:
            r["class"] = "住居表示の番号か地番か見分けられない"
        elif len(hit) > 1:
            r["class"] = "同じ名の町字が複数"
        elif not hit:
            r["class"] = "地番マスターに無い"
        elif not pts:
            r["class"] = "地番はあるが座標が無い"
        elif len(pts) > 1:
            r["class"] = "座標が複数"
            r["spread"] = spread(pts)
        else:
            r["class"] = "座標が1つ"
    (work / "match.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return res


if __name__ == "__main__":
    res = main(Path(sys.argv[1]), Path(sys.argv[2]))
    cls = collections.Counter(r["class"] for r in res)
    print("行", len(res), dict(cls.most_common()))
    cols = list(dict(cls.most_common()))
    print("| 市町 | 行 | " + " | ".join(cols) + " |")
    for t, n in collections.Counter(r["machi"] for r in res).most_common():
        c = collections.Counter(r["class"] for r in res if r["machi"] == t)
        print(f"| {t} | {n} | " + " | ".join(str(c[k] or "") for k in cols) + " |")
