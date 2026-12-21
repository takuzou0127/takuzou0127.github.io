# -*- coding: utf-8 -*-
"""
ブリーフィング（briefing.html）の「🎧 目標と巻き返し作戦」を、クラウドで決まった形にそろえる。

  1. 作戦表（見出しが「項目」の表、または cloud:strategy の印の間）を tools/cloud-briefing.json の strategy から
     カードの形（大きな一手・役割の4枚・日付の線・撤退線・利確）で作り直す（2026-12-09「見栄え良く分かりやすく」）。
     strategy が無ければ従来の strategy_rows の表
  2. 古い「🇯🇵 日本株の候補」の表があれば取り除く（2026-12-07 棚卸の組み直しで、作戦の地図の
     「🔁 入れ替え候補」（ev_ranking の上位から自動）に置き換えた）
  3. 節の一番上に「🔄 作戦の地図・📈 合図」（signals/flow.html）を入れる。先に tools/signal-log.py を動かして
     記録帳（signals/）を1日ぶんふやす（12/1 拓造さん「前日・1週間前・先週と比べる」）。
     signal-log を動かしたくない時は --no-signals

PCは毎回ブリーフィングを作った後に実行する（11/30 拓造さん「候補を毎回ブリーフィングに入れて欲しい」）:
  python tools/apply-cloud-briefing.py
Yahooにつながらない時は株価などを「—」にして表だけ入れる。
"""
import json
import os
import re
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONF = os.path.join(ROOT, "tools", "cloud-briefing.json")
START, END = "<!-- cloud:jp-candidates start -->", "<!-- cloud:jp-candidates end -->"
FSTART, FEND = "<!-- cloud:flow start -->", "<!-- cloud:flow end -->"
FLOW = os.path.join(ROOT, "signals", "flow.html")


def run_signal_log():
    """記録帳を1日ぶんふやす。失敗しても、前回の flow.html があればそれを使う"""
    try:
        import runpy
        runpy.run_path(os.path.join(ROOT, "tools", "signal-log.py"), run_name="__main__")
    except SystemExit:
        pass
    except Exception as e:
        print(f"  signal-log が動かなかった（{e}）")


def fill_days(text, today):
    def rep(m):
        y, mo, d = map(int, m.group(1).split("-"))
        return str(max((date(y, mo, d) - today).days, 0))
    return re.sub(r"\{days:(\d{4}-\d{2}-\d{2})\}", rep, text)


def fetch(sym):
    """株価・来年度EPSの30日修正・予想の人数（うち30日に動かした人）・中央値の目標"""
    try:
        import yfinance as yf
        t = yf.Ticker(sym)
        px = float(t.history(period="5d")["Close"].dropna().iloc[-1])
        tr, rv, es = t.eps_trend, t.eps_revisions, t.earnings_estimate
        cur, ago = tr.loc["+1y", "current"], tr.loc["+1y", "30daysAgo"]
        rev = (cur / ago - 1) * 100 if cur and ago else None
        n = es.loc["+1y", "numberOfAnalysts"]
        moved = rv.loc["+1y", "upLast30days"] + rv.loc["+1y", "downLast30days"]
        med = (t.info or {}).get("targetMedianPrice")
        return {"px": px, "rev": rev, "n": int(n), "moved": int(moved), "med": med}
    except Exception as e:  # つながらない・データがない
        print(f"  {sym}: Yahooから取れなかった（{e}）")
        return {}


def upside(target, px):
    return f"{(target / px - 1) * 100:+.0f}%" if target and px else "—"


