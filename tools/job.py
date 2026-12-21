# -*- coding: utf-8 -*-
"""
長い作業（ダウンロード・取り込み・計算）の「途中」を、黙って終わらせないための仕組み。

2026-12-13 拓造さん「終わっていないなら、終わっていない途中の画面で終わってほしい。
終わったとも、終わっていないとも言わない。これは問題だ。仕組みを善処してほしい」
きっかけ：12/9 に VSD の CT 5人分のダウンロードを始めたが、終わったかどうかを
誰にも言わないまま止まっていた。

台帳は jobs.json（このリポジトリの main。クラウドからも読める）。

使い方（Claude が作業の中で呼ぶ）：
  python tools/job.py start  <id> "<何の作業か>" [--check-dir DIR --count N] [--check-file FILE]
  python tools/job.py note   <id> "<どこまで進んだか>"        例 "5人中2人 取得済み"
  python tools/job.py done   <id>       ← 確かめ方（--check-*）を満たさないと「済み」にしない
  python tools/job.py fail   <id> "<理由>"
  python tools/job.py drop   <id> "<やめた理由>"            （拓造さんの了承があった時だけ）
  python tools/job.py status            未完了の一覧
  python tools/job.py todo   <id> "<何の作業か>"    まだ始めていない作業を「未着手」で載せる（始めたら note で「途中」になる）
  python tools/job.py need   <id> "<拓造さんがやること>"   無くなったら "" を渡して消す
  python tools/job.py first  <id>       一番急ぐ物にする
  python tools/job.py morning           毎朝6:15の通知に入れる3行（2026-12-21 拓造さん「はい、足して」。
                                        台帳に載っていても見張りが読まず、リマインドが無かったため）

フック（PC の ~/.claude/settings.json の "hooks"）：
  "SessionStart": 未完了の一覧を会話の頭に入れる（Claude が最初に伝える）
  "Stop":         Claude が答え終わる時に調べ、次の時は止めて書き直させる
                  ① 未完了の作業があるのに、返答の最後に【未完了】の表が無い
                     （会話の最初の返答・裏の作業を始めた返答・台帳を触った返答・
                       その作業の話をした返答だけ。株の話などには付けさせない）
                  ② この返答の中で裏の作業（run_in_background）を始めたのに、台帳に載せていない
                  ③ 最後の返答に「この後〜に進みます」「終わったら報告します」などの予告があり、
                     その作業が台帳（未完了）に無い（2026-12-13 拓造さん。12/9 に
                     「足の5人分のまとめに進みます」と何度も言って実行しなかったため）。
                     書き直しても残っていれば、もう1回だけ止める
  試験：python tools/test_job.py
"""
import json
import os
import re
import subprocess
import sys
from datetime import datetime

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(REPO, "jobs.json")
OPEN = ("未着手", "実行中", "途中", "失敗", "不明")
MARK = "【未完了】"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def load():
    if not os.path.exists(LEDGER):
        return {"jobs": []}
    with open(LEDGER, encoding="utf-8") as f:
        return json.load(f)


def save(data, msg):
    with open(LEDGER, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    sync(msg)


def sync(msg):
    """main に入れる。失敗しても台帳はローカルに残る（その旨を表示）。"""
    def git(*a):
        return subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=60)
    try:
        git("add", "jobs.json")
        if git("diff", "--cached", "--quiet").returncode == 0:
            return
        git("commit", "-q", "-m", "jobs: " + msg)
        git("pull", "-q", "--rebase", "--autostash")
        r = git("push", "-q")
        if r.returncode != 0:
            print("（注意）jobs.json を push できなかった。ローカルには記録済み：" + r.stderr.strip()[:200])
    except Exception as e:  # git が無い・ネット不通など
        print("（注意）jobs.json を push できなかった：%s" % e)


def find(data, jid):
    for j in data["jobs"]:
        if j["id"] == jid:
            return j
    sys.exit("台帳に %s が無い（python tools/job.py status で確認）" % jid)


def check(job):
    """完了の確かめ方を実際に調べる。(満たしたか, 説明)"""
    c = job.get("check") or {}
    if not c:
        return True, "確かめ方の指定なし"
    if c.get("file"):
        p = c["file"]
        ok = os.path.isfile(p) and os.path.getsize(p) > 0
        return ok, "%s が%s" % (p, "ある" if ok else "無い／空")
    if c.get("dir"):
        d, n = c["dir"], int(c.get("count", 1))
        have = len([x for x in os.listdir(d) if not x.startswith(".")]) if os.path.isdir(d) else 0
        return have >= n, "%s に %d / %d 件" % (d, have, n)
    return True, ""


