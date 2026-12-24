# -*- coding: utf-8 -*-
"""単位4の登録まわりの試験（実装担当）: 直接起動で市町が空にならない事と、見出しが読めない時の警告。

# @owns py watch.py で直接起動した時の kodate_result_ サイトの巡回の再現

一時フォルダに本体の写し・合成の urls.yaml・偽の通信を置き、別プロセスで実際に起動する。
ネットワークに出ない。リポジトリの data/・reports/ は触らない。
"""
import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

import kodate_result
from test_kodate_result import BASE, FILTERS, TOWNS, card, html_page

ROOT = Path(__file__).resolve().parent.parent

# 起動の時に読み込まれる差し替え。通信は全部ここで答え、ソケットは使わせない
_FAKE = """
import socket, requests
PAGE = open(r"{page}", encoding="utf-8").read()


class _Response:
    def __init__(self, status, text):
        self.status_code, self.text, self.headers = status, text, {{}}
        self.encoding = self.apparent_encoding = "utf-8"


def _request(self, method, url, *args, **kwargs):
    return _Response(404, "") if url.endswith("/robots.txt") else _Response(200, PAGE)


def _refuse(*args, **kwargs):
    raise AssertionError("network")


requests.sessions.Session.request = _request
socket.socket.connect = _refuse
"""


def test_direct_launch_keeps_the_municipality(tmp_path):
    for module in ROOT.glob("*.py"):
        shutil.copy(module, tmp_path / module.name)
    page = tmp_path / "page.html"
    page.write_text(html_page([card(1, address="熱海市架空1"), card(2, address="伊豆市架空2")], declared=2),
                    encoding="utf-8")
    filters = yaml.safe_load((ROOT / "urls.yaml").read_text(encoding="utf-8"))["filters"]
    site = {"id": "kodate_result_t", "name": "試験", "url": "https://fudosan.example/kodate/shizuoka/result/atami.html",
            "tab": "home", "status": "verified", "filter_keywords": ["熱海", "伊豆市"]}
    (tmp_path / "urls.yaml").write_text(yaml.safe_dump({"filters": filters, "sites": [site]}, allow_unicode=True),
                                        encoding="utf-8")
    (tmp_path / "sitecustomize.py").write_text(_FAKE.format(page=page), encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(tmp_path), "PYTHONUTF8": "1"}
    done = subprocess.run([sys.executable, "watch.py"], cwd=tmp_path, env=env, capture_output=True,
                          encoding="utf-8", errors="replace", timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    saved = json.loads((tmp_path / "data" / "snapshots" / "kodate_result_t.json").read_text(encoding="utf-8"))
    assert sorted(v["machi"] for v in saved["keys"].values()) == ["伊豆市", "熱海市"]


def _warnings(caplog, html):
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        kodate_result.read(html, BASE, TOWNS, FILTERS)
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


def test_unreadable_header_is_warned_once(caplog):
    got = _warnings(caplog, html_page([card(1), card(2)], words=None, declared=2))
    assert len(got) == 1 and "土地面積が全2件とも不明" in got[0]


def test_readable_header_is_not_warned(caplog):
    assert _warnings(caplog, html_page([card(1)], declared=1)) == []
