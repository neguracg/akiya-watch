"""別荘地の判定 villa.py の独立試験（R13 契約L・設計§2・§3(b)・SPEC §13 AKIYA-R13-03）。

根拠の略号: L1〜L7＝docs/tasks/20261225_r13_contract.md の L。
設計＝docs/tasks/20261225_villa_filter_design.md。V番号＝同§7。
期待値はこれらの原文だけから決めている。合成の辞書の名称は架空。
(b) は docs/research/20261225_villa_areas_seed.csv の現物から自動で並べる。
"""
import ast
import csv
import importlib
import json
import re
import sys
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "docs" / "research" / "20261225_villa_areas_seed.csv"
COLUMNS = ["id", "name", "aliases", "towns", "status", "evidence", "note"]
OLD_VERSION = "000000000000"  # 今の辞書の版ではない版

SYN_ROWS = [
    ("T001", "星見台高原", "星野；星の丘", "函南町:平井", "確認済"),
    ("T002", "月影ニュータウン", "", "伊豆の国市；函南町", "確認済"),
    ("T003", "海原の森", "", "熱海市:網代", "未確認"),
    ("T004", "若葉台", "", "函南町:平井", "確認済"),
    ("T005", "若葉台パークタウン", "", "函南町:平井", "未確認"),
    ("T006", "若葉台グリーンテラス", "", "函南町:平井", "別荘地でない"),
    ("T007", "奥星見台高原", "", "函南町:平井", "確認済"),
    ("T008", "雲海ヶ丘", "", "裾野市:須山", "確認済"),
]


def write_dict(path, rows=SYN_ROWS, *, columns=COLUMNS, encoding="utf-8", newline="\n"):
    lines = [",".join(columns)]
    for row in rows:
        full = dict(zip(COLUMNS, list(row) + ["合成", ""]))
        lines.append(",".join(f'"{full[c]}"' for c in columns))
    path.write_bytes((newline.join(lines) + newline).encode(encoding))
    return path


@pytest.fixture
def villa():
    return importlib.import_module("villa")


@pytest.fixture
def syn(villa, tmp_path):
    return villa.load(write_dict(tmp_path / "syn.csv"))


@pytest.fixture
def seed(villa):
    return villa.load(SEED)


def make(villa, dic, *, machi="函南町", location="函南町平井", headline="中古戸建",
         description="", **extra):
    """巡回時と同じ順: judge の戻り（保存する3項目）を記録に足す。"""
    judged = villa.judge(dic, machi=machi, location=location, headline=headline,
                         description=description)
    return {"machi": machi, "location": location, "text": headline, **judged, **extra}


def entry(record, area_id):
    found = [v for v in record["villa"] if v["id"] == area_id]
    assert len(found) == 1, record["villa"]
    return found[0]


def assert_confirmed(villa, dic, record, area_id, basis):
    assert villa.level(dic, record) == "確定", record["villa"]
    assert entry(record, area_id)["basis"] == basis


# ---------------------------------------------------------------- 契約の形

# L3: level の戻り値は定数5つ。
def test_level_constants(villa):
    assert (villa.CONFIRMED, villa.UNKNOWN, villa.NONE, villa.STALE, villa.OFF) == (
        "確定", "不明", "", "未再判定", "判定なし")


# L 冒頭・L10-1: @owns を持ち、watch.py を import せず、標準ライブラリと fujiview（大字の表）だけ。
def test_module_is_standalone():
    source = (ROOT / "villa.py").read_text(encoding="utf-8")
    assert "# @owns 物件が別荘地の中にあるかの判定" in source
    imported = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            imported.add(node.module.split(".")[0])
    assert "watch" not in imported
    assert imported <= set(sys.stdlib_module_names) | {"fujiview"}


# ---------------------------------------------------------------- L1 辞書の読み込み

# L1: 現物の種辞書がそのまま読め、版は12桁の16進。
def test_load_seed(villa, seed):
    with SEED.open(encoding="utf-8-sig", newline="") as f:
        ids = {r["id"] for r in csv.DictReader(f)}
    assert seed.error == ""
    assert set(seed.areas) == ids
    assert re.fullmatch(r"[0-9a-f]{12}", seed.version)


# L1: BOM の有無はどちらも読める。
@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_load_with_and_without_bom(villa, tmp_path, encoding):
    dic = villa.load(write_dict(tmp_path / "d.csv", encoding=encoding))
    assert dic.error == ""
    assert set(dic.areas) == {r[0] for r in SYN_ROWS}


