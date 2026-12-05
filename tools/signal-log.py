# -*- coding: utf-8 -*-
"""
合図の記録帳（signals/）を毎朝1回ふやし、「前日・1週間前と比べてどう変わったか」を計算する。

  拓造さん 2026-12-01：「前日と比較して、一週間前と比較して、外国人の買いが先週と比べてどうだったか、
  をまずデータ入力できていない。だから推論の精度が低い」→ それを直すための仕組み。

ためるもの（毎朝）
  - 株価：SK Hynix(000660)・Samsung(005930)・テラダイン(TER)・KOSPI・SOX の終値と 1日/5日/20日の騰落、52週の高値・安値からの距離
  - 業績予想：来年度(+1y)EPSの「今・7日前・30日前」と、30日に上げた人／下げた人（Yahoo EPS Trend / Revisions）
  - 目標株価：平均・最低・人数（Yahoo）。前の記録と比べて上がったか下がったか
  - 外国人の売買（韓国）：銘柄ごとの日々の買い越し額（pykrx＝韓国取引所のデータ）。取れない日は
    signals/manual.json に報道の値を手で入れる（出どころを必ず書く）
  - DRAM契約価格（月1回）・大手の設備投資の変更：signals/manual.json に手で入れる
  - ロイターの見出し：Googleニュース検索RSSで site:reuters.com に絞る（ロイターの公式RSSは2020年に終了）
  - Yahoo Finance（米国版）の銘柄ニュースの見出し（SK Hynix・Samsung・テラダイン・MU・NVDA、各3本）

合図（点灯の基準はここで決める。変えたら cloud-memory.md にも書く）
  S1 外国人の買い（韓国2社の合計）  点灯＝3取引日続けて買い越し／兆し＝2日続けて、または直近5日の合計がプラスに転じた
  S2 DRAM契約価格（月次）            点灯＝前月より上げ／撤退線＝前月より下げ
  S3 大手の設備投資・AI大手の計算力契約  点灯＝直近30日に1社でも引き上げ／撤退線＝需要を理由に引き下げ、またはOpenAI・Anthropicが計算力の契約を減らす・見直す・延期する／注意＝売上の未達など手前の材料（direction=warn）
  S4 業績予想の向き（来年度EPS・30日）支え＝+2%以上／撤退線＝−2%以下（銘柄ごと）
  急変（alertsに入る）：1日±7%・5日±15%（銘柄）、1日±3%（指数）、来年度EPSが7日で−1%以下
  まとめ：S1〜S3の点灯が 1つ＝兆し、2つ＝確度 中、3つ＝転換（点灯が無く「兆し」だけなら「兆し（手前）」）

出力
  signals/history.json  … 日付ごとの記録（同じ日に2回動かしたら上書き）
  signals/latest.json   … 今日の計算結果・合図の状態・前日から変わった合図（alerts）
  signals/flow.html     … ブリーフィングに入れる「流れの表」（apply-cloud-briefing.py が差し込む）

実行（PC・毎朝、ブリーフィングを作る前）：
  python tools/signal-log.py
必要：pip install yfinance pykrx
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from xml.etree import ElementTree

try:  # Windowsのcp932で記号（—など）が落ちないように
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIG = os.path.join(ROOT, "signals")
HIST = os.path.join(SIG, "history.json")
LATEST = os.path.join(SIG, "latest.json")
MANUAL = os.path.join(SIG, "manual.json")
FLOW = os.path.join(SIG, "flow.html")

STOCKS = [  # (Yahooの記号, 表示名, 韓国取引所のコード)
    ("000660.KS", "SK Hynix", "000660"),
    ("005930.KS", "Samsung", "005930"),
    ("8035.T", "東京エレクトロン", None),
]
CANDIDATES = [  # 持っていない候補・見張り（業績予想の向きだけ追う。撤退線のまとめには入れない）
    ("005930.KS", "Samsung（保有1株）"), ("MU", "Micron"), ("TER", "テラダイン（12/4売却）"),
    ("6857.T", "アドバンテスト"), ("6762.T", "TDK"), ("6981.T", "村田製作所"),
    ("5802.T", "住友電工"), ("5801.T", "古河電工"),
    # 12/5 半導体以外の受け皿（ev_ranking 12/5：三菱重工 +43.5・ダイフク +39.7）
    ("7011.T", "三菱重工"), ("6383.T", "ダイフク"),
]
INDICES = [("^KS11", "KOSPI"), ("^SOX", "SOX"), ("^GSPC", "S&P500")]
REUTERS_Q = 'site:reuters.com ("SK Hynix" OR "Samsung Electronics" OR "memory chip" OR KOSPI OR "chip stocks")'


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def pct(a, b):
    return round((a / b - 1) * 100, 2) if a is not None and b else None


# ---------- 集める ----------
def price_block(t):
    h = t.history(period="1y")["Close"].dropna()
    if len(h) < 2:
        return {}
    c = float(h.iloc[-1])

    def back(n):
        return float(h.iloc[-1 - n]) if len(h) > n else None
    return {
        "date": h.index[-1].strftime("%Y-%m-%d"), "close": round(c, 2),
        "chg_1d": pct(c, back(1)), "chg_5d": pct(c, back(5)), "chg_20d": pct(c, back(20)),
        "from_52w_high": pct(c, float(h.max())), "from_52w_low": pct(c, float(h.min())),
    }


def collect_stock(sym):
    out = {}
    try:
        import yfinance as yf
        t = yf.Ticker(sym)
        out.update(price_block(t))
        try:
            tr = t.eps_trend
            cur, d7, d30 = (tr.loc["+1y", k] for k in ("current", "7daysAgo", "30daysAgo"))
            out.update({"eps_next_y": cur, "eps_rev_7d": pct(cur, d7), "eps_rev_30d": pct(cur, d30)})
            rv = t.eps_revisions
            out.update({"rev_up_30d": int(rv.loc["+1y", "upLast30days"]),
                        "rev_down_30d": int(rv.loc["+1y", "downLast30days"])})
        except Exception as e:
            out["eps_error"] = str(e)[:120]
        info = t.info or {}
        out.update({"target_mean": info.get("targetMeanPrice"), "target_low": info.get("targetLowPrice"),
                    "analysts": info.get("numberOfAnalystOpinions")})
    except Exception as e:
        out["error"] = str(e)[:160]
    return out


def _foreign_col(df, label):
    """外国人の列を探す。見つからなければ、何が返ってきたかを書いて止める（原因を後で見られるように）"""
    if df is None or len(df) == 0:
        raise RuntimeError(f"{label}: 韓国取引所から空のデータ（ログインが要る等で取れていない可能性）")
    cols = [c for c in df.columns if "외국인" in str(c) or "foreign" in str(c).lower()]
    if not cols:
        raise RuntimeError(f"{label}: 外国人の列が無い。列＝{list(df.columns)}")
    return cols[0]


def collect_foreign(days=40):
    """韓国取引所：銘柄ごとの外国人の日々の買い越し額（ウォン）。取れなければ空"""
    res = {}
    try:
        from pykrx import stock
        to = date.today()
        fr = to - timedelta(days=days)
        for _, _, code in STOCKS:
            if not code:
                continue
            df = stock.get_market_trading_value_by_date(fr.strftime("%Y%m%d"), to.strftime("%Y%m%d"), code)
            col = _foreign_col(df, code)
            res[code] = {d.strftime("%Y-%m-%d"): int(v) for d, v in df[col].items()}
        df = stock.get_market_trading_value_by_date(fr.strftime("%Y%m%d"), to.strftime("%Y%m%d"), "KOSPI")
        col = _foreign_col(df, "KOSPI")
        res["KOSPI"] = {d.strftime("%Y-%m-%d"): int(v) for d, v in df[col].items()}
    except Exception as e:
        krx_err = str(e)[:160]
        # 2026-12-05：韓国取引所（pykrx）がログインを求めるようになったため、Naver証券の公開データで代わりに取る
        #   ログイン不要。値は「外国人の純買い株数 × その日の終値」の概算（ウォン）。向き（買い越し／売り越し）は正確
        try:
            res = collect_foreign_naver()
            res["_source"] = "Naver証券（株数×終値の概算）"
            res["_note"] = "韓国取引所は取れず：" + krx_err
        except Exception as e2:
            res = {"_error": krx_err + " ／ Naverも失敗：" + str(e2)[:120]}
    return res


def collect_foreign_naver(pages=20):
    """Naver証券（m.stock.naver.com）の日別の投資家売買。{code: {date: 概算ウォン}}"""
    res = {}
    for _, _, code in STOCKS:
        if not code:
            continue
        url = f"https://m.stock.naver.com/api/stock/{code}/trend?pageSize={pages}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            rows = json.loads(r.read().decode("utf-8"))
        series = {}
        for row in rows:
            q = int(str(row["foreignerPureBuyQuant"]).replace(",", "").replace("+", ""))
            px = int(str(row["closePrice"]).replace(",", ""))
            d = row["bizdate"]
            series[f"{d[:4]}-{d[4:6]}-{d[6:]}"] = q * px
        if not series:
            raise RuntimeError(f"{code}: Naverから空のデータ")
        res[code] = series
    return res


def collect_reuters(n=8):
    q = urllib.parse.quote(REUTERS_Q + " when:3d")
    url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (briefing signal log)"})
        with urllib.request.urlopen(req, timeout=20) as r:
            root = ElementTree.fromstring(r.read())
        items = []
        for it in root.iter("item"):
            items.append({"title": (it.findtext("title") or "").strip(), "link": it.findtext("link"),
                          "date": it.findtext("pubDate")})
            if len(items) >= n:
                break
        return items
    except Exception as e:
        return [{"error": str(e)[:160]}]


def collect_yahoo_news(per=3):
    """Yahoo Finance（米国版）の銘柄ニュースの見出し（保有と関連銘柄）。本文は取らない"""
    out = []
    try:
        import yfinance as yf
        for sym in [s for s, _, _ in STOCKS] + ["MU", "NVDA"]:
            try:
                k = 0
                for n in yf.Ticker(sym).news or []:
                    c = n.get("content", n)
                    url = c.get("canonicalUrl") or c.get("link") or ""
                    prov = c.get("provider")
                    out.append({"sym": sym, "title": c.get("title", ""),
                                "source": prov.get("displayName", "") if isinstance(prov, dict) else (c.get("publisher") or ""),
                                "date": str(c.get("pubDate") or c.get("providerPublishTime") or ""),
                                "link": url.get("url", "") if isinstance(url, dict) else url})
                    k += 1
                    if k >= per:
                        break
            except Exception as e:
                out.append({"sym": sym, "error": str(e)[:120]})
    except Exception as e:
        out.append({"error": str(e)[:120]})
    return out


# ---------- 計算する ----------
def merged_foreign(hist, fetched, manual):
    """取れた値（pykrx）を優先し、無い日は手入力（報道）で埋める。{code: {date: (value, source)}}"""
    out = {}
    for code in ("000660", "005930"):
        series = {}
        for rec in manual.get("foreign_flows", []):
            if rec.get("code") == code:
                series[rec["date"]] = (rec["net_krw"], rec.get("source", "手入力"))
        for d, v in (hist.get("_foreign", {}).get(code, {}) or {}).items():
            series[d] = (v, "自動の記録")
        for d, v in (fetched.get(code) or {}).items():
            series[d] = (v, fetched.get("_source", "韓国取引所"))
        out[code] = dict(sorted(series.items()))
    return out


def foreign_stats(fx):
    dates = sorted(set(fx["000660"]) | set(fx["005930"]))
    combined = []
    for d in dates:
        a, b = fx["000660"].get(d), fx["005930"].get(d)
        if a is None or b is None:
            continue
        combined.append((d, a[0] + b[0], a[0], b[0], a[1] if a[1] == b[1] else f"{a[1]}／{b[1]}"))
    streak = 0
    for _, v, *_ in reversed(combined):
        if v > 0:
            streak += 1
        else:
            break
    last5 = sum(v for _, v, *_ in combined[-5:]) if combined else None
    prev5 = sum(v for _, v, *_ in combined[-10:-5]) if len(combined) >= 10 else None
    return {"days": combined[-10:], "buy_streak": streak, "sum_5d": last5, "sum_prev_5d": prev5}


def state_s1(st):
    if st["buy_streak"] >= 3:
        return "点灯", f"外国人が{st['buy_streak']}取引日続けて韓国2社を買い越し"
    if st["buy_streak"] == 2:
        return "兆し", "外国人の買い越しが2日続いた"
    if st["sum_5d"] is not None and st["sum_5d"] > 0 and (st["sum_prev_5d"] or 0) < 0:
        return "兆し", "直近5日の外国人の売買がプラスに転じた"
    return "消灯", "外国人の買いは続いていない"


def state_s2(manual):
    rows = sorted(manual.get("dram_contract", []), key=lambda r: r["month"])
    if not rows:
        return "未発表", "DRAM契約価格の記録なし"
    r = rows[-1]
    c = r.get("change_pct")
    if c is None:
        return "未発表", f"{r['month']}：{r.get('note', '数字なし')}"
    if c > 0:
        return "点灯", f"{r['month']}のDRAM契約価格 前月比{c:+.1f}%（{r.get('source', '')}）"
    if c < 0:
        return "撤退線", f"{r['month']}のDRAM契約価格 前月比{c:+.1f}%（{r.get('source', '')}）"
    return "消灯", f"{r['month']}のDRAM契約価格 横ばい"


def state_s3(manual, today):
    recent = [r for r in manual.get("capex", [])
              if (today - date.fromisoformat(r["date"])).days <= 30]
    down = [r for r in recent if r.get("direction") == "down"]
    up = [r for r in recent if r.get("direction") == "up"]
    warn = [r for r in recent if r.get("direction") == "warn"]
    if down:
        return "撤退線", "；".join(f"{r['company']}：{r.get('note', '引き下げ')}（{r['date']}）" for r in down)
    if up and not warn:
        return "点灯", "；".join(f"{r['company']}が引き上げ（{r['date']}）" for r in up)
    if warn:
        return "注意", "；".join(f"{r['company']}：{r.get('note', '')}（{r['date']}）" for r in warn)
    return "消灯", "直近30日に大手の設備投資・AI大手の計算力契約の変更なし"


def state_s4(stocks, names=None):
    out = {}
    for sym, name in (names or [(a, b) for a, b, _ in STOCKS]):
        r = stocks.get(sym, {}).get("eps_rev_30d")
        if r is None:
            out[name] = ("不明", "業績予想が取れなかった")
        elif r <= -2:
            out[name] = ("撤退線", f"来年度EPS 30日 {r:+.1f}%")
        elif r >= 2:
            out[name] = ("支え", f"来年度EPS 30日 {r:+.1f}%")
        else:
            out[name] = ("横ばい", f"来年度EPS 30日 {r:+.1f}%")
    return out


def week_ago(hist, today_s, days=7):
    """7日前（なければそれより前で一番近い日）の記録"""
    target = (date.fromisoformat(today_s) - timedelta(days=days)).isoformat()
    keys = [k for k in hist if not k.startswith("_") and k <= target]
    return hist[max(keys)] if keys else None


def prev_record(hist, today_s):
    keys = [k for k in hist if not k.startswith("_") and k < today_s]
    return hist[max(keys)] if keys else None


# ---------- 書き出す ----------
def won(v):
    return "—" if v is None else f"{v / 1e8:+,.0f}億"


def fmtp(v):
    return "—" if v is None else f"{v:+.1f}%"


def flow_html(latest):
    s = latest["signals"]
    color = {"点灯": "#2e9e5b", "兆し": "#c9a227", "撤退線": "#d64545", "消灯": "#8a94a6", "未発表": "#8a94a6",
             "支え": "#2e9e5b", "注意": "#c9a227", "兆し（手前）": "#c9a227", "確度 中": "#2e9e5b", "転換": "#2e9e5b", "合図なし": "#8a94a6", "横ばい": "#8a94a6", "不明": "#8a94a6"}

    def pill(x):
        return f'<b style="color:{color.get(x, "#8a94a6")}">{x}</b>'
    alerts = "".join(f"<li>{a}</li>" for a in latest["alerts"]) or "<li>前日から変わった合図はなし</li>"
    rows = [
        ("S1 外国人の買い（韓国2社）", *s["S1"]),
        ("S2 DRAM契約価格（月次）", *s["S2"]),
        ("S3 大手の設備投資", *s["S3"]),
    ] + [(f"S4 業績予想の向き（{k}）", *v) for k, v in s["S4"].items()] \
      + [(f"候補 {k}", *v) for k, v in s.get("S4候補", {}).items()]
    sig_rows = "\n".join(f"<tr><td>{a}</td><td>{pill(b)}</td><td>{c}</td></tr>" for a, b, c in rows)
    fx = latest["foreign"]["days"]
    fx_rows = "\n".join(f"<tr><td>{d[5:]}</td><td>{won(a)}</td><td>{won(b)}</td><td><b>{won(t)}</b></td><td>{src}</td></tr>"
                        for d, t, a, b, src in fx) or '<tr><td colspan="5">記録なし</td></tr>'
    px_rows = []
    for name, now, wk in latest["compare"]:
        px_rows.append(f"<tr><td>{name}</td><td>{fmtp(now.get('chg_1d'))}</td><td>{fmtp(now.get('chg_5d'))}</td>"
                       f"<td>{fmtp(now.get('chg_20d'))}</td><td>{fmtp(now.get('from_52w_high'))}</td>"
                       f"<td>{fmtp(now.get('eps_rev_30d'))}{' ←1週間前 ' + fmtp(wk.get('eps_rev_30d')) if wk else ''}</td></tr>")
    yh = "".join(f'<li>{r["sym"]}：<a href="{r["link"]}">{r["title"]}</a>（{r.get("source", "")}）</li>'
                 for r in latest.get("yahoo_news", []) if r.get("title")) or "<li>取れなかった</li>"
    reu = "".join(f'<li><a href="{r["link"]}">{r["title"]}</a></li>' for r in latest["reuters"] if r.get("title")) \
        or "<li>取れなかった</li>"
    return f"""<!-- cloud:flow start -->
