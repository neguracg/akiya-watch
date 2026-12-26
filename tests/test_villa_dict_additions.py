"""別荘地の辞書へ足す3件（契約S）。公開用の辞書は変えず、合わせた一時ファイルで確かめる。

# @owns 辞書の追加分（V017・V019の別名、V027）の中身と、足しても既存の名称が変わらない事の確認

根拠: docs/review/20261226_akiya_ho05_design_RV01.md の T2（URL・確認日とも）。
公開用の data/villa/villa_areas.csv に入った後も、同じ試験がそのまま通る。
"""
import csv
import hashlib
import io
import json

import pytest

import villa

# 未実装: 決定 2026-12-26 #1370 → docs/tasks/20261226_ho06_contract.md の契約S
ALIASES = {"V019": "伊豆天城別荘地", "V017": "富士急十里木別荘地"}
EVIDENCE = {
    "V019": "https://amagi-resort.jp/about | https://www.wakuwakufudousan.com/bkndetail/2020900543/ (2026-12-26 Web確認)",
    "V017": "https://www.city.susono.shizuoka.jp/machizukuri/2/2/3003.html | https://buy.s-est.co.jp/land/68852/ (2026-12-26 Web確認)",
}
NEW = {"id": "V027", "name": "南湯河原温泉別荘地", "aliases": "南湯河原別荘地", "towns": "熱海市:泉元宮上分",
       "status": "確認済", "evidence": "https://www.tokyu-resort.co.jp/atami_yugawara/detail/48612 (2026-12-26 Web確認)",
       "note": "区域の全境界は未確認。泉全域を除外しない"}


BASE_SHA = "494b45c904d663666e06e781490346fb39a88297fb8e10ec061b42628d3d7232"   # 足す前の26行（全部の列）。変わったら、足した3件のほかも変わっている


def _rows(path):
    return list(csv.DictReader(io.StringIO(path.read_bytes().decode("utf-8-sig"))))


def _digest(rows):
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False).encode("utf-8")).hexdigest()


def without_additions(rows):
    """足した3件を正確に取り除いた行。別名・根拠・新しい行が1字でも違えば、取り除けずに残る。"""
    out = []
    for row in rows:
        row, alias = dict(row), ALIASES.get(row["id"])
        if alias:
            row["aliases"] = row["aliases"].removesuffix("；" + alias)
            row["evidence"] = row["evidence"].removesuffix(" | " + EVIDENCE[row["id"]])
        if row != NEW:
            out.append(row)
    return out


def merged_rows():
    rows = _rows(villa.DEFAULT_PATH)
    for row in rows:
        alias = ALIASES.get(row["id"])
        if alias and alias not in row["aliases"].split("；"):
            row["aliases"] = "；".join(filter(None, [row["aliases"], alias]))
            row["evidence"] += " | " + EVIDENCE[row["id"]]
    return rows if any(r["id"] == NEW["id"] for r in rows) else [*rows, dict(NEW)]


def write_merged(path):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(NEW), quoting=csv.QUOTE_ALL)
        w.writeheader()
        w.writerows(merged_rows())
    return path


@pytest.fixture(scope="module")
def dic(tmp_path_factory):
    d = villa.load(write_merged(tmp_path_factory.mktemp("villa") / "villa_areas.csv"))
    assert d.error == ""
    return d


def _level(d, machi, location, text, description=""):
    got = villa.judge(d, machi=machi, location=location, headline=text, description=description)
    return villa.level(d, {"machi": machi, "location": location, "text": text, **got}), [v["id"] for v in got["villa"]]


def test_s2_public_file_is_the_original_rows_with_nothing_but_the_additions():
    """公開用の辞書の生の行を見る。3件は、全部入っているか、1件も入っていないかのどちらか。"""
    rows = _rows(villa.DEFAULT_PATH)
    assert _digest(without_additions(rows)) == BASE_SHA
    assert rows in (without_additions(rows), merged_rows())


@pytest.mark.parametrize("change", [
    lambda rows: rows[16].update(aliases=rows[16]["aliases"] + "x"),
    lambda rows: rows[18].update(evidence=rows[18]["evidence"].replace("2020900543", "2020900544")),
    lambda rows: rows[-1].update(towns="熱海市:泉"),
    lambda rows: rows[0].update(note="x"),
], ids=["別名の誤記", "根拠の誤記", "大字の誤記", "無関係な行の変更"])
def test_s2_a_miscopied_file_is_detected(change):
    rows = merged_rows()
    assert _digest(without_additions(rows)) == BASE_SHA
    change(rows)
    assert _digest(without_additions(rows)) != BASE_SHA


def test_s2_existing_rows_change_only_in_the_added_aliases(dic):
    base = villa.load()
    for area_id, area in base.areas.items():
        now = dic.areas[area_id]
        assert {**now, "aliases": None} == {**area, "aliases": None}
        extra = [a for a in now["aliases"] if a not in area["aliases"]]
        assert set(extra) <= {ALIASES.get(area_id)}
    assert set(dic.areas) - set(base.areas) <= {"V027"}


def test_s2_no_name_belongs_to_two_areas(dic):
    assert [(name, ids) for name, ids in dic.names if len(ids) != 1] == []


@pytest.mark.parametrize("name,area_id,machi,location", [
    ("伊豆天城別荘地", "V019", "伊豆市", "伊豆市冷川"),
    ("富士急十里木別荘地", "V017", "裾野市", "裾野市須山"),
    ("南湯河原温泉別荘地", "V027", "熱海市", "熱海市泉元宮上分字奥西山"),
    ("南湯河原別荘地", "V027", "熱海市", "熱海市泉元宮上分字奥西山"),
])
def test_s1_new_names_confirm_only_with_the_usual_evidence(dic, name, area_id, machi, location):
    assert _level(dic, machi, location, name + "内の中古戸建") == ("確定", [area_id])
    assert _level(dic, machi, location, "眺望の良い家", f"{name}まで車で5分の住宅地")[0] == "不明"
    assert _level(dic, "函南町", "函南町丹那", name + "内の中古戸建")[0] == "不明"   # 市町が違う


@pytest.mark.parametrize("name,area_id,machi,oaza,other", [
    ("伊豆天城別荘地", "V019", "伊豆市", "冷川", "八幡"),
    ("富士急十里木別荘地", "V017", "裾野市", "須山", "下和田"),
    ("南湯河原温泉別荘地", "V027", "熱海市", "泉元宮上分", "泉"),
    ("南湯河原別荘地", "V027", "熱海市", "泉元宮上分", "泉"),
])
def test_s1_new_names_at_the_head_of_a_title_need_the_same_oaza(dic, name, area_id, machi, oaza, other):
    text = name + "　眺望の良い売地"   # 契約R: 題名の先頭の名前は、大字が一致する時だけ確定
    assert _level(dic, machi, machi + oaza, text) == ("確定", [area_id])
    assert _level(dic, machi, machi + other, text)[0] == "不明"


@pytest.mark.parametrize("machi,location,text", [
    ("熱海市", "熱海市泉", "中古戸建"),
    ("熱海市", "熱海市泉元宮上分", "南湯河原の売地"),
    ("伊豆市", "伊豆市冷川", "伊豆天城の売地"),
    ("裾野市", "裾野市須山", "十里木の中古戸建"),
])
def test_s3_place_names_alone_are_not_villas(dic, machi, location, text):
    assert _level(dic, machi, location, text) == ("", [])
