# -*- coding: utf-8 -*-
"""「なぜこの銘柄か」を作る（2026-12-29 拓造さん「あーなるほどというものをつくってほしい。こういう理由でこの銘柄を選んだんだなとか分かるものを」）
  python3 tools/why-page.py <出力フォルダ>
会社ごとの数字は signals/kessan.json、持ち株は today-input.json と prices.json から。利益率は決算書の原本（2026年4〜9月）から手で入れた。決算が出たら MARGIN・GLASS を直す"""
import json
import sys
from pathlib import Path

import kessan

root = Path(__file__).parent.parent
J = lambda p: json.loads((root / p).read_text(encoding="utf-8"))
SHORT = {"6407": "CKD", "5802": "住友電工", "3110": "日東紡", "8035": "東京エレクトロン", "6981": "村田", "6857": "アドバンテスト", "4062": "イビデン", "6752": "パナソニック", "5016": "JX金属", "5803": "フジクラ"}
# 100円売って残る本業の利益（円）。日東紡は社内向けも入れた売上 37,571 で割る（外向けだけの 29,946 で割ると49円になり、高く見えすぎる）
MARGIN = [["アドバンテスト 6857", 456809 / 845200, ""], ["日東紡 3110 のガラス", 14658 / 37571, "me"], ["東京エレクトロン 8035", 506776 / 1667455, ""], ["イビデン 4062 の基板", 50028 / 172551, ""], ["村田 6981", 245907 / 1090764, ""], ["CKD 6407", .174, ""], ["日東紡 3110 のガラス以外", (17331 - 14658) / (82040 - 37571), "rest"]]
GLASS = {"sales": 29946 / 68522 * 100, "profit": 14658 / 17331 * 100, "now": 14658 / 37571 * 100, "last": 8986 / 29584 * 100, "op": 14658 / 16214}
ok, gone = kessan.table(kessan.load())
cs = [{"code": c, "name": SHORT[c], "now": k["vs_now"], "last": k["vs_last"], "per": k["per"], "china": r["china"], "price": r["price"], "day": r["price_date"], "date": r["date"], "src": r["src"], "op": r["op"], "op_prev": r["op_prev"], "fy": r["fy"], "growth": r["fy_growth"], "eps": r["eps"], "own": c in ("6981", "8035")} for c, r, k, m in ok if m != "－"]
d, px = J("tools/today-input.json"), J("signals/prices.json")
val = sum(sorted(px[h["sym"]])[-1][1] * h["shares"] * h["yen"] for h in d["holdings"])
data = {"road": J("signals/pick-road.json"), "cs": cs, "gone": [n for _, n, _ in gone], "margin": [[a, b * 100, c] for a, b, c in MARGIN], "glass": GLASS, "same": val / (val + d["other"]) * 100}
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
html = (Path(__file__).parent / "why-page.html").read_text(encoding="utf-8")
(out / "index.html").write_text(html.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")), encoding="utf-8")
print("✅", len(cs), "社", {k: round(v, 1) for k, v in GLASS.items()}, "同じ箱", round(data["same"], 1), "外れた会社", data["gone"])
