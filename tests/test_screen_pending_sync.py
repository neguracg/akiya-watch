# -*- coding: utf-8 -*-
"""R13 P3「未送信の印」（Q5・QA7）の独立試験。AW-20261225-HO02

根拠: docs/tasks/20261225_r13_contract.md の P3、code_quality_design の §3 Q5・§4 QA7、
akiya_d0_ERV02 の Q5 の確認事項。見るのは画面・localStorage・送信の内容と順・
偽サーバに最後に残った内容だけ（pending の中の形は決め打ちしない）。

決め打ちしない事: 送り直しの時刻と回数、pending の「項目」の細かさ（同じ一覧の中で
サーバと手元が別の印を持つ例は作らない）、失敗した後の確認送信を何秒後にするか。
"""
import pytest

from carryover_harness import LOC, LOC2, LOC3, World, item, ok, site
from sync_harness import NODE, Browser, FakeServer, snap_locs

pytestmark = pytest.mark.skipif(NODE is None, reason="node が無いので画面側の試験は省略")

LOC4 = "静岡県三島市テスト町4-4"
A, B, C, D = "501万", "502万", "503万", "504万"   # 画面の行は価格で見分ける
PENDING = "akiyawatch_pending_"


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        w = World(tmp_path_factory.mktemp("sync"), mp, [site("s_a", "甲社")])
        r = w.run(s_a=ok(item("a", LOC, price=501), item("b", LOC2, price=502),
                         item("c", LOC3, price=503), item("d", LOC4, price=504)))
        r.html                                      # tmp を読み終えておく
    return r


@pytest.fixture
def device(report, tmp_path):
    made = []

    def _make(server):
        b = Browser(report, server, tmp_path)
        made.append(b)
        return b
    yield _make
    for b in made:
        b.close()


@pytest.fixture
def base(device):
    """同期済みの端末。サーバには ★C・非表示D と検索条件が入っている（空でない）。"""
    server = FakeServer()
    b = device(server)
    b.load()
    b.serve()
    b.input("priceMaxInput", 1400)
    b.star(C)
    b.hide(D)
    b.serve()
    assert (snap_locs(server.states.get("ken"), "fav"),
            snap_locs(server.states.get("ken"), "hidden")) == ([LOC3], [LOC4]), "前提の同期"
    return b, server


def _server(server, key="ken"):
    return snap_locs(server.states.get(key), "fav"), snap_locs(server.states.get(key), "hidden")


def _fail(b, kind):
    """出ている PUT を失敗させる。timeout は応答しないまま時間を進める。"""
    for r in b.open("PUT"):
        if kind == "neterr":
            b.lose(r)
        elif kind == "timeout":
            b.advance(60_000)
        else:
            b.reply(r, status=int(kind), body={"detail": "x"})


# ---------------------------------------------------------------- QA7 通信できない→再読込→再接続
def test_offline_marks_survive_reload_and_reach_server(base):
    """P3・QA7: 通信できない間の★・非表示が、再読込でサーバの古い値に戻らず、後で届く。"""
    b, server = base
    b.star(A)
    b.hide(B)
    b.offline()
    b.load()
    b.serve()
    assert b.starred(A) and b.starred(C), "通信できない間の★が再読込で消えた"
    assert b.is_hidden(B) and b.is_hidden(D), "通信できない間の非表示が再読込で消えた"
    assert _server(server) == ([LOC, LOC3], [LOC2, LOC4]), "未送信の印がサーバへ届いていない"


@pytest.mark.parametrize("kind", ["neterr", "500", "429", "timeout"])
def test_failed_send_clears_nothing(base, kind):
    """P3: HTTPの異常・通信エラー・時間切れでは何も消さず、再読込で送る。"""
    b, server = base
    b.star(A)
    b.settle()
    _fail(b, kind)
    b.load()
    b.serve()
    assert b.starred(A), f"{kind} の後の再読込で★が消えた"
    assert LOC in _server(server)[0], f"{kind} の後、★がサーバへ届いていない"


