"""第2・3便（地元業者の追加）の準備。県全体の一覧の読み取りと、足した時の行の順（契約U）。

# @owns 承認前の収集先を足した時に、既存の読み取りと行の順が壊れない事の確認

urls.yaml は変えない。3件のURLは docs/tasks/20261226_batch2_3_plan.md の表（本人の承認待ち）で、
ここでは順の計算の中だけに使い、通信しない。
"""
import copy
import functools

import pytest
import yaml

import carryover
import test_kodate_result as kr
import watch

NINE = ["伊豆の国市", "函南町", "三島市", "沼津市", "裾野市", "清水町", "長泉町", "熱海市", "伊豆市"]
# 未実装: 決定 2026-12-26 #1373 → docs/tasks/20261226_batch2_3_plan.md
CANDIDATES = [
    ("kodate_result_sanyo_shizuoka", "https://www.sanyo-34.co.jp/kodate/shizuoka/result/"),
    ("kodate_result_asunarokan_mishima", "https://www.asunarokan.com/kodate/shizuoka/result/mishima-city.html"),
    ("kodate_result_turukame_shizuoka", "https://www.turukame-fudosan.com/kodate/shizuoka/result/"),
]


@pytest.fixture(autouse=True)
def _towns(monkeypatch):
    monkeypatch.setattr(watch, "_MACHI_NAMES", watch._build_machi_names(_config()["filters"]))


@functools.lru_cache(maxsize=None)
def _config():
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)   # 速さのためだけ。読み方は safe_load と同じ
    return yaml.load((kr.ROOT / "urls.yaml").read_text(encoding="utf-8"), Loader=loader)


def _prefecture_page(cards, **kw):
    """見出しに市町が1つに決まらない一覧（県全体）。"""
    return kr.html_page(cards, note='<h2 class="heading-article">静岡県の中古一戸建て 一覧</h2>', **kw)


# ---------------------------------------------------------------- U1
def test_u1_prefecture_list_keeps_only_used_houses_in_nine_towns():
    inside = [kr.card(i, address=a) for i, a in enumerate(
        ["伊豆の国市架空1", "田方郡函南町架空2", "三島市架空3", "沼津市架空4", "裾野市架空5",
         "駿東郡清水町架空6", "駿東郡長泉町架空7", "熱海市架空8", "伊豆市架空9"], 1)]
    other = [kr.card(i, address=a) for i, a in enumerate(["富士市架空1", "御殿場市架空2", "伊東市架空3", "静岡市清水区架空4"], 20)]
    new = [kr.card(i, kind="新築一戸建", address=a) for i, a in enumerate(["沼津市架空5", "富士市架空6"], 30)]
    page = kr.read(_prefecture_page([*other[:2], *inside, *new, *other[2:]], declared=15), keywords=NINE)
    assert [p["machi"] for p in page.props] == NINE_ORDER
    assert {p["shubetsu"] for p in page.props} == {"中古戸建"}
    assert (page.excluded, page.unreadable, page.declared, len(page.card_keys)) == (6, 0, 15, 15)


NINE_ORDER = ["伊豆の国市", "函南町", "三島市", "沼津市", "裾野市", "清水町", "長泉町", "熱海市", "伊豆市"]


def test_u1_unreadable_address_in_prefecture_list_is_not_dropped_silently():
    page = kr.read(_prefecture_page([kr.card(1, address="沼津市架空1"), kr.card(2, address="所在地はお問い合わせください")],
                                    declared=2), keywords=NINE)
    assert (len(page.props), page.excluded, page.unreadable) == (1, 0, 1)


# ---------------------------------------------------------------- U2（設計 Z3）
def _order(sites):
    sites = watch._disperse_by_domain(copy.deepcopy(sites))
    return [r["id"] for r in carryover._fixed_order([{"id": s["id"]} for s in sites], sites)]


def test_u2_adding_three_sites_does_not_change_the_order_of_existing_sites():
    sites = [s for s in _config()["sites"] if s["id"] not in dict(CANDIDATES)]
    added = sites + [{"id": i, "url": u, "name": i} for i, u in CANDIDATES]
    before, after = _order(sites), _order(added)
    assert [i for i in after if i not in dict(CANDIDATES)] == before
    assert set(after) - set(before) == set(dict(CANDIDATES))
