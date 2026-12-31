"""离线检查普通字段两次暂停及恢复。两边都取自同一计划时刻的原尺寸画面。"""
import argparse
import base64
from io import BytesIO
from pathlib import Path

from tools.activity_fit import inspect
from tools.ahead_trial import screenshot, trajectory
from tools.meter_trial import CHECKS, POINTS, TAGS, review
from tools.ram_check import read

LABELS = ['首次暂停前','第一次暂停','首次恢复','再次暂停前','第二次暂停','再次恢复']
NAMES = ['新版地图字段','旧版地图字段']


def picture(folder, tag, second, run):
    buffer = BytesIO()
    screenshot(folder,tag,second).save(buffer,format='PNG')
    src = base64.b64encode(buffer.getvalue()).decode('ascii')
    at = run['screenshots_ms'][str(second)]/1000
    label = NAMES[TAGS.index(tag)]
    return (f'<figure><figcaption>{label}</figcaption>'
            f'<img src="data:image/png;base64,{src}" width="260" height="260" alt="{label}第 {at:.2f} 秒">'
            f'<small>播放后 {at:.2f} 秒</small></figure>')


def stats(run, memory):
    fit = run['fit']
    checks = fit['crosscheck']
    max_kb = memory['max_displayed_kB']
    return [f'{fit["timer_gps"]} 个',f'{fit["timer_s"]:.3f} 秒',
            f'{fit["distance_m"]:.2f} 米',f'{checks["pauses"]} 次',
            f'{checks["laps"]} 圈',f'{fit["max_gap_s"]:g} 秒',
            f'{checks["heart_rate"]["positive"]} / {checks["cadence"]["positive"]}',
            '已通过' if fit['crc'] and checks['timing_agrees'] else '需复核',
            f'{memory["samples"]} 次','读数未确认' if max_kb is None else f'{max_kb:.1f} kB']


def render(folder, data):
    runs = data['runs']
    buttons, panels, states = [], [], []
    for n,label in zip(CHECKS,LABELS,strict=True):
        selected = ' checked' if n==31 else ''
        buttons.append(f'<input type="radio" id="at{n}" name="step"{selected}><label for="at{n}">{label}</label>')
        shots = ''.join(picture(folder,k,n,runs[k]) for k in TAGS)
        panels.append(f'<section id="shot{n}">{shots}</section>')
        states.append(f'#at{n}:checked ~ #shot{n}{{display:grid}}')
    keys = ['计时内有效位置','活动计时','活动里程','暂停恢复','分圈','最长定位间隔',
            '有效心率 / 步频记录','CRC 与双解码','状态栏采样','状态栏最高读数']
    columns = [stats(runs[k],data['memory'][k]) for k in TAGS]
    rows = ''.join(f'<tr><th scope="row">{k}</th><td>{a}</td><td>{b}</td></tr>'
                   for k,a,b in zip(keys,*columns,strict=True))
    warnings = "".join(f'<p class="issue"><strong>{issue}</strong></p>' for issue in data["issues"])
    notes = ''
    path = folder/'meter-map.ram.csv'
    if path.exists():
        result = read(path,inspect(folder/'meter-map.fit'))
        values = ''.join(f'<li>启动后 {r["at_s"]:g} 秒　'
                         f'{r["used_bytes"] if r["used_bytes"] is not None else "--"} B　'
                         f'N {r["samples"]}</li>' for r in result['readings'])
        notes = ('<h2>新版字段画面读数</h2><ul>'+values+'</ul>'
                 '<p>按画面人工抄录，时间从启动计时算起。'+
                 ('。'.join(result['issues'])+'。' if result['issues'] else '')+'</p>')
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 暂停时查看内存</title><style>
*{{box-sizing:border-box}}body{{background:#eff5f4;color:#17354a;margin:0 auto;padding:30px 14px 52px;
max-width:800px;font:16px/1.55 system-ui,sans-serif}}header{{letter-spacing:.08em;color:#026e67;font-weight:bold}}
h1{{font-size:clamp(25px,5vw,32px);margin:14px 0 6px}}h2{{font-size:21px;margin:24px 0 6px}}
p{{margin:8px 0 16px}}.issue{{color:#9b4414;font-size:14px;margin:4px 0}}input{{position:absolute;opacity:0}}label{{display:inline-block;background:white;
border:1px solid #b3c9ce;border-radius:7px;color:#174457;cursor:pointer;font-size:14px;font-weight:600;
margin:2px;padding:7px 10px}}input:checked+label{{background:#07665e;color:white;border-color:#07665e}}
input:focus-visible+label{{outline:3px solid #d37518}}section{{display:none;grid-template-columns:1fr 1fr;
gap:12px;background:#112c39;color:white;border-radius:16px;padding:18px 10px;margin:14px 0}}
figure{{min-width:0;margin:0;text-align:center}}small{{color:#c7e1e2}}figcaption{{font-weight:650}}
img{{display:block;width:min(100%,260px);height:auto;aspect-ratio:1;border-radius:50%;margin:10px auto}}
table{{width:100%;border-collapse:collapse;font-size:15px;background:white;font-variant-numeric:tabular-nums}}
th,td{{text-align:right;padding:7px;border-bottom:1px solid #d8e4e5}}th[scope=row]{{text-align:left;font-weight:500}}
thead{{background:#d9e9e7}}ul{{padding:12px 18px;list-style:none;background:white;border-left:4px solid #247973}}
@media(max-width:480px){{table{{font-size:13px}}th,td{{padding:6px 4px}}label{{padding:6px 8px}}figcaption{{font-size:14px}}}}
{''.join(states)}</style><header>FR255 PRO　/　香港路线 · 断网模拟器</header>
<h1>暂停时查看字段内存</h1>
<p>两组沿同一条路线播放，每秒前进 4 米。选择时刻，对照整页地图的原始画面。RAM 为已采样的最高字节数，N 为采样次数。</p>
{warnings}<main>{''.join(buttons)}{''.join(panels)}</main>
<p>读数只在暂停时叠加。两边截图各自从点击播放开始计时。两组启动播放相差 {data['skew_ms']} 毫秒。</p>
{notes}<h2>两份原厂模拟器记录</h2>
<table><thead><tr><th scope="col">检查项</th><th scope="col">新版</th><th scope="col">旧版</th></tr></thead>
<tbody>{rows}</tbody></table>
<p>状态栏按每秒四次采样，保留模拟器显示的 kB 单位。字段在计算及绘制后读取字节数，两种方法都可能漏掉瞬时峰值。两组都加载了地图，不能替代真机无字段基线。</p>
<small style="color:#435e68">道路与山径 © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> · ODbL　地形来自 AWS Terrain Tiles Skadi</small></html>'''


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--source',type=Path,default=Path('build/hk/route.gpx'))
    args = parser.parse_args()
    if args.output.suffix.lower()!='.html':
        parser.error('请指定 .html 文件')
    result = review(args.folder,trajectory(args.source,POINTS))
    args.output.write_text(render(args.folder,result),encoding='utf-8')
