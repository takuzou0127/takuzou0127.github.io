# -*- coding: utf-8 -*-
"""
期待値ランキング（米国・韓国・日本の大型株 約1,000社から上位50）

物差しは 2026-11-29 に拓造さんと決めた「下げ込みの期待値」：
  期待値 ＝ 確率の目安 × 平均目標までの上昇余地 − (1 − 確率の目安) × 1年の振れ幅の半分
  - 確率の目安：expected.html と同じ式（分類の基準点＋修正人数の向き−③賭け型−⑤決算リスク−⚠目標が古い、20〜80）
  - 韓国株（.KS/.KQ）は確率に上限を付けない（2026-12-07 拓造さん「45%に抑える条項を外して、フェアに」）。
    代わりに売り買いの往復コスト（SBI：手数料0.99%×2＋為替スプレッド約1.7%×2＋取引税0.2%＝約5.6%）を期待値から KOREA_COST 点引く
  - 米国株も往復コスト（手数料0.495%×2＋為替約0.16%×2＝約1.3%）を US_COST 点引く（2026-12-09）。日本株はS株で0
  - 1年の振れ幅：過去1年の日次の値動きから計算（全銘柄同じ方法）
  - EPS予想が5人以下・データが取れない銘柄は除く
分類・EPS修正・PER変化の計算は tools/stock-params.py と同じ（来年度の列のルールも同じ）。

実行：python tools/ev-ranking.py                       … 約1,000社（40分前後）
      python tools/ev-ranking.py --us 100 --kr 50 --jp 50 … 数を減らして試す
出力：ev_ranking.json・ev_ranking.html（--out-dir で場所を変えられる）
必要：pip install yfinance
"""
# 2026-12-21 拓造さん「はい、切り替えて」：Yahoo の規約（自動取得の禁止）のため止めた。代わりの情報源ができるまで動かさない
if __name__ == "__main__":
    raise SystemExit("止めてある（2026-12-21）。約1,000社のランキングは 12/19 の ev_ranking.json が最後。業績予想・目標は拓造さんの画面で確かめる")
import argparse
import html
import importlib.util
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
JST = timezone(timedelta(hours=9))
BASE = {'①': 65, '②': 65, '④': 60, '⑨': 55, '⑥': 50, '⑤': 45, '⑦': 40, '⑧': 30}
US_COST = 1.3  # 米国株の往復の実費の目安（%）：手数料0.495%×2＋為替スプレッド約0.16%×2（2026-12-09 拓造さん「はい、引いて」）
# 米国にも上場があり、米国で買う韓国株（2026-12-09 拓造さん「韓国株は取得がややこしい」→「はい、そうして」）。
# 米国のコスト（US_COST）で計算し、米国のティッカーを併記する。流動性が十分な上場だけを入れる（SSNLF＝サムスン電子の店頭は売買がほぼ無いので入れない）
US_LISTING = {"000660.KS": "SKHY"}
KOREA_COST = 5.6  # 往復の実費の目安（%）：買い手数料0.99＋為替スプレッド約1.7＋売り手数料0.99＋取引税0.2＋為替約1.7
TOP_N = 50


