"""掲載URLから、物件ごとの詳細IDを読む。

# @owns 掲載URLの物件ごとの詳細ID（どのホストのどのパスが物件ごとのIDか）

契約の正本: docs/tasks/20261225_r13_contract.md の O。IDが物件ごとに振られていると実データで確かめた
収集先だけを登録する。一覧や地区の共通URLは登録しない。このモジュールは watch を読まない。
"""
import re
import urllib.parse

_FORMS = (
    ("suumo.jp", re.compile(r"/nc_(\d+)/")),   # SUUMO売買（賃貸の /jnc_…/ は当たらない）
)


def detail_id(url: str) -> str:
    """物件ごとの詳細ID（ホスト名つき）。登録の無いURLは空文字。"""
    parts = urllib.parse.urlsplit(url)
    for host, path_re in _FORMS:
        found = path_re.search(parts.path) if parts.netloc == host else None
        if found:
            return f"{host}/{found.group(1)}"
    return ""
