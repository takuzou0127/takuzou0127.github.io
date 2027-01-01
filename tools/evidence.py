# -*- coding: utf-8 -*-
"""
銘柄を推す前の確認（2026-12-21 拓造さん「入力情報が浅い状態で推論しないでくれといったはずだ」）

12/20 に「会社の決算短信を読むまで買わない」と決めたのに、止める仕組みが無く、12/21 に村田を未読のまま勧めた。その再発を止める。
  python tools/evidence.py            … 全部の表
  python tools/evidence.py 6752 ...   … その銘柄だけ。1つでも足りなければ終了コード1（＝推さない）
  python tools/evidence.py rank      … 順位。45日以内で、直近の決算・急落より後の目標だけで上げ幅を出す。3社に足りない銘柄は順位に入れない（2026-12-27「どうしてこうも古い情報で進められた」）
  python tools/evidence.py swap 5801 6981 … 入れ替え（売る側・買う側）。両方の確認がそろわないと推さない
記録は signals/evidence.json。決まりの本文は events.md の「Claude が銘柄を推すルール」。載っていない銘柄は「未確認」。PC では tools/job.py の stop-hook も最後の返答を調べる。
"""
import json
import os
import re
import sys
from datetime import date, timedelta
from statistics import median

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITEMS = (("targets", "名前と日付のある目標3社（予想する会社が6社以下の銘柄は2社）"), ("docs", "会社の決算資料を読んだ"), ("per", "PERを自分で計算"),
         ("against", "外れる理由3つを確かめた"))
# 買いを勧める言い方。見送り・未確認・過去の話は _NOT で外す
_PUSH = re.compile(r"第一候補|一押し|注文してOK|注文してよい|買ってOK|買ってよい|買い増し(?:ましょう|てください|をすすめ|が良い|がよい)|買いを(?:勧め|すすめ|推し)ます|買うのが(?:良い|よい)|次の入金は"
                   r"|(?:入れ替え|乗り換え)(?:ましょう|てください|をすすめ|を勧め|るのが(?:良い|よい|ベスト)|が(?:良い|よい|ベスト))|売って(?:OK|よい|ください)|全部売りましょう")
_NOT = re.compile(r"未確認|未読|取り消|外し|外す|待つ|待っ|見送|買わない|買いません|推さない|推しません|推せません|ではない|ではありません|した$|ました$|でした$")


def load():
    with open(os.path.join(ROOT, "signals", "evidence.json"), encoding="utf-8") as f:
        return json.load(f)


FRESH_DAYS = 45  # これより古い目標は数えない


def fresh_targets(r, today=None):
    """数えてよい目標：証券会社の名前と金額があり、45日以内で、targets.since（直近の決算・急落の日）以降の物。1社は最新の1つだけ"""
    t = r.get("targets", {})
    start = max(((today or date.today()) - timedelta(days=FRESH_DAYS)).isoformat(), t.get("since", ""))
    end = (today or date.today()).isoformat()
    latest = {}
    for x in sorted(t.get("list", []), key=lambda x: x["date"]):
        if x.get("firm") and x["date"] <= end:
            latest[x["firm"]] = x
    return [x for x in latest.values() if x["date"] >= start and x.get("target")]


FEW = 6  # 予想する証券会社がこの数以下なら、目標は2社でよい（2027-01-02 拓造さん「構わない」）


def need(r):
    """必要な目標の数。targets.analysts（予想する会社の数）が書いていない銘柄は3社のまま"""
    n = r.get("targets", {}).get("analysts")
    return 2 if n and n <= FEW else 3


def targets_ok(r, today=None):
    return len(fresh_targets(r, today)) >= need(r)


def rank(data, today=None):
    """（順位に入る物, 入らない物）。上げ幅は新しい目標の中央値"""
    ok, ng = [], []
    for c, r in data.items():
        if not isinstance(r, dict) or not r.get("targets", {}).get("list"):
            continue
        f, price = fresh_targets(r, today), r.get("price", {}).get("value")
        up = (median(x["target"] for x in f) / price - 1) * 100 if f and price else None
        (ok if len(f) >= need(r) and up is not None else ng).append((c, r["name"], len(f), up))
    return sorted(ok, key=lambda x: -x[3]), ng


def missing(code, data, today=None):
    """足りない確認の一覧（空なら推してよい）。次の決算の日を過ぎた資料は、読んでいない扱い"""
    today = (today or date.today()).isoformat()
    r = data.get(code)
    if not isinstance(r, dict):
        return [label for _, label in ITEMS]
    return [label for k, label in ITEMS
            if (not targets_ok(r, date.fromisoformat(today)) if k == "targets" else not r.get(k, {}).get("ok"))
            or r.get(k, {}).get("expires", "9999") <= today]


def unsupported(sentences, data, today=None):
    """買いを勧めている文のうち、確認が足りない銘柄（日本株・韓国株の番号つき）の物を返す"""
    out = []
    for s in sentences:
        body = s.rstrip("。！! ")
        if not _PUSH.search(body) or _NOT.search(body):
            continue
        for code in re.findall(r"(?<![\d,.¥$₩])(\d{6}|\d{4}|\d{3}[A-Z])(?![\d,.年円%株社])", body):
            m = missing(code, data, today)
            if m and not re.fullmatch(r"20[2-3]\d", code):
                out.append((s, code, m))
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    d = load()
    if sys.argv[1:2] == ["rank"]:
        good, short = rank(d)
        for i, (c, n, k, up) in enumerate(good, 1):
            print(f"{i}位 {n} {c}  {up:+.0f}%（新しい目標 {k}社の中央値）")
        for c, n, k, up in short:
            print(f"－ 順位に入れない  {n} {c}  新しい目標 {k}社" + (f"（参考 {up:+.0f}%）" if up is not None else ""))
        sys.exit(0)
    swap = sys.argv[1:2] == ["swap"]
    codes = sys.argv[2 if swap else 1:] or [k for k in d if not k.startswith("_")]
    bad = 0
    for c in codes:
        m = missing(c, d)
        bad += bool(m)
        print(f"{'✅ 推してよい' if not m else '❌ 未確認＝推さない'}  {(d.get(c) or {}).get('name', '（記録なし）')} {c}" + (f"  足りない：{'・'.join(m)}" if m else ""))
    if swap:
        print("→ 両方そろった。同じ表（業績の伸び・PER・財務・目標の向き・弱点）で比べてから推す" if not bad else "→ そろっていないので、入れ替えは推さない")
    sys.exit(1 if bad else 0)
