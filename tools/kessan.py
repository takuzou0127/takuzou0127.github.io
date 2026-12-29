# -*- coding: utf-8 -*-
"""
会社の決算短信だけで、全社を同じ条件で比べる（2026-12-27 拓造さん「前提の違いすぎる条件での選定はだめだ。せめて新しい情報で選定する方法を」）

証券会社の目標は使わない。期限は1年先なので、「残りの期間の計画が、ここまでと前年の両方より伸びるか」を見る。
  python3 tools/kessan.py add <URLかPDF> [...]          … 短信の1枚目を読んで signals/kessan.json に入れる（要 pymupdf）
  python3 tools/kessan.py price 2026-12-25 6981=5219 …  … 株価（終値）を入れる。拓造さんの画面で見た値だけ
  python3 tools/kessan.py set <番号> <項目>=<値> …       … 中国の重みなど、短信の1枚目に無い物（china, china_src, next, note, name）
  python3 tools/kessan.py watch                         … 一番手より良い会社が出ていないか（signals/pick-watch.json）
  python3 tools/kessan.py                               … 表。古い決算・日付の違う株価は、自動で比較から外す
買いの推しではない。推す前の確認は tools/evidence.py。
"""
import json
import os
import re
import sys
import unicodedata
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "signals", "kessan.json")
HIST = os.path.join(ROOT, "signals", "kessan-history.json")
MAX_AGE = 100    # 発表から100日を過ぎた決算は、次の決算が出ているはずなので外す
PRICE_AGE = 10   # 株価は10日まで

_N = r"([△▲-]?[\d,]+(?:\.\d+)?|-)"


def _num(s):
    if s == "-":
        return None
    v = float(s.replace(",", "").lstrip("△▲-"))
    return -v if s[0] in "△▲-" else v


def parse(text):
    """短信の1枚目の文字 → 数字。読めない・つじつまが合わない時は ValueError（推測で埋めない）"""
    t = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).replace("−", "-").replace("―", "-")
    d = re.search(r"(20\d\d)年 ?(\d+)月 ?(\d+)日 ?(?:上場会社名|上 ?場 ?会 ?社)", t)
    code = re.search(r"コード番号 ?(\d{3}[\dA-Z])", t)
    name = re.search(r"上場会社名 ?(.+?) ?(?:上場取引所|コード番号)", t)
    rows = re.findall(r"(20\d\d)年 ?(\d+)月期 ?(中間期|第[123]四半期) ?" + " ".join([_N] * 4) + " ", t)
    full = re.search(r"通 ?期 " + " ".join([_N] * 4) + r" (.*?)(?=[^\d,.△▲\- ])", t)
    if not (d and code and name and len(rows) >= 2 and full):
        raise ValueError("短信の1枚目から読めない所がある")
    cur, prev = rows[0], rows[1]
    if int(cur[0]) - int(prev[0]) != 1 or cur[2] != prev[2]:
        raise ValueError("前年の同じ期間の行が見つからない")
    q = 2 if cur[2] == "中間期" else int(cur[2][1])
    op, old, fy, g = _num(cur[5]), _num(prev[5]), _num(full.group(3)), _num(full.group(4))
    if None in (op, old, fy, g) or not re.fullmatch(r"[\d,]+", cur[3]):
        raise ValueError("営業利益か通期の予想が空欄")
    if old > 0 and _num(cur[6]) is not None and abs((op / old - 1) * 100 - _num(cur[6])) > 0.6:
        raise ValueError("営業利益の伸びが短信の％と合わない（列の読み違い）")
    eps = re.findall(r"\d[\d,]*\.\d\d(?!\d)", full.group(5))
    if not eps:
        raise ValueError("通期の1株利益が読めない")
    return code.group(1), {
        "name": re.sub(r"株式会社| ", "", name.group(1)), "date": "%s-%02d-%02d" % (d[1], int(d[2]), int(d[3])),
        "period": f"{cur[0]}年{cur[1]}月期 {cur[2]}", "q": q, "op": op, "op_prev": old, "fy": fy, "fy_growth": g,
        "eps": _num(eps[-1])}


