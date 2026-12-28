"""第4便 H147（採用後は第5便 H150 も）の追加の受入 Y1・Y3〜Y5（AW-20261227-HO09）。

# @owns 第4便以降の収集先を足しても、既存の収集先の中身・順と読み取りが壊れない事の確認

期待値の根拠は docs/tasks/20261227_batch4_5_plan.md の受入と差分の節、
URL は docs/research/20261227_batch4_5_adoption.md（urls.yaml から写さない）。通信しない。
"""
import functools
import hashlib
import json
import socket
import time
import urllib.parse

import pytest
import yaml

import carryover
import fetchstate
import test_kodate_result as kr
import watch

NINE = ["伊豆の国市", "函南町", "三島市", "沼津市", "裾野市", "清水町", "長泉町", "熱海市", "伊豆市"]
# 採用された順に並べる。足す時は1行追記: (id, 一覧の市町, 所在地の書き出し, 採用裁定のURL)
CANDIDATES = [
    ("kodate_result_fp_kannami", "函南町", "田方郡函南町", "https://www.fp-housing.com/kodate/shizuoka/result/tagata_kannami-city.html"),
    ("kodate_result_homepartners_izu", "伊豆市", "伊豆市", "https://www.homepartners-shizuoka.co.jp/kodate/shizuoka/result/izu-city.html"),
]
IDS = [c[0] for c in CANDIDATES]

# 基点 4208a711 の urls.yaml を読んだ中身の固定値（_digest の形。改行コードや注記には左右されない）
BASE_COUNT = 157
BASE_SITES = "3810bc777cc6c631f1b0137caac4a8e8a547a73f8e4c64c5d5e8601b79d115ac"
BASE_FILTERS = "447862b33ae931615d9f53b42ae3eef93b069e268b3903dbfb28a67d1ed94051"
BASE_EXTRA = "ac4d907ae53deb1087977457209b7dda3fd5916bf6fc44b2db8bab706d53eeb5"


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("試験からネットワークに出ようとした")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(watch, "_MACHI_NAMES", watch._build_machi_names(_config()["filters"]))
    monkeypatch.setattr(watch, "_SITE_DEADLINE", [0.0])
    monkeypatch.setattr(time, "sleep", lambda s: None)


@functools.lru_cache(maxsize=None)
def _config():
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)   # 速さのためだけ。読み方は safe_load と同じ
    return yaml.load((kr.ROOT / "urls.yaml").read_text(encoding="utf-8"), Loader=loader)


def _digest(obj):
    text = json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _entry(sid):
    got = [s for s in _config()["sites"] if s["id"] == sid]
    assert len(got) == 1, (sid, len(got))
    return got[0]


# ---------------------------------------------------------------- Y1
def test_y1_base_sites_are_unchanged_at_the_head():
    # Y1: 既存157件の中身と順は不変（後ろに足すのは妨げない）
    assert _digest(_config()["sites"][:BASE_COUNT]) == BASE_SITES


def test_y1_filters_and_sources_extra_are_unchanged():
    # Y1: filters・sources_extra は不変
    assert _digest(_config()["filters"]) == BASE_FILTERS
    assert _digest(_config()["sources_extra"]) == BASE_EXTRA


@pytest.mark.parametrize("sid,town,head,url", CANDIDATES, ids=IDS)
def test_y1_added_entry_is_after_the_base_and_is_the_adopted_one(sid, town, head, url):
    # Y1・差分1: 基点より後ろに1件。URLは一字一句、他の項目は既存13件と同じ
    site = _entry(sid)
    assert _config()["sites"].index(site) >= BASE_COUNT
    assert site.get("name")
    assert {k: v for k, v in site.items() if k != "name"} == {
        "id": sid, "url": url, "status": "verified", "channel": "③-B", "kind": "中古戸建",
        "filter_keywords": NINE,
    }
    assert [s["id"] for s in _config()["sites"] if s["url"] == url] == [sid]


# ---------------------------------------------------------------- Y3
def _order(sites):
    """巡回の並べ替えの後の、行の固定の順（本番と同じ2段）。"""
    sites = watch._disperse_by_domain([dict(s) for s in sites])
    return [r["id"] for r in carryover._fixed_order([{"id": s["id"]} for s in sites], sites)]