@pytest.mark.parametrize("leave", [False, True], ids=["離脱の処理なし", "離脱時の送信が届かない"])
def test_reload_right_after_operation_keeps_mark(base, leave):
    """P3: まとめ送りの前に画面が無くなっても、次の読み込みで手元を使って送る。"""
    b, server = base
    b.star(A)
    b.load(leave=leave)
    b.serve()
    assert b.starred(A), "操作の直後の再読込で★が消えた"
    assert LOC in _server(server)[0]


def test_offline_search_settings_survive_reload(base):
    """P3: タブ・価格・面積・除外エリアも、未送信の間は手元が勝つ。"""
    b, server = base
    b.input("priceMaxInput", 900)
    b.input("aminTsuboInput", 50)
    b.input("areaInput", "テスト追加")
    b.press("追加")
    b.tab("ie")
    b.offline()
    b.load()
    b.serve()
    state = server.states["ken"]
    got = (state["tab"], state["price"]["maxSarachi"], round(state["area"]["min"]),
           "テスト追加" in [a["name"] for a in state["exareas"]["sarachi"]])
    assert got == ("ie", 900, 165, True), "未送信の検索条件が再読込でサーバの古い値に戻った"


def test_pending_is_kept_on_the_device_per_user(base):
    """P3: 端末の akiyawatch_pending_<利用者キー> に持つ（中の形は見ない）。"""
    b, _ = base
    b.star(A)
    b.offline()
    keys = {k for k in b.storage() if k.startswith(PENDING)}
    assert keys == {PENDING + "ken"}


def test_only_unsent_items_are_protected(base, device):
    """P3: 未送信でない項目は、サーバ（別の端末）の新しい値を受け取る。"""
    b, server = base
    b.star(A)
    b.offline()
    other = device(server)
    other.load()
    other.serve()
    other.hide(B)
    other.serve()
    b.load()
    b.serve()
    assert b.is_hidden(B), "手元で触っていない非表示が、サーバの新しい値にならない"
    assert b.starred(A), "未送信の★がサーバの値で上書きされた"
    assert _server(server) == ([LOC, LOC3], [LOC2, LOC4])


def test_after_success_the_server_wins_again(base, device):
    """P3: 成功した項目の印は消える（以後は別の端末の変更が反映される）。"""
    b, server = base
    b.star(A)
    b.serve()
    other = device(server)
    other.load()
    other.serve()
    other.star(A)                                   # ★を外す
    other.serve()
    b.load()
    b.serve()
    assert not b.starred(A), "送り終えた★を手元が持ち続け、別の端末の解除が反映されない"
    assert LOC not in _server(server)[0]


def test_unknown_result_is_cleared_after_later_successes(base, device):
    """P3: 結果不明の後も、成功を重ねれば印は消える（ずっと手元優先にはならない）。"""
    b, server = base
    b.star(A)
    b.settle()
    b.advance(60_000)                               # 時間切れ（サーバには届いていない）
    b.load()
    b.serve()
    assert LOC in _server(server)[0], "時間切れの後の★が届いていない"
    b.hide(B)                                       # 次の送信の機会
    b.serve()
    b.load()
    b.serve()
    other = device(server)
    other.load()
    other.serve()
    other.star(A)
    other.serve()
    b.load()
    b.serve()
    assert not b.starred(A), "成功を重ねても印が消えず、別の端末の解除が反映されない"


def test_next_opportunity_sends_failed_and_new_together(base):
    """P3: 失敗分は次の操作で、後の操作とまとめて送る。"""
    b, server = base
    b.star(A)
    b.settle()
    _fail(b, "500")
    b.hide(B)
    b.serve()
    assert _server(server) == ([LOC, LOC3], [LOC2, LOC4])