# L1: 版は改行コードでは変わらず、内容が違えば変わる。
def test_version_follows_content_not_newline(villa, tmp_path):
    lf = villa.load(write_dict(tmp_path / "lf.csv", newline="\n"))
    crlf = villa.load(write_dict(tmp_path / "crlf.csv", newline="\r\n"))
    changed = villa.load(write_dict(tmp_path / "ch.csv", rows=SYN_ROWS[:-1]))
    assert re.fullmatch(r"[0-9a-f]{12}", lf.version)
    assert lf.version == crlf.version
    assert lf.version != changed.version


# L1: towns が要るのは 確認済 だけ。
@pytest.mark.parametrize("status", ["未確認", "別荘地でない"])
def test_empty_towns_is_allowed_unless_confirmed(villa, tmp_path, status):
    rows = SYN_ROWS + [("T100", "風待ちの丘", "", "", status)]
    dic = villa.load(write_dict(tmp_path / "d.csv", rows=rows))
    assert dic.error == ""
    assert "T100" in dic.areas


def _broken(tmp_path, kind):
    path = tmp_path / "broken.csv"
    good = SYN_ROWS[:2]
    if kind == "無い":
        return tmp_path / "nothing.csv"
    if kind == "読めない:ディレクトリ":
        path.mkdir()
        return path
    if kind == "読めない:文字コード":
        return write_dict(path, good, encoding="cp932")
    if kind.startswith("列不足:"):
        missing = kind.split(":")[1]
        return write_dict(path, good, columns=[c for c in COLUMNS if c != missing])
    bad = {
        "id重複": ("T001", "風待ちの丘", "", "函南町", "確認済"),
        "名前が空": ("T100", "", "", "函南町", "確認済"),
        "未知のstatus": ("T100", "風待ちの丘", "", "函南町", "確認中"),
        "確認済でtownsが空": ("T100", "風待ちの丘", "", "", "確認済"),
    }[kind]
    return write_dict(path, good + [bad])


BROKEN = ["無い", "読めない:ディレクトリ", "読めない:文字コード", "列不足:status", "列不足:note",
          "id重複", "名前が空", "未知のstatus", "確認済でtownsが空"]


# L1・L2・L3・V10: 壊れた辞書は例外を出さず、理由を持ち、一部も使わず、判定なしになる。
@pytest.mark.parametrize("kind", BROKEN)
def test_broken_dictionary(villa, tmp_path, kind):
    dic = villa.load(_broken(tmp_path, kind))
    assert isinstance(dic.error, str) and dic.error
    assert dic.areas == {}
    record = make(villa, dic, location="函南町平井星見台高原",
                  headline="星見台高原中古戸建", description="別荘地内に建つ家")
    assert (record["villa"], record["villa_dict"], record["villa_unnamed"]) == ([], "", False)
    assert villa.level(dic, record) == "判定なし"
    saved = dict(record, villa=[{"id": "T001", "basis": "A", "where": "所在地"}],
                 villa_dict=OLD_VERSION, area_sqm=500.0, price_man=1000)
    assert villa.level(dic, saved) == "判定なし"
    assert villa.names(dic, saved) == []
    assert villa.group_confirmed(dic, [saved]) is False


# ---------------------------------------------------------------- L2 judge の戻り値

# L2: 戻り値は3項目だけ。各要素は id・basis・where だけ。版は今の辞書の版。
def test_judge_shape(villa, syn):
    result = villa.judge(syn, machi="函南町", location="函南町平井星見台高原", headline="中古戸建")
    assert result == {
        "villa": [{"id": "T001", "basis": "A", "where": "所在地"}],
        "villa_dict": syn.version,
        "villa_unnamed": False,
    }


# L2: 1つのidに1件。一番強い根拠（A>B>C>名前だけ>N）とその場所を残す。
@pytest.mark.parametrize("location,headline,description,basis,where", [
    ("函南町平井星見台高原", "中古戸建", "星見台高原内の温泉付き中古戸建", "A", "所在地"),
    ("函南町平井星見台高原", "星見台高原中古戸建", "", "A", "所在地"),
    ("函南町平井", "星見台高原中古戸建", "星見台高原内の温泉付き中古戸建", "B", "説明"),
    ("函南町平井", "星見台高原内の温泉付き中古戸建", "", "B", "見出し"),
    ("函南町平井", "星見台高原中古戸建", "星見台高原の紹介です", "C", "見出し"),
    ("函南町平井", "中古戸建", "星見台高原の近くです。詳しくは【星見台高原】", "名前だけ", "説明"),
    ("函南町平井", "中古戸建", "星見台高原の近くの家", "N", "説明"),
])
def test_one_entry_with_strongest_basis(villa, syn, location, headline, description,
                                        basis, where):
    record = make(villa, syn, location=location, headline=headline, description=description)
    assert record["villa"] == [{"id": "T001", "basis": basis, "where": where}]


