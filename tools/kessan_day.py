# -*- coding: utf-8 -*-
"""
決算の日の判定（2026-12-27 拓造さん「はい、決算の日のスキルを作って」）
条件は signals/kessan_rules.json に決算の前に書いておく。決算を見てから条件を変えない。
  python3 tools/kessan_day.py                       … 決算の日と条件の一覧
  python3 tools/kessan_day.py 6981 fy=530000 q3=140000 bb=1.1 dc=430000
  python3 tools/kessan_day.py 000660 hbm=良い hbm4=良い dram=崩れた law=いいえ eps30=0.5
数字は金額なら百万円。確かめられない項目は書かない（未確認になる）。村田など短信の累計しか無い時は tools/kessan.py の差で q3 を出す。
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "signals", "kessan_rules.json")
YES, NO = ("はい", "崩れた"), ("いいえ", "良い")


def hit(sign, v):
    """True＝悪いサインが点いた、False＝点いていない、None＝未確認"""
    if v is None:
        return None
    if sign.get("yesno"):
        if v not in YES + NO:
            raise ValueError(f"{sign['id']} は「はい・いいえ」か「良い・崩れた」で書く：{v}")
        return v in YES
    x = float(str(v).replace(",", ""))
    if x != x:
        raise ValueError(f"{sign['id']} が数字ではない")
    if "below" in sign:
        return x < sign["below"]
    if "atmost" in sign:
        return x <= sign["atmost"]
    return x >= sign["atleast"]


def judge(rule, facts):
    """（結論, [(文, 点いたか)…]）。未確認しだいで結論が変わる時は「まだ決められない」"""
    first, signs = rule.get("sell_first", []), rule["signs"]
    watch = rule.get("watch", [])   # 参考。結論には使わない
    extra = set(facts) - {s["id"] for s in first + signs + watch}
    if extra:
        raise ValueError("条件に無い項目：" + "・".join(sorted(extra)))
    f = [hit(s, facts.get(s["id"])) for s in first]
    r = [hit(s, facts.get(s["id"])) for s in signs]
    rows = [(s["text"], h) for s, h in zip(first + signs, f + r)]
    rows += [("（参考・結論には使わない）" + s["text"], hit(s, facts.get(s["id"]))) for s in watch]
    if rule["kind"] == "all":
        if True in f + r:
            return rule["bad"], rows
        return (rule["good"] if None not in f + r else "まだ決められない（未確認が残る。期限までに確かめられなければ「残す」の条件を満たさない）"), rows

    def end(n):
        got = [int(k) for k in rule["at"] if n >= int(k)]
        return rule["at"][str(max(got))] if got else "持つ"
    lo, hi = r.count(True), r.count(True) + r.count(None)
    return (end(lo) if end(lo) == end(hi) else f"まだ決められない（未確認しだいで「{end(lo)}」か「{end(hi)}」）"), rows


def main(a):
    with open(PATH, encoding="utf-8") as fh:
        rules = json.load(fh)
    if not a:
        for c, r in sorted(rules.items(), key=lambda x: x[1]["day"]):
            print(f"\n{r['day']}（日付は要確認）{r['name']} {c}【{r['status']}】{r['decided']}")
            for s in r.get("sell_first", []) + r["signs"]:
                print(f"  {s['id']}：{s['text']}")
            for s in r.get("watch", []):
                print(f"  {s['id']}（参考）：{s['text']}")
        return 0
    if a[0] not in rules:
        print(f"{a[0]} は持ち株の条件が無い。候補の会社は tools/kessan.py add で表に入れて比べる")
        return 1
    r = rules[a[0]]
    try:
        ans, rows = judge(r, dict(x.split("=", 1) for x in a[1:]))
    except ValueError as e:
        print(f"❌ {e}")
        return 1
    print(f"{r['name']} {a[0]} の判定：**{ans}**")
    if r["status"] != "決定":
        print("⚠️ この条件はまだ案。拓造さんが決めるまで、この結論を使わない")
    print("\n| 悪いサイン（SK は良いか崩れたか） | 結果 |\n|---|---|")
    for t, h in rows:
        print(f"| {t} | {'❓ 未確認' if h is None else '🔴 点いた' if h else '🟢 点いていない'} |")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