def calc(r):
    """残りの期間の計画を1年分に直して比べる"""
    q, rest = r["q"], r["fy"] - r["op"]
    rest_prev = r["fy"] / (1 + r["fy_growth"] / 100) - r["op_prev"]
    pace = rest / (4 - q) * 4
    fy_prev = r["fy"] / (1 + r["fy_growth"] / 100)
    return {"load": (rest / r["fy"] - rest_prev / fy_prev) * 100 if fy_prev > 0 else None,  # 計画の後半への寄せが、前の年より何ポイント重いか
            "vs_now": (pace / (r["op"] / q * 4) - 1) * 100 if r["op"] > 0 else None,
            "vs_last": (rest / rest_prev - 1) * 100 if rest_prev > 0 else None,
            # 後半に利益が寄る会社を安く見せないよう、残りのペースには直さない（2026-12-29）
            "per": r["price"] / r["eps"] if r.get("price") and r["eps"] > 0 else None}


def table(data, today=None):
    """（比べてよい会社, 外した会社と理由）"""
    today = today or date.today()
    pdays = [r["price_date"] for r in data.values() if r.get("price_date")]
    newest = max(pdays, default="")
    ok, out = [], []
    for c, r in data.items():
        why = None
        if (today - date.fromisoformat(r["date"])).days > MAX_AGE:
            why = f"決算が古い（{r['date']}）"
        elif not r.get("price"):
            why = "株価がまだ無い"
        elif r["price_date"] != newest or (today - date.fromisoformat(newest)).days > PRICE_AGE:
            why = f"株価の日付が古い（{r['price_date']}）"
        if why:
            out.append((c, r["name"], why))
            continue
        k = calc(r)
        grow = [k["vs_now"], k["vs_last"]]
        mark = "－" if None in grow or k["per"] is None else "○" if min(grow) > 0 else "×"
        ok.append((c, r, k, mark))
    return sorted(ok, key=lambda x: ("○×－".index(x[3]), x[2]["per"] or 9e9)), out


def passed(r, k):
    """選ぶ時のふるい：残りの計画がここまでより伸びる・前の年より30%以上・PER20倍以下・中国20%以下"""
    return bool(k["per"] and k["vs_now"] is not None and k["vs_last"] is not None and k["vs_now"] > 0
                and k["vs_last"] >= 30 and k["per"] <= 20 and (r.get("china") or 99) <= 20)


def watch(data, w, today=None):
    """切り替えの見張り（2026-12-29 拓造さん「時間軸でこっちに切り替えた方がいいよと提案できることを期待している」）
    w = signals/pick-watch.json。買う前：一番手がふるいを外れるか、別の会社が伸び・割安さ・計画の無理のなさで全部上なら知らせる。
    買った後：持っている会社がふるいを外れた時か、差が大きい（伸び+20点・PER2割安い）まま決算2回続いた時だけ。株価の上げ下げだけでは言わない"""
    ok, _ = table(data, today)
    rows = {c: (r, k) for c, r, k, _ in ok}
    lead, out = w["lead"], []
    if lead not in rows:
        return [f"⚠️ 一番手 {lead} は、株価か決算が古くて比べられない"]
    r0, k0 = rows[lead]
    if not passed(r0, k0):
        out.append(f"🔁 {r0['name']} {lead} が、選んだ時の条件を外れた")
    gap, cheap = (20, .8) if w.get("bought") else (0, 1)
    for c, (r, k) in rows.items():
        if c == lead or c in w.get("own", []) or not passed(r, k):
            continue
        if k["vs_last"] > k0["vs_last"] + gap and k["per"] < k0["per"] * cheap and k["load"] <= max(k0["load"], 0) + 5:
            why = w.get("not_now", {}).get(c)
            out.append(f"{'－' if why else '🔁'} {r['name']} {c} が {r0['name']} {lead} より上（伸び {k['vs_last']:+.0f}% 対 {k0['vs_last']:+.0f}%、PER {k['per']:.1f} 対 {k0['per']:.1f}倍）" + (f"。替えない理由：{why}" if why else "。切り替えを調べる") + ("。決算2回続けてか確かめる" if w.get("bought") else ""))
    old = [f"{r['name']} {c}（{r['date']}）" for c, r in data.items() if ((today or date.today()) - date.fromisoformat(r["date"])).days > 85]
    if old:
        out.append("📄 次の決算が出ているころ：" + "、".join(old))
    return out or [f"✅ 切り替える相手は無い（一番手 {r0['name']} {lead}）"]