# L2: 並びは id の順（文中の出現順ではない）。名前と別名が両方出ても1件。
def test_entries_sorted_by_id_and_merged(villa, syn):
    record = make(villa, syn,
                  description="月影ニュータウン内の家。星の丘内の区画。星見台高原内の家")
    assert [v["id"] for v in record["villa"]] == ["T001", "T002"]


# L2・V13: 引用文・電話・氏名を保存しない（値は id・根拠・場所・版だけ）。
def test_saved_items_hold_no_quotes(villa, syn):
    secret = "担当は架空太郎、電話000-0000-0000、秘密の引用文"
    record = villa.judge(
        syn, machi="函南町", location="函南町平井星見台高原",
        headline=f"月影ニュータウン内の家 {secret}",
        description=f"星見台高原内の温泉付き中古戸建。{secret}。別荘地内に建つ")
    dumped = json.dumps(record, ensure_ascii=False)
    for word in ["架空太郎", "000-0000-0000", "秘密の引用文", "温泉", "中古戸建", "星見台", "月影"]:
        assert word not in dumped
    assert set(record) == {"villa", "villa_dict", "villa_unnamed"}
    assert type(record["villa_unnamed"]) is bool
    assert record["villa"]
    for item in record["villa"]:
        assert set(item) == {"id", "basis", "where"}
        assert item["basis"] in {"A", "B", "C", "N", "名前だけ"}
        assert item["where"] in {"所在地", "見出し", "説明"}


# ---------------------------------------------------------------- A 所在地欄

# 設計§2の2・V1: 市町（＋大字）に続く住所の一部で、後ろが行末・番号・区画・丁目・期だけ。L9-3: 名前の前は市町か辞書の大字。
@pytest.mark.parametrize("location", [
    "函南町平井星見台高原",
    "函南町星見台高原",
    "田方郡函南町平井星見台高原",
    "静岡県田方郡函南町平井星見台高原529－587",
    "函南町平井星見台高原１７３３－６５３",
    "函南町平井星見台高原12区画",
    "函南町平井星見台高原2丁目",
    "函南町平井星見台高原第3期",
    "静岡県 函南町　平井 星見台高原",
])
def test_basis_a(villa, syn, location):
    record = make(villa, syn, location=location)
    assert_confirmed(villa, syn, record, "T001", "A")


# 設計§2の1・2・5、L7-6・V2: 所在地でも施設・近隣・余分な語なら確定にしない。
@pytest.mark.parametrize("location", [
    "函南町平井星見台高原そば",
    "函南町平井星見台高原入口",
    "函南町平井（星見台高原管理事務所）",
])
def test_location_that_is_not_an_address(villa, syn, location):
    assert villa.level(syn, make(villa, syn, location=location)) == "不明"


# ---------------------------------------------------------------- B 説明・見出しの述語

# 設計§2の3・V1: 述語ごとに確定になる（名前＋「別荘地」「分譲地」も可）。
@pytest.mark.parametrize("phrase", [
    "星見台高原内の温泉付き中古戸建",
    "星見台高原内に建つ住宅",
    "星見台高原内、南向きの平屋",
    "星見台高原内☆南向きの平屋",
    "星見台高原に建つ平屋",
    "星見台高原に佇む平屋",
    "星見台高原にある平屋",
    "星見台高原に位置する平屋",
    "星見台高原の一角の平屋",
    "星見台高原第2期の中古戸建",
    "星見台高原3区画の中古戸建",
    "星見台高原2丁目の中古戸建",
    "星見台高原別荘地内の中古戸建",
    "星見台高原分譲地内に建つ住宅",
])
def test_basis_b(villa, syn, phrase):
    record = make(villa, syn, description=phrase)
    assert_confirmed(villa, syn, record, "T001", "B")
    assert entry(record, "T001")["where"] == "説明"


# L7-3・V2: 述語の後ろに否定が続けば確定にしない。
@pytest.mark.parametrize("phrase", [
    "星見台高原内にない物件です",
    "星見台高原内の物件ではありません",
    "星見台高原内に建つのではなく町中の家",
])
def test_negated_predicate(villa, syn, phrase):
    assert villa.level(syn, make(villa, syn, description=phrase)) == "不明"


