# -*- coding: utf-8 -*-
"""「なぜこの銘柄か」を作る（2026-12-29 拓造さん「あーなるほどというものをつくってほしい。こういう理由でこの銘柄を選んだんだなとか分かるものを」）
  python3 tools/why-page.py <出力フォルダ>
会社ごとの数字は signals/kessan.json、持ち株は today-input.json と prices.json から。順番と替えない理由は signals/pick-watch.json。ダイヘンの受注と売上の内訳は決算書の原本（2026年4〜9月）から why-page.html に手で入れた"""
import json
import sys
from pathlib import Path

import kessan

root = Path(__file__).parent.parent
J = lambda p: json.loads((root / p).read_text(encoding="utf-8"))
ok, gone = kessan.table(kessan.load())
cs = [{"code": c, "name": r["name"].replace("ホールディングス", "").replace("製作所", "").replace("化学工業", "化学"), "now": k["vs_now"], "last": k["vs_last"], "per": k["per"], "china": r.get("china"), "note": r.get("note"), "load": k["load"], "pass": kessan.passed(r, k), "price": r["price"], "day": r["price_date"], "date": r["date"], "src": r["src"], "op": r["op"], "op_prev": r["op_prev"], "fy": r["fy"], "growth": r["fy_growth"], "eps": r["eps"], "own": c in ("6981", "8035")} for c, r, k, m in ok if m != "－"]
d, px = J("tools/today-input.json"), J("signals/prices.json")
val = sum(sorted(px[h["sym"]])[-1][1] * h["shares"] * h["yen"] for h in d["holdings"])
W = J("signals/pick-watch.json")
data = {"road": J("signals/pick-road.json"), "cs": cs, "gone": [n for _, n, _ in gone], "order": W["order"], "why_not": W["not_now"], "same": val / (val + d["other"]) * 100}
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
html = (Path(__file__).parent / "why-page.html").read_text(encoding="utf-8")
(out / "index.html").write_text(html.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")), encoding="utf-8")
print("✅", len(cs), "社", "同じ箱", round(data["same"], 1), "外れた会社", data["gone"])
