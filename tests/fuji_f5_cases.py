# -*- coding: utf-8 -*-
"""富士山可視度 F5 の項目・画面・CSVの独立試験が共有する、合成の表。FUJI-20261227-HO03

数字は全部試験が作った値（実物の番地の表・掲載は写さない）。番地の行は半径100m（面積1500㎡）だけを持つ。
"""
from fuji_harness import chou, city_row, oaza, use_table, write_table
from fuji_lot_harness import line, point_lots, write_lots


def rows():
    return [
        oaza("函南町", "平井", n=100, mn=12, med=40, mx=95, n60=20, nt=90),
        oaza("函南町", "丹那", n=100, mn=0, med=10, mx=40, n60=0, nt=5),
        oaza("函南町", "上沢", n=80, mn=0, med=0, mx=0, n60=0, nt=0),
        oaza("函南町", "間宮", n=50, na=5, mn=0, med=3, mx=20, n60=0, nt=7),
        oaza("函南町", "日守", n=40, na=7, mn=0, med=0, mx=0, n60=0, nt=0),
        oaza("函南町", "大竹", n=60, mn=0, med=2, mx=50, n60=0, nt=0),
        city_row("函南町", n=900, mn=0, med=25, mx=99, n60=50, nt=500, parts=20),
        oaza("富士市", "今泉", n=200, mn=0, med=20, mx=95, n60=9, nt=150),
        chou("富士市", "今泉1丁目", n=10, mn=0, med=5, mx=20, n60=0, nt=3),
        oaza("富士市", "中之郷", n=10, mn=0, med=10, mx=40, n60=0, nt=5),
        oaza("富士市", "中之郷下", n=30, mn=2, med=12, mx=30, n60=0, nt=20),
        city_row("富士市", n=500, mn=0, med=18, mx=95, n60=30, nt=300, parts=30),
    ]


def lot_cities():
    at = lambda oaza_name, number, value, **kw: line(oaza_name, number, r100=value, **kw)
    return {
        "函南町": [
            at("平井", "1689-55", (0, 3)),            # 広い範囲より低い（Y4）
            line("平井", "100", r100=(88, 92), r200=(80, 100)),
            at("平井", "200", (90, 90)),              # 最小＝最大
            at("平井", "201", (90, 91)),              # 幅1
            at("丹那", "9", (60, 80)),                # 広い範囲より高い（Y5）
            at("丹那", "950", (90, 95)),              # 広い方40・推定95（上限の絞り込み。裁定 V-ニ）
            at("上沢", "5", (10, 30)),                # 広い範囲は zero、番地は正
            at("上沢", "6", (0, 0)),                  # zero のまま
            at("間宮", "7", (5, 60)),                 # 一部未評価
            at("日守", "8", (10, 30)),                # 広い範囲は不明
            at("大竹", "3", (5, 9)),                  # 山頂は隠れる
        ],
        "富士市": [at("中之郷", "11", (70, 75))],
    }


GUESS = {"富士市": {"今泉": [1]}}
CHOMES = {"富士市": {"今泉": [1, 2]}}


def install(mp, base, table_rows=None, lots=True):
    """富士山の表と番地の表を置いて、読み先を差し替える。戻り値は番地の表のフォルダ（lots=False は無いフォルダ）。"""
    use_table(mp, write_table(base / "fuji_scores.json", rows() if table_rows is None else table_rows))
    folder = base / "lots"
    if lots:
        write_lots(folder, lot_cities(), chomes=CHOMES, guess=GUESS)
    point_lots(mp, folder)
    return folder