def table(jobs):
    rows = ["| 作業 | 状態 | どこまで | 最終更新 |", "|---|---|---|---|"]
    for j in jobs:
        rows.append("| %s（%s） | %s | %s | %s |" % (
            j["title"], j["id"], j["state"], j.get("progress", "—"), j["updated"]))
    return "\n".join(rows)


def open_jobs(data):
    return [j for j in data["jobs"] if j["state"] in OPEN]


def morning(data):
    """毎朝の通知に入れる3行。未完了が無ければ空。"""
    o = open_jobs(data)
    if not o:
        return ""
    new = sum(j["state"] == "未着手" for j in o)
    order = {"失敗": 0}
    top = sorted(o, key=lambda j: (not j.get("first"), order.get(j["state"], 1), j.get("started", "")))[0]
    title = re.split(r"[。①（(]", top["title"])[0].strip("、 ") if len(top["title"]) > 40 else top["title"]
    title = top.get("short") or title
    needs = ["%s（%s）" % (j["need"], j["id"]) if len(o) > 1 else j["need"] for j in o if j.get("need")]
    return "\n".join([
        "🟠 未着手 %d件・途中 %d件" % (new, len(o) - new),
        "一番急ぐ物：%s（%s・最終更新 %s）" % (title, top["state"], top["updated"][:10]),
        "拓造さんがやること：%s" % ("／".join(needs) if needs else "ありません（Claude が進める）")])


# ---------- 手で呼ぶコマンド ----------
def cmd(argv):
    data = load()
    op = argv[0] if argv else "status"
    if op == "start":
        jid, title = argv[1], argv[2]
        chk = {}
        if "--check-dir" in argv:
            chk["dir"] = argv[argv.index("--check-dir") + 1]
            chk["count"] = int(argv[argv.index("--count") + 1]) if "--count" in argv else 1
        if "--check-file" in argv:
            chk["file"] = argv[argv.index("--check-file") + 1]
        data["jobs"] = [j for j in data["jobs"] if j["id"] != jid]
        data["jobs"].append({"id": jid, "title": title, "state": "実行中", "progress": "開始",
                             "check": chk, "started": now(), "updated": now(), "log": []})
        save(data, "%s を開始" % jid)
        print("台帳に載せた：%s（%s）" % (title, jid))
    elif op in ("note", "fail", "drop"):
        j = find(data, argv[1])
        text = argv[2] if len(argv) > 2 else ""
        j["state"] = {"note": "途中", "fail": "失敗", "drop": "中止"}[op]
        j["progress"] = text or j.get("progress", "")
        j["updated"] = now()
        j["log"].append("%s %s：%s" % (now(), j["state"], text))
        save(data, "%s %s" % (j["id"], j["state"]))
        print("%s → %s：%s" % (j["id"], j["state"], text))
    elif op == "done":
        j = find(data, argv[1])
        ok, why = check(j)
        if not ok:
            j["state"], j["progress"], j["updated"] = "途中", why, now()
            j["log"].append("%s 済みにしようとしたが確かめ方を満たさない：%s" % (now(), why))
            save(data, "%s まだ途中" % j["id"])
            sys.exit("まだ済みではない：%s（途中のままにした）" % why)
        j["state"], j["progress"], j["updated"] = "済み", why, now()
        j["log"].append("%s 済み：%s" % (now(), why))
        save(data, "%s 済み" % j["id"])
        print("済み：%s（%s）" % (j["title"], why))
    elif op == "todo":
        jid, title = argv[1], argv[2]
        if any(j["id"] == jid for j in data["jobs"]):
            sys.exit("%s はもう台帳にある" % jid)
        data["jobs"].append({"id": jid, "title": title, "state": "未着手", "progress": "まだ始めていない",
                             "check": {}, "started": now(), "updated": now(), "log": []})
        save(data, "%s 未着手" % jid)
        print("台帳に載せた（未着手）：" + title)
    elif op in ("need", "first"):
        j = find(data, argv[1])
        if op == "need":
            j["need"] = argv[2]
        else:
            for x in data["jobs"]:
                x.pop("first", None)
            j["first"] = True
        save(data, "%s %s" % (j["id"], op))
        print(morning(data))
    elif op == "morning":
        print(morning(data) or "未着手・途中の作業はない（通知に入れない）")
    elif op == "status":
        o = open_jobs(data)
        print(table(o) if o else "未完了の作業はない")
    else:
        sys.exit(__doc__)


