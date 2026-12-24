"""転送(3xx)を自動で追わず、転送先ごとに robots を確かめてから送る。

# @owns 1回の取得の中の転送の追従（転送先の確認と回数の上限）

契約A（不可のURLへは1バイトも送らない）は転送先にも当たる。robots の判定そのものは呼ぶ側が持ち、
ここは allowed(url) を受け取るだけ。
"""
import urllib.parse

import fetchstate

MAX_HOPS = 5
_STATUSES = (301, 302, 303, 307, 308)


def get(session, url, allowed, **kwargs):
    """session.get を自動追従なしで呼ぶ。転送先が不可なら送らず RobotsDenied。
    MAX_HOPS 回を超える転送は追わず、最後の 3xx の応答を返す（呼ぶ側では 200 以外の扱い）。"""
    resp = session.get(url, allow_redirects=False, **kwargs)
    for _ in range(MAX_HOPS):
        location = resp.headers.get("location") if resp.status_code in _STATUSES else None
        if not location:
            break
        try:   # 日本語を含む転送先（requests と同じ読み方）
            location = location.encode("latin-1").decode("utf-8")
        except UnicodeError:
            pass
        url = urllib.parse.urljoin(url, location)
        if not allowed(url):
            raise fetchstate.RobotsDenied(url)
        resp = session.get(url, allow_redirects=False, **kwargs)
    return resp
