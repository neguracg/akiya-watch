# -*- coding: utf-8 -*-
"""契約Q（別荘地の説明欄）の独立試験。AW-20261226-HO06

# @owns 説明欄を別の欄として判定へ渡す事（契約Q1〜Q5・受入W1・W2・W3・W5）の独立試験

正本: docs/tasks/20261226_ho06_contract.md の Q と V（裁定。Qより優先）。既存の規則は docs/tasks/20261225_r13_contract.md の L。
受入 W は docs/tasks/20261226_villa_description_design.md §4。
辞書は一時ファイルで名称は架空。カードは合成。通信しない。
所在地は大字の無い「函南町」にする（題名の先頭の名前＋大字の判定＝契約Rと混ざらないように）。
"""
import json
import logging

import pytest
from bs4 import BeautifulSoup

import fetchstate
import synth_pages as sp
import villa
import villaview
import watch
from carryover_harness import _real_filters, ok, site
from sync_harness import VillaWorld
from test_villa import write_dict

N = "星見台高原"                 # T001。函南町:平井。確認済
B_COMMENT = [{"id": "T001", "basis": "B", "where": "説明"}]


@pytest.fixture(scope="module")
def dic(tmp_path_factory):
    return villa.load(write_dict(tmp_path_factory.mktemp("q") / "d.csv"))


def jud(dic, comment=None, *, machi="函南町", location="函南町", headline="中古戸建", description=""):
    extra = {} if comment is None else {"comment": comment}
    return villa.judge(dic, machi=machi, location=location, headline=headline,
                       description=description, **extra)


def lvl(dic, comment=None, **kw):
    kw.setdefault("machi", "函南町")
    kw.setdefault("location", "函南町")
    kw.setdefault("headline", "中古戸建")
    judged = jud(dic, comment, **kw)
    return villa.level(dic, {"machi": kw["machi"], "location": kw["location"],
                             "text": kw["headline"], **judged})


# ---------------------------------------------------------------- Q3 説明欄で確定になる形（W1）

FORM_A = [                                  # Q3-a: 「に所在する・に所在します」＝「に位置する・に位置します」
    N + "内に所在する2LDKの戸建です",
    N + "内に所在します。",
    N + "に所在する中古戸建です",
    N + "別荘地内に所在する戸建です",
    "当物件は" + N + "内に所在します。",
    "日当たり良好です。" + N + "内に所在する本物件は南向きです",
]
FORM_B = [                                  # Q3-b: 名前の前に3語のどれか1つ
    "自然豊かな" + N + "に建つ戸建◆",
    "緑豊かな" + N + "内の中古戸建",
    "閑静な" + N + "に佇む",
    "お勧めです。閑静な" + N + "内の中古戸建です",
]
MOD20 = "閑静で眺望良好な高台の手入れが行き届いた"
FORM_C = [                                  # Q3-c: 名前＋内の＋20字以内の修飾＋別荘地（です）で文が終わる
    "南向きで好条件です。" + N + "内の閑静な別荘地です。",
    N + "内の閑静な別荘地",
    N + "内の閑静な別荘地です\n南向き",
    N + "内の" + MOD20 + "別荘地です。",
]
FORM_D = [                                  # Q3-d: 欄の先頭が 〇?「名前（別荘地・分譲地）?内」
    "〇「" + N + "別荘地内」〇3台以上",
    "「" + N + "内」",
    "「" + N + "分譲地内」☆南向き",
    "「" + N + "内」\n南向き",
    "「" + N + "内」。南向き",
    "〇『" + N + "内』〇駐車場2台",
]
FORM_L = [                                  # Q3: Lの今の形（空白の扱いL13を含む）も説明欄で通る
    N + "内の中古戸建です",
    "本物件は" + N + "内にあります。",
    "売地 980万円 " + N + "内に位置する物件です",
]
FORM_V4 = [                                 # V4: 本物件は→飾り→住所→名前、別荘地の後の「内の」、修飾0字、丸は〇と○
    "本物件は自然豊かな" + N + "内の中古戸建です",
    "本物件は閑静な函南町平井" + N + "内の中古戸建です",
    "緑豊かな函南町" + N + "に建つ戸建",
    N + "別荘地内の閑静な別荘地です。",
    N + "内の別荘地です。",
    "○「" + N + "内」○3台以上",
]
POSITIVE = FORM_A + FORM_B + FORM_C + FORM_D + FORM_L + FORM_V4


