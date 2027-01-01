# -*- coding: utf-8 -*-
"""「拓造新聞」を作る（2027-01-01 拓造さん「これを見れば世界の動向と日本の動向がわかる…新聞的なもの」）
  python3 tools/paper-page.py <出力フォルダ>
tools/paper-input.json（記事）と、FRB の公式の円相場（月の最後の値）から index.html を作る。手順は events.md【拓造新聞】"""
import json
import sys
from datetime import date
from pathlib import Path

import trend as t

here = Path(__file__).parent
d = json.loads((here / "paper-input.json").read_text(encoding="utf-8"))
d.pop("_note", None)
try:
    m = {}
    for a, v in t.fx(t.get("https://www.federalreserve.gov/releases/h10/hist/dat00_ja.htm").decode("utf-8", "ignore")):
        m[a.strftime("%Y-%m")] = [a.isoformat(), v]
    d["yen"] = [m[k] for k in sorted(m)]
    print("✅ 円", len(d["yen"]), d["yen"][0], d["yen"][-1])
except Exception as e:
    d["yen"] = []
    print("❌ 円のグラフは出ない：", type(e).__name__, e)
if d.get("chart", "yen") != "yen":  # 一面が円の話でない日は "chart": "" にして図を外す
    d["yen"] = []
if d["date"] != date.today().isoformat():
    print("❌ paper-input.json の日付が今日ではない：", d["date"])
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
html = (here / "paper-page.html").read_text(encoding="utf-8")
(out / "index.html").write_text(html.replace("__DATA__", json.dumps(d, ensure_ascii=False).replace("<", "\\u003c")), encoding="utf-8")
print("✅", out / "index.html")
