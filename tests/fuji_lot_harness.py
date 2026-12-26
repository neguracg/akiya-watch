# -*- coding: utf-8 -*-
"""富士山可視度 F5 の独立試験の部品（合成の番地の表と、表の場所の差し替え）。FUJI-20261227-HO03

表の形の根拠は docs/tasks/20261227_fuji_f5_contract.md の L3。中身は全部、試験が作った値
（実物の番地の資料・掲載の一覧は写さない）。
"""
import gzip
import json
from pathlib import Path

import fujilot


def line(oaza, number, chome=0, block=0, r50=None, r100=None, r200=None):
    """L3 の1行。出せない半径の lo・hi は2つとも空。"""
    pair = lambda v: ("", "") if v is None else (str(v[0]), str(v[1]))
    return "\t".join([oaza, str(chome), number, str(block), *pair(r50), *pair(r100), *pair(r200)])


def write_lots(folder, cities=None, chomes=None, guess=None, version=1, generated="2026-12-27T00:00:00+09:00"):
    """cities={市町: [line(...), ...]}。戻り値はフォルダ。市町のファイルの名前は index.json が持つ。"""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    listing = {}
    for i, (city, lines) in enumerate((cities or {}).items()):
        name = f"c{i}.tsv.gz"
        (folder / name).write_bytes(gzip.compress("".join(x + "\n" for x in lines).encode("utf-8"), mtime=0))
        listing[city] = {"file": name, "rows": len(lines)}
    index = {"version": version, "generated": generated, "method": {},
             "sources": [{"name": "試験", "url": "https://example.invalid/", "date": "2026-12-27"}],
             "cities": listing, "chomes": chomes or {}, "guess": guess or {}}
    (folder / "index.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    return folder


def city_file(folder, city):
    index = json.loads((Path(folder) / "index.json").read_text(encoding="utf-8"))
    return Path(folder) / index["cities"][city]["file"]


def point_lots(monkeypatch, folder):
    """番地の表の読み先を folder にする。fuji_harness.use_table の後で呼ぶ（そちらが読込の覚えを捨てる）。"""
    monkeypatch.setattr(fujilot, "LOTS_DIR", Path(folder), raising=False)


def lot_notices(out):
    """標準出力のうち、頭が [fujilot] の行。"""
    return [text for text in out.splitlines() if text.startswith("[fujilot]")]
