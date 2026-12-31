"""离线查看同一段合成位移下的逐秒输入、地图位移及原厂 FIT。"""
from html import escape

from tools.arrival_report import STYLE,gallery
from tools.lap_clock_report import table
from tools.transition_trial import TAGS,SHOTS,FIRST,LAST

NAMES = dict(zip(TAGS,('跳变地图','匀速地图','跳变计时','匀速计时'),strict=True))


def graph(runs,kind):
    """三种时间原点有少量偏差。按各自相对秒数显示，不在 FIT 位置之间插值。"""
    def x(t):
        return 44+(t-FIRST)*23
    def y(v):
        return 102+v*5
    def dot(t,v,colour,caption,r=4):
        return (f'<circle cx="{x(t):.2f}" cy="{y(v):.2f}" r="{r}" fill="{colour}">'
                f'<title>{caption} · {t:g} 秒 · {v:g} px</title></circle>')
    field = runs[kind+'-map']
    route = field['segment']['input_south_px']
    parts = ['<svg viewBox="0 0 720 226" role="img" aria-label="向南位移，单位像素">']
    for value in (-10,-5,0,5,10,15):
        parts.append(f'<path d="M44 {y(value)}h644" stroke="#d7e3e3"/>'
                     f'<text x="31" y="{y(value)+5}" text-anchor="end">{value}</text>')
    for t in range(FIRST,LAST+1,4):
        parts.append(f'<text x="{x(t)}" y="211" text-anchor="middle">{t}s</text>')
    for i,v in enumerate(route,FIRST):
        parts.append(dot(i,v,'#7e99a8','GPX 输入',3))
    for row in field['screen']['track']:
        if row['shift_px'] is not None and row['fraction']>=.7:
            parts.append(dot(row['ms']/1000,row['shift_px'][1],'#006c52','地图画面'))
    for name,colour,r in [('control','#8638b1',8),('map','#e27014',5)]:
        tag = kind+'-'+name
        for fix in runs[tag]['segment']['fixes']:
            parts.append(dot(fix['elapsed_s'],fix['south_px'],colour,NAMES[tag]+' FIT',r))
    return ''.join(parts)+'</svg>'


