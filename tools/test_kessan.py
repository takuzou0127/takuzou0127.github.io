# -*- coding: utf-8 -*-
import copy, os, sys
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kessan as k

T = """2027年３月期 第２四半期（中間期）決算短信〔日本基準〕（連結） 2026年11月５日 上場会社名 株式会社見本 上場取引所 東 コード番号 1234 URL
2027年３月期中間期 1,000 20.0 150 50.0 150 50.0 100 50.0 2026年３月期中間期 833 2.0 100 △5.0 100 1.0 66 1.0 (注)
通期 2,200 10.0 320 60.0 320 60.0 210 △4.2 131.85 (注)"""
c, r = k.parse(T)
assert (c, r["name"], r["date"], r["q"], r["op"], r["op_prev"], r["fy"], r["eps"]) == ("1234", "見本", "2026-11-05", 2, 150, 100, 320, 131.85)
x = k.calc({**r, "price": 1000})
assert round(x["vs_now"], 1) == 13.3 and round(x["vs_last"], 1) == 70.0
c, r3 = k.parse(T.replace("第２四半期（中間期）決算", "第３四半期決算").replace("月期中間期", "月期第３四半期"))
assert r3["q"] == 3 and round(k.calc(r3)["vs_now"]) == 240   # 残り170を1年分680に、ここまで150を200に直す
for bad in (T.replace("150 50.0 150", "150 80.0 150", 1), T.replace("通期", "通年"), T.replace("131.85", "－"), T.replace("2026年３月期中間期", "2025年３月期中間期")):
    try:
        k.parse(bad)
    except ValueError:
        continue
    raise AssertionError("読み違いを通した")
base = {**r, "price": 1000, "price_date": "2026-12-25"}
D = {"a": base, "b": {**base, "price_date": "2026-12-24"}, "c": {**base, "date": "2026-08-05"}, "d": {**r}}
ok, out = k.table(copy.deepcopy(D), date(2026, 12, 27))
assert [o[0] for o in ok] == ["a"] and [o[0] for o in out] == ["b", "c", "d"]
assert not k.table(D, date(2027, 1, 10))[0]     # 株価が古い
L = {**base, "china": 5.0}
R = {**L, "name": "上", "price": 700, "fy_growth": 40.0, "fy": 320.0}
W = {"lead": "a", "own": []}
day = date(2026, 12, 27)
assert "切り替える相手は無い" in k.watch({"a": L, "b": {**L, "price": 1200}}, W, day)[0]
assert "より上" in k.watch({"a": L, "b": {**L, "price": 700, "op_prev": 110}}, W, day)[0]
assert "無い" in k.watch({"a": L, "b": {**L, "price": 900, "op_prev": 110}}, {**W, "bought": True}, day)[0]   # 買った後は小さい差で動かない
assert "条件を外れた" in k.watch({"a": {**L, "china": 40.0}}, W, day)[0]
h = {}
k.keep(h, "a", {**r, "date": "2026-11-05"}); k.keep(h, "a", {**r, "date": "2027-02-05", "fy": 352, "period": "2027年3月期 第3四半期"}); k.keep(h, "a", {**r, "date": "2027-02-05", "fy": 352, "period": "2027年3月期 第3四半期"})
assert len(h["a"]) == 2 and round(k.change(h["a"])) == 10
k.keep(h, "a", {**r, "date": "2027-08-05", "period": "2028年3月期 第1四半期"})
assert k.change(h["a"]) is None     # 年度が替わったら比べない
print("ok")
