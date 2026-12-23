# -*- coding: utf-8 -*-
"""
合図の記録帳（signals/）を毎朝1回ふやし、「前日・1週間前と比べてどう変わったか」を計算する。

  拓造さん 2026-12-01：「前日と比較して、一週間前と比較して、外国人の買いが先週と比べてどうだったか、
  をまずデータ入力できていない。だから推論の精度が低い」→ それを直すための仕組み。

ためるもの（毎朝）
  - 株価：SK Hynix(000660)・Samsung(005930)・テラダイン(TER)・KOSPI・SOX の終値と 1日/5日/20日の騰落、52週の高値・安値からの距離
  - 業績予想・目標株価：2026-12-21 に自動取得をやめた（Yahoo の規約）。拓造さんの画面を見た会話の Claude が、結論だけを
    signals/manual.json の consensus_checks に足す：{"sym","date","eps":"支え/横ばい/撤退線/不明","target_dir":"上向き/横ばい/下向き","source"}
    **画面の数字は公開の場所に書かない**（憲法 第5条）。10日より古い確認は「未確認」になる
  - 外国人の売買（韓国）：銘柄ごとの日々の買い越し額（pykrx＝韓国取引所のデータ）。取れない日は
    signals/manual.json に報道の値を手で入れる（出どころを必ず書く）
  - DRAM契約価格（月1回）・大手の設備投資の変更：signals/manual.json に手で入れる
  - ロイター・CNBC の見出し：**2026-12-21 に止めた**（拓造さん「はい、止めて」）。Googleニュースの RSS は「個人のフィードリーダーで読むためだけ」の決まりで、
    自動の取得はその外になるため（憲法 第5条）。collect_reuters は残してあるが呼ばない。latest.json の reuters・cnbc は空のリスト
  - Yahoo Finance の銘柄ニュースの見出し：2026-12-21 に外した（Yahoo の規約）。代わりは下の「材料」
  - 材料（latest.json の materials、直近3日）：SECの8-K（MU・NVDA・ANT）、OpenAI・Anthropic の公式発表の見出し

合図（点灯の基準はここで決める。変えたら cloud-memory.md にも書く）
  S1 外国人の買い（韓国2社の合計）  点灯＝3取引日続けて買い越し／兆し＝2日続けて、または直近5日の合計がプラスに転じた
  S2 DRAM契約価格（月次）            点灯＝前月より上げ／撤退線＝前月より下げ
  S3 大手の設備投資・AI大手の計算力契約  点灯＝直近30日に1社でも引き上げ／撤退線＝需要を理由に引き下げ、またはOpenAI・Anthropicが計算力の契約を減らす・見直す・延期する／注意＝売上の未達など手前の材料（direction=warn）
  S4 業績予想の向き（来年度EPS・30日）支え＝+2%以上／撤退線＝−2%以下（銘柄ごと）
  急変（alertsに入る）：1日±7%・5日±15%（銘柄）、1日±3%（指数）、来年度EPSが7日で−1%以下
  まとめ：S1〜S3の点灯が 1つ＝兆し、2つ＝確度 中、3つ＝転換（点灯が無く「兆し」だけなら「兆し（手前）」）

棚卸の形（2026-12-07 拓造さん「攻めの古河電工、安定の東京エレクトロンと保有のSKハイニックス・サムスン電子、
  ねらい目の村田製作所などを中心に」「サムスン電子はないに等しい」→ OK）
  - 一番上は「🔄 作戦の地図」：役割ごとの4銘柄（tools/cloud-briefing.json の roles）を同じ列で並べる
    （株価の動き・来年度EPS 30日/7日・目標の中央値までの上げ幅・期待値（ev_ranking）と1週間前・撤退線まで・効く合図）
  - サムスン電子は地図の下に1行だけ（small）。撤退線は見張り続ける
  - 合図は「どの銘柄に効くか」を付けて並べる。外国人の売買は1行にまとめ、10日の表は「参考」に畳む
  - 「🔁 入れ替え候補」：ev_ranking の上位から、地図に無い銘柄を3つ。ねらい目より期待値が5点以上高ければ印を付ける
  - SECの届け出・公式発表の見出しは「参考」に畳む

出力
  signals/history.json  … 日付ごとの記録（同じ日に2回動かしたら上書き）
  signals/latest.json   … 今日の計算結果・合図の状態・前日から変わった合図（alerts）
  signals/flow.html     … ブリーフィングに入れる「流れの表」（apply-cloud-briefing.py が差し込む）

実行（PC・毎朝、ブリーフィングを作る前）：
  python tools/signal-log.py
必要：pip install yfinance pykrx
"""
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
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
    ("8035.T", "東京エレクトロン", None),
    ("6981.T", "村田製作所", None),  # 12/18 7株
]
# 役割（棚卸の「作戦の地図」）。正本は tools/cloud-briefing.json の roles / small。無い時はこの既定
DEFAULT_ROLES = [  # [記号, 表示名, 役割, 状態, 効く合図]
    ["5801.T", "古河電工", "攻め", "12/10に買う予定", ["S3", "S4"]],
    ["8035.T", "東京エレクトロン", "安定", "12/8に買う予定", ["S3", "S4"]],
    ["000660.KS", "SK Hynix", "保有", "1株・持ち続ける", ["S1", "S2", "S4"]],
    ["6981.T", "村田製作所", "ねらい目", "次の資金の候補", ["S3", "S4"]],
]
DEFAULT_SMALL = []  # 2026-12-14 Samsung 005930 1株を売却（trade-log #12）
CHECK_DAYS = 10  # 画面で確かめた業績予想の向きを使える日数（毎週日曜＋遅れ3日）
SWAP_N, SWAP_MARGIN = 3, 5   # 入れ替え候補の数／ねらい目より何点高ければ印を付けるか
INDICES = [("^N225", "日経平均"), ("^KS11", "KOSPI"), ("^SOX", "SOX"), ("^GSPC", "S&P500")]
REUTERS_Q = ('site:reuters.com ("SK Hynix" OR "Tokyo Electron" OR "Furukawa Electric" OR "Murata" '
             'OR "memory chip" OR "data center" OR "chip stocks")')