<p style="font-size:20px;margin-top:6px;"><b>📈 流れの表（合図の記録帳・{latest['date']}）</b> ── まとめ：{pill(latest['summary'])}</p>
<p><b>前日から変わった合図</b></p><ul>{alerts}</ul>
<table>
<tr><th>合図</th><th>状態</th><th>中身</th></tr>
{sig_rows}
</table>
<p style="margin-top:12px;"><b>外国人の売買（韓国、直近10日）</b>　連続の買い越し {latest['foreign']['buy_streak']}日／直近5日 {won(latest['foreign']['sum_5d'])}（その前の5日 {won(latest['foreign']['sum_prev_5d'])}）</p>
<table>
<tr><th>日付</th><th>SK Hynix</th><th>Samsung</th><th>合計</th><th>出どころ</th></tr>
{fx_rows}
</table>
<p style="margin-top:12px;"><b>株価と業績予想（1日・5日・20日）</b></p>
<table>
<tr><th>銘柄</th><th>1日</th><th>5日</th><th>20日</th><th>52週高値から</th><th>来年度EPS 30日</th></tr>
{''.join(px_rows)}
</table>
<p style="margin-top:12px;"><b>ロイターの見出し（直近3日）</b></p><ul>{reu}</ul>
<p style="margin-top:12px;"><b>Yahoo Finance（米国版）の銘柄ニュース</b></p><ul>{yh}</ul>
<p style="font-size:16px;color:#9aa4b2;">点灯の基準：S1＝3取引日続けて買い越し（2日・5日合計の転換は兆し）／S2＝前月比で上げ（下げは撤退線）／S3＝直近30日に1社でも引き上げ（引き下げは撤退線）／S4＝来年度EPS 30日 −2%以下で撤退線。S1〜S3の点灯が1つ＝兆し、2つ＝確度 中、3つ＝転換。外国人の売買は韓国取引所（pykrx）、取れない日は報道の値（出どころ欄）。</p>
<!-- cloud:flow end -->"""


def main():
    today = date.today()
    today_s = today.isoformat()
    hist = load(HIST, {})
    manual = load(MANUAL, {})

    stocks = {sym: collect_stock(sym) for sym, _, _ in STOCKS}
    for sym, _ in CANDIDATES:
        if sym not in stocks:
            stocks[sym] = collect_stock(sym)
    idx = {name: collect_stock(sym) for sym, name in INDICES}
    fetched = collect_foreign()
    reuters = collect_reuters()
    ynews = collect_yahoo_news()

    # 外国人の売買の系列を記録帳にためる（取れた分だけ）
    fstore = hist.setdefault("_foreign", {})
    for code, series in fetched.items():
        if code.startswith("_"):
            continue
        fstore.setdefault(code, {}).update(series)
    fx = merged_foreign(hist, fetched, manual)
    fst = foreign_stats(fx)

    signals = {"S1": state_s1(fst), "S2": state_s2(manual), "S3": state_s3(manual, today), "S4": state_s4(stocks),
               "S4候補": state_s4(stocks, [(a, b) for a, b in CANDIDATES if a not in {x for x, _, _ in STOCKS}])}
    lit = sum(1 for k in ("S1", "S2", "S3") if signals[k][0] == "点灯")
    exits = [k for k in ("S2", "S3") if signals[k][0] == "撤退線"] + \
            [f"S4({n})" for n, v in signals["S4"].items() if v[0] == "撤退線"]
    sprouts = sum(1 for k in ("S1", "S2", "S3") if signals[k][0] == "兆し")
    if exits:
        summary = "撤退線"
    elif lit:
        summary = {1: "兆し", 2: "確度 中", 3: "転換"}[lit]
    else:
        summary = "兆し（手前）" if sprouts else "合図なし"

    # 前日と比べて変わった合図
    prev = prev_record(hist, today_s)
    alerts = []
    if prev:
        ps = prev.get("signals", {})
        for k in ("S1", "S2", "S3"):
            if ps.get(k, [None])[0] != signals[k][0]:
                alerts.append(f"{k}：{ps.get(k, ['—'])[0]} → {signals[k][0]}（{signals[k][1]}）")
        for key in ("S4", "S4候補"):
            for n, v in signals[key].items():
                pv = ps.get(key, {}).get(n, [None])[0]
                if pv != v[0]:
                    alerts.append(f"{key} {n}：{pv or '—'} → {v[0]}（{v[1]}）")
        if prev.get("summary") != summary:
            alerts.append(f"まとめ：{prev.get('summary', '—')} → {summary}")

    # 急変（波が一気に変わる時。12/3 拓造さん「波の流れは時間で一気に変化する」）
    #   保有・候補とも：1日で±7%以上／5日で±15%以上の値動き、利益予想が7日で−1%以下
    #   5日の動き・EPSの下げは、前日に基準を超えていなかった時だけ知らせる（同じ知らせを毎日くり返さない）
    pst = (prev or {}).get("stocks", {})
    for sym, st in stocks.items():
        nm = next((n for a, n, _ in STOCKS if a == sym), None) or next((n for a, n in CANDIDATES if a == sym), sym)
        d1, d5, e7 = st.get("chg_1d"), st.get("chg_5d"), st.get("eps_rev_7d")
        p5, pe7 = pst.get(sym, {}).get("chg_5d"), pst.get(sym, {}).get("eps_rev_7d")
        if d1 is not None and abs(d1) >= 7:
            alerts.append(f"急変 {nm}：1日で{d1:+.1f}%")
        elif d5 is not None and abs(d5) >= 15 and not (p5 is not None and abs(p5) >= 15):
            alerts.append(f"急変 {nm}：5日で{d5:+.1f}%")
        if e7 is not None and e7 <= -1 and not (pe7 is not None and pe7 <= -1):
            alerts.append(f"急変 {nm}：来年度EPSが7日で{e7:+.1f}%（下げ始め）")
    for name, st in idx.items():
        d1 = st.get("chg_1d")
        if d1 is not None and abs(d1) >= 3:
            alerts.append(f"急変 {name}：1日で{d1:+.1f}%")

    record = {"date": today_s, "stocks": stocks, "indices": idx, "signals": signals, "summary": summary,
              "foreign_error": fetched.get("_error")}
    hist[today_s] = record
    save(HIST, hist)

    wk = week_ago(hist, today_s)
    compare = [(name, stocks.get(sym, {}), (wk or {}).get("stocks", {}).get(sym)) for sym, name, _ in STOCKS] + \
              [(name, stocks.get(sym, {}), (wk or {}).get("stocks", {}).get(sym)) for sym, name in CANDIDATES
               if sym not in {x for x, _, _ in STOCKS}] + \
              [(name, idx.get(name, {}), (wk or {}).get("indices", {}).get(name)) for _, name in INDICES]
    latest = {"date": today_s, "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
              "summary": summary, "signals": signals, "alerts": alerts, "exits": exits,
              "foreign": fst, "compare": compare, "reuters": reuters, "yahoo_news": ynews,
              "foreign_error": fetched.get("_error")}
    save(LATEST, latest)
    with open(FLOW, "w", encoding="utf-8") as f:
        f.write(flow_html(latest))
    print(f"記録した：{today_s}　まとめ＝{summary}　変わった合図＝{len(alerts)}件")
    for a in alerts:
        print("  ", a)
    if fetched.get("_error"):
        print("  外国人の売買は韓国取引所から取れなかった：", fetched["_error"])


if __name__ == "__main__":
    main()