def load_module(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sp = load_module("stock-params")


def screen(yf, region, exchanges, n):
    q = yf.EquityQuery("and", [yf.EquityQuery("eq", ["region", region]),
                               yf.EquityQuery("is-in", ["exchange", *exchanges])])
    out, seen = [], set()
    for offset in range(0, n, 250):
        res = yf.screen(q, sortField="intradaymarketcap", sortAsc=False, size=min(250, n - offset), offset=offset)
        quotes = (res or {}).get("quotes") or []
        for x in quotes:
            s = x.get("symbol")
            if s and s not in seen and x.get("quoteType", "EQUITY") == "EQUITY":
                seen.add(s)
                out.append((s, x.get("shortName") or x.get("longName") or s))
        if not quotes:
            break
    return out[:n]


def probability(c):
    cls = c["classification"] or ""
    key = next((k for k in BASE if cls.startswith(k)), None)
    if key is None:
        return None, []
    p, notes = BASE[key], []
    u, d = c.get("rev_up_30d") or 0, c.get("rev_down_30d") or 0
    if u + d >= 3:
        p += (u - d) / (u + d) * 10
    if c.get("bet_type"):
        p -= 5
        notes.append("③賭け型")
    if key == "⑤" and "決算リスク" in cls:
        p -= 5
    if d > u:
        p -= 10
        notes.append("⚠目標が古い可能性")
    # 境目の年度（例：3月決算の11月末）で、使っていない方の年度が下方修正なら割り引く（11/29 キオクシアの誤りから）
    other = c.get("eps_rev_30d_other")
    if other is not None and other <= -2:
        p -= 10
        notes.append(f"⚠もう一方の年度は下方修正（{other:+.1f}%）")
    return max(20, min(80, p)), notes


def evaluate(yf, sym, name):
    c = sp.compute(yf, sym)
    if not c.get("price") or not c.get("target_mean") or c.get("upside_pct") is None:
        return None
    if c["classification"].startswith("⚠") or c["classification"].startswith("判定"):
        return None
    p, notes = probability(c)
    if p is None:
        return None
    korea = sym.endswith((".KS", ".KQ"))
    h = yf.Ticker(sym).history(period="1y")["Close"].dropna()
    if len(h) < 120:
        return None
    vol = float(np.log(h).diff().std() * np.sqrt(252) * 100)
    down = vol / 2
    up = c["upside_pct"]
    ev = p / 100 * up - (1 - p / 100) * down
    if korea and sym in US_LISTING:
        ev -= US_COST
        notes.append(f"米国上場 {US_LISTING[sym]} で買う前提（往復コスト −{US_COST}点）")
    elif korea:
        ev -= KOREA_COST
        notes.append(f"韓国株の往復コスト −{KOREA_COST}点")
    elif not sym.endswith(".T"):
        ev -= US_COST
        notes.append(f"米国株の往復コスト −{US_COST}点")
    return {"symbol": sym, "name": name, "market": "韓国" if korea else ("日本" if sym.endswith(".T") else "米国"),
            "currency": c["currency"], "price": c["price"], "price_date": c["price_date"],
            "us_listing": US_LISTING.get(sym), "ev": ev, "prob": p, "upside": up, "down": down, "vol": vol,
            "classification": c["classification"], "notes": notes,
            "eps_rev_30d": c["eps_rev_30d"], "per_chg_30d": c["per_chg_30d"], "column": c["column"],
            "analysts": c["target_analysts"], "eps_analysts": c["eps_analysts"],
            "rev_up": c["rev_up_30d"], "rev_down": c["rev_down_30d"],
            "target_mean": c["target_mean"]}


CSS = """body{background:#0f1117;color:#e6e6e6;font-family:-apple-system,"Hiragino Sans","Noto Sans JP",sans-serif;font-size:17px;line-height:1.7;margin:0;padding:16px;}
h1{font-size:24px;} h2{font-size:21px;margin:30px 0 6px;} .note{font-size:16px;color:#9aa4b2;} .box{background:#181b24;border:1px solid #2a2e3a;border-radius:8px;padding:14px 16px;margin:14px 0;}
.tbl{overflow-x:auto;} table{border-collapse:collapse;min-width:1100px;width:100%;} th,td{padding:7px 9px;border-bottom:1px solid #2a2e3a;white-space:nowrap;text-align:right;}
th{color:#9aa4b2;font-weight:normal;font-size:16px;} td.l,th.l{text-align:left;} .up{color:#3fb950;font-weight:bold;} .down{color:#f85149;font-weight:bold;}"""


def pct(v):
    if v is None:
        return "—"
    return f'<span class="{"up" if v >= 0 else "down"}">{v:+.1f}%</span>'


def render(data):
    def table(lst):
        rows = []
        for i, r in enumerate(lst, 1):
            rows.append(row(i, r))
        return f"<div class=tbl><table>{head}{''.join(rows)}</table></div>"

    def row(i, r):
        cur = {"KRW": "₩", "JPY": "¥", "USD": "$"}.get(r["currency"], "")
        price = f"{cur}{r['price']:,.0f}" if r["price"] >= 100 else f"{cur}{r['price']:,.2f}"
        return (f"<tr><td>{i}</td><td class=l>{html.escape(r['name'])}<br><span class=note>{r['symbol']}{('／米国 ' + r['us_listing']) if r.get('us_listing') else ''}｜{r['market']}</span></td>"
                    f"<td>{pct(r['ev'])}</td><td>{r['prob']:.0f}%</td><td>{pct(r['upside'])}</td><td>-{r['down']:.0f}%</td>"
                    f"<td class=l>{html.escape(r['classification'])}<br><span class=note>{'・'.join(r['notes'])}</span></td>"
                    f"<td>{pct(r['eps_rev_30d'])}</td><td>{pct(r['per_chg_30d'])}</td><td>{r['analysts']}人</td>"
                    f"<td>↑{r['rev_up']}／↓{r['rev_down']}</td><td>{price}<br><span class=note>{r['price_date']}</span></td></tr>")

    head = ("<tr><th>順位</th><th class=l>銘柄</th><th>期待値<br>（下げ込み）</th><th>確率の目安</th><th>平均目標まで</th><th>届かない時</th>"
            "<th class=l>分類</th><th>予想EPS修正<br>（30日）</th><th>PER変化<br>（30日）</th><th>目標の人数</th><th>修正人数</th><th>株価</th></tr>")
    return ("<!DOCTYPE html><html lang=ja><head><meta charset=UTF-8><meta name=viewport content='width=device-width, initial-scale=1'>"
            f"<title>期待値ランキング50</title><style>{CSS}</style></head><body>"
            f"<h1>期待値ランキング 上位{TOP_N}（米国・韓国・日本の大型株）</h1>"
            f"<div class=note>取得：{data['generated_at']}（Yahoo Finance）｜対象 {data['universe']}社 → 計算できた {data['evaluated']}社</div>"
            "<div class=box>期待値 ＝ 確率の目安 × 平均目標までの上昇余地 − (1 − 確率の目安) × 1年の振れ幅の半分。"
            "確率の目安はクラウドの式（分類と修正人数）。売り買いの往復コストを期待値から引く（韓国株 約5.6点・米国株 約1.3点・日本株のS株 0点。米国にも上場がある韓国株〔SKハイニックス→SKHY〕は米国で買う前提で1.3点）。韓国株の確率に上限はない。"
            "EPS予想が5人以下の銘柄は除外。今年度・来年度のどちらかの予想が下方修正なら確率を10点下げる。"
            "業界のニュース（価格の見通しなど）は計算に入らないので、毎朝のブリーフィングの総合判定と合わせて見る。予想であり、この額が増える約束ではない。</div>"
            f"<h2>候補：業績の予想が上がっている株（上位{len(data['top'])}）</h2>"
            "<div class=note>分類が①②④⑨で、今年度・来年度のどちらも下方修正でなく、⚠目標が古い可能性もない株だけ</div>"
            f"{table(data['top'])}"
            f"<h2>参考：業績の予想が横ばい・下がっている株（期待値の上位{len(data.get('others', []))}）</h2>"
            "<div class=note><b>候補ではない。</b>期待値が高く出ても、業績の予想ごと下がっている株は「割安」ではなく「下がっている」（例：キオクシア）</div>"
            f"{table(data.get('others', []))}"
            + (f"<h2>参考：韓国の会社（期待値の上位{len(data['korea'])}）</h2>"
               "<div class=note><b>巻き返し作戦では新しく買わない</b>（2026-12-09の決まり）。例外：次回以降まとまった資金が入った時はサムスン電機 009150 を考慮に入れる。持っている2株の見張りと、業種の流れを見るために計算だけ続ける</div>"
               f"{table(data['korea'])}" if data.get("korea") else "")
            + "</body></html>")


def is_candidate(r):
    """業績の予想が上がっている株だけを候補にする（11/4の原則・11/29拓造さん「キオクシアと韓国2社は区別せよ」）。
    キオクシアのように業績の予想ごと下がっている株は「割安」ではなく「下がっている」ので、期待値が高くても候補にしない"""
    cls = r["classification"] or ""
    if not cls.startswith(("①", "②", "④", "⑨")):
        return False
    return not any(n.startswith(("⚠もう一方の年度は下方修正", "⚠目標が古い")) for n in r["notes"])


# 韓国株を候補から外すかどうか。2026-12-09に一度 True にしたが、同じ日に拓造さん「韓国株のSKハイニックスもないわけではない。
# 今回は判定の結果、古河電工が優位だからそうしているだけ」→ 決まりとしての除外はしない（False）。韓国株も同じ表で比べる
EXCLUDE_KOREA = False


def split(data):
    kr = lambda r: r.get("market") == "韓国"
    data["top"] = [r for r in data["all"] if is_candidate(r) and not (EXCLUDE_KOREA and kr(r))][:TOP_N]
    data["others"] = [r for r in data["all"] if not is_candidate(r) and not (EXCLUDE_KOREA and kr(r))][:20]
    data["korea"] = [r for r in data["all"] if EXCLUDE_KOREA and kr(r)][:15]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--us", type=int, default=500)
    ap.add_argument("--kr", type=int, default=300)
    ap.add_argument("--jp", type=int, default=225)
    ap.add_argument("--sleep", type=float, default=0.2)
    ap.add_argument("--out-dir", default=str(HERE.parent))
    ap.add_argument("--from-json", help="取得せず、保存済みの ev_ranking.json から並べ直してHTMLを作る")
    args = ap.parse_args()
    if args.from_json:
        data = json.loads(Path(args.from_json).read_text(encoding="utf-8"))
        split(data)
        out = Path(args.out_dir)
        (out / "ev_ranking.json").write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        (out / "ev_ranking.html").write_text(render(data), encoding="utf-8")
        return
    import yfinance as yf
    uni = []
    for region, ex, n in (("us", ["NMS", "NYQ", "NGM", "NCM", "ASE"], args.us), ("kr", ["KSC", "KOE"], args.kr), ("jp", ["JPX"], args.jp)):
        if n:
            got = screen(yf, region, ex, n)
            print(f"{region}: {len(got)}社", file=sys.stderr)
            uni += got
    res, errors = [], []
    for k, (sym, name) in enumerate(uni, 1):
        for attempt in range(2):
            try:
                r = evaluate(yf, sym, name)
                if r:
                    res.append(r)
                break
            except Exception as e:
                if attempt:
                    errors.append({"symbol": sym, "error": str(e)[:150]})
                time.sleep(2)
        if k % 50 == 0:
            print(f"  {k}/{len(uni)}（計算できた {len(res)}社）", file=sys.stderr)
        time.sleep(args.sleep)
    res.sort(key=lambda r: r["ev"], reverse=True)
    data = {"generated_at": datetime.now(JST).strftime("%Y-%m-%d %H:%M JST"), "universe": len(uni),
            "evaluated": len(res), "all": res, "errors": errors}
    split(data)
    out = Path(args.out_dir)
    (out / "ev_ranking.json").write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    (out / "ev_ranking.html").write_text(render(data), encoding="utf-8")
    print(f"保存：{out / 'ev_ranking.html'}（計算できた {len(res)}社・失敗 {len(errors)}社）", file=sys.stderr)


if __name__ == "__main__":
    main()