def load_roles():
    try:
        with open(os.path.join(ROOT, "tools", "cloud-briefing.json"), encoding="utf-8") as f:
            c = json.load(f)
        return c.get("roles") or DEFAULT_ROLES, (c["small"] if "small" in c else DEFAULT_SMALL)
    except (OSError, ValueError):
        return DEFAULT_ROLES, DEFAULT_SMALL


ROLES, SMALL = load_roles()
CANDIDATES = [(r[0], r[1]) for r in ROLES if r[0] not in {x for x, _, _ in STOCKS}]  # ねらい目など（撤退線のまとめには入れない）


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


# ---------- 取引日の数え方（2026-12-24：Yahoo の日足に 12/22 の行が無く、2日分を「1日」と計算した誤りの直し） ----------
# 平日の休場日（2026年11月〜2027年）。Claude がまとめた物で、韓国の2027年は取引所の発表では未確認。
# 表に無い休場日があると「抜け」と見なして変化を出さない（間違った数字を出すより安全な側）。2028年の分は年末に足す
CLOSED = {
    "US": "2026-11-26 2026-12-25 2027-01-01 2027-01-18 2027-02-15 2027-03-26 2027-05-31 2027-06-18 2027-07-05 "
          "2027-09-06 2027-11-25 2027-12-24",
    "JP": "2026-11-03 2026-11-23 2026-12-31 2027-01-01 2027-01-11 2027-02-11 2027-02-23 2027-03-22 2027-04-29 "
          "2027-05-03 2027-05-04 2027-05-05 2027-07-19 2027-08-11 2027-09-20 2027-09-23 2027-10-11 2027-11-03 "
          "2027-11-23 2027-12-31",
    "KR": "2026-12-25 2026-12-31 2027-01-01 2027-02-08 2027-02-09 2027-03-01 2027-05-05 2027-05-13 2027-08-16 "
          "2027-09-14 2027-09-15 2027-09-16 2027-10-04 2027-10-11 2027-12-27 2027-12-31",
}
CLOSED = {k: set(v.split()) for k, v in CLOSED.items()}


def market_of(sym):
    if sym.endswith(".T") or sym == "^N225":
        return "JP"
    if sym.endswith((".KS", ".KQ")) or sym == "^KS11":
        return "KR"
    return "US"


def trading_day_back(d, n, market):
    """d から n 取引日前の日付（土日と休場日を飛ばす）"""
    while n > 0:
        d -= timedelta(days=1)
        if d.weekday() < 5 and d.isoformat() not in CLOSED[market]:
            n -= 1
    return d


