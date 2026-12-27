# -*- coding: utf-8 -*-
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kessan_day as k
R = json.load(open(k.PATH, encoding="utf-8"))
j = lambda c, **f: k.judge(R[c], f)[0]
assert j("6981", fy="520,000") == "持つ" and j("6981", fy="530000", q3="1", bb="0.5", dc="1") == "持つ"   # 参考は結論を変えない
assert j("6981", fy="519999").startswith("一緒に見直す")
assert j("6981").startswith("まだ") and j("6981", bb="1.2").startswith("まだ")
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
