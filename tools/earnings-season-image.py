"""決算の季節マップ（tools/earnings-season.html）を PNG にする。
使い方: python tools/earnings-season-image.py <出力フォルダ>
日曜のまとめで、決算の結果・点数・立ち位置・日付を earnings-season.html に書き込んでから実行する。
"""
import os, subprocess, sys

here = os.path.dirname(os.path.abspath(__file__))
src = os.path.join(here, "earnings-season.html")
out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
os.makedirs(out, exist_ok=True)
png = os.path.join(out, "earnings-season.png")
js = (
    "const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();"
    "const p=await b.newPage({viewport:{width:1200,height:1720},deviceScaleFactor:2});"
    f"await p.goto('file://{src}');await p.screenshot({{path:'{png}',fullPage:true}});await b.close();}})()"
)
subprocess.run(["node", "-e", js], check=True)
print("ok", png)
