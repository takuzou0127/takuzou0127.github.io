"""期待値を「目標の平均」と「目標の中央値」の両方で出す（2026-12-18 拓造さん「期待値の中央値も併記して」）。
使い方: python tools/ev-both.py 5801.T 8035.T 000660.KS 6981.T
式は tools/ev-ranking.py の evaluate と同じ。中央値の方は、上値を 目標の中央値÷株価−1 に置き換えるだけ（確率・下げ幅・コストは同じ）。"""
import sys, importlib.util, yfinance as yf
spec = importlib.util.spec_from_file_location("evr", __file__.replace("ev-both.py", "ev-ranking.py"))
evr = importlib.util.module_from_spec(spec); spec.loader.exec_module(evr)
for sym in sys.argv[1:]:
    r = evr.evaluate(yf, sym, sym)
    if not r:
        print(sym, "計算できない"); continue
    med = (yf.Ticker(sym).analyst_price_targets or {}).get("median")
    cost = r["prob"] / 100 * r["upside"] - (1 - r["prob"] / 100) * r["down"] - r["ev"]
    ev_med = None
    if med:
        up_med = (med / r["price"] - 1) * 100
        ev_med = r["prob"] / 100 * up_med - (1 - r["prob"] / 100) * r["down"] - cost
    print(f"{sym}\t株価 {r['price']}\t平均の期待値 {r['ev']:+.0f}\t中央値の期待値 {ev_med:+.0f}\t確率 {r['prob']:.0f}%\t{r['classification']}" if ev_med is not None else f"{sym}\t平均 {r['ev']:+.0f}\t中央値なし")
