# -*- coding: utf-8 -*-
"""
米国政府の「正式な決定」を、公式の原本から拾う（2026-12-27 拓造さん「この戦略に重要なニュースを入れる仕組みはできないか？トランプ大統領の話など」）
  python3 tools/gov-news.py [何日分（既定3）]
見る所：ホワイトハウスの大統領令など・声明（公式の配信）、官報（Federal Register の公式 API、輸出規制の役所 BIS と、題名に半導体がある物）
大統領の取材・SNS での発言はここには出ない。発言は報道で確かめ、「発言」と書いて分ける（events.md「重要ニュース」）。
何も保存しない。読めなかった所は ❌ と出す（「新しい物は無い」と取り違えない）。
"""
import html
import json
import re
import subprocess
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

JST = timezone(timedelta(hours=9))
BILLS = {"S. 6088": "半導体の輸出規制の法案（SK 000660 を売る合図・TEL 8035）"}
STRONG = re.compile(r"semiconductor|microchip|\bchips?\b|integrated circuit|export control|export administration|entity list|data cent(?:er|re)|artificial intelligence|\bAI\b|hynix|samsung|nvidia|micron\b|tokyo electron|murata", re.I)
TITLE = re.compile(r"tariff|section (?:232|301)|adjusting imports|reciprocal|trade|china|chinese|taiwan|japan|korea|federal reserve", re.I)
WH = {"大統領令など": "https://www.whitehouse.gov/presidential-actions/feed/", "声明・署名の知らせ": "https://www.whitehouse.gov/briefings-statements/feed/"}
FR = "https://www.federalregister.gov/api/v1/documents.json?"


def get(url):
    return subprocess.run(["curl", "-sSfL", "-m", "40", url], check=True, capture_output=True).stdout


def bill(text):
    """見張っている法案の番号があれば返す（S.6088 / S. 6088 / S 6088。H.R.6088 や S.60881 は別物）"""
    for b in BILLS:
        n = b.split()[1]
        if re.search(rf"(?<![\w.])S\.?\s*{n}(?!\d)", text):
            return b
    return None


def classify(title, body):
    """（重さ, 理由）。0＝関係なし"""
    b = bill(title) or bill(body)
    if b:
        return 3, BILLS[b]
    m = STRONG.search(title)
    if m:
        return 2, f"題名に {m[0]}"
    m = TITLE.search(title)
    if m:
        return 2, f"題名に {m[0]}"
    m = re.search(r"semiconductor|export control|entity list|hynix", body, re.I)
    return (1, f"本文に {m[0]}") if m else (0, "")


def feed(raw):
    out = []
    for i in ET.fromstring(raw).iter("item"):
        body = i.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or i.findtext("description") or ""
        text = html.unescape(re.sub(r"<[^>]+>", " ", body))
        out.append((parsedate_to_datetime(i.findtext("pubDate")), html.unescape(i.findtext("title")), i.findtext("link"), text))
    if not out:
        raise ValueError("記事が1件も無い（形が変わったかもしれない）")
    return out


def main(days):
    now = datetime.now(JST)
    since, rows, bad, seen = now - timedelta(days=days), [], [], set()
    for name, url in WH.items():
        try:
            items = feed(get(url))
            print(f"✅ ホワイトハウス {name}：一番新しい物 {max(i[0] for i in items).astimezone(JST):%m/%d %H:%M}（日本時間）")
            if min(i[0] for i in items) > since:
                bad.append(f"{name}：配信に {days}日前までの物が残っていない（古い分は見落としがありうる）")
        except Exception as e:
            bad.append(f"ホワイトハウス {name}：{e}")
            continue
        for d, t, link, text in items:
            w, why = classify(t, text)
            if d >= since and w and link not in seen:
                seen.add(link)
                rows.append((w, f"{d.astimezone(JST):%Y-%m-%d %H:%M}", "ホワイトハウス", t, link, why))
    for cond in ({"conditions[agencies][]": "industry-and-security-bureau"}, {"conditions[term]": "semiconductor"}):
        q = {**cond, "conditions[publication_date][gte]": (date.today() - timedelta(days=days + 1)).isoformat(), "per_page": 100, "order": "newest"}
        fields = [("fields[]", f) for f in ("title", "publication_date", "html_url", "type", "abstract")]
        name = "輸出規制の役所" if "conditions[agencies][]" in q else "半導体"
        try:
            j = json.loads(get(FR + urllib.parse.urlencode(list(q.items()) + fields)))
            n = j["count"]
            print(f"✅ 官報 {name}：{n}件")
            if n > 100:
                bad.append(f"官報 {name}：{n}件のうち新しい100件だけ見た")
        except Exception as e:
            bad.append(f"官報 {name}：{e}")
            continue
        for r in j.get("results") or []:
            w, why = classify(r["title"], r.get("abstract") or "")
            if w and r["html_url"] not in seen:
                seen.add(r["html_url"])
                rows.append((w, r["publication_date"], f"官報 {r['type']}", r["title"], r["html_url"], why))
    for b in bad:
        print(f"❌ {b}")
    print(f"\n直近{days}日の、持ち株に関わりうる正式な文書：{len(rows)}件")
    for w, d, src, t, link, why in sorted(rows, key=lambda r: (-r[0], r[1]), reverse=False):
        print(f"{'🚨' if w == 3 else '・'} {d} {src}｜{t}（{why}）\n   {link}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 3))