def _ids(texts):
    return [t.replace("\n", "<改行>") for t in texts]


@pytest.mark.parametrize("comment", POSITIVE, ids=_ids(POSITIVE))
def test_comment_form_is_confirmed(dic, comment):
    assert len(MOD20) == 20
    got = jud(dic, comment)
    assert (got["villa"], got["villa_unnamed"], lvl(dic, comment)) == (B_COMMENT, False, "確定")


# Q4: 欄全体を落とすのは挙げた語だけ。別の文の駅・周辺・管理事務所では落とさない
@pytest.mark.parametrize("tail", ["最寄り駅まで車10分、周辺は静かです。", "管理事務所もあります。"])
def test_other_sentences_do_not_drop_the_field(dic, tail):
    assert jud(dic, N + "内の中古戸建です。" + tail)["villa"] == B_COMMENT


# Q3: 足す形は説明欄だけ。説明（カード全文）・見出し・所在地では a と d を確定にしない
@pytest.mark.parametrize("where,text", [("description", N + "内に所在する戸建です"),
                                        ("headline", "「" + N + "別荘地内」〇3台以上")], ids=["a", "d"])
def test_new_forms_work_only_in_the_comment(dic, where, text):
    assert lvl(dic, **{where: text}) != "確定"


# ---------------------------------------------------------------- Q4 欄の全体を使わない（W2）

DROP = [
    "弊社は地域密着の不動産会社です。", "当社にお任せください。", "別荘地の物件を多数掲載中。", "別荘の買取も行っています。",
    "ご紹介できる物件があります。", "価値が高いと思われます。", "物件を取り扱っています。", "豊富に取り揃えています。",
    "別荘をお探しの方へ。", "売却のお悩みはご相談ください。", "モニター募集中です。", "区域かは要確認です。",
    "区域外の土地もあります。", "こちらは成約しました。", "隣の区画は売約済みです。", "姉妹サイトもご覧ください。",
    "近隣物件のご案内です。", "他の物件もございます。", "別の物件もご覧ください。", "他物件も掲載中。",
    "別物件もあります。", "最寄り施設の一覧です。", "周辺施設のご案内です。",
    # V8 で足した語
    "こちらもおすすめです。", "関連物件はこちら。", "類似物件もあります。", "ほかの物件もご覧ください。", "販売事例を公開中。",
]


# Q4: 2文目より後ろ（改行の後でも）に語があれば、1文目が許す形でも欄の全体を使わない
@pytest.mark.parametrize("sentence", DROP)
def test_later_sentence_drops_the_whole_field(dic, sentence):
    for comment in (N + "内の中古戸建です。日当たり良好。" + sentence, N + "内の中古戸建です\n南向き\n" + sentence):
        assert jud(dic, comment) == jud(dic, ""), comment
        assert jud(dic, comment)["villa"] == []


# Q4: 名前の文より前にある時も同じ
@pytest.mark.parametrize("sentence", ["当社の一押しです。", "近隣物件もあります。", "周辺施設は充実。"])
def test_earlier_sentence_drops_the_whole_field(dic, sentence):
    assert jud(dic, sentence + N + "内の中古戸建です") == jud(dic, "")


# Q4: 足した4つの形（a〜d）にも同じく掛かる
@pytest.mark.parametrize("first", [FORM_A[0], FORM_B[0], FORM_C[0], FORM_D[3]], ids=["a", "b", "c", "d"])
def test_drop_words_apply_to_new_forms(dic, first):
    for tail in ("\n他物件も掲載中。", "。周辺施設：温泉。"):
        assert jud(dic, first + tail) == jud(dic, ""), first + tail


