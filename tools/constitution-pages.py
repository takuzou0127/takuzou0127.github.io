# -*- coding: utf-8 -*-
"""
constitution.md（憲法・正本）から、ピン止め用の2枚のページを作る。
  （どちらも一番上に「大前提」）
  株式投資の憲法 … 第1〜10条・第12条・履歴
  レントゲン撮影の憲法 … 第11条 ＋ 共通の約束（第3条 答え方・第5条 確からしさ・第12条 記録）
正本は constitution.md だけ。ページは毎回ここから作り直すので、追加・変更は constitution.md に書く。
2026-12-06 拓造さん「株式投資の憲法とレントゲン撮影の憲法を各々ピン止め。追加事項も再確認もあるので目に付きやすい所に」
使い方：python tools/constitution-pages.py 出力フォルダ
"""
import html, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "constitution.md")
OUT = sys.argv[1] if len(sys.argv) > 1 else "."
text = open(SRC, encoding="utf-8").read()

head, rest = text.split("\n## ", 1)
secs = {}
for s in ("## " + rest).split("\n## "):
    s = s.lstrip("# ").rstrip().rstrip("-").rstrip()
    title, body = s.split("\n", 1)
    m = re.match(r"第(\d+)条", title)
    key = int(m.group(1)) if m else ("大前提" if title.startswith("大前提") else title.strip())
    secs[key] = (title.strip(), body.strip())


def inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    t = re.sub(r"(https?://[^\s）)]+)", r'<a href="\1">\1</a>', t)
    return t


def md(body):
    out, stack = [], []
    for line in body.splitlines():
        if not line.strip() or line.strip() == "---":
            continue
        m = re.match(r"^(\s*)(-|\d+\.)\s+(.*)", line)
        if m:
            depth = len(m.group(1)) // 2
            tag = "ol" if m.group(2)[0].isdigit() else "ul"
            while len(stack) > depth + 1 or (len(stack) == depth + 1 and stack[-1] != tag):
                out.append(f"</li></{stack.pop()}>")
            if len(stack) < depth + 1:
                out.append(f"<{tag}>"); stack.append(tag)
            else:
                out.append("</li>")
            out.append(f"<li>{inline(m.group(3))}")
        else:
            while stack:
                out.append(f"</li></{stack.pop()}>")
            out.append(f"<p>{inline(line.strip())}</p>")
    while stack:
        out.append(f"</li></{stack.pop()}>")
    return "\n".join(out).replace("<ul></li>", "<ul>").replace("<ol></li>", "<ol>")


def section(key, note=""):
    t, b = secs[key]
    sid = f"a{key}" if isinstance(key, int) else ("premise" if key == "大前提" else "hist")
    return f'<section id="{sid}"><h2>{inline(t)}</h2>{note}{md(b)}</section>'


def page(title, lead, keys, accent, extra=""):
    nav = '<a href="#premise">大前提</a>' + "".join(f'<a href="#{"a"+str(k) if isinstance(k,int) else "hist"}">{"第"+str(k)+"条" if isinstance(k,int) else "履歴"}</a>' for k in keys)
    body = "".join(section(k) for k in keys)
    pre = md(head.split("\n", 1)[1]) if "\n" in head else ""
    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Zen+Kaku+Gothic+New:wght@400;700&display=swap" rel="stylesheet">
<style>
/* VOICE: 静かで正式。読み返すための約束の文
   IDEA: 一枚の綴じた規約書。条ごとに見出し
   PICTURE: なし（文字が主役）。上の帯に題と最終更新
   COLOUR and TYPE: 白地に墨、差し色1つ／Zen Kaku Gothic New、本文17px・補足16px・見出し20〜24px
   LAYOUT: 1段組 最大720px、条へ飛ぶ目次を1行 */
:root{{color-scheme:light dark;--bg:light-dark(#ffffff,#121417);--ink:light-dark(#1b1d21,#e9eaec);--sub:light-dark(#555b63,#a9afb7);--line:light-dark(#e3e5e8,#2a2e34);--ac:{accent}}}
:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:var(--bg);color:var(--ink);font:17px/1.8 "Zen Kaku Gothic New","Hiragino Sans","Meiryo",sans-serif;overflow-x:clip}}
header{{background:var(--ac);color:#fff;padding:clamp(28px,5vw,56px) max(5vw,16px) 24px}}
header h1{{margin:0;font-size:clamp(26px,5vw,36px);line-height:1.25}}
header p{{margin:.6em 0 0;font-size:16px;opacity:.92;max-width:720px}}
nav{{position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--line);overflow-x:auto;white-space:nowrap;padding:8px max(5vw,16px);z-index:2}}
nav a{{display:inline-block;padding:8px 10px;min-height:44px;line-height:28px;color:var(--ac);text-decoration:none;font-size:16px}}
main{{max-width:760px;margin:0 auto;padding:8px max(5vw,16px) 64px}}
section{{border-bottom:1px solid var(--line);padding:20px 0}}
h2{{font-size:22px;line-height:1.4;margin:0 0 8px;color:var(--ink)}}
p,li{{font-size:17px}} ul,ol{{padding-inline-start:1.4em;margin:.3em 0}} li{{margin:.25em 0}}
strong{{color:var(--ac)}} code{{font-size:16px;overflow-wrap:anywhere}}
a{{color:var(--ac);overflow-wrap:anywhere}}
.pre{{color:var(--sub);font-size:16px}} .pre p{{font-size:16px}}
.note{{font-size:16px;color:var(--sub);margin:.2em 0 .6em}}
footer{{font-size:16px;color:var(--sub);max-width:760px;margin:0 auto;padding:0 max(5vw,16px) 48px}}
#premise{{border:2px solid var(--ac);border-radius:8px;padding:16px;margin:16px 0}}
html{{scroll-padding-top:72px}}
</style></head><body>
<header><h1>{title}</h1><p>{lead}</p></header>
<nav>{nav}</nav>
<main>{section("大前提")}<div class="pre">{pre}</div>{extra}{body}</main>
<footer>正本：GitHub の constitution.md。このページはそこから自動で作り直す。追加・変更は「憲法に足して」と頼めば、正本を直してこのページも更新する。</footer>
</body></html>"""


os.makedirs(os.path.join(OUT, "stock"), exist_ok=True)
os.makedirs(os.path.join(OUT, "xray"), exist_ok=True)
stock_keys = [k for k in secs if isinstance(k, int) and k != 11] + [k for k in secs if not isinstance(k, int) and k != "大前提"]
open(os.path.join(OUT, "stock", "index.html"), "w", encoding="utf-8").write(
    page("株式投資の憲法", "音響機器を買うお金を、1年で取りにいくための約束。迷ったらここに戻る。", stock_keys, "#1f4e79"))
xnote = '<p class="note">第11条がレントゲンの本体。その下は、株と共通の約束（答え方・確からしさ・記録）。</p>'
open(os.path.join(OUT, "xray", "index.html"), "w", encoding="utf-8").write(
    page("レントゲン撮影の憲法", "解剖を3次元でとらえ、撮影を見直すための約束。", [11, 3, 5, 12], "#0f6b5c", xnote))
print("ok", sorted(k for k in secs if isinstance(k, int)))
