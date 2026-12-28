"""市町の誤読の直し（watch.extract_machi）の独立試験 M1〜M6（AW-20261228-HO10 単位1）。

# @owns 市町村名で始まる所在地の市町を、後ろの字で取り違えない事の確認

期待値の根拠は docs/tasks/20261228_ho10_parse_contract.md の単位1だけ。所在地は架空。通信しない。
M4・M5 の値は「変更前と同じ」事を見る値で、正しい市町という意味ではない（M5 の後の2例は別の不具合）。
"""
import socket
from pathlib import Path

import pytest
import yaml

import watch

ROOT = Path(__file__).resolve().parent.parent
URL = "https://fudosan.example.test/detail/1"
FILTERS = {
    "price_max_man": 1000,
    "area_min_sqm": 330,
    "price_ceiling_by_type": {"中古戸建": 3000},
    "exclude_areas": [],
    "interest_keywords": [],
    "caution_keywords": [],
    "interest_groups": {"架空の熱海の組": {"熱海市": ["清水町"]}, "架空の清水の組": {"清水町": ["清水町"]}},
}


@pytest.fixture(autouse=True)
def _offline_with_registered_towns(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("試験からネットワークに出ようとした")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    # 登録した市町は本番と同じ組み立て（urls.yaml の filters.camp.tiers）
    config = yaml.safe_load((ROOT / "urls.yaml").read_text(encoding="utf-8"))
    monkeypatch.setattr(watch, "_MACHI_NAMES", watch._build_machi_names(config["filters"]))


def record(location, flag_text=None):
    return watch._make_record(URL, location or flag_text, 480, 352.0, False,
                              flag_text if flag_text is not None else f"中古戸建 {location}",
                              FILTERS, location=location, default_type="中古戸建")


@pytest.mark.parametrize("text,town", [
    ("熱海市清水町", "熱海市"),
    ("静岡県熱海市清水町12-7", "熱海市"),
    ("伊東市清水町1", "伊東市"),
    ("富士宮市清水町", "富士宮市"),
])
def test_m1_leading_city_wins_over_the_town_name_behind_it(text, town):
    # M1: 先頭の市を返す（後ろの「清水町」で清水町にしない）
    assert watch.extract_machi(text) == town


def test_m1_card_text_without_location_follows_the_same_rule():
    # M1・M4後段: 所在地が無くカードの文で判定する掲載も、市町村名で始まれば先頭の市町
    got = record("", "熱海市清水町12 中古戸建")
    assert got["machi"] == "熱海市"


@pytest.mark.parametrize("text", ["静岡市清水区下清水町", "静岡県静岡市清水区下清水町"])
def test_m2_ward_is_not_read_as_shimizu_town(text):
    # M2: 静岡市清水区の「下清水町」を清水町にしない
    assert watch.extract_machi(text) == "静岡市清水区"


@pytest.mark.parametrize("text", ["駿東郡清水町伏見", "清水町徳倉", "中古戸建　清水町徳倉"])
def test_m3_shimizu_town_stays(text):
    # M3: 本当の清水町は清水町のまま
    assert watch.extract_machi(text) == "清水町"


@pytest.mark.parametrize("text,same_as_before", [
    ("浜松市中央区清水町", "清水町"),       # 登録の無い市で始まる（先頭の市をそのまま返さない）
    ("神奈川県藤沢市清水町", "清水町"),
    ("磐田市見付", ""),
    ("静岡県掛川市下垂木", ""),
    ("格安物件　熱海市清水町", "清水町"),   # 市町村名で始まらない文は今の探し方のまま
    ("海の見える町　熱海市下多賀", "熱海市"),
    ("中古戸建　伊豆の国市長岡", "伊豆の国市"),
    ("富士山を望む高台の家　御殿場市印野", "御殿場市"),
    ("駅近・南向き", ""),
    ("", ""),
])
def test_m4_other_texts_give_the_same_result_as_before(text, same_as_before):
    # M4: 登録の無い市町村で始まる文・市町村名で始まらない文・空の文は、変更前と同じ
    assert watch.extract_machi(text) == same_as_before


@pytest.mark.parametrize("flag_text,same_as_before", [
    ("架空の家　清水町徳倉　中古戸建", "清水町"),
    ("架空の家　浜松市中央区　中古戸建", ""),
    ("", ""),
])
def test_m4_card_text_without_location_is_unchanged_when_not_leading(flag_text, same_as_before):
    # M4後段: 所在地の無い掲載で、先頭が市町村名でない文は変更前と同じ
    got = watch._make_record(URL, "架空の家", 480, 352.0, False, flag_text, FILTERS,
                             location="", default_type="中古戸建")
    assert got["machi"] == same_as_before


@pytest.mark.parametrize("text,same_as_before", [
    ("三島市街まで10分　函南町平井", "函南町"),
    ("三島市街まで10分　伊豆市修善寺", "三島市"),   # 広告文を拾う別の不具合。今回は変えない
    ("函南町まで10分　三島市谷田", "函南町"),       # 同上
])
def test_m5_advertisement_at_the_head_is_unchanged(text, same_as_before):
    # M5: 先頭が広告文なら、結果は変更前と同じ値
    assert watch.extract_machi(text) == same_as_before


@pytest.mark.parametrize("location,town", [
    ("田方郡函南町平井1", "函南町"),
    ("静岡県伊豆の国市長岡2", "伊豆の国市"),
    ("三島市谷田3", "三島市"),
    ("沼津市内浦4", "沼津市"),
    ("駿東郡清水町徳倉5", "清水町"),
    ("静岡県駿東郡長泉町下土狩6", "長泉町"),
    ("裾野市佐野7", "裾野市"),
    ("熱海市下多賀8", "熱海市"),
    ("伊豆市修善寺9", "伊豆市"),
])
def test_m6_nine_towns_keep_their_record(location, town):
    # M6: 9市町の代表の所在地は key・種別・価格・面積・市町が不変
    got = record(location)
    assert (got["key"], got["shubetsu"], got["price_man"], got["area_sqm"], got["machi"]) == (
        f"{URL}|{location}", "中古戸建", 480, 352.0, town)


def test_m6_atami_shimizu_changes_only_the_town_and_what_follows_from_it():
    # M6: 「熱海市清水町」は key・種別・価格・面積・判定が不変。市町と、市町で決まる地区グループは新しい市町に従う
    got = record("熱海市清水町")
    assert (got["key"], got["shubetsu"], got["price_man"], got["area_sqm"], got["verdict"], got["location"]) == (
        f"{URL}|熱海市清水町", "中古戸建", 480, 352.0, "適合", "熱海市清水町")
    assert got["machi"] == "熱海市"
    assert got["interest"] == ["架空の熱海の組"]
