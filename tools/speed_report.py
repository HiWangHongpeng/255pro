"""从速度对照摘要生成可在本地切换时间和距离轴的中文报告，无脚本和外部依赖。"""
import argparse
from html import escape
import json
from pathlib import Path

from tools.paired_fields import FIELDS
from tools.speed_trial import ORDERS, PHASE, TRIM, distance_at

NAMES = {'accelerate': '先慢后快', 'decelerate': '先快后慢'}
LABELS = {'map': '地图', 'control': '纯计时'}


def plot(report, meters):
    end = 450 if meters else 165
    unit = '米' if meters else '秒'
    out = ['<svg viewBox="0 0 960 260" role="img" xmlns="http://www.w3.org/2000/svg">',
           f'<title>按{unit}对齐的定位记录</title>']

    def x(value):
        return round(142+800*value/end, 2)

    for tick in range(0, end+1, 50 if meters else 15):
        p = x(tick)
        out.append(f'<text x="{p}" y="21" text-anchor="middle">{tick}</text>')
        out.append(f'<path d="M{p} 30v218" stroke="#c8d5d8"/>')
    for i, (order, speeds) in enumerate(ORDERS.items()):
        y = 41+i*111
        out.append(f'<text x="2" y="{y+44}">{NAMES[order]}</text>')
        if meters:
            switch = x(distance_at(PHASE, speeds))
            out.append(f'<path d="M{switch} {y-7}v94" stroke="#516578" stroke-dasharray="4 3"/>')
        for j, field in enumerate(FIELDS):
            run = report['runs'][order][field]
            mid = y+16+j*45
            out.append(f'<text x="129" y="{mid+5}" text-anchor="end">{LABELS[field]}</text>')
            finish = end if meters else run['fit']['crosscheck']['actions']['stop'][0]
            out.append(f'<path d="M142 {mid}H{x(finish)}" stroke="#96a7b6" stroke-width="2"/>')
            for k, (time, idx) in enumerate(run['fixes']):
                dist = distance_at(idx, speeds)
                p = x(dist if meters else time)
                speed = run['spans'][k-1].get('speed_mps') if k else None
                color = {1.5: '#006c68', 4.5: '#b44912'}.get(speed, '#738497')
                out.append(f'<path d="M{p} {mid-12}v24" stroke="{color}" stroke-width="3">'
                           f'<title>FIT {time:g} 秒 · 输入点 {idx} · {dist:g} 米</title></path>')
    return ''.join(out)+'</svg>'


def render(report):
    rows, details = [], []
    for order in ORDERS:
        for field in FIELDS:
            data = report['runs'][order][field]
            a, b = data['by_speed']
            label = f'{NAMES[order]} · {LABELS[field]}'
            def cells(stats):
                return (f'<td>{stats["count"]}</td><td>{stats["median_s"]:g} 秒</td>'
                        f'<td>{stats["median_m"]:g} 米</td>')
            rows.append(f'<tr><th>{label}</th>{cells(a)}{cells(b)}</tr>')
            raw = []
            for span in data['spans']:
                start, stop = span['at_s']
                kind = ({'repeat':'重复位置', 'edge_or_switch':'边界或变速', 'same_second':'同秒多点'}
                        [span['exclude']] if 'exclude' in span else f'{span["speed_mps"]:g} 米/秒')
                raw.append(f'<tr><td>{start:g}–{stop:g}</td><td>{span["gap_s"]:g} 秒</td>'
                           f'<td>{span["span_m"]:g} 米</td><td>{escape(kind)}</td></tr>')
            details.append(f'<details><summary>{label}　·　{len(raw)} 个间隔</summary>'
                           '<table><tr><th>FIT 秒数</th><th>记录间隔</th><th>输入距离</th><th>分组</th></tr>'
                           +''.join(raw)+'</table></details>')
    return f'''<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><title>速度和位置记录间隔</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
*{{box-sizing:border-box}}body{{background:#f4f7f8;color:#152f3d;font:16px/1.55 system-ui,sans-serif;
margin:32px auto;padding:0 18px;max-width:1060px}}h1{{font-size:clamp(25px,4vw,36px);margin:4px 0 12px}}
header{{letter-spacing:.06em;font-size:14px;font-weight:650;color:#006c68}}
section,details{{padding:18px;background:#fff;border:1px solid #dbe4e6;border-radius:12px;margin:10px 0}}
input{{position:absolute;opacity:0}}label{{cursor:pointer;display:inline-block;padding:8px 14px;
background:#edf1f3;border-radius:7px;font-weight:650}}input:checked+label{{background:#173848;color:white}}
input:focus-visible+label{{outline:3px solid #b44912}}#time:checked~.meters,#meters:checked~.time{{display:none}}
div{{overflow:auto}}svg,table{{display:block;width:100%;min-width:700px}}svg{{font-size:14px;fill:#334f60}}
table{{display:table;border-collapse:collapse;font-size:15px;font-variant-numeric:tabular-nums}}
td,th{{padding:9px;text-align:center;border-bottom:1px solid #e1eaeb}}th:first-child{{text-align:left}}
tr:last-child td{{border:none}}small{{color:#4c6674;font-size:14px}}summary{{font-weight:600;cursor:pointer}}
details{{overflow:auto}}strong{{color:#006c68}}b{{color:#b44912}}h2{{font-size:21px;margin:18px 0 6px}}
</style>
<header>FR255 PRO　/　断网模拟器　/　合成 GPX</header>
<h1>速度提高三倍，记录间隔怎样变化？</h1>
<p>沿同一条 450 米直线，分别从慢速和快速出发。每段 75 秒，原厂活动计时不中断。</p>
<section>
<input type="radio" name="axis" id="time" checked><label for="time">按 FIT 时间（秒）</label>
<input type="radio" name="axis" id="meters"><label for="meters">按输入距离（米）</label>
<p><strong>┃ 1.5 米/秒</strong>　<b>┃ 4.5 米/秒</b>　<small>┃ 灰色位置的前一段未参与匀速比较</small></p>
<div class="time">{plot(report,False)}</div><div class="meters">{plot(report,True)}</div>
<small>每条竖线是一条位置记录。时间从首次启动算起。距离取匹配的 GPX 点，同一位置的多条记录可能重叠。虚线为换速地点。</small>
</section>
<section><div><table><thead><tr><th>匀速段</th><th colspan="3"><strong>1.5 米/秒</strong></th>
<th colspan="3"><b>4.5 米/秒</b></th></tr><tr><th>回放与字段</th>
{'<th>段数</th><th>时间中位数</th><th>距离中位数</th>'*2}</tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<p><small>仅比较两端均落在同一匀速段内的位置记录，段首段尾各留 {TRIM} 秒。距离由输入轨迹计算。重复位置和同秒多点保留在明细里。</small></p></section>
<h2>相邻位置记录明细</h2>{''.join(details)}
<p>纯计时字段也使用 Connect IQ。每种条件仅有一份记录，不能代替无字段真机对照。</p></html>'''


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.write_text(render(json.loads(args.report.read_text())), encoding='utf-8')