def changes(closes, market):
    """closes＝{日付: 終値}。n取引日前の「日付」の行と比べる。その行が無ければ None（隣の日で代用しない）"""
    last = max(closes)
    out, gaps = {}, []
    for n in (1, 5, 20):
        base = trading_day_back(last, n, market)
        out[f"chg_{n}d"] = pct(closes[last], closes.get(base))
        if base not in closes and base > min(closes):
            gaps.append(base.isoformat())
    if gaps:
        out["gap_days"] = gaps
    return out


# ---------- 集める ----------
def price_block(t, sym):
    h = t.history(period="1y")["Close"].dropna()
    if len(h) < 2:
        return {}
    # 2026-12-08：Yahooの日次の履歴は韓国・日本株で前の営業日の行が抜けることがある（12/8朝に12/4の値のまま）。
    # .info の終値（regularMarketPrice・regularMarketTime）の方が新しい日付なら、その行を足す。
    try:
        import pandas as pd
        info = t.info or {}
        p, ts = info.get("regularMarketPrice"), info.get("regularMarketTime")
        if p and ts:
            d = pd.Timestamp(ts, unit="s", tz="UTC").tz_convert(h.index.tz).normalize()
            if d.date() > h.index[-1].date():
                h = pd.concat([h, pd.Series([float(p)], index=[d])])
    except Exception:
        pass
    c = float(h.iloc[-1])

    return {
        "date": h.index[-1].strftime("%Y-%m-%d"), "close": round(c, 2),
        **changes({i.date(): float(v) for i, v in h.items()}, market_of(sym)),
        "from_52w_high": pct(c, float(h.max())), "from_52w_low": pct(c, float(h.min())),
    }


def collect_stock(sym):
    out = {}
    try:
        import yfinance as yf
        t = yf.Ticker(sym)
        out.update(price_block(t, sym))
        # 予想EPS・目標株価は 2026-12-21 から自動で取らない（拓造さん「はい、切り替えて」）。S4 は state_s4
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


CNBC_Q = "site:cnbc.com (semiconductor OR chip OR Micron OR Nvidia OR OpenAI OR Anthropic OR \"S&P 500\")"


def collect_reuters(n=8, query=None):
    # 12/19：CNBCはクラウドから直接読むと断られる（Access Denied）ので、Reutersと同じく見出しと日時をここで取る
    q = urllib.parse.quote((query or REUTERS_Q) + " when:3d")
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


