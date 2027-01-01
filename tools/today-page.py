# -*- coding: utf-8 -*-
"""「今朝の1枚」を作る（2026-12-28 拓造さん「変化がまるでわからない」）
  python3 tools/today-page.py <出力フォルダ>
tools/today-input.json（言葉と持ち株）と、公式の金利・円（tools/trend.py）から index.html を作る。公開の手順は events.md【今朝の1枚】"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import kessan
import trend as t

here = Path(__file__).parent
d = json.loads((here / "today-input.json").read_text(encoding="utf-8"))
d["sp"] = json.loads((here.parent / "index_forecast.json").read_text(encoding="utf-8"))
px = json.loads((here.parent / "signals" / "prices.json").read_text(encoding="utf-8"))
for h in d["holdings"]:  # 株価・損益・全体の金額は signals/prices.json から計算する
    a, b = sorted(px[h["sym"]])[-2:]
    h.update(price=b[1], day=b[0], src=b[2], prev=a[1], prev_day=a[0], value=b[1] * h["shares"] * h["yen"], target=(h["goal"] / b[1] - 1) * 100)
d["total"] = round(sum(h["value"] for h in d["holdings"]) + d["other"])
days = sorted({h["day"] for h in d["holdings"]})
d["total_date"] = "・".join(f"{int(x[5:7])}/{int(x[8:])}" for x in days) + "の終値で計算（およそ）"
late = [h["name"] for h in d["holdings"] if (date.today() - date.fromisoformat(h["day"])).days > 4]
print("❌ 株価が古い：" + "・".join(late) if late else "✅ 株価 " + d["total_date"])
d["road"] = json.loads((here.parent / "signals" / "pick-road.json").read_text(encoding="utf-8"))
ok, gone = kessan.table(kessan.load())
d["cand"] = [{"name": f"{r['name']} {c}", "code": c, "date": r["date"], "now": round(k["vs_now"]), "last": round(k["vs_last"]), "china": r.get("china"), "price": r["price"], "pday": r["price_date"], "per": round(k["per"], 1), "ok": kessan.passed(r, k)} for c, r, k, m in ok if m != "－"]
d["order"] = json.loads((here.parent / "signals" / "pick-watch.json").read_text(encoding="utf-8"))["order"]
d["gone"] = [f"{n} {c}（{why}）" for c, n, why in gone]
y = date.today().year
since = date.today() - timedelta(days=365)
UST = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{0}/all?type=daily_treasury_yield_curve&field_tdr_date_value={0}&page&_format=csv"
MOF = "https://www.mof.go.jp/jgbs/reference/interest_rate/"


def jp():
    return sorted(set(t.jgb(t.get(MOF + "data/jgbcm_all.csv").decode("cp932")) + t.jgb(t.get(MOF + "jgbcm.csv").decode("cp932"))))


def us10():
    rows = t.ust(t.get(UST.format(y - 1)).decode("utf-8-sig"), "10 Yr")
    try:
        rows += t.ust(t.get(UST.format(y)).decode("utf-8-sig"), "10 Yr")
    except Exception:
        if date.today().month > 1:  # 年明けは、その年の表がまだ無い。1月だけ前の年の分で出す
            raise
    return rows


src = {
    "us10": us10,
    "yen": lambda: t.fx(t.get("https://www.federalreserve.gov/releases/h10/hist/dat00_ja.htm").decode("utf-8", "ignore")),
    "jp10": jp,
}
d["series"] = {}
for k, f in src.items():
    try:
        rows = [(a.isoformat(), v) for a, v in f() if a >= since]
        assert rows, "数字が無い"
        d["series"][k] = rows
        print("✅", k, len(rows), rows[-1])
    except Exception as e:
        d["series"][k] = []
        print("❌", k, type(e).__name__, e)
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
html = (here / "today-page.html").read_text(encoding="utf-8")
(out / "index.html").write_text(html.replace("__DATA__", json.dumps(d, ensure_ascii=False).replace("<", "\\u003c")), encoding="utf-8")
