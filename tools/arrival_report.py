"""生成离线环线出发与终点对照，每组取同一计划秒数的原始画面。"""
from base64 import b64encode
from html import escape
from io import BytesIO

from tools.ahead_trial import screenshot
from tools.arrival_trial import ARRIVAL, SHOTS, SPEED, TAGS
from tools.lap_clock_report import table


STYLE = """*{box-sizing:border-box}body{background:#eef3f2;color:#19323c;max-width:800px;margin:auto;
padding:24px 14px 60px;font:16px/1.6 system-ui,sans-serif;font-variant-numeric:tabular-nums}
header{color:#14695c;letter-spacing:.06em;font-weight:700}h1{margin:10px 0;font-size:27px}
h2{font-size:20px}p{margin:8px 0 18px}input{opacity:0;position:absolute}
label{display:inline-block;border-radius:6px;padding:6px 11px;background:white;
margin:2px;border:1px solid #aec6c2;cursor:pointer;font-size:14px}
input:checked+label{background:#006657;color:white}input:focus-visible+label{outline:3px solid #b76218}
section{display:none;background:#101d23;border-radius:14px;margin:14px 0;
padding:18px 0;color:white;justify-content:space-evenly;flex-wrap:wrap;gap:18px}
figure{text-align:center;margin:0}img,small{display:block;margin:6px auto}
small{color:#bcd2d2}figcaption{font-weight:600}table{border-collapse:collapse;width:100%;
font-size:15px;background:white}td,th{text-align:right;padding:7px;border-bottom:1px solid #dce5e4}
th{background:#dcebe7}td:first-child,th:first-child{text-align:left}
aside{background:#fff3df;border-left:4px solid #ac610c;padding:4px 12px;color:#743900}
ul{padding-left:18px}footer{margin-top:18px;color:#445e62;font-size:14px}
@media(max-width:540px){body{padding:18px 10px}td,th{font-size:clamp(11px,3.35vw,15px);padding:7px 2px}}
"""


def arrival_label(tag,i):
    return f'出发后 {i*SPEED} 米' if tag=='out-map' else f'距终点 {max(0,ARRIVAL-i)*SPEED} 米'


def panel(folder, tag, i, run, label, *, fps=1):
    out = BytesIO()
    screenshot(folder,tag,i*fps).save(out,format='PNG')
    data = b64encode(out.getvalue()).decode('ascii')
    capture = run['screen']['screens_ms'][str(i)]/1000
    return (f'<figure><figcaption>{label}</figcaption>'
            f'<img width="260" height="260" alt="{label}模拟器原图" src="data:image/png;base64,{data}">'
            f'<small>起播后 {capture:.3f} 秒</small></figure>')


def gallery(folder,runs,shots,tags,initial,label,*,fps=1):
    controls,views,rules = [],[],[]
    for n in shots:
        selected = ' checked' if n==initial else ''
        controls.append(f'<input type="radio" id="at{n}" name="t"{selected}>'
                        f'<label for="at{n}">{n} 秒</label>')
        images = ''.join(panel(folder,tag,n,runs[tag],label(tag,n),fps=fps) for tag in tags)
        rules.append(f'#at{n}:checked ~ #view{n}{{display:flex}}')
        views.append(f'<section id="view{n}">{images}</section>')
    return ''.join(controls)+''.join(views),''.join(rules)


def render(folder,result):
    runs = result['runs']
    pictures,rules = gallery(folder,runs,SHOTS,TAGS[:2],94,arrival_label)
    names = ('出发地图','终点地图','终点计时')
    warnings = []
    for item in result['issues']:
        for tag,name in zip(TAGS,names,strict=True):
            item = item.replace(tag,name)
        warnings.append('<li>'+escape(item)+'</li>')
    rows = []
    for tag in TAGS:
        run = runs[tag]
        data = run['fit']
        end = data['finish']
        mem = result['memory'][tag]['max_displayed_kB']
        rows.append([data['timer_gps'],data['max_gap_s'],run['decoded']['pauses'],run['decoded']['laps'],
                     f"{run['clocks']['summary_minus_observed']['timer_s']:+.3f}",
                     '未核对' if mem is None else f'{mem:.1f}',
                     end['record_to_lap_m'],end['lap_to_session_m'],
                     data.get('last_m','—'),end.get('lap_to_marker_m','—'),end.get('session_to_marker_m','—')])
    labels = ['计时内定位数','最长间隔 / 秒','暂停次数','圈数','净计时差 / 秒','最高读数 / kB',
              '末定位至末圈 / 米','摘要至末圈 / 米','末定位至目标 / 米','末圈至目标 / 米','摘要至目标 / 米']
    metrics = table(['原厂记录',*names],zip(labels,*rows,strict=True))
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 环线出发与终点</title>
<style>
{STYLE}{rules}
</style><body><header>FR255 PRO　/　断网模拟器</header><h1>同一条环线，出发与终点</h1>
<p>香港路线的首末点仅相距 {result['loop_gap_m']} 米。选择回放时刻，比较从起点出发和从最后 530 米接近终点的画面。下方距离为计划输入，手表显示可能有延迟。</p>
{pictures}
<p>黑白旗杆下端标记 GPX 终点。NEAR END 只提示接近终点，计时仍由原厂运动控制。第 26 至 35 秒安排暂停，轨迹继续播放。</p>
<h2>保存的 FIT 与模拟器读数</h2>{metrics}
<p>目标为合成输入的 GPX 终点。出发组未到达终点，留空。净计时差为活动摘要减主机操作表。最高读数来自模拟器状态栏采样。</p>
<aside><h2>需要复核</h2><ul>{''.join(warnings)}</ul></aside>
<footer>纯计时对照也运行 Connect IQ。真机无字段对照、功耗和同步均待验。地图 © OpenStreetMap contributors，ODbL。高程来自 AWS Terrain Tiles Skadi。轨迹由 TrailArc 的 HK100 The Half 公开样本插值生成。</footer></body></html>
"""
