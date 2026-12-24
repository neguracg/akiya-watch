"""「/kodate/…/result/<市町>.html」型（地場業者8社が共通で使う配信基盤）の一覧の読み取り。

# @owns 「/kodate/…/result/」型の一覧HTML→物件の生データ

契約の正本: docs/tasks/20261225_contract.md（E）。
"""


def read(html, page_url, filter_keywords, filters):
    raise NotImplementedError