@pytest.mark.parametrize("kind", ["pagehide", "hidden"])
def test_failed_send_is_retried_on_leave(base, kind):
    """P3: 失敗分は離脱（pagehide・非表示）の時にすぐ送る。"""
    b, _ = base
    b.star(A)
    b.settle()
    _fail(b, "neterr")
    mark = b.last_id()
    b.leave(kind)
    assert any(LOC in snap_locs(r.state, "fav") for r in b.puts("ken", since=mark)), "離脱で送り直さない"


@pytest.mark.parametrize("kind", ["neterr", "500"])
def test_no_endless_retry_without_opportunity(base, kind):
    """P3: 失敗の後、操作・離脱・再読込が無ければ送り続けない。"""
    b, _ = base
    b.star(A)
    b.settle()
    for _ in range(3):
        _fail(b, kind)
        b.advance(200_000)
    mark = b.last_id()
    b.advance(600_000)
    assert b.puts(since=mark) == [], "機会が無いのに送り直し続けている"


@pytest.mark.parametrize("kind", ["pagehide", "hidden"])
def test_leave_sends_immediately(base, kind):
    """P3: 離脱時は今と同じくすぐ送る（まとめ送りを待たない・keepalive）。"""
    b, _ = base
    b.star(A)
    mark = b.last_id()
    b.leave(kind)
    sent = b.puts("ken", since=mark)
    assert sent and sent[-1].keepalive and LOC in snap_locs(sent[-1].state, "fav")


# ---------------------------------------------------------------- 送信の順と版
def test_one_send_at_a_time_then_all_together(base):
    """P3: 送信は1つずつ。送信中の操作は、終わってからまとめて送る。"""
    b, _ = base
    b.star(A)
    b.settle()
    first = b.open("PUT")
    assert len(first) == 1, "前提: 1件目が送信中"
    b.hide(B)
    b.settle()
    b.star(C)                                       # ★Cを外す
    b.settle()
    assert [r.id for r in b.open("PUT")] == [first[0].id], "送信中に次の送信を重ねた"
    b.ok(first[0])
    b.settle()
    after = b.open("PUT")
    assert len(after) == 1, "送信中の操作が、終わった後にまとめて1回で送られない"
    assert (snap_locs(after[0].state, "fav"), snap_locs(after[0].state, "hidden")) == (
        [LOC], [LOC2, LOC4])


def test_success_of_older_send_does_not_clear_newer_operation(base):
    """P3・QA7: 送信Aの後の操作Bが、Aの成功で消えない。"""
    b, server = base
    b.star(A)
    b.settle()
    a = b.open("PUT")[0]
    b.hide(B)
    b.settle()
    b.ok(a)
    b.load(leave=False)
    b.serve()
    assert b.is_hidden(B), "Aの成功で、後の操作Bの印まで消えた"
    assert LOC2 in _server(server)[1]


@pytest.mark.parametrize("kind", ["neterr", "timeout"])
def test_unknown_result_that_arrives_late_does_not_lose_marks(base, kind):
    """P3・ERV02 Q5: 結果不明の古い全体内容が後から届いて上書きしても、手元の印が残る。"""
    b, server = base
    b.star(A)
    b.settle()
    old = b.open("PUT")[0]
    _fail(b, kind)                                  # 画面からは失敗。通信はまだ途中
    b.hide(B)
    b.settle()
    sent = b.open("PUT")
    assert sent, "失敗の後の操作が送られない"
    for r in sent:
        b.ok(r)                                     # 次の成功は1回だけ
    server.arrive(old)                              # 古い内容が後から届く
    assert LOC2 not in _server(server)[1], "前提: 古い内容で上書きされた"
    b.load(leave=False)
    b.serve()
    assert b.is_hidden(B), "次の成功1回で印を消したので、後から届いた古い内容に負けた"
    assert b.starred(A)
    assert _server(server) == ([LOC, LOC3], [LOC2, LOC4])


