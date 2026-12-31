"""只用于固定香港公开 GPX 及合成噪声。离线比较四个位置，不绘制私人轨迹。"""
import numpy as np

from tools.ahead_trial import reference


def diagram(xy,d,clean,bad,site):
    t = site['first_s']
    mid = (clean[t]+bad[t])/2

    def project(points):
        return (points-mid)*2.4+[200,125]

    def line(points,color,width,dash=''):
        coords = ' '.join(f'{x:.1f},{y:.1f}' for x,y in project(points))
        return (f'<polyline fill="none" stroke="{color}" stroke-width="{width}" '
                f'stroke-linejoin="round" points="{coords}" {dash}/>')

    paths = []
    for key,color in [('other_m','#9cb0da'),('start_m','#37ceae')]:
        u = site[key]+np.arange(-160,161,2)
        path = np.stack([np.interp(u,d,col) for col in xy.T],axis=1)
        paths.append(line(path,color,4))
    paths.append(line(clean[t-5:t+11],'white',1.7))
    paths.append(line(bad[t-1:t+7],'#ffb44d',2,'stroke-dasharray="5 4"'))
    for x,y in project(bad[t:t+6]):
        paths.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="#ffb44d" stroke="#17293a"/>')
    return f'''<svg viewBox="0 0 400 250" role="img" aria-label="两段规划路线、对照定位及六个偏移点">
<rect width="400" height="250" fill="#102432"/>{''.join(paths)}
<g fill="white" font-size="13"><path d="M18 225v5h48v-5" stroke="white" fill="none" stroke-width="2"/>
<text x="18" y="219">20 m</text><text x="360" y="25">北 ↑</text></g></svg>'''


def render(data,source,clean,bad):
    route,xy,d = reference(source)
    # 噪声坐标与路线共用投影原点，避免两个局部示意图各自居中。
    middle = (route.min(axis=0)+route.max(axis=0))/2
    def project(points):
        return (points[:,::-1]-middle)*[111320*np.cos(np.radians(middle[1])),-111320]
    clean,bad = project(clean),project(bad)
    controls,panels,rules = [],[],[]
    synth = data['synthetic']
    for i,site in enumerate(data['targets']):
        selected = 'checked' if i==0 else ''
        controls.append(f'<input type="radio" id="at{i}" name="site" {selected}>'
                        f'<label for="at{i}">{site["start_m"]/1000:.3f} km</label>')
        rules.append(f'#at{i}:checked ~ #site{i}{{display:grid}}')
        jumps = synth['injected']['branches']['jumps']
        rows = []
        for label,at in [('偏移',site['first_s']),('返回',site['return_s'])]:
            r = next((v for v in jumps if v['end_s']==at),None)
            if r is None:
                rows.append(f'<p>{label} · 第 {at} 秒未检出</p>')
            else:
                rows.append(f'<p>{label} · 第 {at} 秒<br>直线 {r["move_m"]:.2f} 米'
                            f'<br><b>沿路线至少约 {r["min_course_m"]/1000:.2f} 公里</b></p>')
        panels.append(f'''<section id="site{i}">{diagram(xy,d,clean,bad,site)}
<div><strong>从 {site["start_m"]:,} 米偏到 {site["other_m"]:,} 米附近</strong>{''.join(rows)}</div></section>''')
    summary = []
    for k,name in [('clean','仅加噪声'),('injected','噪声与四次漂移')]:
        r = synth[k]
        summary.append(f'<tr><td>{name}</td><td>{r["matched"]} / {r["stations"]}</td>'
                       f'<td>{r["branches"]["checked_pairs"]:,}</td><td>{len(r["branches"]["jumps"])}</td></tr>')
    groups = {'laps':'四圈','lap-clock':'十圈','turn':'折返与停留','ahead':'弯道','branch':'六秒漂移','drift':'持续漂移'}
    labels = dict(map='地图',control='纯计时',old='旧版',new='新版',field='地图')
    details = []
    for name,r in data['simulator'].items():
        group,tag = name.split('/')
        prefix,_,kind = tag.rpartition('-')
        sub = dict(a='A 轮',b='B 轮',turn='折返',stay='停留').get(prefix,'')
        branches = r['branches']
        hits = '、'.join(f'{a["start_s"]:g}–{a["end_s"]:g} 秒' for a in branches['jumps'])
        details.append(f'<tr><td>{groups[group]} · {sub}{labels[kind]}</td>'
                       f'<td>{branches["checked_pairs"]}</td><td>{sum(branches["skipped"].values())}</td>'
                       f'<td>{hits or "无"}</td></tr>')
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>FR255 Pro · 近邻路段跳变</title>
<style>
*{{box-sizing:border-box}}body{{background:#f0f5f3;color:#162f40;font:16px/1.6 system-ui,sans-serif;
max-width:860px;margin:auto;padding:28px 14px 50px;font-variant-numeric:tabular-nums}}
header,strong{{color:#09695a;font-weight:700}}h1{{font-size:27px}}h2{{font-size:20px;margin:22px 0 8px}}
input{{position:absolute;opacity:0;width:1px;height:1px;margin:0}}label{{cursor:pointer;background:white;
border:1px solid #acc6bf;border-radius:6px;display:inline-block;margin:2px;padding:5px 9px}}
input:checked+label{{background:#006658;color:white}}input:focus-visible+label{{outline:3px solid #be6407}}
section{{display:none;grid-template-columns:1.4fr 1fr;background:white;border-radius:12px;margin:12px 0;overflow:hidden}}
svg{{width:100%;align-self:center}}section div{{padding:12px 16px}}section p{{margin:8px 0 0;font-size:15px}}
small{{display:block;color:#455e65;font-size:14px}}table{{width:100%;border-collapse:collapse;background:white}}
td,th{{border-bottom:1px solid #dbe6e3;text-align:right;padding:7px}}td:first-child,th:first-child{{text-align:left}}
th{{background:#dceae6}}summary{{cursor:pointer;color:#006658;font-weight:650}}details{{margin:14px 0}}
@media(max-width:650px){{section{{grid-template-columns:1fr}}label{{font-size:14px}}
td,th{{padding:6px 3px;font-size:clamp(12px,3.4vw,15px)}}}}{''.join(rules)}
</style><header>FR255 PRO　/　香港环线 · 离线复核</header>
<h1>定位只偏了几十米，路线进度会跳多远？</h1>
<p>切换四个位置，查看六秒漂移的开始和返回。绿色为原路段，蓝色为邻近路段，白线为加噪声的对照定位，橙点为偏移后的定位。</p>
{''.join(controls)}{''.join(panels)}
<small>局部示意只画所选两段。按钮里程按制图投影标注，筛查距离按球面计算。合成轨迹请勿用于出行。</small>
<h2>两份 10 小时合成 FIT</h2>
<table><thead><tr><th>输入</th><th>按序抽查</th><th>定位对</th><th>跳变</th></tr></thead>
<tbody>{''.join(summary)}</tbody></table>
<p>两组每秒定位一次，每组 36,001 点。一次偏移和返回可分别触发提示。沿路线的距离是候选里程差的保守估计，不能当作实际运动距离。</p>
<details><summary>查看 {len(details)} 份模拟器 FIT 对照</summary>
<table><thead><tr><th>回放</th><th>检查对数</th><th>跳过对数</th><th>触发时段</th></tr></thead>
<tbody>{''.join(details)}</tbody></table></details>
<small>时刻相对活动开始。暂停、重复时间、离路线较远等情形可能跳过。真实捷径也会触发，重叠支路可能漏检。试验使用 TrailArc 公开 GPX，真机记录和续航待验。</small></html>'''
