# -*- coding: utf-8 -*-
"""朝のブリーフィングに、図と写真を必ず入れる（2026-12-21 拓造さん「視覚的なものを入れるといった約束を君は破っている」「一年間の見通し図がない、とても残念だ」）。

入れる物：①📈 1年の見通し ②📍 現在地 ③🧩 組み方 ④📊 持ち株の値動き ⑤🗓 次の一歩 ⑥📷 写真1枚
  python tools/briefing-visuals.py <html>            … 入れる（何度動かしても1組だけ）
  python tools/briefing-visuals.py <html> --check    … 図と写真があるか確かめる。足りなければ終了コード1
apply-cloud-briefing.py が最後に呼び、PC の run-briefing.ps1 が公開の前に --desktop でもう一度確かめ、足りなければ入れる。
数字は mission-map-input.json（全体・線・点数・組み方）、signals/history.json（株価）、cloud-briefing.json（予定・持ち株）。
その日の話題の写真は、ブリーフィング本文に <!-- photo: 言葉 --> と書くと、briefing-photos.json の tags が合う物を使う。
"""
import hashlib
import html as H
import json
import os
import re
import sys
import urllib.parse
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START, END = "<!-- cloud:visuals start -->", "<!-- cloud:visuals end -->"
BLUE, ORANGE, GREEN, GOLD = "#3987e5", "#d95926", "#199e70", "#fbbf24"
INK, SUB, GRID = "#f0f4ff", "#a9b4cc", "#26345c"
HOLD = {"主力", "攻め", "安定", "分散", "保有"}


def load(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return json.load(f)


def man(v):
    return f"{v / 10000:.1f}万円"


def text(x, y, s, size=16, fill=INK, anchor="start", bold=False):
    w = ' font-weight="bold"' if bold else ""
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}"{w}>{H.escape(str(s))}</text>'


def svg(h, body, label):
    return (f'<svg viewBox="0 0 360 {h}" width="100%" role="img" aria-label="{H.escape(label)}" '
            f'style="display:block;font-family:inherit">{body}</svg>')


def card(title, body, wide=False):
    return f'<section class="vz{" vz-w" if wide else ""}"><div class="vz-t">{title}</div>{body}</section>'


