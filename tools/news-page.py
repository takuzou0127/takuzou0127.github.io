# -*- coding: utf-8 -*-
"""「世界と持ち株」を作る（2027-01-01 拓造さん「ワクワクし、変化もわかるニュースを」）
  python3 tools/news-page.py <出力フォルダ>
tools/news-input.json（言葉）・signals/prices.json（株価）・index_forecast.json（S&P500の判定）から作る。手順は events.md【世界と持ち株】"""
import json
import sys
from datetime import date
from pathlib import Path

here = Path(__file__).parent
load = lambda p: json.loads(p.read_text(encoding="utf-8"))
d = load(here / "news-input.json")
px = load(here.parent / "signals" / "prices.json")
f = load(here.parent / "index_forecast.json")
d.pop("_note", None)
d["verdict"] = {k: f["verdict"][k] for k in ("date", "label", "confidence")}
d["cases"] = [{k: c[k] for k in ("name", "level", "prob")} for c in f["mine"]["cases"]]
d["spnow"] = [f["sp500_level"], f["sp500_level_date"]]
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
for h in d["holdings"]:
    a, b = sorted(px[h["sym"]])[-2:]
    h.update(price=b[1], day=b[0], pct=round((b[1] / a[1] - 1) * 100, 2))
    if (date.fromisoformat(d["date"]) - date.fromisoformat(b[0])).days > 4:
        print("❌ 株価が古い", h["name"], b[0])
if d["date"] != date.today().isoformat():
    print("❌ news-input.json の日付が今日ではない：", d["date"])
html = (here / "news-page.html").read_text(encoding="utf-8")
(out / "index.html").write_text(html.replace("__DATA__", json.dumps(d, ensure_ascii=False).replace("<", "\\u003c")), encoding="utf-8")
print("✅", out / "index.html")