# ---------------------------------------------------------------- Q2・Q3 確定しない（W2）
# どれも欄の外の判定と完全に同じ（「不明」も villa_unnamed も basis・where も増えない・変わらない）

NOT_NEW_FORMS = [
    # a の外し方
    N + "内に所在する管理事務所", N + "内に所在しません", N + "の近くに所在する戸建", "レストランは" + N + "内に所在します",
    # b の外し方（1つだけ・挙げた3語だけ・後ろは今の条件のまま）
    "自然豊かな緑豊かな" + N + "に建つ戸建", "静かな" + N + "に建つ戸建", "自然豊かな" + N + "まで車5分",
    "自然豊かな東" + N + "に建つ戸建", "隣の自然豊かな" + N + "内の戸建",
    # c の外し方
    N + "内の管理事務所のある別荘地です", N + "内の向かいの別荘地です", N + "内の緑豊かで、閑静な別荘地です",
    N + "内の" + MOD20 + "広別荘地です。", N + "内の閑静な別荘地ではありません", N + "内の閑静な別荘地を望む高台です",
    # d の外し方（欄の先頭でない・直後が挙げた物でない・〇の後ろが助詞・内が無い）
    "お勧め物件「" + N + "内」", "南向き\n「" + N + "内」", "「" + N + "内」の隣", "「" + N + "内」徒歩圏の戸建",
    "〇「" + N + "内」〇の近く", "〇「" + N + "内」〇まで3分", "「" + N + "」", "「" + N + "内の管理事務所」",
    # V4: 順が逆（住所→飾り）・○の後ろが助詞
    "函南町閑静な" + N + "内の中古戸建", "○「" + N + "内」○の近く", "○「" + N + "内」○まで3分",
]
OLD_COUNTEREXAMPLES = [
    # 設計 別荘地 §2
    "【" + N + "】近くの一般住宅", N + "別荘地外", "弊社は" + N + "にも物件があります", N + "を望む高台",
    # L9〜L12
    "最寄りのホテルは" + N + "内にあります", "大野東" + N + "内の中古戸建", N + "内の土地で南向き",
    N + "内の裏手の戸建", "眺望良好な" + N + "内", N + "内☆", N + "内の友人の家",
    N + "別荘地で過ごす", N + "別荘地内月極駐車場",
    # L13
    "当社は " + N + "内の中古戸建", "バス停まで徒歩5分 " + N + "内の戸建", "近隣物件 " + N + "内の売地",
    "徒歩圏の 中古戸建 1,200万円 " + N + "内に位置します", "成約済み事例 " + N + "内の中古戸建",
]
FACILITY_SENTENCES = [                      # 名前の文そのものが施設の話
    "周辺のご案内。温泉大浴場は" + N + "内にあります。", "南向き。" + N + "内のゴルフ場まで車3分",
]
NEGATIVE = NOT_NEW_FORMS + OLD_COUNTEREXAMPLES + FACILITY_SENTENCES


@pytest.mark.parametrize("comment", NEGATIVE, ids=_ids(NEGATIVE))
def test_comment_does_not_confirm(dic, comment):
    assert jud(dic, comment) == jud(dic, "")


# Q2・L7: 未確認・別荘地でない名前は、説明欄でも使わない
@pytest.mark.parametrize("name", ["海原の森", "若葉台グリーンテラス", "若葉台パークタウン"])
def test_unconfirmed_names_stay_unused(dic, name):
    machi = "熱海市" if name == "海原の森" else "函南町"
    got = jud(dic, name + "内の中古戸建です", machi=machi, location=machi)
    assert got == jud(dic, "", machi=machi, location=machi)


