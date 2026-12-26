# -*- coding: utf-8 -*-
"""富士山可視度 F2・F3 の独立試験の部品（表の組み立てと、表の場所の差し替え）。FUJI-20261226-HO02

表の形の根拠は docs/tasks/20261226_fuji_contract.md の T4・T6。所在地の索引の形は P。
表の実物（data/fujimap/fuji_scores.json）は読まない。fujiview.SCORES_PATH を試験用の表へ差し替える。
"""
import importlib
import json
from pathlib import Path

import fujilot
import fujiplace
import fujiview

KEYS13 = ("fuji", "fuji_max", "fuji_lo", "fuji_med", "fuji_n", "fuji_na", "fuji_n60", "fuji_nt",
          "fuji_g", "fuji_oaza", "fuji_lv", "fuji_st", "fuji_why")
NEW7 = ("fuji_st", "fuji_na", "fuji_n60", "fuji_nt", "fuji_g", "fuji_lv", "fuji_why")  # 契約 S7
PKEYS = ("fuji_p_lo", "fuji_p_hi", "fuji_p_by")          # F5 の契約 V8・V14 で足す3項目
KEYS16 = KEYS13 + PKEYS
OOAZA, CHOU, CITY, BUNDLE = "大字", "町丁", "市町", "大字（束ね）"


def row(kind, city, name, n=100, na=0, mn=0, med=40, mx=95, n60=20, nt=90, g=50, parts=1):
    """T4 の1行（12項目）。n=0 の行は min・med・max が null。"""
    if n == 0:
        mn = med = mx = None
        n60 = nt = 0
    return {"kind": kind, "city": city, "name": name, "n": n, "na": na, "min": mn, "med": med,
            "max": mx, "n60": n60, "nt": nt, "g": g, "parts": parts}


def oaza(city, name, **kw):
    return row(OOAZA, city, name, **kw)


def chou(city, name, **kw):
    return row(CHOU, city, name, **kw)


def city_row(city, **kw):
    return row(CITY, city, "", **kw)


def table(rows, version=1):
    """T6 の形。"""
    return {"version": version, "generated": "2026-12-26T00:00:00+09:00", "grid_m": 50,
            "method": {}, "sources": [{"name": "試験", "url": "https://example.invalid/", "date": "2026-12-26"}],
            "rows": rows}


def write_table(path, rows, version=1):
    path.write_text(json.dumps(table(rows, version), ensure_ascii=False), encoding="utf-8")
    return path


def index_of(rows):
    """P の索引の形 {市町: {"町丁": {名前: 行}, "大字": {名前: 行}, "市町": 行}}。"""
    index = {}
    for r in rows:
        entry = index.setdefault(r["city"], {CHOU: {}, OOAZA: {}})
        if r["kind"] == CITY:
            entry[CITY] = r
        else:
            entry[r["kind"]][r["name"]] = r
    return index


def use_table(monkeypatch, path):
    """読込の覚えを捨て（モジュールを読み直す）、表の場所を path にする。後で reset() を呼ぶ。"""
    importlib.reload(fujilot)
    importlib.reload(fujiview)
    monkeypatch.setattr(fujiview, "SCORES_PATH", path, raising=False)
    # 番地の表(F5)は、試験が別に置いた時だけ読ませる。実物の有無で結果を変えない
    monkeypatch.setattr(fujilot, "LOTS_DIR", Path(path).with_name("no-lots"), raising=False)


def reset():
    importlib.reload(fujilot)
    importlib.reload(fujiview)


def swap_choose(mp, replacement):
    """fujiplace.choose を差し替える。fujiview が名前で取り込んでいても同じ物に差し替える。"""
    original = fujiplace.choose
    mp.setattr(fujiplace, "choose", replacement)
    for name, value in list(vars(fujiview).items()):
        if value is original:
            mp.setattr(fujiview, name, replacement)


def notices(out):
    """標準出力のうち、頭が [fujiview] の行。"""
    return [line for line in out.splitlines() if line.startswith("[fujiview]")]