# L7-3・L9-2: 述語が施設へ続く時は確定にしない（N と 名前だけ のどちらに記録してもよい）。
@pytest.mark.parametrize("phrase", [
    "星見台高原内の管理事務所が受付です",
    "星見台高原にあるセンターで案内します",
    "星見台高原内の施設を利用できます",
])
def test_predicate_leading_to_facility(villa, syn, phrase):
    record = make(villa, syn, description=phrase)
    assert villa.level(syn, record) == "不明"


# ---------------------------------------------------------------- C 物件名が別荘地名＋種別だけ

# 設計§2の4・V1: 見出し全体が 名前（＋別荘地）（＋丁目）＋種別。
@pytest.mark.parametrize("headline", [
    "星見台高原中古戸建",
    "星見台高原別荘地中古戸建",
    "星見台高原別荘地2丁目中古戸建",
    "星見台高原　中古戸建",
])
def test_basis_c(villa, syn, headline):
    record = make(villa, syn, headline=headline)
    assert_confirmed(villa, syn, record, "T001", "C")
    assert entry(record, "T001")["where"] == "見出し"


# 設計§2の4・5、L7-6・V2: 余分な語、括弧だけ、見出し先頭だけ、「別荘地」だけは不明。
@pytest.mark.parametrize("headline", [
    "値下げ星見台高原中古戸建",
    "星見台高原の眺めが自慢の中古戸建",
    "星見台高原別荘地眺望良好中古戸建",
    "【星見台高原】家庭菜園の楽しめる庭",
    "星見台高原　家庭菜園の楽しめる庭",
    "星見台高原別荘地　南道路の土地",
])
def test_name_alone_is_unknown(villa, syn, headline):
    # HO06 V3: 大字が一致しない所在地では、今も不明
    assert villa.level(syn, make(villa, syn, location="函南町丹那", headline=headline)) == "不明"


# ---------------------------------------------------------------- N 打ち消し

# 設計§2の反例の原文・V2: どれも確定にしない（名前は出るので不明）。
@pytest.mark.parametrize("headline,description", [
    ("【南箱根ダイヤランド】近くの一般住宅", ""),
    ("中古戸建", "南箱根ダイヤランド別荘地外"),
    ("中古戸建", "南箱根ダイヤランドに隣接する分譲地"),
    ("中古戸建", "南箱根ダイヤランドではありません"),
    ("中古戸建", "弊社は南箱根ダイヤランドにも物件があります"),
    ("中古戸建", "南箱根ダイヤランドを望む高台"),
    ("【伊豆エメラルドタウン】家庭菜園の楽しめる庭", ""),
])
def test_design_counterexamples(villa, seed, headline, description):
    record = make(villa, seed, headline=headline, description=description)
    assert villa.level(seed, record) == "不明", record["villa"]


# 設計§2の反例・V2: 管理事務所の括弧（所在地欄）は確定にしない。
@pytest.mark.parametrize("location,expected", [
    ("裾野市須山（十里木高原別荘地管理事務所）", {"不明"}),
    ("裾野市須山（十里木高原別荘管理事務所）", {"不明", ""}),  # 辞書の名称と一字違い
])
def test_management_office_in_location(villa, seed, location, expected):
    record = make(villa, seed, machi="裾野市", location=location)
    assert villa.level(seed, record) in expected


# 設計§2の1・L7-2・V2: 名前（＋別荘地・分譲地、閉じ括弧、助詞）の直後の打ち消し語は N。
@pytest.mark.parametrize("phrase", [
    "星見台高原外の土地",
    "星見台高原ではありません",
    "星見台高原の区域外です",
    "星見台高原の近くの家",
    "星見台高原近隣の家",
    "星見台高原の隣の土地",
    "星見台高原に隣接する土地",
    "星見台高原まで車5分",
    "星見台高原から徒歩圏",
    "星見台高原方面の土地",
    "星見台高原入口の角地",
    "星見台高原手前の土地",
    "星見台高原を望む高台",
    "星見台高原が見える高台",
    "星見台高原にも物件があります",
    "星見台高原管理事務所",
    "星見台高原のバス停そば",
    "星見台高原センター",
    "星見台高原管理センター",
    "星見台高原別荘地の近くの家",
    "「星見台高原」の近くの家",
    "星見台高原分譲地に隣接",
])
def test_negation_after_name(villa, syn, phrase):
    record = make(villa, syn, description=phrase)
    assert entry(record, "T001")["basis"] == "N"
    assert villa.level(syn, record) == "不明"


