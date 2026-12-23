# -*- coding: utf-8 -*-
"""
米国の株とETFの終値を Alpha Vantage から取り、PCの中（claude_work/private/us_prices.json）だけに置く（2026-12-24、yfinance の代わり）

拓造さん 2026-12-24「はい、切り替えて」：日本株・韓国株の毎朝の自動記録はやめ、米国だけ自動で取る。
**このリポジトリは公開。取った数字・変化率を、公開のファイルやページに書かない。** ページの指数は報道の数字を出典つきで書く。
SOX の代わりに SOXX、S&P500 は SPY、ナスダック100は QQQ（どれも ETF。指数そのものではない）。SK 000660 の向きは米国上場の SKHY で見る。
無料の鍵は1日25回まで。6銘柄を、6時より前と後で1回ずつ＝1日12回。

実行：python tools/us-prices.py
"""
import importlib.util
import json
import sys
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import market_source as ms

OUT = ms.PRIVATE / "us_prices.json"
SYMS = {"SOXX": "SOX の代わり（半導体の ETF）", "SPY": "S&P500 の代わり（ETF）", "QQQ": "ナスダック100の代わり（ETF）",
        "NVDA": "NVIDIA", "SKHY": "SKハイニックスの米国上場（000660 の向きを見る）", "ANT": "Anthropic"}


def signal_log():
    spec = importlib.util.spec_from_file_location("signal_log", HERE / "signal-log.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def row(daily, changes):
    s = daily["Time Series (Daily)"]
    c = {date.fromisoformat(d): float(v["4. close"]) for d, v in s.items()}
    days = sorted(c)
    for a, b in zip(days, days[1:]):  # この口の株価は分割を直していない
        if abs(c[b] / c[a] - 1) > 0.4:
            raise RuntimeError(f"{b} に1日で4割を超える動き。株式分割の疑いがあるので計算しない")
    r = {"date": days[-1].isoformat(), "close": c[days[-1]], **changes(c, "US")}
    d1, d5 = r.get("chg_1d"), r.get("chg_5d")
    r["big_move"] = bool((d1 is not None and abs(d1) >= 7) or (d5 is not None and abs(d5) >= 15))
    return r


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    now, apikey = datetime.now(), ms.key()
    out = {"generated_at": now.strftime("%Y-%m-%d %H:%M"), "source": "Alpha Vantage（公開の場所に書かない）", "stocks": {}}
    if not apikey:
        out["error"] = "鍵がまだ無い。米国の株価は取れていない"
    else:
        changes, slot = signal_log().changes, "early" if now.hour < 6 else "late"
        for sym, note in SYMS.items():
            try:
                out["stocks"][sym] = {"note": note, **row(ms.fetch("TIME_SERIES_DAILY", sym, apikey, slot), changes)}
            except Exception as e:
                out["stocks"][sym] = {"note": note, "error": str(e).replace(apikey, "***")[:200]}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = sum("close" in v for v in out["stocks"].values())
    print(out.get("error") or f"米国の株価：{ok}/{len(SYMS)} 取れた")  # 数字は出さない


if __name__ == "__main__":
    main()
