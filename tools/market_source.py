# -*- coding: utf-8 -*-
"""
米国株の株価・業績予想・目標株価を、規約で許された API（Alpha Vantage）から取る（yfinance の代わり、2026-12-21）

規約（https://www.alphavantage.co/terms_of_service/ 本文を 2026-12-21 に確認）：個人の・商用でない投資の調べ物に使える。
無料の鍵は1日25回まで（https://www.alphavantage.co/support/）。毎朝の us-prices.py が12回使い、残りは13回。stock-params.py は1銘柄に3回なので、1日4銘柄まで。
**このリポジトリは公開。取った数字はリポジトリに書かない**（第三者に渡す使い方の可否は規約に書かれていないため）。
  鍵と控え：C:/Users/home/claude_work/private/（リポジトリの外）。鍵は market_keys.json の {"alphavantage": "..."}
対象：米国の上場だけ。韓国（data.go.kr）・日本（J-Quants）は、鍵と規約がそろってから足す。

試す：python tools/market_source.py            … 公式の見本の鍵（demo）で IBM だけ
使う：python tools/stock-params.py MU NVDA    … 鍵があれば、米国株は自動でこちらを使う
"""
import importlib.util
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIVATE = HERE.parent.parent / "private"
KEYS, CACHE = PRIVATE / "market_keys.json", PRIVATE / "av_cache"
_last = [0.0]


def key():
    try:
        return json.loads(KEYS.read_text(encoding="utf-8-sig")).get("alphavantage", "").strip() or None
    except (OSError, ValueError):
        return None


def is_us(symbol):
    return "." not in symbol and not symbol.startswith("^")


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def fetch(function, symbol, apikey, slot=""):
    """同じ日（slot があればその時間帯）に同じ物は2度取らない（1日25回の枠を守る）"""
    f = CACHE / f"{date.today()}{slot}_{function}_{symbol}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    time.sleep(max(0, 1.2 - (time.time() - _last[0])))
    q = urllib.parse.urlencode({"function": function, "symbol": symbol, "apikey": apikey})
    with urllib.request.urlopen("https://www.alphavantage.co/query?" + q, timeout=30) as r:
        d = json.loads(r.read().decode("utf-8"))
    _last[0] = time.time()
    if not d or any(k in d for k in ("Information", "Note", "Error Message")):
        # 断り書きには鍵が入ることがあるので、伏せて出す
        raise RuntimeError(f"{symbol} {function}：取れなかった " + str(d)[:200].replace(apikey, "***"))
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(d), encoding="utf-8")
    return d


def compute_from(sp, daily, est, ov, symbol, today=None):
    """stock-params.py の compute と同じ形の dict にする"""
    today = today or date.today()
    s = daily["Time Series (Daily)"]
    days = sorted(s)
    close = {d: float(s[d]["4. close"]) for d in days}
    # この口の株価は分割を直していない。1日で4割を超える動きは分割の疑いとして止める
    for a, b in zip(days, days[1:]):
        if abs(close[b] / close[a] - 1) > 0.4:
            raise RuntimeError(f"{symbol}：{b} に1日で4割を超える動き。株式分割の疑いがあるので計算しない")
    last = days[-1]
    before = [d for d in days if d <= (date.fromisoformat(last) - timedelta(days=30)).isoformat()]
    price, p30 = close[last], close[before[-1]] if before else None

    # 0y ＝ まだ決算が出ていない一番近い年度、+1y ＝ その次
    years = sorted((e for e in est["estimates"] if e["horizon"] == "fiscal year" and e["date"] > ov["LatestQuarter"]),
                   key=lambda e: e["date"])
    if len(years) < 2:
        raise RuntimeError(f"{symbol}：年度の予想が2年分そろわない")
    left = (date.fromisoformat(years[0]["date"]) - today).days / 30.4
    col = "+1y" if left <= 4 else "0y"
    e, o = (years[1], years[0]) if col == "+1y" else (years[0], years[1])
    cur, d30, d60 = (_num(e["eps_estimate_average" + k]) for k in ("", "_30_days_ago", "_60_days_ago"))
    eps30, eps60, px30 = sp.pct(cur, d30), sp.pct(cur, d60), sp.pct(price, p30)
    per30 = ((1 + px30 / 100) / (1 + eps30 / 100) - 1) * 100 if px30 is not None and eps30 is not None else None
    n = _num(e["eps_estimate_analyst_count"])
    tgt, peg, trail = _num(ov.get("AnalystTargetPrice")), _num(ov.get("PEGRatio")), _num(ov.get("EPS"))
    votes = [_num(ov.get("AnalystRating" + k)) for k in ("StrongBuy", "Buy", "Hold", "Sell", "StrongSell")]
    jump = cur / trail if cur and trail and trail > 0 else None
    few = n is not None and n < sp.MIN_ANALYSTS
    return {
        "name": ov.get("Name") or symbol, "currency": ov.get("Currency") or "", "source": "Alpha Vantage",
        "column": col, "column_note": f"{e['date']} に終わる年度", "other_column": "0y" if col == "+1y" else "+1y",
        "eps_30daysAgo": d30, "eps_current": cur, "eps_rev_30d": eps30, "eps_rev_60d": eps60,
        "eps_rev_7d": sp.pct(cur, _num(e["eps_estimate_average_7_days_ago"])),
        "eps_rev_30d_other": sp.pct(_num(o["eps_estimate_average"]), _num(o["eps_estimate_average_30_days_ago"])),
        "price": price, "price_date": last, "price_chg_30d": px30, "per_chg_30d": per30,
        "classification": "⚠ 予想5人以下のため分類しない" if few else sp.classify(eps30, eps60, per30, peg),
        "bet_type": bool(jump and jump >= 2), "jump": jump, "target_mean": tgt,
        "target_analysts": int(sum(v or 0 for v in votes)) if any(v is not None for v in votes) else None,
        "upside_pct": sp.pct(tgt, price), "peg": peg,
        "fwd_pe": price / cur if cur and cur > 0 else None, "eps_analysts": int(n) if n is not None else None,
        "rev_up_30d": int(_num(e["eps_estimate_revision_up_trailing_30_days"]) or 0),
        "rev_down_30d": int(_num(e["eps_estimate_revision_down_trailing_30_days"]) or 0),
    }


def compute(sp, symbol, apikey):
    return compute_from(sp, *(fetch(f, symbol, apikey) for f in ("TIME_SERIES_DAILY", "EARNINGS_ESTIMATES", "OVERVIEW")),
                        symbol)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    spec = importlib.util.spec_from_file_location("stock_params", HERE / "stock-params.py")
    sp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sp)
    sp.show(None, "IBM", compute(sp, "IBM", "demo"))