# Q2: 説明欄で足すのは確定だけ。市町が合わない・空の掲載に「不明」を足さない
@pytest.mark.parametrize("machi", ["熱海市", ""])
def test_other_town_gets_no_unknown(dic, machi):
    assert lvl(dic, N + "内の中古戸建です", machi=machi, location=machi) == ""


# Q2: 「別荘地内」だけの説明欄は villa_unnamed を立てない
@pytest.mark.parametrize("comment", ["緑豊かな別荘地内に建つ戸建"])
def test_unnamed_is_not_added(dic, comment):
    got = jud(dic, comment)
    assert (got["villa"], got["villa_unnamed"]) == ([], False)


# ---------------------------------------------------------------- Q2 既にある判定

# Q2・L2: A・B・C の付いた id は、説明欄が確定の形でも basis・where が変わらない
@pytest.mark.parametrize("kw,basis,where", [
    ({"location": "函南町平井" + N}, "A", "所在地"),
    ({"headline": N + " 中古戸建"}, "C", "見出し"),
    ({"headline": N + "内の中古戸建"}, "B", "見出し"),
    ({"description": N + "内の中古戸建"}, "B", "説明"),
], ids=["A", "C", "見出しB", "説明B"])
def test_existing_basis_is_kept(dic, kw, basis, where):
    assert jud(dic, N + "内の中古戸建です", **kw)["villa"] == [{"id": "T001", "basis": basis, "where": where}]


# Q2: 別の id の確定は、既にある id の横に足す（idの順）
def test_other_id_is_added_beside_existing(dic):
    got = jud(dic, "月影ニュータウン内の中古戸建です", location="函南町平井" + N)
    assert got["villa"] == [{"id": "T001", "basis": "A", "where": "所在地"},
                            {"id": "T002", "basis": "B", "where": "説明"}]


# Q2・L7-4: 名前だけ・打ち消し（確定でない）の id は、説明欄の確定の形で確定になる
@pytest.mark.parametrize("kw", [
    {"location": "函南町（" + N + "）"}, {"headline": N + "まで車5分"}, {"description": N + "の近くの一般住宅"},
], ids=["名前だけ", "見出しのN", "説明のN"])
def test_weak_record_becomes_confirmed(dic, kw):
    assert jud(dic, N + "内の中古戸建です", **kw)["villa"] == B_COMMENT


# Q2: 説明欄が確定の形でなければ、既にある弱い根拠は変えない
@pytest.mark.parametrize("kw,comment", [
    ({"headline": N + "まで車5分"}, N + "の眺め"),
    ({"location": "函南町（" + N + "）"}, N + "まで車5分"),
    ({"description": "別荘地内の中古戸建です"}, N + "まで車5分"),
], ids=["Nのまま", "名前だけのまま", "unnamedのまま"])
def test_weak_record_is_not_changed_by_weak_comment(dic, kw, comment):
    assert jud(dic, comment, **kw) == jud(dic, "", **kw)


# ---------------------------------------------------------------- W3 説明欄が空なら今と同じ

# 期待値は起点 03be7506 の judge（説明欄なし）の実測
@pytest.mark.parametrize("kw,villa_items,unnamed", [
    ({"location": "函南町平井" + N}, [("T001", "A", "所在地")], False),
    ({"headline": N + " 中古戸建"}, [("T001", "C", "見出し")], False),
    ({"description": N + "内の中古戸建"}, [("T001", "B", "説明")], False),
    ({"headline": N + "まで車5分"}, [("T001", "N", "見出し")], False),
    ({"description": N + "内ではありません"}, [("T001", "名前だけ", "説明")], False),
    ({"description": "別荘地内の中古戸建です"}, [], True),
    ({"description": "南向き"}, [], False),
], ids=["A", "C", "B", "N", "名前だけ", "unnamed", "なし"])
def test_empty_comment_is_the_same_as_today(dic, kw, villa_items, unnamed):
    for got in (jud(dic, "", **kw), jud(dic, None, **kw)):
        assert [(v["id"], v["basis"], v["where"]) for v in got["villa"]] == villa_items
        assert got["villa_unnamed"] is unnamed and got["villa_dict"] == dic.version


