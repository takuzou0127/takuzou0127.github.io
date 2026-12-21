# -*- coding: utf-8 -*-
"""
SEC の届け出の本文を読む（2026-12-21 拓造さん「はい、伝えてよい」）

www.sec.gov は、自動で読む人に連絡先を名乗るよう求めている。連絡先は拓造さんが自分で環境変数 SEC_CONTACT に登録した物だけを使う。
連絡先は sec.gov にだけ送る。画面・記録・このリポジトリには出さない。
  python tools/sec-read.py <会社の番号> <この日から> <保存フォルダ>   例：2120882（SKハイニックス） 2026-10-14 C:/.../skh
保存フォルダはリポジトリの外にする。403 が返ったらそこで止まる（回り込まない）
"""
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")


class NoRedirect(urllib.request.HTTPRedirectHandler):   # 別のサイトへ連絡先を持って行かない
    def redirect_request(self, *a):
        return None


OPEN = urllib.request.build_opener(NoRedirect)


def get(url, contact):
    u = urllib.parse.urlparse(url)
    if u.scheme != "https" or u.hostname not in ("www.sec.gov", "data.sec.gov"):
        raise ValueError("sec.gov 以外には送らない")
    time.sleep(0.2)
    with OPEN.open(urllib.request.Request(url, headers={"User-Agent": contact}), timeout=40) as r:
        return r.read().decode("utf-8", "replace")


def text(t):
    t = re.sub(r"(?i)</(p|div|tr|h\d)>|<br[^>]*>", "\n", t)
    t = re.sub(r"[ \xa0\t]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))
    return re.sub(r"\n\s*\n+", "\n", t)


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    contact = os.environ.get("SEC_CONTACT", "").strip()
    if not contact:
        sys.exit("SEC_CONTACT が未登録。拓造さんに登録を頼む（Claude は登録しない）")
    cik, since, out = int(sys.argv[1]), sys.argv[2], sys.argv[3]
    os.makedirs(out, exist_ok=True)
    r = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", contact))["filings"]["recent"]
    for a, d, f, p in zip(r["accessionNumber"], r["filingDate"], r["form"], r["primaryDocument"]):
        if d < since:
            continue
        base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{a.replace('-', '')}/"
        try:
            items = json.loads(get(base + "index.json", contact))["directory"]["item"]
            names = [p] + [x["name"] for x in items if re.search(r"ex\d+.*\.htm$", x["name"]) and x["name"] != p]
            for n in names:
                t = text(get(base + n, contact))
                with open(os.path.join(out, f"{d}_{os.path.basename(n)}.txt"), "w", encoding="utf-8") as w:
                    w.write(base + n + "\n" + t)
                print(d, f, n, len(t), "|", re.sub(r"\s+", " ", t[t.lower().find("form 40-f") + 9:])[:200])
        except urllib.error.HTTPError as e:
            sys.exit(f"{d} {f}：SEC が断った（{e.code}）。ここで止める")


if __name__ == "__main__":
    main()