# ---------- 材料集め（2026-12-21、pc-todo 13番）----------
# 規約で許された所だけ（憲法 第5条）。見出し・日付・リンクだけをためる。本文は写さない
#   SEC EDGAR（data.sec.gov の公開API）／OpenAI の公式RSS／Anthropic の公式ニュース（robots.txt が全て許可）
#   入れなかったもの：Googleニュースの RSS（個人のフィードリーダー以外の利用を禁止）、yfinance の目標株価（Yahooが自動取得を禁止）
UA = "briefing-material-log/1.0 (personal use)"
SEC_CIK = {"MU": 723125, "NVDA": 1045810, "ANT": 2130357}


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def collect_sec(days=3):
    """SECの8-K（直近days日に提出された分）。itemsは届け出の項目番号（2.02＝決算 など）"""
    since = (date.today() - timedelta(days=days)).isoformat()
    out = []
    for sym, cik in SEC_CIK.items():
        try:
            d = json.loads(_get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
            if sym not in d.get("tickers", []):
                raise RuntimeError(f"CIK {cik} は {d.get('name')}（{d.get('tickers')}）で {sym} ではない")
            f = d["filings"]["recent"]
            for i, form in enumerate(f["form"]):
                if form.startswith("8-K") and f["filingDate"][i] >= since:
                    acc = f["accessionNumber"][i].replace("-", "")
                    out.append({"sym": sym, "form": form, "date": f["filingDate"][i], "items": f["items"][i],
                                "link": f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{f['primaryDocument'][i]}"})
        except Exception as e:
            out.append({"sym": sym, "error": str(e)[:160]})
    return out


def collect_openai(days=3):
    since = date.today() - timedelta(days=days)
    try:
        items = list(ElementTree.fromstring(_get("https://openai.com/news/rss.xml")).iter("item"))
        if not items:
            raise RuntimeError("RSSに記事が無い（形が変わった可能性）")
        out = []
        for it in items:
            d = parsedate_to_datetime(it.findtext("pubDate")).date()
            if d >= since:
                out.append({"title": (it.findtext("title") or "").strip(), "date": d.isoformat(),
                            "link": it.findtext("link")})
        return out
    except Exception as e:
        return [{"error": str(e)[:160]}]


def collect_anthropic(days=3):
    since = date.today() - timedelta(days=days)
    try:
        page = re.sub(r"(?s)<(script|style)\b.*?</\1>", "", _get("https://www.anthropic.com/news"))
        rows = re.findall(r'(?s)aria-label="([^"]+) details">.{0,200}?<div[^>]*>([A-Z][a-z]{2} \d{1,2}, \d{4})</div>'
                          r'.{0,600}?href="([^"]+)"[^>]*><h3', page)
        if not rows:
            raise RuntimeError("一覧を読み取れない（ページの形が変わった可能性）")
        out = []
        for title, d, link in rows:
            d = datetime.strptime(d, "%b %d, %Y").date()
            if d >= since:
                out.append({"title": html.unescape(title), "date": d.isoformat(),
                            "link": urllib.parse.urljoin("https://www.anthropic.com", link)})
        return out
    except Exception as e:
        return [{"error": str(e)[:160]}]


def collect_sec_screen():
    """SEC の決算の実績で絞った米国株の候補（tools/sec-screen.py、2026-12-21）。取れない日は前の記録を使い、そう書く"""
    import runpy
    path = os.path.join(SIG, "sec_screen.json")
    try:
        return runpy.run_path(os.path.join(ROOT, "tools", "sec-screen.py"))["update"](path)
    except Exception as e:
        return dict(load(path, {"date": None, "rows": []}), new=[], gone=[], error=str(e)[:160])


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


def state_s4(manual, today, names):
    """拓造さんの画面で確かめた結論（manual.json の consensus_checks）だけを使う。数字は公開の場所に書かない。
    10日より古い・無いは「未確認」＝撤退線を見張れていない、と正直に出す"""
    out = {}
    for sym, name in names:
        rows = sorted((r for r in manual.get("consensus_checks", []) if r.get("sym") == sym), key=lambda r: r["date"])
        if not rows:
            out[name] = ("未確認", "画面をまだもらっていない")
            continue
        r = rows[-1]
        info = f"{r['date']} に確認（{r.get('source', '画面')}）" + (f"・目標の平均は{r['target_dir']}" if r.get("target_dir") else "")
        if (today - date.fromisoformat(r["date"])).days > CHECK_DAYS or r.get("eps") not in ("支え", "横ばい", "撤退線"):
            out[name] = ("未確認", "業績予想は未確認。前の記録は " + info)
        else:
            out[name] = (r["eps"], info)
    return out


def load_ranking():
    """ev_ranking.json（全業種の期待値ランキング）を期待値の順に。{generated_at, rows:[{symbol,name,ev,eps_rev_30d,rank}]}"""
    try:
        with open(os.path.join(ROOT, "ev_ranking.json"), encoding="utf-8-sig") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {"generated_at": None, "rows": []}
    rows = [r for r in d.get("top", []) + d.get("others", []) if r.get("ev") is not None]
    rows.sort(key=lambda r: -r["ev"])
    out = []
    for i, r in enumerate(rows, 1):
        out.append({"symbol": r.get("symbol"), "name": (r.get("name") or "").strip(), "ev": round(r["ev"], 1),
                    "eps_rev_30d": r.get("eps_rev_30d"), "rank": i})
    return {"generated_at": d.get("generated_at"), "rows": out}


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


def money(sym, v):
    if v is None:
        return "—"
    if sym.endswith(".KS"):
        return f"₩{v:,.0f}"
    if sym.endswith(".T"):
        return f"¥{v:,.0f}"
    return f"${v:,.2f}"


def tick(sym):  # 12/19 拓造さん「企業名の横にはティッカーを必ず入れる」
    return (sym or "").split(".")[0]


def jp_candidates_html():
    """日本株の候補の表（signals/jp_candidates.json、2026-12-22）。Claude が決算ごとに手で書き直す。無ければ何も出さない"""
    d = load(os.path.join(SIG, "jp_candidates.json"), {})
    if not d.get("rows"):
        return ""
    e = html.escape
    rows = "".join(f'<tr><td>{e(r["name"])} {r["code"]}<br><span style="font-size:16px">{e(r["business"])}</span></td>'
                   f'<td>{r["rev_yoy"]:+g}%<br><span style="font-size:16px">{e(r["period"])}</span></td>'
                   f'<td>{r["op_yoy"]:+g}%<br><span style="font-size:16px">利益率 {r["margin"][0]:.0f}→{r["margin"][1]:.0f}%</span></td>'
                   f'<td>👍 {e(r["next"])}<br>⚠ {e(r["weak"])}</td></tr>' for r in d["rows"])
    return f"""<p style="font-size:20px;margin-top:14px;"><b>🔎 日本株の候補（上がりそうな幅の大きい順）</b></p>
<table>
<tr><th>会社</th><th>売上（前年比）</th><th>営業利益（前年比）</th><th>来期の材料と弱点</th></tr>
{rows}
</table>
<p style="font-size:16px;color:#9aa4b2;">{e(d["date"])} に会社の決算資料で確認。並びは 12/19 の集計の上昇余地の順。買いの推しではなく、調べる順番。毎日は変わらず、次の決算（1月末〜2月）で書き直す。</p>
"""


def flow_html(latest):
    s = latest["signals"]
    color = {"点灯": "#2e9e5b", "兆し": "#c9a227", "撤退線": "#d64545", "消灯": "#8a94a6", "未発表": "#8a94a6",
             "未確認": "#c9a227", "支え": "#2e9e5b", "注意": "#c9a227", "兆し（手前）": "#c9a227", "確度 中": "#2e9e5b", "転換": "#2e9e5b", "合図なし": "#8a94a6", "横ばい": "#8a94a6", "不明": "#8a94a6"}

    def pill(x):
        return f'<b style="color:{color.get(x, "#8a94a6")}">{x}</b>'

    def sig_state(k, name):
        if k == "S4":
            v = s["S4"].get(name) or s.get("S4候補", {}).get(name)
            return f"S4 {pill(v[0])}" if v else "S4 —"
        return f"{k} {pill(s[k][0])}"

    alerts = "".join(f"<li>{a}</li>" for a in latest["alerts"]) or "<li>前日から変わった合図はなし</li>"

    def map_row(r):  # スマホで読めるように、1銘柄＝1枚のカード
        ev = "—" if r["ev"] is None else f'{r["ev"]:+.0f}（{r["rank"]}位）'
        if r.get("ev_wk") is not None and r["ev"] is not None:
            ev += f'・1週間前 {r["ev_wk"]:+.0f}'
        s4 = s["S4"].get(r["name"]) or s.get("S4候補", {}).get(r["name"]) or ("未確認", "")
        sigs = "／".join(sig_state(k, r["name"]) for k in r["sigs"])
        return (f'<div style="border:1px solid #30363d;border-radius:8px;padding:10px 12px;margin:8px 0;">'
                f'<div style="font-size:20px;"><b>{r["role"]}｜{r["name"]} {tick(r["sym"])}</b></div>'
                f'<div style="font-size:16px;color:#9aa4b2;">{r["status"]}</div>'
                f'<div>株価 <b>{money(r["sym"], r["close"])}</b>（1日 {fmtp(r["d1"])}／5日 {fmtp(r["d5"])}／20日 {fmtp(r["d20"])}）</div>'
                f'<div>業績予想の向き（画面で確認） <b>{pill(s4[0])}</b><br><span style="font-size:16px">{s4[1]}</span></div>'
                f'<div>期待値 <b>{ev}</b>（{(latest.get("ranking_at") or "—")[:10]} の集計。更新は止めた）</div>'
                f'<div>効く合図：{sigs}</div></div>')
    map_rows = "\n".join(map_row(r) for r in latest["map"])
    small = "".join(
        f'<p style="font-size:16px;margin:6px 0 0;">{r["role"]}：<b>{r["name"]} {tick(r["sym"])}</b> {money(r["sym"], r["close"])}'
        f'（1日 {fmtp(r["d1"])}）　{r["status"]}</p>'
        for r in latest.get("small", []))

    who = latest.get("sig_targets", {})
    rows = [("S1 外国人の買い（韓国）", *s["S1"]), ("S2 DRAM契約価格（月次）", *s["S2"]), ("S3 大手の設備投資・AI大手の契約", *s["S3"])]
    sig_rows = "\n".join(f"<li><b>{a}</b>：{pill(b)}（効く：{'・'.join(who.get(a[:2], [])) or '—'}）<br>"
                         f'<span style="font-size:16px">{c}</span></li>' for a, b, c in rows)
    f = latest["foreign"]
    idx_line = "／".join(f"{n} {fmtp(v.get('chg_1d'))}（5日 {fmtp(v.get('chg_5d'))}）" for n, v in latest.get("indices", {}).items())

    sw = latest.get("swap", [])
    sw_rows = "\n".join(
        f'<tr><td>{r["rank"]}位 {r["name"]}（{r["symbol"]}）{" 🆕" if r.get("new") else ""}</td><td>{r["ev"]:+.0f}</td>'
        f'<td>{fmtp(r.get("eps_rev_30d"))}</td><td>{"<b>+{:.0f}点 ← ねらい目の見直しを</b>".format(r["vs_nerai"]) if r.get("vs_nerai") is not None and r["vs_nerai"] >= SWAP_MARGIN else ("{:+.0f}点".format(r["vs_nerai"]) if r.get("vs_nerai") is not None else "—")}</td></tr>'
        for r in sw) or '<tr><td colspan="4">ランキングが読めなかった</td></tr>'

    fx = f["days"]
    fx_rows = "\n".join(f"<tr><td>{d[5:]}</td><td>{won(a)}</td><td>{won(b)}</td><td><b>{won(t)}</b></td><td>{src}</td></tr>"
                        for d, t, a, b, src in fx) or '<tr><td colspan="5">記録なし</td></tr>'
    cd = latest.get("sec_screen") or {}
    newc = set(cd.get("new", []))
    pick = [r for r in cd.get("rows", []) if r["ticker"] in newc][:5] + \
           [r for r in cd.get("rows", []) if r["ticker"] not in newc and not r["acquired"]][:5]
    cd_rows = "".join(f'<tr><td>{"🆕 " if r["ticker"] in newc else ""}{html.escape(r["name"])} {r["ticker"]}{" ⚠買収" if r["acquired"] else ""}<br>'
                      f'<span style="font-size:16px">{html.escape(r["industry"])}</span></td><td>{r["quarter_end"]}</td>'
                      f'<td>{r["rev_yoy"]:+.0f}%（前 {r["rev_yoy_prev"]:+.0f}%）</td><td>{r["op_margin_prev"]:.0f}→{r["op_margin"]:.0f}%</td></tr>'
                      for r in pick) or '<tr><td colspan="4">取れなかった</td></tr>'
    cd_note = f'{cd.get("date") or "—"} の記録。比べた {cd.get("checked", "—")}社 → 残った {len(cd.get("rows", []))}社' + \
              ("。今日は取れなかったので前の記録" if cd.get("error") else "")
    mt = latest.get("materials", {})
    yh = "".join(f'<li>{r["date"]} {r["sym"]}：<a href="{r["link"]}">SECの届け出 {r["form"]}（項目 {r["items"]}）</a></li>'
                 for r in mt.get("sec_8k", []) if r.get("link"))
    yh += "".join(f'<li>{r["date"]} {who}：<a href="{r["link"]}">{html.escape(r["title"])}</a></li>'
                  for k, who in (("openai", "OpenAI"), ("anthropic", "Anthropic")) for r in mt.get(k, []) if r.get("title"))
    yh = yh or "<li>直近3日の新しい届け出・発表は無い</li>"
    reu = "".join(f'<li><a href="{r["link"]}">{r["title"]}</a></li>' for r in latest["reuters"] if r.get("title")) \
        or "<li>止めた（2026-12-21、Googleニュースの規約のため）</li>"
    return f"""<!-- cloud:flow start -->
<p style="font-size:20px;margin-top:6px;"><b>🔄 作戦の地図（{latest['date']}）</b> ── 合図のまとめ：{pill(latest['summary'])}</p>
<p><b>前日から変わったこと</b></p><ul>{alerts}</ul>
{map_rows}
{small}
<p style="font-size:16px;color:#9aa4b2;">期待値＝全業種ランキング（ev_ranking {latest.get('ranking_at') or '—'}）の点。自動更新は 2026-12-21 に止めた。撤退線＝来年度EPSの30日の変化が−2%以下で、拓造さんの画面で確かめる。10日より古い確認は「未確認」にする。</p>
<p style="font-size:20px;margin-top:14px;"><b>📈 合図（どの銘柄に効くか）</b></p>
<ul>{sig_rows}</ul>
<p>外国人の売買（韓国2社）：連続の買い越し <b>{f['buy_streak']}日</b>／直近5日 <b>{won(f['sum_5d'])}</b>（その前の5日 {won(f['sum_prev_5d'])}）</p>
<p>指数：{idx_line}</p>
<p style="font-size:20px;margin-top:14px;"><b>🔁 入れ替え候補（{(latest.get('ranking_at') or '—')[:10]} のランキング。更新は止めた）</b></p>
<table>
<tr><th>銘柄</th><th>期待値</th><th>EPS 30日</th><th>ねらい目との差</th></tr>
{sw_rows}
</table>
<p style="font-size:16px;color:#9aa4b2;">🆕＝1週間前の候補に無かった銘柄。ねらい目より{SWAP_MARGIN}点以上高い時は、ねらい目の入れ替えを考える（第7条：順位を先に出してから決める）。</p>
<p style="font-size:20px;margin-top:14px;"><b>🔎 米国株の新しい候補（決算の実績だけで絞った）</b></p>
<table>
<tr><th>会社</th><th>決算の締め日</th><th>売上（前年比）</th><th>営業利益率</th></tr>
{cd_rows}
</table>
<p style="font-size:16px;color:#9aa4b2;">{cd_note}。出典：SEC の公式データ。買いの推しではなく、調べる順番。株価が割高かは見ていない。⚠買収＝買収で大きくなった疑い。</p>
{jp_candidates_html()}<details style="margin-top:12px;"><summary><b>参考（外国人の売買10日・ニュースの見出し・合図の基準）</b></summary>
<table>
<tr><th>日付</th><th>SK Hynix</th><th>Samsung</th><th>合計</th><th>出どころ</th></tr>
{fx_rows}
</table>
<p style="margin-top:12px;"><b>ロイターの見出し（直近3日）</b></p><ul>{reu}</ul>
<p style="margin-top:12px;"><b>会社の届け出・公式発表（SEC・OpenAI・Anthropic、直近3日）</b></p><ul>{yh}</ul>
<p style="font-size:16px;color:#9aa4b2;">点灯の基準：S1＝3取引日続けて買い越し（2日・5日合計の転換は兆し）／S2＝前月比で上げ（下げは撤退線）／S3＝直近30日に1社でも引き上げ（引き下げ・AI大手の契約の縮小は撤退線、売上未達などは注意）／S4＝来年度EPS 30日 −2%以下で撤退線。S1〜S3の点灯が1つ＝兆し、2つ＝確度 中、3つ＝転換。</p>
</details>
<!-- cloud:flow end -->"""


def main():
    today = date.today()
    today_s = today.isoformat()
    hist = load(HIST, {})
    manual = load(MANUAL, {})

    stocks = {sym: collect_stock(sym) for sym, _, _ in STOCKS}
    for sym, *_ in ROLES + SMALL:
        if sym not in stocks:
            stocks[sym] = collect_stock(sym)
    ranking = load_ranking()
    idx = {name: collect_stock(sym) for sym, name in INDICES}
    fetched = collect_foreign()
    # 2026-12-21 拓造さん「はい、止めて」：Googleニュースの RSS の自動取得は規約の外なので呼ばない
    reuters = []
    cnbc = []
    cand = collect_sec_screen()
    materials = {"sec_8k": collect_sec(), "openai": collect_openai(), "anthropic": collect_anthropic()}

    # 外国人の売買の系列を記録帳にためる（取れた分だけ）
    fstore = hist.setdefault("_foreign", {})
    for code, series in fetched.items():
        if code.startswith("_"):
            continue
        fstore.setdefault(code, {}).update(series)
    fx = merged_foreign(hist, fetched, manual)
    fst = foreign_stats(fx)

    signals = {"S1": state_s1(fst), "S2": state_s2(manual), "S3": state_s3(manual, today), "S4": state_s4(manual, today, [(a, b) for a, b, _ in STOCKS]),
               "S4候補": state_s4(manual, today, CANDIDATES)}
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
                if pv is not None and pv != v[0]:  # 新しく見張りに入った銘柄は知らせない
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

    # 株価の行の抜け（比べる日の終値が無い → その変化は「—」。急変の判定もしていない）
    gaps = {}
    names = {a: n for a, n in CANDIDATES} | {a: n for a, n, _ in STOCKS}
    for nm, st in [(names.get(k, k), v) for k, v in stocks.items()] + list(idx.items()):
        for d in st.get("gap_days", []):
            gaps.setdefault(d, []).append(nm)
    for d, who in sorted(gaps.items()):
        alerts.append(f"株価の抜け：{d[5:]} の終値が無い（{'・'.join(who)}）→ その日と比べる変化は「—」にした。急変の判定もしていない")

    if cand.get("new"):
        alerts.append("決算で新しく条件に入った米国株：" + "・".join(cand["new"][:8]) + (f" ほか{len(cand['new']) - 8}社" if len(cand["new"]) > 8 else ""))

    # 作戦の地図・入れ替え候補（12/7）
    by_sym = {r["symbol"]: r for r in ranking["rows"]}
    wk0 = week_ago(hist, today_s)

    def map_entry(r):
        sym, name, role, status, sigs = r[:5]
        st = stocks.get(sym, {})
        rk = by_sym.get(sym, {})
        med = st.get("target_median") or st.get("target_mean")
        return {"sym": sym, "name": name, "role": role, "status": status, "sigs": sigs,
                "close": st.get("close"), "d1": st.get("chg_1d"), "d5": st.get("chg_5d"), "d20": st.get("chg_20d"),
                "eps30": st.get("eps_rev_30d"), "eps7": st.get("eps_rev_7d"),
                "to_median": pct(med, st.get("close")) if med and st.get("close") else None,
                "target": med,
                "ev": rk.get("ev"), "rank": rk.get("rank"),
                "ev_wk": (wk0 or {}).get("ev", {}).get(sym)}
    smap = [map_entry(r) for r in ROLES]
    ssmall = [map_entry(r) for r in SMALL]
    held = {r[0] for r in ROLES + SMALL}
    nerai = [m["ev"] for m in smap if m["role"] == "ねらい目" and m["ev"] is not None]
    prev_swap = set((wk0 or {}).get("swap", []))
    swap = []
    for r in ranking["rows"]:
        if r["symbol"] in held:
            continue
        swap.append(dict(r, new=bool(prev_swap) and r["symbol"] not in prev_swap,
                         vs_nerai=round(r["ev"] - max(nerai), 1) if nerai else None))
        if len(swap) >= SWAP_N:
            break
    y_swap = (prev or {}).get("swap")
    if y_swap and {r["symbol"] for r in swap} != set(y_swap):
        alerts.append("入れ替え候補の顔ぶれが変わった：" + "・".join(r["name"] for r in swap))
    flag = next((r for r in swap if r.get("vs_nerai") is not None and r["vs_nerai"] >= SWAP_MARGIN), None)
    if flag and (prev or {}).get("swap_flag") != flag["symbol"]:  # 同じ知らせを毎日くり返さない
        alerts.append(f"入れ替え候補 {flag['name']} がねらい目より{flag['vs_nerai']:+.0f}点（ねらい目の見直しを）")
    targets = {}
    for r in ROLES + SMALL:
        for k in r[4]:
            targets.setdefault(k, []).append(r[1])

    record = {"date": today_s, "stocks": stocks, "indices": idx, "signals": signals, "summary": summary,
              "foreign_error": fetched.get("_error"),
              "ev": {m["sym"]: m["ev"] for m in smap + ssmall if m["ev"] is not None},
              "swap": [r["symbol"] for r in swap], "swap_flag": flag["symbol"] if flag else None}
    hist[today_s] = record
    save(HIST, hist)

    wk = week_ago(hist, today_s)
    compare = [(r[1], stocks.get(r[0], {}), (wk or {}).get("stocks", {}).get(r[0])) for r in ROLES + SMALL] + \
              [(name, idx.get(name, {}), (wk or {}).get("indices", {}).get(name)) for _, name in INDICES]
    latest = {"date": today_s, "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
              "summary": summary, "signals": signals, "alerts": alerts, "exits": exits,
              "foreign": fst, "compare": compare, "reuters": reuters, "cnbc": cnbc,
              "materials": materials, "sec_screen": cand,
              "map": smap, "small": ssmall, "swap": swap, "sig_targets": targets, "indices": idx,
              "ranking_at": ranking["generated_at"],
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