# ---------- フック ----------
def last_turn(transcript):
    """最後の拓造さんの発言より後の、Claude の文章と道具の呼び出し。"""
    lines = []
    try:
        with open(transcript, encoding="utf-8") as f:
            for ln in f:
                try:
                    lines.append(json.loads(ln))
                except ValueError:
                    pass
    except OSError:
        return "", [], False
    start = 0
    for i, e in enumerate(lines):
        m = e.get("message") or {}
        if e.get("type") == "user" and m.get("role") == "user":
            c = m.get("content")
            is_tool_result = isinstance(c, list) and any(
                isinstance(b, dict) and b.get("type") == "tool_result" for b in c)
            if not is_tool_result:
                start = i
    texts, bg, touched = [], [], False
    for e in lines[start:]:
        m = e.get("message") or {}
        if e.get("type") != "assistant":
            continue
        c = m.get("content")
        if isinstance(c, str):
            texts.append(c)
            continue
        for b in c or []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text":
                texts.append(b.get("text", ""))
            elif b.get("type") == "tool_use":
                inp = b.get("input") or {}
                if "job.py" in json.dumps(inp, ensure_ascii=False):
                    touched = True
                if inp.get("run_in_background"):
                    bg.append(inp.get("description") or str(inp.get("command", ""))[:80])
    final = texts[-1] if texts else ""
    return final, bg, touched


# 予告＝Claude が自分で「これからやる」と言い切る文。拓造さんへのお願い・株の説明・画面の案内は含めない
_WHEN = (r"この後|このあと|その後|そのあと|(?:終わっ|終え|済ん|完了し|届い|そろっ|揃っ)(?:たら|てから)|終わり次第|完了次第"
         r"|次に|次は|続けて|続いて|あとで|後で|後ほど|のちほど|これから|今から|いまから|引き続き|明日")
_ACT = (r"(?:報告|お知らせ|お見せ|確認|計算|整理|点検|登録|実行|生成|判定|反映|検証|記録|追加|更新|公開|比較|作成|作図|ダウンロード)(?:いた)?し"
        r"|お伝えし|知らせ|伝え|確かめ|進み|進め|取りかかり|取り掛かり|移り|始め|続け|まとめ|測り|比べ|調べ|作り|直し|書き|出し|送り|試し|行い|やり|見")
_END = r"(?:ます|る予定です|ていきます|ておきます)(?:ね)?$"
_PROMISE = (
    re.compile(r"(?:%s).*(?:%s)%s" % (_WHEN, _ACT, _END)),
    re.compile(r"(?:報告し|お知らせし|お見せし|に進み|に取りかかり|に取り掛かり|に移り)ます(?:ね)?$"),
    re.compile(r"(?:%s).*(?:予定|つもり)です$" % _WHEN),
)
_NOT_PROMISE = re.compile(
    r"もらえれば|もらえたら|いただければ|いただけれ|いただいてから|くれれば|くだされば|よければ|良ければ|必要なら"  # 拓造さんの返事待ち
    r"|了承|と言えば|と送れば|拓造さんが"
    r"|これからは|これからも|今後|たびに|毎朝|毎日|毎週|毎回|自動"                                    # 続く決まり・予約の作業
    r"|予約済み|登録済み|画面に進み|次の順に進み|→「」に進み|、先に進み|一気に|見送り|教えてください|ので報告し")                                          # 案内・その場の報告
_GENERIC = re.compile(r"ダウンロード|データ|まとめ|計算|報告|確認|確かめ|直し|[0-9０-９/:年月日人分\s]+")


def _sentences(text):
    """表・コード・引用・見出しを除き、文ごとに分ける。「」の中は人に言ってもらう文や題名なので中身を見ない。"""
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    out = []
    for ln in text.split("\n"):
        ln = ln.strip()
        if not ln or ln[0] in "|>#":
            continue
        ln = re.sub(r"「[^」]*」", lambda m: re.sub(r"[。！？!?]", "、", m.group()), ln)  # 「」の中では文を切らない
        for x in re.split(r"(?<=[。！？!?])", ln):
            x = re.sub(r"[*_`]|^\s*(?:[-・]|\d+[.．])\s+", "", x).strip()
            if x:
                out.append(x)
    return out


def _in_ledger(text, jobs):
    """文の中に、未完了の作業の id か、作業名と同じ言葉（4文字以上）があるか。"""
    t = _GENERIC.sub("\n", text)
    for j in jobs:
        if j["id"] in text:
            return True
        title = _GENERIC.sub("\n", j["title"])
        for i in range(len(title) - 3):
            w = title[i:i + 4]
            if re.fullmatch(r"[一-龥々ァ-ヶーA-Za-z]{4}", w) and w in t:
                return True
    return False


