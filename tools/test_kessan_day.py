# -*- coding: utf-8 -*-
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kessan_day as k
R = json.load(open(k.PATH, encoding="utf-8"))
j = lambda c, **f: k.judge(R[c], f)[0]
good = dict(fy="530,000", q3="137000", bb="1.0", dc="425000")
assert j("6981", **good) == "持つ"
assert j("6981", **{**good, "fy": "519999"}) == "持つ"
assert j("6981", **{**good, "fy": "519999", "bb": "0.99"}).startswith("減らす")
assert j("6981", fy="1", q3="1", bb="0.5", dc="425000").startswith("売る")
assert j("6981", fy="530000").startswith("まだ") and j("6981").startswith("まだ")
assert j("6981", fy="530000", q3="137000", bb="1.2") == "持つ"      # 残り1つが点いても2つに届かない
tel = dict(eps30="0", low="1.2", cuts="3")
assert j("8035", **tel, result="いいえ") == "持つ" and j("8035", **tel, result="はい").startswith("入れ替え") and j("8035", **tel).startswith("まだ")
assert j("8035", **{**tel, "eps30": "-2"}).startswith("入れ替え")
sk = dict(hbm="良い", hbm4="良い", dram="良い", law="いいえ", eps30="1")
assert j("000660", **sk) == "残す"
for bad in (dict(dram="崩れた"), dict(law="はい"), dict(eps30="-2.0")):
    assert j("000660", **{**sk, **bad}).startswith("売る")
assert j("000660", **{**sk, "law": "はい", "hbm": "良い"}).startswith("売る")
assert j("000660", hbm="良い").startswith("まだ") and j("000660", dram="崩れた").startswith("売る")
for c, f in (("000660", dict(hbm="たぶん")), ("6981", dict(fy="増えた")), ("6981", dict(fyy="1")), ("6981", dict(fy="nan"))):
    try:
        j(c, **f)
    except ValueError:
        continue
    raise AssertionError((c, f))
print("ok")