# H150 だけの再確定（docs/review/20261228_akiya_ho09_RV01.md 判定4）。同じドメインが2件になり、清水町の一覧が
# 次の7件を追い越すことに限って許す。値は追い越される側の (設定の名前の市町, URLの市町の名前)
H150 = "kodate_result_homepartners_izu"
H150_MOVED = "kodate_result_homepartners_shimizu"
H150_OVERTAKEN = {
    "kodate_result_ozaki_atami": ("熱海市", "atami-city"),
    "kodate_result_room_mishima": ("三島市", "mishima-city"),
    "kodate_result_nirafu_izunokuni": ("伊豆の国市", "izunokuni-city"),
    "kodate_result_coconest_susono": ("裾野市", "susono-city"),
    "kodate_result_very_susono": ("裾野市", "susono-city"),
    "kodate_result_kubota_susono": ("裾野市", "susono-city"),
    "kodate_result_fstyle_mishima": ("三島市", "mishima-city"),
}


def _orders_around(sid):
    """sid を足す前と後の固定の順。後の順からは sid を除く。"""
    before = _config()["sites"][:BASE_COUNT] + [_entry(i) for i in IDS[:IDS.index(sid)]]
    added = _order(before + [_entry(sid)])
    assert added.count(sid) == 1
    return _order(before), [i for i in added if i != sid]


@pytest.mark.parametrize("sid", [i for i in IDS if i != H150])
def test_y3_adding_the_site_keeps_the_order_of_existing_sites(sid):
    # Y3: 足しても、既存どうし（基点157件と先に足した候補）の固定の順＝行の代表と★・非表示の引き先が変わらない
    old, new = _orders_around(sid)
    assert new == old


def test_y3_h150_changes_only_the_ruled_seven_pairs():
    # Y3（H150の再確定）: 入れ替わる組は、清水町の一覧が追い越す7件と厳密に一致。ほかの組は0
    old, new = _orders_around(H150)
    assert sorted(new) == sorted(old)
    was = {sid: n for n, sid in enumerate(old)}
    swapped = {(a, b) for n, a in enumerate(new) for b in new[n + 1:] if was[a] > was[b]}
    assert swapped == {(H150_MOVED, other) for other in H150_OVERTAKEN}


def test_y3_h150_overtaken_lists_are_not_the_shimizu_town_list():
    # Y3（H150の再確定）・RV01判定4の市町の非重複: 設定の名前とURLで、追い越される側に清水町の一覧が無い
    moved = _entry(H150_MOVED)
    assert moved["name"].endswith("清水町") and moved["url"].endswith("/sunto_shimizu-city.html")
    for sid, (town, slug) in H150_OVERTAKEN.items():
        site = _entry(sid)
        path = urllib.parse.urlsplit(site["url"]).path
        assert site["name"].endswith(town) and path.endswith(f"/{slug}.html"), (sid, site["name"], site["url"])
        assert "清水" not in site["name"] and "shimizu" not in path, sid


# ---------------------------------------------------------------- Y4
@pytest.mark.parametrize("sid", IDS)
def test_y4_new_id_uses_the_existing_adapter(sid):
    # Y4: 既存のアダプタ parse_kodate_result に割り当たる
    assert watch.get_adapter(_entry(sid)["id"]) is watch.parse_kodate_result


# ---------------------------------------------------------------- Y5
@pytest.mark.parametrize("sid,town,head,url", CANDIDATES, ids=IDS)
def test_y5_town_list_keeps_used_houses_and_counts_new_builds_as_excluded(sid, town, head, url):
    # Y5: 市町の一覧の合成ページを、urls.yaml の設定と登録アダプタで読む。中古だけがその市町で残る
    site = _entry(sid)
    html = kr.html_page(
        [kr.card(1, address=f"{head}架空1"),
         kr.card(2, kind="新築一戸建", address=f"{head}架空2"),
         kr.card(3, address=f"{head}架空3"),
         kr.card(4, kind="新築売戸建住宅", address=f"{head}架空4")],
        declared=4, note=f'<h2 class="heading-article">{town}の中古一戸建て 一覧</h2>')
    session = kr.Site()
    out = watch.get_adapter(sid)(html, site["url"], site["filter_keywords"], _config()["filters"], session)
    host = "https://" + url.split("/")[2]
    assert [r["url"] for r in out] == [f"{host}/kodate/detail-T0001/", f"{host}/kodate/detail-T0003/"]
    assert [(r["machi"], r["shubetsu"]) for r in out] == [(town, "中古戸建")] * 2
    assert (out.state, out.raw, out.declared, out.excluded, out.unreadable) == (fetchstate.DONE, 4, 4, 2, 0)
    assert session.calls == []