# L7-2: 名前の直前の「近くの」「隣の」は、後ろに述語があっても打ち消す。
@pytest.mark.parametrize("phrase", [
    "近くの星見台高原内の温泉が使えます",
    "隣の星見台高原内に建つ家も紹介できます",
])
def test_negation_before_name(villa, syn, phrase):
    record = make(villa, syn, description=phrase)
    assert entry(record, "T001")["basis"] == "N"
    assert villa.level(syn, record) == "不明"


# L7-2・L7-4・設計§2・V2: 別の所の打ち消し語では消さず、肯定が1つあれば肯定を採る。
@pytest.mark.parametrize("location,description,basis", [
    ("函南町平井", "星見台高原内の中古戸建、函南駅まで車10分", "B"),
    ("函南町平井", "星見台高原内に建つ住宅。窓から海を望む", "B"),
    ("函南町平井", "隣の区画も販売中。星見台高原内の中古戸建", "B"),
    ("函南町平井", "星見台高原の近くに店。星見台高原内の温泉付き中古戸建", "B"),
    ("函南町平井", "星見台高原内の温泉付き中古戸建。星見台高原まで車5分", "B"),
    ("函南町平井星見台高原", "星見台高原まで車5分", "A"),
])
def test_positive_survives_other_negation(villa, syn, location, description, basis):
    record = make(villa, syn, location=location, description=description)
    assert_confirmed(villa, syn, record, "T001", basis)


# ---------------------------------------------------------------- 市町

# 設計§2・L3・V2・V3: 市町が空・towns に無いなら、A・B・C があっても不明。
@pytest.mark.parametrize("machi", ["", "熱海市"])
@pytest.mark.parametrize("fields", [
    {"location": "{machi}星見台高原"},
    {"description": "星見台高原内の温泉付き中古戸建"},
    {"headline": "星見台高原中古戸建"},
], ids=["A", "B", "C"])
def test_town_empty_or_different(villa, syn, machi, fields):
    args = {"location": "", **{k: v.format(machi=machi) for k, v in fields.items()}}
    record = make(villa, syn, machi=machi, **args)
    assert villa.level(syn, record) == "不明"


# L7-5・V1: 2市町にまたがる名称はどちらでも確定、他の市町は不明。
@pytest.mark.parametrize("machi,expected", [
    ("伊豆の国市", "確定"), ("函南町", "確定"), ("熱海市", "不明"),
])
def test_name_spanning_two_towns(villa, syn, machi, expected):
    record = make(villa, syn, machi=machi, location=machi + "月影ニュータウン")
    assert villa.level(syn, record) == expected


# V2: 対象町の外にある同名系の別荘地（天城ハイランド＝東伊豆町）は、市町違いで確定にしない。
def test_seed_same_like_name_in_other_town(villa, seed):
    record = make(villa, seed, machi="伊豆市", location="伊豆市天城ハイランド")
    assert villa.level(seed, record) == "不明"


# ---------------------------------------------------------------- 別荘の語・地名・名称なし

# 設計§2の表・SPEC R13-03・V2: 「別荘」の語だけは、なし。
@pytest.mark.parametrize("phrase", [
    "別荘にも最適",
    "定住、別荘、保養所等としても利用可能",
    "別荘向きの静かな家",
    "大型別荘",
])
def test_villa_word_alone_is_none(villa, seed, phrase):
    record = make(villa, seed, description=phrase)
    assert (record["villa"], record["villa_unnamed"]) == ([], False)
    assert villa.level(seed, record) == ""
    assert villa.names(seed, record) == []


# SPEC R13-03（地名と別荘地名は別）・種辞書の note: 地名だけでは当たらない。
@pytest.mark.parametrize("machi,location", [
    ("熱海市", "熱海市伊豆山1102-1"),
    ("熱海市", "熱海市西熱海町2丁目"),
    ("熱海市", "熱海市上多賀"),
    ("伊豆の国市", "伊豆の国市富士見"),
    ("裾野市", "裾野市須山"),
    ("函南町", "田方郡函南町平井"),
])
def test_place_names_are_not_villa_names(villa, seed, machi, location):
    record = make(villa, seed, machi=machi, location=location)
    assert record["villa"] == []
    assert villa.level(seed, record) == ""