# L2: 辞書が使えない時は、説明欄があっても何も付けない
def test_broken_dictionary_ignores_comment(tmp_path):
    broken = villa.load(tmp_path / "none.csv")
    assert jud(broken, N + "内の中古戸建です") == {"villa": [], "villa_dict": "", "villa_unnamed": False}


# ---------------------------------------------------------------- Q1 入口

# Q1: comment_of は当たった要素の文字を改行でつなぐ。無ければ空
@pytest.mark.parametrize("html,expected", [
    ('<p class="txt">一つ目</p>', "一つ目"),
    ('<p class="txt">一つ目</p><p class="other">別</p><p class="txt">二つ目</p>', "一つ目\n二つ目"),
    ('<p class="other">別</p><div class="txt">pでない</div>', ""),
], ids=["1つ", "2つ", "無し"])
def test_comment_of(html, expected):
    card = BeautifulSoup(f'<div id="c">{html}</div>', "html.parser").div
    assert villaview.comment_of(card, "p.txt") == expected


# Q1: villaview.judged は comment を渡すだけ。辞書が無ければ今と同じ {}
def test_judged_passes_comment(dic):
    got = villaview.judged({villaview.KEY: dic}, "函南町", "函南町", "中古戸建", "", comment=N + "内の中古戸建です")
    assert got["villa"] == B_COMMENT
    assert villaview.judged({}, "函南町", "函南町", "中古戸建", "", comment=N + "内の中古戸建です") == {}


def _record(dic, **kw):
    return watch._make_record("https://h.example/1", "中古戸建", 500, 300.0, False, "中古戸建 500万円",
                              {**sp.FILTERS, villaview.KEY: dic}, location="静岡県田方郡函南町",
                              default_type="中古戸建", **kw)


# Q1・Q5: _make_record は comment を判定へ渡すだけ。ほかの項目・key は変わらない
def test_make_record_passes_comment(dic):
    mark = "目印QZX"
    with_comment = _record(dic, comment=N + "内の中古戸建です。" + mark)
    without = _record(dic)
    assert with_comment["villa"] == B_COMMENT and without["villa"] == []
    assert {k: v for k, v in with_comment.items() if k != "villa"} == {k: v for k, v in without.items() if k != "villa"}
    assert mark not in json.dumps(with_comment, ensure_ascii=False)


# Q1: 賃貸には、comment を渡しても判定を付けない
def test_rent_record_gets_no_villa(dic):
    rec = _record(dic, comment=N + "内の中古戸建です", shubetsu_override="賃貸戸建")
    assert not {"villa", "villa_dict", "villa_unnamed"} & set(rec)


# ---------------------------------------------------------------- Q1 アダプタ（合成カードを実物の読み手へ）

FILLER = "設備はバス・トイレ別、システムキッチン、追い焚き、温水洗浄便座、室内洗濯機置場があります。" * 3 + "駐車場あり 南向き"
IN_COMMENT = N + "内に所在する2LDKの戸建です"            # 全文の道では確定にならない形（a）
AFTER_WORDS = N + "内の中古戸建です"                      # 全文では前の「南向き」で止まる形（設計§0の原因）


def lifull_card(comment, i=1, tag="p", cls="textFeatureComment"):
    table = ('<table><tr><th>交通所在地</th><th>価格</th><th>土地面積</th></tr>'
             '<tr><td>静岡県田方郡函南町</td><td>1000万円</td><td>200.00m²</td></tr></table>')
    extra = "" if comment is None else f'<{tag} class="{cls}">{comment}</{tag}>'
    return (f'<div class="mod-mergeBuilding--sale"><span class="bukkenName">函南の家{i}</span>'
            f'<table class="unitSummary"><tr><td>{table}</td></tr></table><p class="spec">{FILLER}</p>'
            f'{extra}<a href="/kodate/b-{i}/">詳細</a></div>')