def outlook(m):
    """1年の見通し。入金は足さない概算"""
    t, line, ev, down = m["total"], m["base_line"] + m["next_price"], m["ev_after"], m["down_12m"]
    rows = [("点数どおり", t * (1 + ev / 100), BLUE), ("半分だけ", t * (1 + ev / 200), GREEN), ("全部外れ", down, ORANGE)]
    lo, hi = min(r[1] for r in rows) * .9, max(line, rows[0][1]) * 1.05
    x0, x1, y0, y1 = 46, 238, 250, 24
    y = lambda v: y0 - (y0 - y1) * (v - lo) / (hi - lo)
    b = ""
    for v in range(int(lo // 100000 + 1) * 100000, int(hi) + 1, 100000):
        b += f'<line x1="{x0}" x2="{x1}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{GRID}"/>' + text(x0 - 6, y(v) + 5, f"{v // 10000}万", 15, SUB, "end")
    d0 = date.fromisoformat(m["date"])
    for i, k in ((0, "今"), (6, None), (12, None)):
        mo = (d0.month - 1 + i) % 12 + 1
        b += text(x0 + (x1 - x0) * i / 12, y0 + 24, k or f"{mo}月", 16, SUB, "middle")
    b += f'<line x1="{x0}" x2="{x1}" y1="{y(line):.1f}" y2="{y(line):.1f}" stroke="{GOLD}" stroke-width="2" stroke-dasharray="7 5"/>'
    b += text(x0 + 4, y(line) - 7, f"買える線 {line / 10000:.1f}万", 15, INK)
    for name, v, c in rows:
        b += (f'<line x1="{x0}" y1="{y(t):.1f}" x2="{x1}" y2="{y(v):.1f}" stroke="{c}" stroke-width="3" stroke-linecap="round">'
              f'<title>{name}：12か月後 {man(v)}</title></line><circle cx="{x1}" cy="{y(v):.1f}" r="5" fill="{c}"/>')
        b += text(x1 + 12, y(v) - 3, name, 16, INK) + text(x1 + 12, y(v) + 16, f"{man(v)}（{(v / t - 1) * 100:+.0f}%）".replace("万円", "万"), 15, SUB)
    b += f'<circle cx="{x0}" cy="{y(t):.1f}" r="5" fill="{INK}"/>'
    note = (f'<p class="vz-n">全体の金額（入金は足さない）。予想ではなく、まっすぐ伸びたと仮定した<b>概算</b>。'
            f'点数（+{ev}）の元は 12/19 の集計で、上がる確率の答え合わせはまだ。実際は途中で大きく上下する。</p>')
    return card("📈 1年の見通し", svg(284, b, "1年の見通し"
                + "、".join(f"{n} {man(v)}" for n, v, _ in rows)) + note, True)


DAC = ('<g transform="translate({x},{y}) scale({s})"><rect x="-60" y="-28" width="120" height="56" rx="8" fill="#111827" stroke="#67e8f9" stroke-width="2.5"/>'
       '<rect x="-48" y="-14" width="44" height="22" rx="3" fill="#0e7490"/><path d="M-44 0 l6 -8 l6 6 l6 -10 l6 12 l6 -6 l6 4" stroke="#a5f3fc" stroke-width="2" fill="none"/>'
       '<circle cx="22" cy="0" r="13" fill="#1f2937" stroke="#94a3b8" stroke-width="2"/><line x1="22" y1="0" x2="29" y2="-8" stroke="#e5e7eb" stroke-width="2.5"/>'
       '<circle cx="46" cy="10" r="4" fill="#475569"/></g>')


def now(m):
    t, base, p = m["total"], m["base_line"], m["next_price"]
    line, w = base + p, 340
    r = max(0, min(1, (t - base) / p))
    d = date.fromisoformat(m.get("total_date", m["date"]))
    b = text(10, 40, f"¥{t:,}", 32, INK, bold=True) + text(10, 66, f"{d.month}/{d.day} の SBI の画面", 16, SUB)
    b += DAC.format(x=292, y=42, s=.95)
    b += f'<rect x="10" y="88" width="{w}" height="12" rx="6" fill="{GRID}"/><rect x="10" y="88" width="{max(12, w * r):.0f}" height="12" rx="6" fill="{BLUE}"/>'
    b += text(10, 126, f"あと ¥{max(line - t, 0):,}（{(line / t - 1) * 100:+.1f}%）", 18, INK, bold=True)
    b += text(10, 152, f"買える日の線 ¥{line:,}", 16, SUB) + text(10, 176, "1台目：ADI-2 DAC FS（2027年12月に買う）", 16, SUB)
    return card("📍 現在地", svg(186, b, f"現在地 {t}円、線まで {line - t}円"))


def mix(m):
    cols, x, b, rows = [BLUE, GREEN, ORANGE, "#6b7690"], 10, "", ""
    hs = [h for h in m["holdings"] if h["pct"]]
    for i, h in enumerate(hs):
        w = 340 * h["pct"] / 100
        b += f'<rect x="{x:.1f}" y="6" width="{max(w - 2, 3):.1f}" height="44" rx="4" fill="{cols[i % 4]}"><title>{h["name"] or "その他・現金"} 約{h["pct"]}%</title></rect>'
        x += w
        y = 82 + 28 * i
        rows += f'<rect x="10" y="{y - 13}" width="14" height="14" rx="3" fill="{cols[i % 4]}"/>' + text(32, y, h["name"] or "その他・現金") + text(350, y, f"約{h['pct']}%", 16, INK, "end", True)
    return card("🧩 組み方", svg(82 + 28 * len(hs) - 12, b + rows, "持ち株の割合") + f'<p class="vz-n">{H.escape(m["mix_title"])}</p>')


def prices(roles):
    hist = load("signals", "history.json")
    ser = {}
    for k in sorted(k for k in hist if not k.startswith("_")):
        for sym, st in hist[k].get("stocks", {}).items():
            if st.get("date") and st.get("close"):
                ser.setdefault(sym, {})[st["date"]] = st["close"]
    for sym, rows in load("signals", "prices.json").items():  # 12/24 からは、画面と報道の終値（events.md【株価の取り方】）
        if not sym.startswith("_"):
            ser.setdefault(sym, {}).update({x[0]: x[1] for x in rows})
    rs = [r for r in roles if r[2] in HOLD and len(ser.get(r[0], {})) >= 2][:3]
    if not rs:
        return card("📊 持ち株の値動き", '<p class="vz-n">株価の記録が読めなかった</p>')
    newest = max(max(ser[r[0]]) for r in rs)
    if (date.today() - date.fromisoformat(newest)).days > 5:  # 株価の自動の記録は 2026-12-24 にやめた。古い線を今の動きに見せない
        return card("📊 持ち株の値動き", f'<p class="vz-n">株価の自動の記録は {newest} で終わり（Yahoo の規約のため）。signals/prices.json に新しい終値がまだ無い</p>')
    common = sorted(set.intersection(*[set(ser[r[0]]) for r in rs]))
    last = max(max(ser[r[0]]) for r in rs)
    recent = [d for d in common if (date.fromisoformat(last) - date.fromisoformat(d)).days <= 31]
    if len(recent) < 2:
        return card("📊 持ち株の値動き", '<p class="vz-n">比べられる日の記録がまだ足りない</p>')
    d0 = recent[0]
    pts = {r[0]: [(d, (v / ser[r[0]][d0] - 1) * 100) for d, v in sorted(ser[r[0]].items()) if d >= d0] for r in rs}
    al = [v for p in pts.values() for _, v in p]
    lo, hi = min(al + [0]) - 1, max(al + [0]) + 1
    n = max((date.fromisoformat(last) - date.fromisoformat(d0)).days, 1)
    X = lambda d: 48 + 292 * (date.fromisoformat(d) - date.fromisoformat(d0)).days / n
    Y = lambda v: 170 - 156 * (v - lo) / (hi - lo)
    step = 5 if hi - lo < 25 else 10
    b = ""
    for v in range(int(lo // step) * step, int(hi) + 1, step):
        if v >= lo:
            b += f'<line x1="48" x2="340" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{"#7f8db0" if v == 0 else GRID}"/>' + text(42, Y(v) + 5, f"{v:+d}%" if v else "0%", 15, SUB, "end")
    colors = {"主力": BLUE, "攻め": BLUE, "安定": GREEN, "分散": BLUE, "保有": ORANGE}
    gap = False
    leg = ""
    for i, r in enumerate(rs):
        c, p = colors[r[2]], pts[r[0]]
        for (da, va), (db, vb) in zip(p, p[1:]):
            far = (date.fromisoformat(db) - date.fromisoformat(da)).days > 4
            gap |= far
            dash = ' stroke-dasharray="3 6"' if far else ""
            b += f'<line x1="{X(da):.1f}" y1="{Y(va):.1f}" x2="{X(db):.1f}" y2="{Y(vb):.1f}" stroke="{c}" stroke-width="2.5" stroke-linecap="round"{dash}/>'
        b += f'<circle cx="{X(p[-1][0]):.1f}" cy="{Y(p[-1][1]):.1f}" r="5" fill="{c}" stroke="#0b1430" stroke-width="2"/>'
        y = 224 + 28 * i
        leg += f'<rect x="10" y="{y - 10}" width="18" height="5" rx="2" fill="{c}"/>' + text(36, y, f"{r[1]} {r[0].split('.')[0]}【{r[2]}】") + text(350, y, f"{p[-1][1]:+.1f}%", 16, INK, "end", True)
    f = lambda d: f"{int(d[5:7])}/{int(d[8:])}"
    b += text(48, 194, f(d0), 15, SUB) + text(340, 194, f(last), 15, SUB, "end")
    return card("📊 持ち株の値動き", svg(224 + 28 * len(rs) - 12, b + leg, "持ち株の値動き")
                + f'<p class="vz-n">{f(d0)} の終値からの変化。{"点線は記録の無い期間。" if gap else ""}</p>')


def steps(brief, today):
    seen, li = set(), ""
    tl = sorted((t for t in brief["strategy"]["timeline"] if date.fromisoformat(t["date"]) >= today), key=lambda t: t["date"])
    for t in tl[:5]:
        n = (date.fromisoformat(t["date"]) - today).days
        li += (f'<li><span class="vz-d">{H.escape(t["label"])}</span><span class="vz-c">{"今日" if n == 0 else f"あと{n}日"}</span>'
               f'<div>{H.escape(t["what"])}</div></li>')
    return card("🗓 次の一歩", f'<ul class="vz-s">{li or "<li>予定なし</li>"}</ul>')


def photo(page, today):
    ps = load("tools", "briefing-photos.json")["photos"]
    want = re.search(r"<!--\s*photo:\s*(.+?)\s*-->", page)
    hit = [p for p in ps if want and any(t in want.group(1) or want.group(1) in t for t in p["tags"])]
    p = (hit or ps)[today.toordinal() % len(hit or ps)]
    n = p["file"].replace(" ", "_")
    h = hashlib.md5(n.encode()).hexdigest()
    q = urllib.parse.quote(n)
    src = f"https://upload.wikimedia.org/wikipedia/commons/thumb/{h[0]}/{h[:2]}/{q}/960px-{q}"
    return card("📷 今日の1枚", f'<img src="{src}" alt="{H.escape(p["cap"])}" loading="lazy" referrerpolicy="no-referrer">'
                f'<p class="vz-n">{H.escape(p["cap"])}<br>出典：<a href="https://commons.wikimedia.org/wiki/File:{q}">Wikimedia Commons</a>（{H.escape(p["by"])}、{p["lic"]}）</p>')


CSS = """<style>
.vz-g{display:flex;flex-wrap:wrap;gap:12px;margin:16px 0;}
.vz{flex:1 1 320px;max-width:520px;box-sizing:border-box;background:#0b1430;border:1px solid #2b4a86;border-radius:14px;padding:12px;}
.vz-w{border:2px solid #4a9eff;}
.vz-t{font-size:20px;font-weight:bold;color:#9fe3ff;margin-bottom:8px;}
.vz-n{font-size:16px;color:#a9b4cc;margin:8px 0 0;line-height:1.6;}
.vz a{color:#9fe3ff;}
.vz img{width:100%;border-radius:8px;display:block;}
.vz-s{list-style:none;margin:0;padding:0;}
.vz-s li{border-left:3px solid #3987e5;padding:2px 0 2px 12px;margin:0 0 12px;}
.vz-d{font-weight:bold;color:#fff;}.vz-c{font-size:16px;color:#a9b4cc;margin-left:8px;}
</style>"""


def build(page, today):
    m, brief = load("tools", "mission-map-input.json"), load("tools", "cloud-briefing.json")
    out = []
    for name, f in (("1年の見通し", lambda: outlook(m)), ("現在地", lambda: now(m)), ("組み方", lambda: mix(m)),
                    ("持ち株の値動き", lambda: prices(brief["roles"])), ("次の一歩", lambda: steps(brief, today)), ("写真", lambda: photo(page, today))):
        try:
            out.append(f())
        except Exception as e:  # 1つ失敗しても残りは出す。失敗は隠さない
            out.append(card(name, f'<p class="vz-n">⚠️ この図は作れなかった（{H.escape(type(e).__name__)}）</p>'))
            print(f"  {name} が作れなかった：{type(e).__name__} {e}")
    return f'{START}\n{CSS}\n<h2>🗺 図で見る今日の作戦</h2>\n<div class="vz-g">\n' + "\n".join(out) + f"\n</div>\n{END}\n"


def insert(page, today):
    page = re.sub(re.escape(START) + ".*?" + re.escape(END) + r"\n?", "", page, flags=re.S)
    block = build(page, today)
    i = page.find('<div class="action">')
    pos = page.find("<h2", i if i >= 0 else 0)  # 🎯今日の行動のすぐ後、最初の見出しの前
    for mark in ("👍 良い材料",):
        k = page.find(mark, max(i, 0))
        if 0 <= k < (pos if pos >= 0 else len(page)):
            pos = page.rfind("<p", 0, k)
    if pos < 0:
        pos = page.find("</body>")
    if pos < 0:
        raise ValueError("図を入れる場所が見つからない")
    return page[:pos] + block + page[pos:]


def check(page):
    m = re.search(re.escape(START) + "(.*?)" + re.escape(END), page, re.S)
    b = m.group(1) if m else ""
    bad = [n for n, ok in (("1年の見通し図", 'aria-label="1年の見通し' in b), ("図が3つ", b.count("<svg") >= 3), ("写真", "<img" in b),
                           ("作れなかった図がある", "この図は作れなかった" not in b)) if not ok]
    return bad


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if "--desktop" in sys.argv:  # 朝の実行の最後の確認。そろっていれば触らない
        path = os.path.join(os.path.expanduser("~"), "Desktop", "今日のブリーフィング.html")
        if not check(open(path, encoding="utf-8").read()):
            print("図と写真：そろっている")
            return
    else:
        path = next(a for a in sys.argv[1:] if not a.startswith("--"))
    page = open(path, encoding="utf-8").read()
    if "--check" not in sys.argv:
        page = insert(page, date.today())
        with open(path, "w", encoding="utf-8") as f:
            f.write(page)
    bad = check(page)
    print("図と写真：そろっている" if not bad else "図と写真：❌ 足りない → " + "・".join(bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