@pytest.mark.parametrize("kind", ["neterr", "timeout", "離脱時の重なり"])
def test_unknown_result_is_remembered_across_reload(base, kind):
    """P7-3・4: 結果不明の送信があった事は再読込後も残り、再読込後の成功1回では印を消さない。"""
    b, server = base
    b.star(A)
    b.settle()
    old = b.open("PUT")[0]
    if kind == "離脱時の重なり":
        b.hide(B)
        b.load()                                    # 離脱の送信が重なる（どちらも応答なし）
    else:
        _fail(b, kind)
        b.load(leave=False)
        b.hide(B)                                   # 読み込みが返る前の操作
    for r in b.open("GET"):
        b.ok(r)
    b.settle()
    sent = b.open("PUT")
    assert sent and LOC2 in snap_locs(sent[0].state, "hidden"), "再読込の後に送らない"
    b.ok(sent[0])                                   # 再読込後の成功は1回だけ
    server.arrive(old)                              # 古い内容が後から届く
    assert LOC2 not in _server(server)[1], "前提: 古い内容で上書きされた"
    b.load(leave=False)
    b.serve()
    assert b.is_hidden(B), "結果不明を忘れ、再読込後の成功1回で印を消した"
    assert b.starred(A)
    assert _server(server) == ([LOC, LOC3], [LOC2, LOC4])


@pytest.mark.parametrize("order", ["古い方の応答が先", "離脱の応答が先"])
def test_leave_overlapping_a_send_does_not_lose_marks(base, order):
    """P3: 離脱時に重なった送信の後は、次の成功1回で印を消さない（応答の順が入れ替わっても）。"""
    b, server = base
    b.star(A)
    b.settle()
    old = b.open("PUT")[0]
    b.hide(B)
    mark = b.last_id()
    b.leave("hidden")
    flush = b.puts("ken", since=mark)
    assert flush and LOC2 in snap_locs(flush[-1].state, "hidden"), "離脱ですぐ送らない"
    server.arrive(flush[-1])
    server.arrive(old)                              # 古い内容が後からサーバに届く
    replies = [old, flush[-1]] if order == "古い方の応答が先" else [flush[-1], old]
    for r in replies:
        b.reply(r)
    b.load(leave=False)
    b.serve()
    assert b.is_hidden(B), "重なった送信の成功で印を消し、古い内容に負けた"
    assert LOC2 in _server(server)[1]


def test_delayed_old_success_does_not_clear_a_later_operation(base):
    """P3・ERV02 Q5: 印を消した後の操作Cは、遅れて届く操作Aの成功応答で消えない（版は戻らない）。"""
    b, server = base
    b.star(A)
    b.settle()
    a = b.open("PUT")[0]
    server.arrive(a)                                # 届いたが応答が遅れる
    for operate in (None, lambda: b.hide(B)):       # 2回の成功で印が消える
        if operate:
            operate()
        mark = b.last_id()
        b.leave("hidden")
        for r in b.puts("ken", since=mark):
            b.ok(r)
    b.star(A)                                       # 操作C: ★Aを外す（まだ送らない）
    b.reply(a)                                      # 遅れてAの成功が返る
    b.load(leave=False)
    b.serve()
    assert not b.starred(A), "遅れたAの成功で操作Cの印が消え、サーバの古い★が戻った"
    assert LOC not in _server(server)[0]


@pytest.mark.parametrize("reload_first", [False, True], ids=["同じ画面のまま", "応答の前に再読込"])
def test_operation_before_first_load_returns(base, reload_first):
    """P3: 初回の読み込みが返る前の操作も、サーバの値で上書きされない。"""
    b, server = base
    b.load()
    b.star(A)
    if reload_first:
        b.load(leave=False)
    b.serve()
    assert b.starred(A) and b.starred(C)
    assert LOC in _server(server)[0]


def test_nothing_is_sent_while_first_load_failed(base):
    """P3: 初回の読み込みに失敗した間は、未送信があっても送らない（今と同じ）。"""
    b, _ = base
    b.star(A)
    b.offline()
    b.load()
    mark = b.last_id()
    for r in b.open("GET"):
        b.reply(r, status=500, body={"detail": "x"})
    b.hide(B)
    b.settle()
    b.leave("pagehide")
    b.advance(60_000)
    assert b.puts(since=mark) == []
    assert b.starred(A) and b.is_hidden(B)


