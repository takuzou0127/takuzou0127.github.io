# -*- coding: utf-8 -*-
"""tools/job.py の stop-hook の試験。本物の台帳と git には触らない（写しを一時フォルダで動かす）。
  python tools/test_job.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
JOB = {"id": "subtalar-skin", "title": "距踵関節：皮膚を入れて補助具を計算し直す", "state": "途中",
       "progress": "計算は済み", "check": {}, "started": "2026-12-13", "updated": "2026-12-13 15:00", "log": []}
TABLE = "\n\n【未完了】\n| 作業 | 終わったか |\n|---|---|\n| 距踵関節（subtalar-skin） | 終わっていない |"
bad = 0


def run(text, jobs=(), retry=False, root=None):
    """フックを1回動かす。(止めた理由 or "", 一時フォルダ)"""
    root = root or tempfile.mkdtemp()
    os.makedirs(os.path.join(root, "tools"), exist_ok=True)
    os.makedirs(os.path.join(root, ".git"), exist_ok=True)
    shutil.copy(os.path.join(HERE, "job.py"), os.path.join(root, "tools"))
    with open(os.path.join(root, "jobs.json"), "w", encoding="utf-8") as f:
        json.dump({"jobs": list(jobs)}, f, ensure_ascii=False)
    inp = {"session_id": "t", "transcript_path": os.path.join(root, "none.jsonl"),
           "stop_hook_active": retry, "last_assistant_message": text}
    r = subprocess.run([sys.executable, os.path.join(root, "tools", "job.py"), "stop-hook"],
                       input=json.dumps(inp, ensure_ascii=False).encode("utf-8"), capture_output=True)
    out = r.stdout.decode("utf-8").strip()
    if r.returncode:
        return "異常終了：" + r.stderr.decode("utf-8", "replace"), root
    return (json.loads(out)["reason"] if out else ""), root


def expect(name, reason, stop):
    global bad
    ok = ("予告" in reason) if stop else (reason == "")
    bad += not ok
    print("%s %s%s" % ("○" if ok else "×", name, "" if ok else " → " + (reason or "止まらなかった")[:200]))


STOP = [
    "肩の結果は上のとおりです。\n\nこの後は、足の5人分のまとめに進みます。",          # 12/9 の実物
    "終わったら、10肩そろえて肩から報告します。",                                      # 12/9 の実物
    "次に、膝の図を作ります。",
    "あとで数字を確かめます。",
    "結果が出たら、また報告します。",
    "**この後、足のまとめを書く予定です。**",
    "- 続けて、肘の計算を始めます",
]
PASS = [
    "終わったら「ダウンロードした」と一言ください。",
    "ダウンロードが終わったら教えてください。",
    "進めますか？",
    "NVIDIAの利益はこれから大きく伸びると見られています。",
    "次に値が動くのは11/23（月）9時の韓国市場です。",
    "東京エレクトロン 8035 の買いは明日は見送ります。",
    "保存したCSVのパスを教えてもらえれば進めます。",
    "これからは、決算のたびにこの3点で判定します。",
    "| 次に | 足のまとめに進みます |",
    "12/9に「この後は、足の5人分のまとめに進みます。」と書いたのに、実行していませんでした。",
    "SOXは+3.0%前後でした。静観でOKです。",
]
for t in STOP:
    expect("止める：" + t[-30:].replace("\n", " "), run(t)[0], True)
for t in PASS:
    expect("通す　：" + t[:30], run(t)[0], False)

P = "この後は、%sのまとめに進みます。"
expect("台帳にある作業（作業名が一致）は通す", run(P % "距踵関節" + TABLE, [JOB])[0], False)
expect("台帳にある作業（文に id）は通す", run(P % "足の5人分（subtalar-skin）" + TABLE, [JOB])[0], False)
expect("別の作業しか台帳に無ければ止める", run(P % "肩の10肩" + TABLE, [JOB])[0], True)
expect("台帳で「済み」の作業なら止める", run(P % "距踵関節", [dict(JOB, state="済み")])[0], True)

r, root = run(P % "足の5人分")
expect("1回目：止める", r, True)
r, _ = run(P % "足の5人分", retry=True, root=root)
expect("2回目：直っていなければ、もう一度止める", r, True)
r, _ = run(P % "足の5人分", retry=True, root=root)
expect("3回目：止め続けない", r, False)
r, root = run(P % "足の5人分")
r, _ = run(P % "足の5人分（subtalar-skin）" + TABLE, [JOB], retry=True, root=root)
expect("台帳に載せて id と表を書いたら通す", r, False)

def morning(jobs):
    root = tempfile.mkdtemp()
    os.makedirs(os.path.join(root, "tools"))
    shutil.copy(os.path.join(HERE, "job.py"), os.path.join(root, "tools"))
    with open(os.path.join(root, "jobs.json"), "w", encoding="utf-8") as f:
        json.dump({"jobs": jobs}, f, ensure_ascii=False)
    return subprocess.run([sys.executable, os.path.join(root, "tools", "job.py"), "morning"],
                          capture_output=True).stdout.decode("utf-8").strip().splitlines()


def same(name, got, want):
    global bad
    ok = got == want
    bad += not ok
    print("%s %s%s" % ("○" if ok else "×", name, "" if ok else " → %s" % got))


NEW = dict(JOB, id="b", title="別の作業", state="未着手", started="2026-12-20")
m = morning([JOB, NEW, dict(JOB, id="c", state="済み")])
same("朝の3行：件数（済みは数えない）", m[0], "🟠 未着手 1件・途中 1件")
same("朝の3行：古い物が一番急ぐ物", m[1].startswith("一番急ぐ物：距踵関節"), True)
same("朝の3行：拓造さんの手作業なし", m[2], "拓造さんがやること：ありません（Claude が進める）")
m = morning([JOB, dict(NEW, first=True, need="画面を送る")])
same("朝の3行：指定した物が一番急ぐ物", m[1].startswith("一番急ぐ物：別の作業"), True)
same("朝の3行：拓造さんの手作業", m[2], "拓造さんがやること：画面を送る（b）")
same("朝の3行：未完了なし", morning([dict(JOB, state="済み")]), ["未着手・途中の作業はない（通知に入れない）"])

print("全部合格" if not bad else "%d 件が不合格" % bad)
sys.exit(bool(bad))