# L7-7・V3: 名称の無い「別荘地内」等は unnamed=真で不明（確定にしない）。
@pytest.mark.parametrize("fields", [
    {"description": "別荘地内に建つ家"},
    {"description": "別荘地の中の静かな家"},
    {"description": "緑豊かな別荘地に建つ平屋"},
    {"headline": "閑静な別荘地内の中古戸建"},
])
def test_unnamed_villa_area(villa, syn, fields):
    record = make(villa, syn, **fields)
    assert (record["villa"], record["villa_unnamed"]) == ([], True)
    assert villa.level(syn, record) == "不明"
    assert villa.names(syn, record) == []


# L7-7: 打ち消しは unnamed にしない。
def test_unnamed_negated(villa, syn):
    record = make(villa, syn, description="別荘地内ではありません")
    assert record["villa_unnamed"] is False
    assert villa.level(syn, record) == ""


# L7-7: 確認済の名前が出る時は unnamed にしない。
def test_unnamed_is_false_when_a_name_appears(villa, syn):
    record = make(villa, syn, description="星見台高原内に建つ。別荘地内の静かな家")
    assert record["villa_unnamed"] is False
    assert villa.level(syn, record) == "確定"


# ---------------------------------------------------------------- 未確認・長い方・短い別名

# L7-1・V3: 未確認・別荘地でない の名前は判定に使わない。
@pytest.mark.parametrize("machi,location,description", [
    ("函南町", "函南町上沢パサディナタウン", "パサディナタウン内の中古戸建"),
    ("三島市", "三島市東大場", "東大場内の中古戸建"),
    ("三島市", "三島市富士ビレッジ", "富士ビレッジ内に建つ家"),
])
def test_seed_unconfirmed_names_are_ignored(villa, seed, machi, location, description):
    record = make(villa, seed, machi=machi, location=location, description=description)
    assert record["villa"] == []
    assert villa.level(seed, record) == ""


# 設計§2・L7-1: 長い 未確認・別荘地でない の名前の一部に、短い 確認済 を当てない。
@pytest.mark.parametrize("long_name", ["若葉台パークタウン", "若葉台グリーンテラス"])
def test_longer_unused_name_wins(villa, syn, long_name):
    record = make(villa, syn, location=f"函南町平井{long_name}",
                  description=f"{long_name}内の温泉付き中古戸建")
    assert record["villa"] == []
    assert villa.level(syn, record) == ""
    short = make(villa, syn, location="函南町平井若葉台")  # 短い方そのものは当たる
    assert_confirmed(villa, syn, short, "T004", "A")


# 設計§2: 確認済どうしでも長い方を採る。
def test_longer_confirmed_name_wins(villa, syn):
    record = make(villa, syn, location="函南町平井奥星見台高原")
    assert [v["id"] for v in record["villa"]] == ["T007"]


# 設計§2: 2文字以下の別名は A だけに使う。
def test_two_char_alias_works_in_a(villa, syn):
    record = make(villa, syn, location="函南町平井星野")
    assert_confirmed(villa, syn, record, "T001", "A")


# 設計§2: 2文字以下の別名は B・C では確定にしない。
@pytest.mark.parametrize("fields", [
    {"description": "星野内の温泉付き中古戸建"},
    {"headline": "星野中古戸建"},
], ids=["B", "C"])
def test_two_char_alias_not_in_b_or_c(villa, syn, fields):
    assert villa.level(syn, make(villa, syn, **fields)) != "確定"


# 設計§2（境界）: 3文字の別名は B にも使う。
def test_three_char_alias_works_in_b(villa, syn):
    record = make(villa, syn, description="星の丘内の温泉付き中古戸建")
    assert_confirmed(villa, syn, record, "T001", "B")


# ---------------------------------------------------------------- L6 正規化

# L6・V1: 長音とハイフンの類を1つに寄せる。
@pytest.mark.parametrize("dash", ["ー", "ｰ", "−", "－", "‐", "‑", "–", "—", "-"],
                         ids=lambda c: f"U+{ord(c):04X}")
def test_dash_variants(villa, syn, dash):
    name = f"月影ニュ{dash}タウン"
    record = make(villa, syn, machi="伊豆の国市", location="伊豆の国市" + name)
    assert_confirmed(villa, syn, record, "T002", "A")


# L6・V1: NFKC（半角カナ）と空白除去。
@pytest.mark.parametrize("name", ["月影ﾆｭｰﾀｳﾝ", "月影 ニュー　タウン"], ids=["半角カナ", "空白"])
def test_width_and_space_variants(villa, syn, name):
    record = make(villa, syn, machi="伊豆の国市", description=f"{name}内の温泉付き中古戸建")
    assert_confirmed(villa, syn, record, "T002", "B")