def jp_block(conf):
    rows = []
    for c in conf["jp_candidates"]:
        d = fetch(c["sym"])
        px = d.get("px")
        tgt = c.get("fresh_price") or d.get("med")
        rows.append(
            f'<tr><td>{c["name"]}（{c["sym"].split(".")[0]}）</td><td>{c["type"]}</td>'
            f'<td>{"¥{:,.0f}".format(px) if px else "—"}</td>'
            f'<td>{"{:+.1f}%".format(d["rev"]) if d.get("rev") is not None else "—"}</td>'
            f'<td>{"{}人（{}人）".format(d["n"], d["moved"]) if d.get("n") is not None else "—"}</td>'
            f'<td>{c["fresh"]}（{upside(tgt, px)}）</td><td>{c["treat"]}</td></tr>')
    watch = []
    for c in conf["jp_watch"]:
        d = fetch(c["sym"])
        px = d.get("px")
        watch.append(
            f'<tr><td>{c["name"]}（{c["sym"].split(".")[0]}）</td>'
            f'<td>{"¥{:,.0f}".format(px) if px else "—"}</td>'
            f'<td>{"{:+.1f}%".format(d["rev"]) if d.get("rev") is not None else "—"}</td>'
            f'<td>{c["fresh"]}{"（" + upside(c.get("fresh_price"), px) + "）" if c.get("fresh_price") else ""}</td>'
            f'<td>{c["treat"]}</td></tr>')
    return (
        f'{START}\n<p style="margin-top:18px;"><b>🇯🇵 日本株の候補（S株・買いたい時用）</b>'
        f'（拓造さん「候補を毎回ブリーフィングに入れて欲しい」・{date.today():%m/%d} Yahoo）</p>\n<table>\n'
        '<tr><th>銘柄</th><th>型</th><th>株価</th><th>来年度EPS（30日）</th><th>予想の人数（うち30日に動かした人）</th>'
        '<th>急落後の目標・上昇余地</th><th>扱い</th></tr>\n' + "\n".join(rows) + "\n</table>\n"
        '<p style="margin-top:10px;"><b>見張り（今は候補の外）</b></p>\n<table>\n'
        '<tr><th>銘柄</th><th>株価</th><th>来年度EPS（30日）</th><th>一番新しい目標</th><th>扱い・戻す条件</th></tr>\n'
        + "\n".join(watch) + "\n</table>\n"
        '<p style="font-size:16px;color:#9aa4b2;">テラダイン型＝届く確率が高く年単位の予想が上がる／SK型＝1年で2倍の余地・高値から6〜7割下げ。'
        '「予想の人数」は年度の予想を出している人数、括弧内は直近30日に数字を変えた人数（少ない＝古い数字が混じっているかもしれない）。'
        'S株は1日3回（9:00／12:30／15:30）の成行のみ。来年度EPSが−2%以下になった銘柄は外す。</p>\n' + END)