def bukken_card(comment, i=1, tag="p", cls="txt"):
    extra = "" if comment is None else f'<{tag} class="{cls}">{comment}</{tag}>'
    return (f'<a href="/detail/{i}/"><h3>函南町 平井 中古戸建 <span class="price">500万円</span></h3>'
            f'<p class="spec">{FILLER}</p>{extra}</a>')


def _soup(kind, *cards):
    body = "".join(cards)
    if kind != "lifull":
        body = f'<div class="bukken-items">{body}</div>'
    return BeautifulSoup(sp.doc(body), "html.parser")


ADAPTERS = {"lifull": ("_extract_lifull_cards", "https://www.homes.co.jp/kodate/shizuoka/kannami/list/", lifull_card),
            "inakamo": ("_resort_bukken_cards", "https://resort-bukken.example/izu/", bukken_card),
            "mount": ("_resort_estate_cards", "https://resort-estate.example/izu/", bukken_card)}


@pytest.fixture
def parse(dic, monkeypatch):
    monkeypatch.setattr(watch, "_MACHI_NAMES", watch._build_machi_names(_real_filters()))

    def _parse(kind, comment, **kw):
        func, base, make = ADAPTERS[kind]
        (rec,) = getattr(watch, func)(_soup(kind, make(comment, **kw)), base, [],
                                      {**sp.FILTERS, villaview.KEY: dic})
        assert rec["machi"] == "函南町", rec["location"]
        return rec
    return _parse


# Q1・W1: LIFULL売買の p.textFeatureComment と resortbukken_ の p.txt が説明欄として渡る
@pytest.mark.parametrize("kind", ["lifull", "inakamo"])
@pytest.mark.parametrize("comment", [IN_COMMENT, AFTER_WORDS], ids=["a", "前に別の語"])
def test_adapter_passes_the_comment_element(dic, parse, kind, comment):
    rec = parse(kind, comment)
    assert rec["villa"] == B_COMMENT and villa.level(dic, rec) == "確定"


# Q1: 日本マウント（resort_estate_）には渡さない
@pytest.mark.parametrize("comment", [IN_COMMENT, AFTER_WORDS], ids=["a", "前に別の語"])
def test_mount_adapter_does_not_pass_comment(dic, parse, comment):
    assert villa.level(dic, parse("mount", comment)) != "確定"


# Q1: 渡すのは指定の要素だけ
@pytest.mark.parametrize("kind,tag,cls", [("lifull", "p", "txt"), ("inakamo", "p", "textFeatureComment")])
def test_other_elements_are_not_the_comment(dic, parse, kind, tag, cls):
    assert villa.level(dic, parse(kind, IN_COMMENT, tag=tag, cls=cls)) != "確定"


# Q5: 説明欄の有無で key・見出し・ほかの項目は変わらない
@pytest.mark.parametrize("kind", ["lifull", "inakamo"])
def test_key_does_not_change(parse, kind):
    before, after = parse(kind, None), parse(kind, IN_COMMENT)
    keep = lambda r: {k: v for k, v in r.items() if k not in ("villa", "villa_dict", "villa_unnamed")}
    assert keep(before) == keep(after)


# ---------------------------------------------------------------- Q5 巡回を通して、どこにも出ない（W5）

MARK_YES, MARK_NO = "目印アオゾラ甲", "目印アオゾラ乙"
DICT_TEXT = ("id,name,aliases,towns,status,evidence,note\n"
             f"T001,{N},,函南町:平井,確認済,https://example.invalid/,\n")


class CardWorld(VillaWorld):
    """World の偽アダプタの代わりに、合成HTMLを実物のカードの読み手に通す。"""

    pages = {}

    def _adapter(self, html, url, filter_kws, filters, session):
        sid = self.by_url[url]
        kind = "lifull" if "lifull" in sid else "inakamo"
        cards = fetchstate.Cards(getattr(watch, ADAPTERS[kind][0])(
            _soup(kind, *self.pages[sid]), url, filter_kws, filters))
        cards.state, cards.ending = fetchstate.DONE, "end"
        cards.declared = cards.raw = len(cards)
        cards.excluded = cards.unreadable = 0
        cards.pages = 1
        return cards


