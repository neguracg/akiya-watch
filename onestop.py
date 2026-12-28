"""ワンストップ（熱海）の売買一覧の読み取り。空の骨組み（独立試験の確定用。中身は次のコミット）。

# @owns ワンストップの売買一覧HTML→物件の生データ

契約の正本: docs/tasks/20261228_ho10_parse_contract.md（単位2）。
"""


def read(html, page_url, filter_keywords, filters):
    raise NotImplementedError


def parse_onestop(first_html, base_url, filter_keywords, filters, session):
    raise NotImplementedError