SSTART, SEND = "<!-- cloud:strategy start -->", "<!-- cloud:strategy end -->"
ROLE_COLOR = {"主力": "#ff7b72", "攻め": "#ff7b72", "安定": "#58a6ff", "保有": "#3fb950", "ねらい目": "#d2a8ff"}
STRAT_CSS = """<style>
.st-h{font-size:20px;font-weight:bold;color:#fff;margin:18px 0 8px;}
.st-grid{display:flex;flex-wrap:wrap;gap:10px;}
.st-role{flex:1 1 calc(50% - 10px);min-width:260px;background:#161b22;border:1px solid #2d333b;border-left:5px solid var(--c);border-radius:8px;padding:10px 12px;}
.st-badge{display:inline-block;background:var(--c);color:#0f1117;font-weight:bold;font-size:16px;border-radius:5px;padding:0 8px;margin-right:6px;}
.st-name{font-size:20px;font-weight:bold;color:#fff;}
.st-ev{font-size:16px;color:#9aa4b2;}
.st-next{font-size:16px;margin-top:4px;}
.st-big{background:#141826;border:2px solid #4a9eff;border-radius:10px;padding:14px 16px;margin:12px 0;}
.st-big-t{font-size:20px;font-weight:bold;color:#fff;}
.st-cd{display:inline-block;background:#4a9eff;color:#0f1117;font-weight:bold;border-radius:5px;padding:0 8px;margin-right:8px;font-size:16px;}
.st-big ol{margin:8px 0 0;padding-left:1.4em;}
.st-big li{margin:3px 0;}
.st-tl{list-style:none;margin:0;padding:0;border-left:3px solid #2d333b;}
.st-tl li{position:relative;padding:4px 0 10px 16px;}
.st-tl li::before{content:"";position:absolute;left:-8px;top:12px;width:12px;height:12px;border-radius:50%;background:#2d333b;border:2px solid #0f1117;}
.st-tl li.soon::before{background:#4a9eff;}
.st-tl li.key::before{background:#e3b341;}
.st-when{font-weight:bold;color:#fff;}
.st-days{font-size:16px;color:#9aa4b2;margin-left:6px;}
.st-chip{display:inline-block;font-size:16px;border:1px solid #444c56;border-radius:12px;padding:0 8px;margin:2px 4px 0 0;color:#cdd3db;}
.st-exit{background:#2a1414;border:1px solid #f85149;border-radius:8px;padding:10px 14px;}
.st-exit ul{margin:4px 0;padding-left:1.2em;}
.st-tp{background:#13201a;border:1px solid #3fb950;border-radius:8px;padding:10px 14px;display:flex;flex-wrap:wrap;gap:12px;align-items:center;}
.st-tp-n{font-size:28px;font-weight:bold;color:#3fb950;line-height:1.2;}
.st-tp-n small{font-size:16px;color:#9aa4b2;font-weight:normal;}
.st-tp-t{flex:1 1 240px;}
</style>"""


def _d(s):
    y, m, d = map(int, s.split("-"))
    return date(y, m, d)


def chips(names):
    return "".join(f'<span class="st-chip">{n}</span>' for n in names)