def render(data,folder):
    runs = data['runs']
    pictures,rules = gallery(folder,runs,SHOTS,TAGS[:2],71,lambda tag,i:NAMES[tag])
    charts = ''.join(f'<article><strong>{label}</strong>{graph(runs,kind)}</article>'
                     for kind,label in [('jump','停留后跳变'),('ramp','同一段匀速移动')])
    rows,details,by_input = [],[],[]
    for tag in TAGS:
        run = runs[tag]
        fit,section = run['fit'],run['segment']
        fixes = section['fixes']
        times = '、'.join(f"{r['elapsed_s']:g}" for r in fixes)
        gaps = section['gaps']
        rows.append((NAMES[tag],len(fixes),len(gaps),fit['timer_gps'],fit['max_gap_s'],
                     data['memory'][tag]['max_displayed_kB']))
        exact,ambiguous = [],[]
        for row in section['by_input']:
            ids = row['candidates']
            if len(ids)==1:
                exact.append(f"{ids[0]} → {row['elapsed_s']:g}")
            else:
                ambiguous.append('/'.join(map(str,ids))+f" → {row['elapsed_s']:g}")
        by_input.append([NAMES[tag],'、'.join(exact) or '无',len(ambiguous)])
        items = []
        for gap in gaps:
            limits = gap['input_motion']
            def bounds(key):
                if not limits:
                    return '待查'
                a,b = limits[key]
                return str(a) if a==b else f'{a}–{b}'
            items.append([f"{gap['start_s']:g}–{gap['end_s']:g}",gap['timer_s'],
                          bounds('changed_s'),bounds('repeated_s'),bounds('peak_step_m')])
        sub = table(['时间段 / 秒','净秒数','变化秒数','重复秒数','最大单秒位移 / 米'],items) if items else ''
        details.append(f'<details><summary>{NAMES[tag]} · FIT 位置与长间隔</summary>'
                       f'<p>位置记录秒数　{times or "无"}</p>'
                       f'<p>多候选匹配　{"、".join(ambiguous) or "无"}</p>{sub}</details>')
    summary = table(['程序','窗内位置','相交长间隔','全程位置','最长 / 秒','内存 / kB'],rows)
    matches = table(['程序','唯一匹配的 GPX 点号 → FIT 秒数','多候选条数'],by_input)
    common = []
    for kind in ('jump','ramp'):
        ends = []
        for field in ('map','control'):
            section = runs[kind+'-'+field]['segment']
            ends.append({r['candidates'][0] for r in section['by_input'] if len(r['candidates'])==1})
        common.append(len(ends[0]&ends[1]))
    warnings = []
    for msg in data['issues']:
        for k,v in NAMES.items():
            msg = msg.replace(k,v)
        warnings.append('<li>'+escape(msg)+'</li>')
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 屏幕跟随与 FIT 记录</title><style>{STYLE}{rules}
input{{width:1px;height:1px;margin:0}}
article,details{{padding:10px;background:white;border-radius:10px;margin:10px 0}}
td,p{{overflow-wrap:anywhere}}summary{{cursor:pointer;font-weight:bold}}svg{{display:block;width:100%;font-size:15px;fill:#455764}}
.legend{{display:flex;flex-wrap:wrap;gap:5px 18px;margin:10px 0;font-size:14px;font-weight:600}}
</style><header>FR255 PRO · 香港 · 四台断网模拟器</header>
<h1>移动同样的 92 米，FIT 记录了几次位置？</h1>
<p>两次回放只改了第 57 到 75 秒的坐标。跳变组在原地停留后跳到另一条支路，匀速组在 20 秒内移动到同一位置。每次都有纯计时字段同时对照。</p>
{pictures}
<h2>屏幕在动时，FIT 写入了哪些点？</h2>
<p>纵轴朝下为南，单位是地图像素，每像素约 4 米。以起播第 20 秒的位置为零。只画实际采样点。两组 FIT 重合时会看到紫色外圈。</p>
<div class="legend"><span style="color:#587386">● 输入 GPX</span><span style="color:#006c52">● 地图画面</span>
<span style="color:#ad5000">● 地图 FIT</span><span style="color:#8638b1">● 计时 FIT</span></div>{charts}
<p>横轴为各自的相对秒数。GPX 和截图从起播算起。FIT 从首次启动计时算起，约早 0.4 秒，时间戳为整秒。FIT 只画第 56 至 77 秒的记录。图中差异不能直接换算为定位延迟。</p>
<h2>原厂记录与内存</h2>{summary}
<p>窗内位置按 FIT 第 56 至 77 秒统计。相交长间隔指超过 5 秒且与窗口内部相交的定位间隔，最长间隔取全程。展开可见逐秒回放候选范围。状态栏每秒采四次，最高读数可能漏掉瞬时峰值。</p>
<h2>换用 GPX 点号核对</h2>
<p>再从所有记录中找出能对应到输入第 56 至 77 秒的位置。即使记录的时间戳晚一秒，仍可在这里找到。一个位置匹配多个输入点时单列。展开可核对候选点号。</p>
<p><strong>两种字段共同匹配的唯一位置有多少？</strong> 按输入点号去重，跳变组 {common[0]} 个，匀速组 {common[1]} 个。固定秒数窗口内的条数差不能单独证明丢点。</p>
{matches}{''.join(details)}<aside><strong>待复核项</strong><ul>{''.join(warnings)}</ul></aside>
<footer>每组各一次，纯计时对照也使用 Connect IQ。合成位移仅用于测试，不能用于实地导航或真机验收。
TrailArc 香港 GPX · 地形 AWS Terrain Tiles Skadi · 道路及山径 © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap 贡献者</a>，ODbL。</footer></html>"""