def show(data):
    ok, out = table(data)
    pct = lambda v: "－" if v is None else f"{v:+.0f}%"
    print("| 会社 | 決算の発表日 | 残りの計画（ここまで比） | 残りの計画（前年比） | PER（今年度の計画） | 中国 | 両方伸びる |\n|---|---|---|---|---|---|---|")
    for c, r, k, m in ok:
        ch = f"{r['china']}%" if r.get("china") else "未確認"
        per = "－" if k["per"] is None else f"{k['per']:.1f}倍"
        print(f"| {r['name']} {c} | {r['date']} | {pct(k['vs_now'])} | {pct(k['vs_last'])} | {per} | {ch} | {m} |")
    for c, n, why in out:
        print(f"外した：{n} {c}　{why}")


def keep(hist, code, r):
    """決算ごとの数字を消さずに残す（2026-12-29 拓造さん「今後も58社の経時的変化を追って欲しい」）。同じ発表日は上書き"""
    row = {k: r.get(k) for k in ("date", "period", "op", "op_prev", "fy", "fy_growth", "eps")}
    hist[code] = sorted([x for x in hist.get(code, []) if x["date"] != r["date"]] + [row], key=lambda x: x["date"])


def change(rows):
    """前の決算から、会社の今年度の利益の計画がどう動いたか。年度が替わった時は比べない"""
    if len(rows) < 2 or rows[-1]["period"].split(" ")[0] != rows[-2]["period"].split(" ")[0]:
        return None
    return (rows[-1]["fy"] / rows[-2]["fy"] - 1) * 100 if rows[-2]["fy"] > 0 else None


def load_hist():
    if not os.path.exists(HIST):
        return {}
    with open(HIST, encoding="utf-8") as f:
        return json.load(f)


def save_hist(h):
    with open(HIST, "w", encoding="utf-8") as f:
        f.write("{\n" + ",\n".join(f'"{c}": [\n ' + ",\n ".join(json.dumps(x, ensure_ascii=False) for x in v) + "]" for c, v in sorted(h.items())) + "\n}\n")


def load():
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as f:
        return json.load(f)


def save(data):
    with open(PATH, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=1) + "\n")


def _text(src):
    import subprocess
    import tempfile
    import pymupdf
    if not src.startswith("https://"):
        return "\n".join(p.get_text() for p in list(pymupdf.open(src))[:2])
    with tempfile.TemporaryDirectory() as tmp:
        f = os.path.join(tmp, "a.pdf")
        subprocess.run(["curl", "-sSf", "-m", "50", "-o", f, src], check=True)
        return "\n".join(p.get_text() for p in list(pymupdf.open(f))[:2])


def main(a):
    data = load()
    if a[:1] == ["watch"]:
        with open(os.path.join(ROOT, "signals", "pick-watch.json"), encoding="utf-8") as f:
            print("\n".join(watch(data, json.load(f))))
        for c, v in load_hist().items():
            ch = change(v)
            if ch and (date.today() - date.fromisoformat(v[-1]["date"])).days <= 7:
                print(f"{'📈' if ch > 0 else '📉'} {data[c]['name']} {c}：今年度の計画を {ch:+.1f}% 直した（{v[-1]['date']}）")
        return 0
    if a[:1] == ["add"]:
        bad, hist = 0, load_hist()
        for src in a[1:]:
            try:
                code, new = parse(_text(src))
            except Exception as e:
                print(f"❌ {src}：{e}")
                bad = 1
                continue
            old = {k: v for k, v in data.get(code, {}).items() if k not in ("next", "note")}
            if old.get("date", "") > new["date"]:
                print(f"－ {new['name']} {code}：もっと新しい決算が入っている")
                continue
            data[code] = {**old, **new, **({"src": src} if src.startswith("https://") else {})}
            keep(hist, code, data[code])
            c = change(hist[code])
            if c is not None:
                print(f"   会社の今年度の計画：前の決算から {c:+.1f}%" + ("（上げた）" if c > 0 else "（下げた）" if c < 0 else "（同じ）"))
            print(f"✅ {new['name']} {code} {new['date']} {new['period']} 営業利益 {new['op']:,.0f}／通期 {new['fy']:,.0f} 百万円 1株利益 {new['eps']}")
        save(data)
        save_hist(hist)
        return bad
    if a[:1] == ["price"]:
        day = date.fromisoformat(a[1]).isoformat()
        for x in a[2:]:
            c, v = x.split("=")
            data[c].update(price=float(v), price_date=day)
        save(data)
    elif a[:1] == ["set"]:
        for x in a[2:]:
            k, v = x.split("=", 1)
            if k not in ("china", "china_src", "next", "note", "name"):
                raise SystemExit(f"項目が違う：{k}")
            data[a[1]][k] = float(v) if k == "china" else v
        save(data)
    show(data)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
