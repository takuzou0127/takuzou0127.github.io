# -*- coding: utf-8 -*-
"""
米国株の新しい候補を、SEC に出された決算の実績だけで絞る（2026-12-21 拓造さん「平日でも構わないよ」→ 毎朝動かす）

アナリスト予想・株価は使わない。**買いの推しではなく、調べる順番**。割高かどうかは分からない。
データ：SEC の公式 API（data.sec.gov の frames）。自動の取得は1秒10回まで認められ、公開の情報なので数字をためてよい
条件（全部満たす。数字は Claude の目安）
  1. 前年の同じ四半期の売上が 10億ドル超
  2. 売上が前年より 20% 超の増加（一番新しい四半期と、その前に数字がある四半期の両方）
  3. 営業利益が前年は黒字で、売上より大きく伸びた（一番新しい四半期）
並べ方：2つの四半期のうち、低い方の売上の伸びの順（1回だけの急増を上に出さないため）
⚠買収：のれんが1年で、前年の四半期の売上の20%を超えて増えた会社（買収で大きくなった疑い）
漏れる会社：四半期の数字が無い会社（年度の最後の四半期は年間の数字しか出ないことが多い）、銀行など営業利益の項目が無い会社、外国企業の多く

実行：python tools/sec-screen.py → signals/sec_screen.json（毎朝は signal-log.py が呼ぶ。30秒ほど）
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "signals", "sec_screen.json")
UA = "briefing-material-log/1.0 (personal use)"
REV = ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues",
       "RevenueFromContractWithCustomerIncludingAssessedTax"]
MIN_REV, MIN_G, GOODWILL = 1e9, 0.20, 0.20


def get(url):
    time.sleep(0.2)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=40) as r:
        return json.load(r)


def frame(tag, q, instant=False):
    """{会社の番号: (値, 名前, 締め日, 書類番号)}。まだ誰も出していない四半期は空"""
    y, n = q
    try:
        d = get(f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/CY{y}Q{n}{'I' if instant else ''}.json")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {}
        raise
    return {x["cik"]: (x["val"], x["entityName"], x["end"], x["accn"]) for x in d["data"]}


def back(q, n=1):
    i = q[0] * 4 + q[1] - 1 - n
    return i // 4, i % 4 + 1


def screen(today=None, known=None):
    today = today or date.today()
    # 11月締めの決算などは、まだ終わっていない暦の四半期に入るので、今の四半期から見る
    qs = [back((today.year, (today.month - 1) // 3 + 1), i) for i in range(9)]
    use = [qs[i] for i in (0, 1, 2, 4, 5, 6)]
    jobs = [("rev", t, q, False) for t in REV for q in qs] + [("op", "OperatingIncomeLoss", q, False) for q in use] + \
           [("gw", "Goodwill", q, True) for q in use]
    with ThreadPoolExecutor(2) as ex:   # 2本 × 0.2秒待ち ＝ 1秒10回までに収まる
        got = dict(zip(jobs, ex.map(lambda j: frame(*j[1:]), jobs)))
    rev = {(j[1], j[2]): v for j, v in got.items() if j[0] == "rev"}
    op, gw = ({j[2]: v for j, v in got.items() if j[0] == k} for k in ("op", "gw"))
    if len(op[qs[2]]) < 1000:
        raise RuntimeError(f"SEC のデータが少なすぎる（{len(op[qs[2]])}社）。絞り込みをしない")
    known = dict(known or {})

    def ticker(c):   # 一覧表（www.sec.gov）は自動の読み取りを断るので、会社ごとの公式 API で引く
        if c not in known:
            d = get(f"https://data.sec.gov/submissions/CIK{c:010d}.json")
            known[c] = ((d.get("tickers") or [None])[0], d.get("sicDescription") or "")
        return known[c][0]

    def growth(c, q):
        """同じ項目どうしで前年と比べる。両年そろう項目のうち、売上が一番大きい物"""
        best = None
        for t in REV:
            a, b = rev[t, q].get(c), rev[t, back(q, 4)].get(c)
            if a and b and b[0] > 0 and (best is None or a[0] > best[0][0]):
                best = (a, b)
        return best

    rows, checked = [], 0
    for c in set(op[qs[0]]) | set(op[qs[1]]) | set(op[qs[2]]):
        q = next((k for k in qs[:3] if c in op[k] and c in op[back(k, 4)] and growth(c, k)), None)
        if not q:
            continue
        a, b = growth(c, q)
        prev = growth(c, back(q)) or growth(c, back(q, 2))   # 年度末の四半期は抜けることが多い
        o, p = op[q][c][0], op[back(q, 4)][c][0]
        if b[0] < MIN_REV or not prev:
            continue
        checked += 1
        g, g1 = a[0] / b[0] - 1, prev[0][0] / prev[1][0] - 1
        if min(g, g1) <= MIN_G or p <= 0 or o / p - 1 <= g:
            continue
        if not ticker(c):   # 上場していない会社
            continue
        w1, w0 = gw[q].get(c, (0,))[0], gw[back(q, 4)].get(c, (0,))[0]
        rows.append({"ticker": ticker(c), "industry": known[c][1], "name": a[1], "cik": c, "quarter_end": a[2],
                     "revenue_musd": round(a[0] / 1e6), "rev_yoy": round(g * 100, 1), "rev_yoy_prev": round(g1 * 100, 1),
                     "op_yoy": round((o / p - 1) * 100, 1), "op_margin": round(o / a[0] * 100, 1),
                     "op_margin_prev": round(p / b[0] * 100, 1), "acquired": (w1 - w0) > GOODWILL * b[0],
                     "link": f"https://www.sec.gov/Archives/edgar/data/{c}/{a[3].replace('-', '')}/"})
    rows.sort(key=lambda r: -min(r["rev_yoy"], r["rev_yoy_prev"]))
    return {"date": today.isoformat(), "checked": checked, "passed": len(rows), "rows": rows}


def update(path=OUT, today=None):
    """絞り直して保存する。new＝前の記録に無かった会社、gone＝外れた会社（初めての日は空）"""
    try:
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = None
    if old and old["date"] == (today or date.today()).isoformat():
        return old   # 1日1回だけ（見張りは1日に何度か動く。「新しい」が消えないように）
    d = screen(today, {r["cik"]: (r["ticker"], r.get("industry", "")) for r in old["rows"]} if old else None)
    now, was = {r["ticker"] for r in d["rows"]}, {r["ticker"] for r in old["rows"]} if old else None
    d["new"] = [r["ticker"] for r in d["rows"] if was is not None and r["ticker"] not in was]
    d["gone"] = sorted(was - now) if was is not None else []
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    return d


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    d = update()
    print(f"比べた {d['checked']}社 → 残った {d['passed']}社　新しい {d['new']}　外れた {d['gone']}")
    for r in d["rows"][:25]:
        print(f"{r['ticker']:6} {r['name'][:32]:32} {r['quarter_end']} 売上 {r['rev_yoy']:+.0f}%（前 {r['rev_yoy_prev']:+.0f}%）"
              f" 営業益 {r['op_yoy']:+.0f}% 利益率 {r['op_margin_prev']}→{r['op_margin']}%{' ⚠買収' if r['acquired'] else ''}")