def strategy_html(st, today):
    out = [SSTART, STRAT_CSS]
    # ② 今日〜明日の大きな一手（日付が過ぎたら出さない）
    big = st.get("big")
    if big and _d(big["date"]) >= today:
        n = (_d(big["date"]) - today).days
        cd = "今日" if n == 0 else f"あと{n}日"
        steps = "".join(f"<li>{x}</li>" for x in big["steps"])
        out.append(f'<div class="st-big"><div class="st-big-t"><span class="st-cd">{cd}</span>'
                   f'{_d(big["date"]).month}/{_d(big["date"]).day}　{big["title"]}</div><ol>{steps}</ol></div>')
    # ① 作戦：役割の4枚
    out.append('<div class="st-h">① 作戦（役割ごとの銘柄）</div><div class="st-grid">')
    for r in st["roles"]:
        c = ROLE_COLOR.get(r["role"], "#8a94a6")
        out.append(f'<div class="st-role" style="--c:{c}"><span class="st-badge">{r["role"]}</span>'
                   f'<span class="st-name">{r["name"]}</span> <span class="st-ev">{r["ev"]}</span>'
                   f'<div class="st-next">{r["next"]}</div></div>')
    out.append("</div>")
    if st.get("done"):
        out.append(f'<div class="note" style="margin-top:6px;">{st["done"]}</div>')
    # ② 次の一手：日付の線
    out.append('<div class="st-h">② 次の一手と日付（→ 効く銘柄）</div><ul class="st-tl">')
    for t in st["timeline"]:
        dd = _d(t["date"])
        if dd < today:
            continue
        n = (dd - today).days
        cls = "key" if t.get("key") else ("soon" if n <= 2 else "")
        days = "今日" if n == 0 else f"あと{n}日"
        out.append(f'<li class="{cls}"><span class="st-when">{t["label"]}</span><span class="st-days">{days}</span>'
                   f'<div>{t["what"]}</div><div>{chips(t["affects"])}</div></li>')
    out.append("</ul>")
    # ③ 撤退線
    ex = st["exit"]
    rows = "".join(f"<li>{w}<br>{chips(a)}</li>" for w, a in ex["all"])
    out.append(f'<div class="st-h">③ 撤退線</div><div class="st-exit"><div>{ex["each"]}</div>'
               f'<div style="margin-top:6px;"><b>全体の撤退線</b></div><ul>{rows}</ul>'
               f'<div class="note">{ex["then"]}</div></div>')
    # ④ 利確
    tp = st["take_profit"]
    left = max((_d(tp["date"]) - today).days, 0)
    out.append(f'<div class="st-h">④ 利確</div><div class="st-tp"><div class="st-tp-n">あと{left}日<br><small>2027年末まで</small></div>'
               f'<div class="st-tp-t"><b>{tp["rule"]}</b><br><span style="font-size:16px;">{tp["sub"]}</span></div></div>')
    out.append(SEND)
    return "\n".join(out)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    path = args[0] if args else os.path.join(ROOT, "briefing.html")
    if "--no-signals" not in sys.argv:
        run_signal_log()
    conf = json.load(open(CONF, encoding="utf-8"))
    s = open(path, encoding="utf-8").read()
    today = date.today()

    i = s.find("目標と巻き返し作戦")
    if i < 0:
        sys.exit("「目標と巻き返し作戦」の節が見つからない")
    end_sec = s.find("<h2>", i + 10)
    end_sec = len(s) if end_sec < 0 else end_sec

    # 1. 作戦表の行を置き換える
    m = (re.search(re.escape(SSTART) + ".*?" + re.escape(SEND), s[i:end_sec], re.S)
         or re.search(r"<table>\s*<tr><th>項目</th>.*?</table>", s[i:end_sec], re.S))
    if not m:
        sys.exit("作戦表（見出し「項目」）が見つからない")
    if conf.get("strategy"):
        table = strategy_html(conf["strategy"], today)
    else:
        rows = "\n".join(f"<tr><td>{k}</td><td>{fill_days(v, today)}</td></tr>" for k, v in conf["strategy_rows"])
        table = "<table>\n<tr><th>項目</th><th>今日の状態</th></tr>\n" + rows + "\n</table>"
    a, b = i + m.start(), i + m.end()
    s = s[:a] + table + s[b:]

    # 2. 古い日本株の候補の表を取り除く（12/7から入れ替え候補は作戦の地図の中）
    s = re.sub(re.escape(START) + ".*?" + re.escape(END) + r"\n?", "", s, flags=re.S)
    s = re.sub(r'<p style="margin-top:18px;"><b>🇯🇵 日本株の候補.*?</table>\s*<p style="font-size:16px;color:#9aa4b2;">数字は[^<]*</p>\n?', "", s, flags=re.S)

    # 3. 流れの表を節の一番上（<h2>の直後の box の頭）に入れる
    s = re.sub(re.escape(FSTART) + ".*?" + re.escape(FEND) + r"\n?", "", s, flags=re.S)
    if os.path.exists(FLOW):
        flow = open(FLOW, encoding="utf-8").read().strip()
        i = s.find("目標と巻き返し作戦")
        j = s.find('<div class="box">', i)
        k = s.find("</h2>", i)
        first = min([x for x in (s.find("<table>", i), s.find(SSTART, i)) if x >= 0] or [len(s)])
        pos = (j + len('<div class="box">')) if 0 <= j < first else (k + len("</h2>"))
        s = s[:pos] + "\n" + flow + "\n" + s[pos:]
    else:
        print("  signals/flow.html が無いので、流れの表は入れなかった")

    open(path, "w", encoding="utf-8").write(s)
    print(f"更新した：{path}")
    # 4. 図と写真（2026-12-21 拓造さん「視覚的なものを入れるといった約束を君は破っている」）
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "briefing-visuals.py"), path])
    if r.returncode:
        sys.exit("図と写真が足りない。上の行を見て直す")


if __name__ == "__main__":
    main()