class _Keep(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.messages = []

    def emit(self, record):
        self.messages.append(self.format(record))


@pytest.fixture(scope="module")
def crawl(tmp_path_factory):
    """1回目は説明の要素なし、2回目は要素あり。"""
    keep, root = _Keep(), logging.getLogger()
    with pytest.MonkeyPatch.context() as mp:
        base = tmp_path_factory.mktemp("crawl")
        w = CardWorld(base, mp, [site("s_lifull", "甲社", path="kodate"), site("s_inaka", "乙社", path="kodate")],
                      dictionary=DICT_TEXT)
        level = root.level
        root.addHandler(keep)
        root.setLevel(logging.DEBUG)          # pytest の下では WARNING のままで info が出ない
        try:
            comments = {1: N + "内に所在する2LDKの戸建です。" + MARK_YES, 2: N + "の眺め " + MARK_NO}
            behaviors = {"s_lifull": ok(), "s_inaka": ok()}
            w.pages = {"s_lifull": [lifull_card(None, i) for i in comments],
                       "s_inaka": [bukken_card(None, i) for i in comments]}
            first = w.run(behaviors)
            before = {sid: w.saved_keys(sid) for sid in behaviors}
            w.pages = {"s_lifull": [lifull_card(c, i) for i, c in comments.items()],
                       "s_inaka": [bukken_card(c, i) for i, c in comments.items()]}
            second = w.run()
        finally:
            root.removeHandler(keep)
            root.setLevel(level)
        outputs = {str(p.relative_to(base)): p.read_text(encoding="utf-8-sig")
                   for p in base.rglob("*") if p.is_file() and p.suffix in (".json", ".html", ".csv", ".md")}
        yield {"first": first, "second": second, "before": before, "outputs": outputs,
               "after": {sid: w.saved_keys(sid) for sid in behaviors}, "log": keep.messages}


# Q1・W1: 巡回を通しても、説明欄だけの物件が確定で保存され、CSVに名前が出る
def test_crawl_confirms_from_the_comment(crawl):
    for sid in ("s_lifull", "s_inaka"):
        props = crawl["second"].rows[sid]["props"]
        # 2件目の名前はカード全文にもあるので、今と同じ「名前だけ」
        assert [p["villa"] for p in props] == [B_COMMENT, [{"id": "T001", "basis": "名前だけ", "where": "説明"}]], sid
    (csv_text,) = [v for k, v in crawl["outputs"].items() if k.startswith("reports2") and k.endswith(".csv")]
    assert sum(N in line for line in csv_text.splitlines()) == 2


# Q5・W5: 説明欄の文字は、保存・archive・CSV・ページ・SOURCES.md・ログに出ない
def test_comment_text_appears_nowhere(crawl):
    names = list(crawl["outputs"])
    for part in ("snapshots", "index.html", ".csv", "SOURCES.md"):
        assert any(part in n for n in names), part
    assert crawl["log"], "ログを捕まえていない"
    for mark in (MARK_YES, MARK_NO, "に所在する2LDK"):
        assert [n for n, v in crawl["outputs"].items() if mark in v] == [], mark
        assert not any(mark in m for m in crawl["log"]), mark


# Q5・W5: key・検出日は不変（新着にも消滅にもならない）
def test_key_and_first_seen_are_kept(crawl):
    for sid, before in crawl["before"].items():
        after = crawl["after"][sid]
        assert {k: v["first_seen"] for k, v in after.items()} == {k: v["first_seen"] for k, v in before.items()}
        assert crawl["second"].rows[sid]["added_cnt"] == 0
    assert crawl["second"].disappeared == []