# ---------------------------------------------------------------- 利用者の切り替え
def test_unsent_marks_stay_with_their_user(base):
    """P3: 切り替えても前の利用者の未送信は消えず、別の利用者へ送らない。戻ると送る。"""
    b, server = base
    b.star(A)
    b.offline()
    b.load("?u=yumiko")
    b.serve()
    assert not b.starred(A) and not b.starred(C), "前の利用者の★が別の利用者の画面に出た"
    b.hide(B)
    b.serve()
    assert all(LOC not in snap_locs(r.state, "fav") for r in b.puts("yumiko")), "別の利用者へ送った"
    b.load("?u=ken")
    b.serve()
    assert b.starred(A), "戻っても前の利用者の未送信の★が無い"
    assert not b.is_hidden(B), "別の利用者の非表示が混ざった"
    assert _server(server) == ([LOC, LOC3], [LOC4])
    assert _server(server, "yumiko") == ([], [LOC2])


def test_switching_back_shows_unsent_even_if_load_fails(base):
    """P3: 戻ってきた時は、サーバの応答を待たず未送信分を手元へ戻す。読めるまで送らない。"""
    b, server = base
    b.star(A)
    b.offline()
    b.load("?u=yumiko")
    b.serve()
    mark = b.last_id()
    b.load("?u=ken")
    for r in b.open("GET"):
        b.lose(r)
    b.settle()
    assert b.starred(A), "戻った時に未送信の★が画面に出ない"
    assert b.puts("ken", since=mark) == []
    b.load()
    b.serve()
    assert LOC in _server(server)[0]


# ---------------------------------------------------------------- キーなし・壊れた保存・容量超過
@pytest.mark.parametrize("search", ["", "?u=off", "?u=BAD!"])
def test_without_user_key_nothing_is_sent_or_kept(device, search):
    """P3・守り: 利用者キーが無ければ、送信0で pending も作らない（操作は端末に残る）。"""
    b = device(FakeServer())
    b.load(search)
    b.star(A)
    b.hide(B)
    b.leave("pagehide")
    b.advance(60_000)
    b.load(search)
    assert b.log == []
    assert not [k for k in b.storage() if k.startswith(PENDING)]
    assert b.starred(A) and b.is_hidden(B)


@pytest.mark.parametrize("broken", ["garbage{", "null", '"x"', "[1,2]", '{"zzz":1}'])
def test_broken_pending_is_ignored(base, broken):
    """P3: pending が壊れていれば無いものとして扱う。"""
    b, server = base
    b.leave("pagehide")
    b.set_storage(PENDING + "ken", broken, raw=True)
    b.load(leave=False)
    b.serve()
    assert b.starred(C) and b.is_hidden(D)
    b.star(A)
    b.serve()
    assert _server(server) == ([LOC, LOC3], [LOC4])


def test_quota_exceeded_keeps_working_in_memory(base):
    """P3: 端末に書けなくても、操作は送られ、失敗分も次の操作で一緒に送る。"""
    b, server = base
    b.quota()
    b.star(A)
    b.settle()
    sent = b.open("PUT")
    assert sent and LOC in snap_locs(sent[-1].state, "fav"), "書けない時に、操作が送信に入らない"
    _fail(b, "neterr")
    b.hide(B)
    b.serve()
    assert _server(server) == ([LOC, LOC3], [LOC2, LOC4])
    assert b.starred(A) and b.is_hidden(B)


def test_quota_exceeded_operation_before_load_returns(base):
    """P3: 端末に書けない時も、読み込み前の操作はサーバの値で上書きされない。"""
    b, server = base
    b.load()
    b.quota()
    b.star(A)
    b.serve()
    assert b.starred(A) and b.starred(C)
    assert LOC in _server(server)[0]
