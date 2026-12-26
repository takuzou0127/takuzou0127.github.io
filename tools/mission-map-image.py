"""作戦の地図（絵入り）の画像を作る。日曜のまとめで見張りが使う（2026-12-20 拓造さん「日曜のまとめでこの図も描き直して」）。
使い方: python tools/mission-map-image.py <出力フォルダ>
数字は tools/mission-map-input.json を書き換えてから実行する。出力: <出力フォルダ>/mission-map.png
"""
import json,sys,os,subprocess
HERE=os.path.dirname(os.path.abspath(__file__))
D=json.load(open(os.path.join(HERE,'mission-map-input.json'),encoding='utf-8'))
OUT=sys.argv[1] if len(sys.argv)>1 else '.'
os.makedirs(OUT,exist_ok=True)
T=D['total']; B=D['base_line']; LINE=B+D['next_price']; GAP=LINE-T; PCT=GAP/T*100
def proj(rate):
    v=T;base=B;V=[v];L=[base+D['next_price']]
    for m in range(1,13):
        dep=D['monthly']+(D['bonus'] if (D['start_month']+m-1)%12+1 in (6,12) else 0)
        v=v*(1+rate/12)+dep; base+=dep; V.append(v); L.append(base+D['next_price'])
    return V,L
V,L=proj(D['ev_after']/100); H,_=proj(D['ev_after']/200)
X0,X1,Y0,Y1=110,1110,1080,640  # chart box (y0 bottom)
import math
vmin=int(min(V+L+H)*0.92//100000*100000); vmax=int(math.ceil(max(V+L+H)*1.04/100000)*100000)
x=lambda i:X0+(X1-X0)*i/12
y=lambda val:Y0-(Y0-Y1)*(val-vmin)/(vmax-vmin)
def path(a): return "M"+" L".join(f"{x(i):.1f},{y(v):.1f}" for i,v in enumerate(a))
area=path(V)+f" L{x(12):.1f},{Y0} L{x(0):.1f},{Y0} Z"
cross=next((i for i in range(13) if V[i]>=L[i]),None)
crossH=next((i for i in range(13) if H[i]>=L[i]),None)
months=[f"{(D['start_month']+i-1)%12+1}月" for i in range(13)]
grid="".join(f'<line x1="{X0}" x2="{X1}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke="#1e3a8a" stroke-opacity=".5"/><text x="{X0-12}" y="{y(t)+5:.1f}" fill="#64748b" font-size="14" text-anchor="end">{t//10000}万</text>' for t in range(vmin+100000,vmax+1,100000))
xl="".join(f'<text x="{x(i):.1f}" y="{Y0+26}" fill="#64748b" font-size="14" text-anchor="middle">{m}</text>' for i,m in enumerate(months))
coin=lambda i,lab:f'<g transform="translate({x(i):.1f},{Y0-26})"><circle r="17" fill="#f59e0b" stroke="#fde68a" stroke-width="2" filter="url(#glow)"/><text y="6" fill="#422006" font-size="18" font-weight="bold" text-anchor="middle">¥</text><text y="-26" fill="#fcd34d" font-size="13" text-anchor="middle">{lab}</text></g>'
# gear icons
dac=lambda tx,ty,s:f'''<g transform="translate({tx},{ty}) scale({s})"><rect x="-60" y="-28" width="120" height="56" rx="8" fill="#111827" stroke="#67e8f9" stroke-width="2.5"/><rect x="-48" y="-14" width="44" height="22" rx="3" fill="#0e7490"/><path d="M-44 0 l6 -8 l6 6 l6 -10 l6 12 l6 -6 l6 4" stroke="#a5f3fc" stroke-width="2" fill="none"/><circle cx="22" cy="0" r="13" fill="#1f2937" stroke="#94a3b8" stroke-width="2"/><line x1="22" y1="0" x2="29" y2="-8" stroke="#e5e7eb" stroke-width="2.5"/><circle cx="46" cy="10" r="4" fill="#475569"/></g>'''
iem=lambda tx,ty,s:f'''<g transform="translate({tx},{ty}) scale({s})"><path d="M-30 -10 C -10 -40, 20 -40, 30 -10" stroke="#a78bfa" stroke-width="3" fill="none"/><ellipse cx="-32" cy="4" rx="14" ry="18" fill="#312e81" stroke="#c4b5fd" stroke-width="2.5"/><ellipse cx="32" cy="4" rx="14" ry="18" fill="#312e81" stroke="#c4b5fd" stroke-width="2.5"/><circle cx="-32" cy="4" r="5" fill="#a78bfa"/><circle cx="32" cy="4" r="5" fill="#a78bfa"/></g>'''
hp=lambda tx,ty,s:f'''<g transform="translate({tx},{ty}) scale({s})"><path d="M-40 10 C -40 -50, 40 -50, 40 10" stroke="#f9a8d4" stroke-width="7" fill="none" stroke-linecap="round"/><rect x="-54" y="0" width="26" height="40" rx="10" fill="#831843" stroke="#f9a8d4" stroke-width="2.5"/><rect x="28" y="0" width="26" height="40" rx="10" fill="#831843" stroke="#f9a8d4" stroke-width="2.5"/></g>'''
spk=lambda tx,ty,s:f'''<g transform="translate({tx},{ty}) scale({s})"><rect x="-30" y="-30" width="60" height="60" rx="16" fill="#1c1917" stroke="#fbbf24" stroke-width="2.5"/><circle r="17" fill="#292524" stroke="#fbbf24" stroke-width="2.5"/><circle r="6" fill="#fbbf24"/></g>'''

def _bars():
    out=[];xx=0;W=1080
    for h in D['holdings']:
        w=max(20,W*h['pct']/100-4)
        out.append(f'<rect x="{xx:.0f}" y="0" width="{w:.0f}" height="56" rx="10" fill="{h["color"]}"/>')
        if w>120: out.append(f'<text x="{xx+14:.0f}" y="25" fill="#f8fafc" font-size="17" font-weight="bold">{h["name"]}</text><text x="{xx+14:.0f}" y="46" fill="#e2e8f0" font-size="14">{h["note"]}</text>')
        xx+=w+4
    return ''.join(out)
def _cards():
    out=[];cols=['#22d3ee','#38bdf8','#a78bfa']
    for k,c in enumerate(D['cards'][:3]):
        tx=60+k*367
        lines=''.join(f'<text x="20" y="{80+28*j}" fill="{"#94a3b8" if l.startswith("🤖") else "#f0f9ff"}" font-size="{14 if l.startswith("🤖") else 17}">{l}</text>' for j,l in enumerate(c['lines'][:4]))
        out.append(f'<g transform="translate({tx},1320)"><rect width="345" height="190" rx="16" fill="#0b1430" stroke="{cols[k]}"/><text x="20" y="42" font-size="34">{c["icon"]}</text><text x="70" y="40" fill="{cols[k]}" font-weight="bold">{c["title"]}</text>{lines}</g>')
    return ''.join(out)
BARS=_bars(); CARDS=_cards()
CALLOUT=(f'''<g transform="translate({x(cross):.1f},{y(V[cross]):.1f})">
 <circle r="14" fill="#fbbf24" filter="url(#glow)"/><text y="5" fill="#422006" font-size="14" font-weight="bold" text-anchor="middle">★</text>
</g>
<g transform="translate({x(cross)-430:.1f},{y(V[cross])-150:.1f})">
 <rect width="280" height="96" rx="12" fill="#1c1917" stroke="#fbbf24"/>
 {dac(48,48,0.6)}
 <text x="95" y="38" fill="#fde68a" font-size="17" font-weight="bold">{months[cross] if cross is not None else ''}ごろ線に届く</text>
 <text x="95" y="62" fill="#fcd34d" font-size="14">買うのは12月に入ってから</text>
 <text x="95" y="82" fill="#94a3b8" font-size="12">半分なら{months[crossH] if crossH else "年内は届かない"}</text>
</g>

''' if cross is not None else '')
html=f'''<!doctype html><html><head><meta charset="utf-8"><style>body{{margin:0;background:#05070f;font-family:"WenQuanYi Zen Hei",sans-serif}}</style></head><body>
<svg width="1200" height="1560" viewBox="0 0 1200 1560" xmlns="http://www.w3.org/2000/svg">
<defs>
<radialGradient id="bg" cx="50%" cy="25%" r="85%"><stop offset="0" stop-color="#10224d"/><stop offset="1" stop-color="#03050c"/></radialGradient>
<linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#22d3ee" stop-opacity=".45"/><stop offset="1" stop-color="#22d3ee" stop-opacity="0"/></linearGradient>
<linearGradient id="bar" x1="0" x2="1"><stop offset="0" stop-color="#22d3ee"/><stop offset="1" stop-color="#8b5cf6"/></linearGradient>
<filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
<pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse"><path d="M40 0H0V40" fill="none" stroke="#1e3a8a" stroke-opacity=".18"/></pattern>
</defs>
<rect width="1200" height="1560" fill="url(#bg)"/><rect width="1200" height="1560" fill="url(#grid)"/>
<text x="60" y="78" fill="#e0f2fe" font-size="44" font-weight="bold">作戦の地図</text>
<text x="60" y="114" fill="#7dd3fc" font-size="18" letter-spacing="4">MISSION MAP · 音の機材へ、1年1台</text>

<!-- goal shelf: 4 gear -->
<g>
 <rect x="60" y="150" width="1080" height="230" rx="20" fill="#0b1430" stroke="#334155"/>
 <text x="90" y="188" fill="#67e8f9" font-size="20">🎯 目的：年に1台ずつ</text>
 {dac(210,275,1.25)}<text x="210" y="345" fill="#a5f3fc" font-size="17" text-anchor="middle">① ADI-2 DAC FS</text><text x="210" y="368" fill="#67e8f9" font-size="15" text-anchor="middle">約15万円・2027年12月に買う</text>
 <rect x="115" y="222" width="190" height="104" rx="14" fill="none" stroke="#22d3ee" stroke-width="2.5" stroke-dasharray="8 6" filter="url(#glow)"/>
 {iem(470,270,1.3)}<text x="470" y="345" fill="#c4b5fd" font-size="17" text-anchor="middle">② IE900</text><text x="470" y="368" fill="#64748b" font-size="15" text-anchor="middle">約19万円</text>
 {hp(730,262,1.15)}<text x="730" y="345" fill="#f9a8d4" font-size="17" text-anchor="middle">③ HD800S</text><text x="730" y="368" fill="#64748b" font-size="15" text-anchor="middle">約21万円</text>
 {spk(990,270,1.3)}<text x="990" y="345" fill="#fcd34d" font-size="17" text-anchor="middle">④ KEF KC62</text><text x="990" y="368" fill="#64748b" font-size="15" text-anchor="middle">約22万円</text>
</g>

<!-- now -->
<g transform="translate(60,410)">
 <rect width="1080" height="150" rx="20" fill="#0b1430" stroke="#22d3ee" stroke-opacity=".6"/>
 <text x="30" y="40" fill="#67e8f9" font-size="20">📍 現在地</text>
 <text x="30" y="96" fill="#f0f9ff" font-size="46" font-weight="bold">¥{T:,}</text>
 <text x="300" y="96" fill="#64748b" font-size="30">→</text>
 <text x="350" y="96" fill="#fbbf24" font-size="38" font-weight="bold">¥{LINE:,}</text>
 <text x="350" y="122" fill="#fcd34d" font-size="15">買える日の線</text>
 <text x="720" y="96" fill="#f0f9ff" font-size="34" font-weight="bold">あと ¥{GAP:,}</text>
 <text x="1050" y="96" fill="#22d3ee" font-size="26" font-weight="bold" text-anchor="end">+{PCT:.1f}%</text>
 <rect x="30" y="128" width="1020" height="8" rx="4" fill="#1e293b"/><circle cx="{34+1012*max(0,min(1,(T-B)/D["next_price"])):.0f}" cy="132" r="7" fill="#22d3ee" filter="url(#glow)"/>
</g>

<!-- chart -->
<text x="60" y="610" fill="#67e8f9" font-size="20">📈 これからの見通し（概算）</text>
{grid}{xl}
<path d="{area}" fill="url(#area)"/>
<path d="{path(L)}" stroke="#fbbf24" stroke-width="3" fill="none" stroke-dasharray="10 7"/>
<text x="{x(1):.0f}" y="{y(L[1])-22:.0f}" fill="#fcd34d" font-size="15">買える日の線（入金で一緒に上がる）</text>
<path d="{path(H)}" stroke="#94a3b8" stroke-width="2.5" fill="none" stroke-dasharray="3 6"/>
<text x="{x(9):.0f}" y="{y(H[9])+28:.0f}" fill="#94a3b8" font-size="14" text-anchor="middle">点数の半分しか出ない場合（年内は線に届かない）</text>
<path d="{path(V)}" stroke="#22d3ee" stroke-width="4" fill="none" filter="url(#glow)"/>
<text x="{x(12)-6:.0f}" y="{y(V[12])-14:.0f}" fill="#67e8f9" font-size="15" text-anchor="end">点数（+{D['ev_after']}）どおりの場合</text>
{''.join(coin(i,'夏のボーナス' if (D['start_month']+i-1)%12+1==6 else '冬のボーナス') for i in range(1,13) if (D['start_month']+i-1)%12+1 in (6,12))}<g transform="translate({x(12):.1f},{y(V[12]):.1f})"><circle r="16" fill="#fbbf24" filter="url(#glow)"/><text y="6" fill="#422006" font-size="16" text-anchor="middle">🎧</text></g><text x="{x(12)-24:.0f}" y="{y(V[12])+40:.0f}" fill="#fde68a" font-size="14" text-anchor="end">12月：線を越えていれば1台目を買う</text>
{CALLOUT}
<!-- portfolio bar -->
<text x="60" y="1170" fill="#67e8f9" font-size="20">🧩 {D['mix_title']}</text>
<g transform="translate(60,1190)">{BARS}</g>
<!-- next steps with icons -->
<text x="60" y="1300" fill="#67e8f9" font-size="20">🗓 次の一歩</text>
<g font-size="17">{CARDS}</g>
<text x="1140" y="1545" fill="#475569" font-size="13" text-anchor="end">見通しは毎月1万円と6・12月のボーナス11万円を足した概算。決まった日ではない。数字は{D.get('total_date','')} の SBI の画面</text>
</svg></body></html>'''
h=os.path.join(OUT,'mission-map.html'); open(h,'w',encoding='utf-8').write(html)
js="const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1200,height:1560},deviceScaleFactor:2});await p.goto('file://"+os.path.abspath(h)+"');await p.screenshot({path:'"+os.path.abspath(os.path.join(OUT,'mission-map.png'))+"'});await b.close();})()"
subprocess.run(['node','-e',js],check=True)
print('ok', os.path.join(OUT,'mission-map.png'), '線に届く月:', months[cross] if cross is not None else 'なし')