def promises(text, jobs):
    """台帳に無い予告の文を返す。"""
    found, prev = [], ""
    for x in _sentences(text):
        body = re.sub(r"「[^」]*」", "「」", x)
        body = re.sub(r"[（(][^（()）]*[）)]", "", body).rstrip("。！! ")
        if (any(p.search(body) for p in _PROMISE) and not _NOT_PROMISE.search(body)
                and not _in_ledger(prev + x, jobs)):
            found.append(x)
        prev = x
    return found


def hook_session_start():
    o = open_jobs(load())
    if not o:
        return
    print("【未完了の作業がある】jobs.json より。拓造さんへの最初の返答の頭で、"
          "下の表のとおり『まだ終わっていない』ことを必ず伝えること。"
          "終わったか確かめられる物は確かめて、python tools/job.py done/note で台帳を直す。\n")
    print(table(o))


def hook_stop():
    try:
        # Windows の標準入力は cp932 で読まれ、全角の直後の " で壊れる → 必ず UTF-8 で読む（2026-12-13 PC）
        inp = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
    except ValueError:
        inp = {}
    flagdir = os.path.join(REPO, ".git", "jobs-reported")
    flag = os.path.join(flagdir, str(inp.get("session_id", "nosession")))
    again = flag + ".promise"  # 予告で1回止めた印
    retry = bool(inp.get("stop_hook_active"))
    if retry and not os.path.exists(again):
        return  # 一度書き直させた後は通す（止め続けない）
    if os.path.exists(again):
        os.remove(again)  # 予告で止めた後の書き直しは、もう1回だけ調べる
    final, bg, touched = last_turn(inp.get("transcript_path", ""))
    final = inp.get("last_assistant_message") or final  # 会話の控えへの書き込みが遅れても最後の返答を見る
    o = open_jobs(load())
    reasons = []
    # この会話でもう表を出したか（.git の中に印。公開されない）
    reported = os.path.exists(flag)
    mentioned = any(j["id"] in final or j["title"][:8] in final for j in o)
    complete = MARK in final and all(j["id"] in final for j in o)
    if o and complete:
        os.makedirs(flagdir, exist_ok=True)
        open(flag, "w").close()
    told = promises(final, o)
    if told:
        if not retry:
            os.makedirs(flagdir, exist_ok=True)
            open(again, "w").close()
        reasons.append("最後の返答に、これからやるという予告があるのに、その作業が台帳（jobs.json）に無い：\n%s\n"
                       "次のどれかにすること。①今この場で実行して、結果を書く ②今できないなら "
                       "python \"%s\" start <id> \"<何の作業か>\" で台帳に載せ、予告の文にその id を書き、"
                       "返答の最後に「%s」の表を付ける（台帳は公開されるので患者・個人の情報は書かない。"
                       "もう載っている作業なら、文に id を書くだけでよい） ③やらないなら予告の文を消す。"
                       % ("\n".join("・" + x for x in told), os.path.abspath(__file__).replace("\\", "/"), MARK))
    try:   # 会社の資料を読んでいない銘柄を勧めていないか（2026-12-21、tools/evidence.py）
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import evidence
        weak = [] if retry else evidence.unsupported(_sentences(final), evidence.load())
    except Exception:
        weak = []
    if weak:
        reasons.append("確認が足りない銘柄の買いを勧めている：\n%s\n足りない確認をこの場で済ませて signals/evidence.json に書くか、"
                       "「未確認なので推さない」と書き直すこと（2026-12-20 の最低線）。"
                       % "\n".join("・%s（%s 足りない：%s）" % (s, c, "・".join(m)) for s, c, m in weak))
    if bg and not o:
        reasons.append("この返答の中で裏の作業を始めた（%s）。終わりまで待てないなら、"
                           "python tools/job.py start で台帳に載せること。" % " / ".join(bg))
    # 表を求める時：この会話の最初の返答／裏の作業を始めた／台帳を触った／その作業の話をした
    if o and not complete and (not reported or bg or touched or mentioned):
        reasons.append("終わっていない作業がある。返答の最後に「%s」で始まる表を書き、"
                       "作業ごとに id・何が済んで何が残っているか・終わったかどうか・"
                       "拓造さんがすること（PCを開いたままにする等）を書くこと。"
                       "『終わった』とも『終わっていない』とも言わずに終えてはいけない。\n%s"
                       % (MARK, table(o)))
    if reasons:
        print(json.dumps({"decision": "block", "reason": "\n".join(reasons)}, ensure_ascii=False))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["session-start"]:
        hook_session_start()
    elif a[:1] == ["stop-hook"]:
        hook_stop()
    else:
        cmd(a)
