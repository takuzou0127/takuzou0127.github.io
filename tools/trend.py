# -*- coding: utf-8 -*-
"""
金利と為替の流れを、公式の発表元だけから読む（2026-12-28 拓造さん「今の情勢や経済のトレンドがわからない」）
  python3 tools/trend.py
米10年・2年の金利＝米財務省／日本10年＝日本の財務省／ドル円＝FRB（週1回まとめて更新）／FRB・日銀の新しい発表
何も保存しない。読めない所は ❌ と出す。書き方は events.md【経済の流れ】。
"""
import csv
import html
import re
import subprocess
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

JST = timezone(timedelta(hours=9))


def get(url):
    return subprocess.run(["curl", "-sSfL", "-m", "40", url], check=True, capture_output=True).stdout


def ust(text, col):
    return sorted((datetime.strptime(r["Date"], "%m/%d/%Y").date(), float(r[col])) for r in csv.DictReader(text.splitlines()) if r.get(col))


def jgb(text):
    out = []
    for r in csv.reader(text.splitlines()):
        m = re.fullmatch(r"R(\d+)\.(\d+)\.(\d+)", r[0]) if r else None
        if m and len(r) > 10 and re.fullmatch(r"[\d.]+", r[10]):
            out.append((date(2018 + int(m[1]), int(m[2]), int(m[3])), float(r[10])))
    return sorted(out)


def fx(text):
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)))
    return sorted((datetime.strptime(d.title(), "%d-%b-%y").date(), float(v)) for d, v in re.findall(r"(\d{1,2}-[A-Za-z]{3}-\d{2}) (\d+\.\d+)", t))


def compare(rows, flat, today):
    """最新・1週間前・約1か月前と、1か月の向き。30日前の行が無ければ一番古い行と比べる"""
    if not rows:
        raise ValueError("数字が無い")
    d, v = rows[-1]

    def before(n):
        old = [r for r in rows if r[0] <= d - timedelta(days=n)]
        return old[-1] if old else rows[0]
    w, m = before(7), before(30)
    diff = v - m[1]
    way = "横ばい" if abs(diff) < flat else "上がっている" if diff > 0 else "下がっている"
    stale = "（⚠️ 8日より古い）" if (today - d).days > 8 else ""
    return f"{v:g}（{d:%m/%d}）{stale}｜1週間前 {w[1]:g}（{w[0]:%m/%d}）｜前の月 {m[1]:g}（{m[0]:%m/%d}）→ {way}"


def streak(rows, line):
    """最新から数えて、線を超えている日が何営業日続いているか"""
    n = 0
    for _, v in reversed(rows):
        if v <= line:
            break
        n += 1
    return n


def main():
    now = datetime.now(JST)
    y = now.year
    base = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{0}/all?type=daily_treasury_yield_curve&field_tdr_date_value={0}&page&_format=csv"

    def us(col):
        try:
            rows = ust(get(base.format(y)).decode("utf-8-sig"), col)
        except subprocess.CalledProcessError:
            if now.month > 1:
                raise
            rows = []  # 年明けは、その年の表がまだ無い（404）。前の年の表だけで見る
        return rows if now.month > 2 else ust(get(base.format(y - 1)).decode("utf-8-sig"), col) + rows
    mof = "https://www.mof.go.jp/jgbs/reference/interest_rate/"

    def jp():
        return sorted(set(jgb(get(mof + "data/jgbcm_all.csv").decode("cp932")) + jgb(get(mof + "jgbcm.csv").decode("cp932"))))
    for name, f, flat in [("米国10年の金利 %（米財務省）", lambda: us("10 Yr"), 0.1), ("米国2年の金利 %（米財務省）", lambda: us("2 Yr"), 0.1),
                          ("日本10年の金利 %（日本の財務省）", jp, 0.07),
                          ("ドル円（FRB）", lambda: fx(get("https://www.federalreserve.gov/releases/h10/hist/dat00_ja.htm").decode("utf-8", "ignore")), 1.5)]:
        try:
            rows = f()
            print(f"✅ {name}：{compare(rows, flat, now.date())}")
            if name.startswith("米国10年"):
                n = streak(rows, 5.0)
                print(f"   5%超が続く日数：{n}営業日" + ("　🚨 10日以上＝S&P500の判定を中立へ見直す" if n >= 10 else "（10日で見直し）"))
        except Exception as e:
            print(f"❌ {name}：読めなかった（{type(e).__name__}: {e}）")
    for name, url, key in [("FRB", "https://www.federalreserve.gov/feeds/press_monetary.xml", ""), ("日銀", "https://www.boj.or.jp/rss/whatsnew.xml", "金融政策|政策金利|短観|展望レポート|主な意見|議事要旨|総裁")]:
        try:
            items = [(parsedate_to_datetime(i.findtext("pubDate").strip()).astimezone(JST), i.findtext("title").strip(), i.findtext("link").strip()) for i in ET.fromstring(get(url)).iter("item")]
            hit = [i for i in items if re.search(key, i[1])][:3]
            print(f"✅ {name}の発表（配信 {len(items)}件）" + ("" if hit else "：金融政策の新しい物は無し"))
            for d, t, u in hit:
                print(f"   {d:%m/%d %H:%M} {t} {u}")
        except Exception as e:
            print(f"❌ {name}の発表：読めなかった（{type(e).__name__}: {e}）")


if __name__ == "__main__":
    main()
