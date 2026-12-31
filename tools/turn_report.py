"""离线对照两组终点画面与四份原厂 FIT 的实际定位。"""
from html import escape
from math import ceil

from tools.arrival_report import STYLE, gallery
from tools.lap_clock_report import table

NAMES = ('停留地图','折返地图','停留计时','折返计时')


def plot(title,tail):
    """只画记录点，避免跨长空档连线暗示已知中间轨迹。"""
    right = max(155,ceil(max((p['at_s'] for p in tail),default=0)/5)*5)
    top = max(100,ceil(max((p['from_end_m'] for p in tail),default=0)/20)*20)
    parts = [f'<article><b>{title}</b><svg role="img" aria-label="{title}各次定位距终点的直线距离" '
             'viewBox="0 0 320 163" xmlns="http://www.w3.org/2000/svg">']
    for level in [0,top//2,top]:
        y = 130-110*level/top
        parts.append(f'<path d="M54 {y}h240" stroke="#c8d8d9"/>'
                     f'<text x="44" y="{y+4}" text-anchor="end">{level} m</text>')
    for t in (105,120,135,right):
        x = 54+(t-105)*240/(right-105)
        parts.append(f'<text x="{x}" y="152" text-anchor="middle">{t} s</text>')
    for p in tail:
        t,d = p['at_s'],p['from_end_m']
        x,y = 54+(t-105)*240/(right-105),130-d*110/top
        parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4" fill="#007768" stroke="white">'
                     f'<title>{t:g} 秒，距终点 {d:.2f} 米</title></circle>')
    if not tail:
        parts.append('<text x="100" y="58">此段无计时内定位</text>')
    return ''.join(parts)+'</svg></article>'


def render(folder,result,shots,tags):
    runs = result['runs']
    def label(tag,n):
        return ('停留组' if tag.startswith('stay') else '折返组')+f' · 第 {n} 秒'
    pictures,rules = gallery(folder,runs,shots,tags[:2],131,label)
    plots,rows,warnings = [],[],[]
    for tag,name in zip(tags,NAMES,strict=True):
        r = runs[tag]
        plots.append(plot(name,r['tail']))
        data = r['fit']
        mem = result['memory'][tag]['max_displayed_kB']
        rows.append([f"{r[k]['matched_prefix']}/{r[k]['stations']}" for k in ('regular','bends')]+[
            data['timer_gps'],data['max_gap_s'],data['distance_m'],
            f"{r['clocks']['summary_minus_observed']['timer_s']:+.3f}",
            data['last_m'],data['finish']['lap_to_session_m'],'待核' if mem is None else mem])
    for item in result['issues']:
        for tag,name in zip(tags,NAMES,strict=True):
            item = item.replace(tag,name)
        warnings.append('<li>'+escape(item)+'</li>')
    labels = ['等距抽查','加查弯道','计时内定位数','最长间隔 / 秒','FIT 里程 / 米',
              '净计时差 / 秒','末定位距目标 / 米','摘要距末圈 / 米','最高读数 / kB']
    metrics = table(['核查项目',*NAMES],zip(labels,*rows,strict=True))
    missing = [f"{name}在 {runs[tag]['bends']['first_missing_m']:g} 米处中断"
               for tag,name in zip(tags,NAMES,strict=True) if runs[tag]['bends']['first_missing_m'] is not None]
    note = '，'.join(missing)+'。' if missing else ''
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 终点折返记录</title>
<style>{STYLE}{rules}
.charts{{display:grid;grid-template-columns:1fr 1fr;gap:10px}}
article{{background:white;border-radius:12px;padding:12px}}
svg{{display:block;width:100%;font-size:12px;fill:#465f66}}
@media(max-width:620px){{.charts{{grid-template-columns:1fr}}th{{word-break:keep-all}}
td,th{{font-size:clamp(10px,3vw,14px);padding:8px 1px}}}}
</style><body><header>FR255 PRO　/　原厂活动记录对照</header>
<h1>停在终点，还是再跑一个来回？</h1>
<p>两组按计划在第 106 秒到达同一终点。一组原地停留，另一组从第 111 秒开始沿原路折返 100 米，在第 131 秒掉头，计划第 151 秒回到终点。选择起播后的时刻查看地图字段。</p>
{pictures}
<p>黑白旗标记路线末点。NEAR END 提醒接近终点，原厂计时继续。两种输入各有一个纯计时字段对照。时间和速度为合成。</p>
<h2>原厂 FIT 记录了哪些位置</h2>
<p>每个圆点代表一次计时内定位。横轴为 FIT 启动后经过秒数，从第 106 秒开始取样。纵轴为距 GPX 终点的直线距离。空档不补点。起播和计时相差约 0.4 秒，FIT 时间为整秒。</p>
<div class="charts">{''.join(plots)}</div>
<h2>用同一条含折返的路线核查四份 FIT</h2>
{metrics}
<p>前两行是从起点连续配对的点数与抽查总数。停留组有意省略最后一次折返。{note}抽查中断只能说明无法按序核实。净计时差取摘要减去按键表，最高读数来自模拟器状态栏。</p>
<aside><h2>需要复核</h2><ul>{''.join(warnings)}</ul></aside>
<footer>四组均为断网 fr255 模拟器，缺少无字段真机对照。结果不能用于判定真机稳定性、心率或续航。香港路线来自 TrailArc 的 HK100 The Half 公开轨迹。道路及山径 © OpenStreetMap contributors，ODbL。高程来自 AWS Terrain Tiles Skadi。</footer></body></html>
"""