# L6: ヶ・ケ・が はコードで寄せない（辞書の別名で吸収する）。
@pytest.mark.parametrize("name", ["雲海ケ丘", "雲海が丘", "雲海ガ丘"])
def test_ke_ga_is_not_folded(villa, syn, name):
    record = make(villa, syn, machi="裾野市", location="裾野市須山" + name)
    assert villa.level(syn, record) == ""


# ---------------------------------------------------------------- L3 level

def saved_record(dic_version, items, *, machi="函南町", unnamed=False):
    return {"machi": machi, "location": "函南町平井", "text": "中古戸建",
            "villa": items, "villa_dict": dic_version, "villa_unnamed": unnamed}


# L3: 版が同じなら保存した villa から決める。
@pytest.mark.parametrize("basis,machi,expected", [
    ("A", "函南町", "確定"), ("B", "函南町", "確定"), ("C", "函南町", "確定"),
    ("名前だけ", "函南町", "不明"), ("N", "函南町", "不明"),
    ("B", "", "不明"), ("B", "熱海市", "不明"),
])
def test_level_from_saved_items(villa, syn, basis, machi, expected):
    record = saved_record(syn.version, [{"id": "T001", "basis": basis, "where": "説明"}],
                          machi=machi)
    assert villa.level(syn, record) == expected


# L3: 確定には id が 確認済 である事が要る。
def test_level_requires_confirmed_status(villa, syn):
    record = saved_record(syn.version, [{"id": "T003", "basis": "A", "where": "所在地"}],
                          machi="熱海市")
    assert villa.level(syn, record) != "確定"


# L3: 版が同じで何も無ければ、なし。unnamed だけなら不明。
@pytest.mark.parametrize("unnamed,expected", [(False, ""), (True, "不明")])
def test_level_without_saved_names(villa, syn, unnamed, expected):
    record = saved_record(syn.version, [], unnamed=unnamed)
    assert villa.level(syn, record) == expected


# L3: 版が同じなら所在地を読み直さない（保存が正）。
def test_level_same_version_trusts_saved(villa, syn):
    record = saved_record(syn.version, [])
    record["location"] = "函南町平井星見台高原"
    assert villa.level(syn, record) == ""


def old_record(kind, **fields):
    record = {"machi": "函南町", "location": "函南町平井", "text": "中古戸建", **fields}
    if kind == "版違い":
        record.update(villa=[{"id": "T001", "basis": "B", "where": "説明"}],
                      villa_dict=OLD_VERSION, villa_unnamed=False)
    return record


# L3・V13: 版違い・項目なしは、所在地と見出しだけで確定になる物は確定。
@pytest.mark.parametrize("kind", ["版違い", "項目なし"])
@pytest.mark.parametrize("fields", [
    {"location": "函南町平井星見台高原"},
    {"text": "星見台高原中古戸建"},
    {"text": "星見台高原内の温泉付き中古戸建"},
], ids=["A", "C", "B見出し"])
def test_stale_record_rejudged_from_location_and_headline(villa, syn, kind, fields):
    record = old_record(kind, **fields)
    assert villa.level(syn, record) == "確定"
    assert villa.names(syn, record) == ["星見台高原"]


# L3・V13: ほかは未再判定（保存した根拠は使わない）。
@pytest.mark.parametrize("kind", ["版違い", "項目なし"])
@pytest.mark.parametrize("fields", [
    {},
    {"text": "【星見台高原】家庭菜園の楽しめる庭"},
    {"location": "平井星見台高原", "machi": ""},
], ids=["名前なし", "名前だけ", "市町が空"])
def test_stale_record_otherwise(villa, syn, kind, fields):
    assert villa.level(syn, old_record(kind, **fields)) == "未再判定"


# L1・L3・V13: 辞書を直すと版が変わり、次の巡回で判定し直せる。
def test_dictionary_update_cycle(villa, tmp_path):
    before = villa.load(write_dict(tmp_path / "a.csv"))
    after = villa.load(write_dict(
        tmp_path / "b.csv", rows=[r if r[0] != "T001" else r[:4] + ("未確認",) for r in SYN_ROWS]))
    record = make(villa, before, description="星見台高原内の温泉付き中古戸建")
    assert villa.level(before, record) == "確定"
    assert villa.level(after, record) == "未再判定"
    again = make(villa, after, description="星見台高原内の温泉付き中古戸建")
    assert villa.level(after, again) == ""


# ---------------------------------------------------------------- L4 names

