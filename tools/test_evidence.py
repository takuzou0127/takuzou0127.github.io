# -*- coding: utf-8 -*-
"""目標株価の必要な数：予想する会社が6社以下なら2社、それ以外と不明は3社"""
from datetime import date
import evidence as e

T = date(2027, 1, 2)


def rec(k, analysts=None):
    t = {"ok": True, "list": [{"firm": f"社{i}", "date": "2026-12-20", "target": 100} for i in range(k)]}
    if analysts:
        t["analysts"] = analysts
    return {"targets": t}


for k, n, want in ((2, 5, True), (2, 6, True), (1, 5, False), (2, 7, False), (2, None, False), (3, None, True), (3, 12, True)):
    assert e.targets_ok(rec(k, n), T) is want, (k, n)
print("OK")
