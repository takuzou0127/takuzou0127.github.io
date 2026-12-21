"""期待値を「目標の平均」と「目標の中央値」の両方で出す（2026-12-18 拓造さん「期待値の中央値も併記して」）。
使い方: python tools/ev-both.py 5801.T 8035.T 000660.KS 6981.T
式は tools/ev-ranking.py の evaluate と同じ。中央値の方は、上値を 目標の中央値÷株価−1 に置き換えるだけ（確率・下げ幅・コストは同じ）。"""
# 2026-12-21 拓造さん「はい、切り替えて」：Yahoo の規約（自動取得の禁止）のため止めた。代わりの情報源ができるまで動かさない
if __name__ == "__main__":
    raise SystemExit("止めてある（2026-12-21）。約1,000社のランキングは 12/19 の ev_ranking.json が最後。業績予想・目標は拓造さんの画面で確かめる")
import os, sys, subprocess, importlib.util, yfinance as yf


def upgrade_and_retry():
    """12/19：Yahooが 401 Invalid Crumb を返した。古い yfinance（1.8.0）が原因で、1.9.0 に上げたら直った。
    ただし後で 1.8.0 に戻しても取れたので、一時的な拒否（混雑）の可能性もある。
    クラウドは会話ごとに古い版に戻るので、計算できない銘柄が出たら、30秒待って版を上げ、1回だけやり直す"""
    if os.environ.get("EVBOTH_RETRIED"):
        return
    print("Yahooから取れなかった → yfinance を最新にしてやり直す", file=sys.stderr)
    import time; time.sleep(30)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "yfinance"], check=False)
    os.environ["EVBOTH_RETRIED"] = "1"
    os.execv(sys.executable, [sys.executable] + sys.argv)

spec = importlib.util.spec_from_file_location("evr", __file__.replace("ev-both.py", "ev-ranking.py"))
evr = importlib.util.module_from_spec(spec); spec.loader.exec_module(evr)
for sym in sys.argv[1:]:
    r = evr.evaluate(yf, sym, sym)
    if not r:
        upgrade_and_retry()
        print(sym, "計算できない（Yahooから取れない。latest.json の map と ev_ranking.json の値を使い、そう書く）"); continue
    med = (yf.Ticker(sym).analyst_price_targets or {}).get("median")
    cost = r["prob"] / 100 * r["upside"] - (1 - r["prob"] / 100) * r["down"] - r["ev"]
    ev_med = None
    if med:
        up_med = (med / r["price"] - 1) * 100
        ev_med = r["prob"] / 100 * up_med - (1 - r["prob"] / 100) * r["down"] - cost
    print(f"{sym}\t株価 {r['price']:,.0f}\t目標の中央値 {med:,.0f}（今の {up_med:+.0f}%）\t平均の期待値 {r['ev']:+.0f}\t中央値の期待値 {ev_med:+.0f}\t確率 {r['prob']:.0f}%\t{r['classification']}" if ev_med is not None else f"{sym}\t平均 {r['ev']:+.0f}\t中央値なし")