# L4: 確定・不明の根拠になった id の正式名（別名で当たっても正式名）。
@pytest.mark.parametrize("description,expected_level", [
    ("星の丘内の温泉付き中古戸建", "確定"),
    ("星の丘まで車5分", "不明"),
])
def test_names_returns_official_name(villa, syn, description, expected_level):
    record = make(villa, syn, description=description)
    assert villa.level(syn, record) == expected_level
    assert villa.names(syn, record) == ["星見台高原"]


# ---------------------------------------------------------------- L5 行のまとまり

def row_member(villa, dic, confirmed, *, location="函南町平井", area=500.0, price=1000):
    """同じ行の1掲載。確定かどうかは説明文だけが違う。"""
    record = make(villa, dic, location=location,
                  description="星見台高原内の温泉付き中古戸建" if confirmed else "")
    record.update(area_sqm=area, price_man=price)
    assert (villa.level(dic, record) == "確定") is confirmed
    return record


# L5・V7: 片方だけが確定でも行ごと真（順序によらない）。
@pytest.mark.parametrize("order", [(True, False), (False, True), (False, False, True)])
def test_group_widens(villa, syn, order):
    rows = [row_member(villa, syn, c) for c in order]
    assert villa.group_confirmed(syn, rows) is True


# L5: 確定が無ければ偽（不明の掲載があっても）。
def test_group_without_confirmed(villa, syn):
    unknown = make(villa, syn, description="星見台高原まで車5分", area_sqm=500.0, price_man=1000)
    assert villa.group_confirmed(syn, [row_member(villa, syn, False), unknown]) is False


GROUP_BLOCKERS = [
    {"price": None},
    {"area": None},
    {"location": "函南町"},
    {"location": "静岡県田方郡函南町"},
    {"location": ""},
]


# L5・V7: 面積か価格が空、大字の無い所在地へは、ほかの掲載へ広げない。
@pytest.mark.parametrize("blocker", GROUP_BLOCKERS,
                         ids=["価格が空", "面積が空", "市町まで", "県郡市町まで", "所在地なし"])
def test_group_does_not_widen(villa, syn, blocker):
    rows = [row_member(villa, syn, True, **blocker), row_member(villa, syn, False, **blocker)]
    assert villa.group_confirmed(syn, rows) is False
    assert villa.group_confirmed(syn, rows[::-1]) is False


# L5: 自分自身が確定なら、条件に欠けていても真。
@pytest.mark.parametrize("blocker", GROUP_BLOCKERS,
                         ids=["価格が空", "面積が空", "市町まで", "県郡市町まで", "所在地なし"])
def test_group_own_confirmation(villa, syn, blocker):
    assert villa.group_confirmed(syn, [row_member(villa, syn, True, **blocker)]) is True


# ---------------------------------------------------------------- 設計§3の合格(b)・V12

def _confirmed_cases():
    """種辞書の 確認済 の全名称・全別名 × 市町 × A・B・C。判定側の読み込みは使わない。"""
    cases = []
    with SEED.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if row["status"] != "確認済":
                continue
            towns = {}
            for town in row["towns"].split("；"):
                machi, _, oaza = town.partition(":")
                towns.setdefault(machi, oaza)  # 市町ごとに1つ（L7-5: 大字では落とさない）
            names = [row["name"]] + [a for a in row["aliases"].split("；") if a]
            for name in names:
                short = len(re.sub(r"\s", "", unicodedata.normalize("NFKC", name))) <= 2
                for machi, oaza in towns.items():
                    for basis in ("A",) if short else ("A", "B", "C"):
                        cases.append(pytest.param(
                            row["id"], row["name"], name, machi, oaza, basis,
                            id=f"{row['id']}-{name}-{machi}-{basis}"))
    return cases


# 設計§3(b)・L7-6: 確認済の全名称・全別名の代表的な肯定の書き方が確定になる。
@pytest.mark.parametrize("area_id,official,name,machi,oaza,basis", _confirmed_cases())
def test_every_confirmed_name_is_confirmed(villa, seed, area_id, official, name,
                                           machi, oaza, basis):
    place = machi + oaza
    fields = {
        "A": {"location": place + name},
        "B": {"location": place, "description": f"{name}内の温泉付き中古戸建"},
        "C": {"location": place, "headline": f"{name}中古戸建"},
    }[basis]
    record = make(villa, seed, machi=machi, **fields)
    assert_confirmed(villa, seed, record, area_id, basis)
    assert villa.names(seed, record) == [official]
