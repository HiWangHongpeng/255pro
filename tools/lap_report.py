"""将 FIT 的逐点、末圈、活动摘要和实测终点距离输出到本地复核页。"""
import argparse
from html import escape
from pathlib import Path

from tools.activity_fit import inspect, marker_issues

LABELS = {
    'earlier': '只与较早一圈重合',
    'last': '只与末圈重合',
    'repeated': '与多圈重合',
    'different': '与各圈均不完全重合',
    'incomplete': '部分圈缺少终点',
    'unavailable': '缺少活动摘要终点或分圈',
}


def meters(value):
    return '缺失' if value is None else f'{value:,.2f} m'


def detail(name, fit):
    data = fit['lap_positions']
    finish = fit['finish']
    matches = data['matching_laps']
    numbers = '、'.join(str(i) for i in matches)
    label = LABELS[data['status']]
    if numbers:
        label += f' · 第 {numbers} 圈'
    items = [('末条定位到末圈',finish['record_to_lap_m']),
             ('末条定位到摘要',finish['record_to_session_m']),
             ('末圈到摘要',finish['lap_to_session_m'])]
    if 'ends_ok' in fit:
        items += [('末条定位到实测终点',fit['last_m']),
                  ('末圈到实测终点',finish['lap_to_marker_m']),
                  ('摘要到实测终点',finish['session_to_marker_m'])]
    flag = ' class="alert"' if data['status']=='earlier' else ''
    parts = [f'<article><h3>{escape(name)}</h3><p{flag}>活动摘要{label}</p><dl>']
    parts.extend(f'<div><dt>{k}</dt><dd>{meters(v)}</dd></div>' for k,v in items)
    parts.append('</dl>')
    if 'ends_ok' in fit:
        parts.extend(f'<p class="alert">{escape(x)}</p>' for x in marker_issues(fit))
    if not fit['lap_check']['ordered'] or not fit['lap_check']['count_ok']:
        parts.append('<p class="alert">请核对分圈数量和顺序，以下序号只表示文件中的排列。</p>')
    parts.append('<details><summary>各圈终点到活动摘要终点</summary><ol>')
    matched = set(matches)
    for n,dist in enumerate(data['session_distances_m'],1):
        desc = '坐标相同' if n in matched else ('少于 0.01 m' if dist==0 else meters(dist))
        parts.append(f'<li>第 {n} 圈　{desc}</li>')
    parts.append('</ol></details></article>')
    return ''.join(parts)


STYLE = """
.ends{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:16px}
.ends article{background:#fff;border:1px solid #d5dfde;border-radius:12px;padding:16px;min-width:0}
.ends h3{font-size:18px;margin:0}.ends article>p{font-weight:600;color:#14685b}
.ends article>p.alert{color:#9f4215}.ends dl{margin:14px 0}
.ends dl div{display:flex;justify-content:space-between;gap:6px;border-top:1px solid #ecf1f2;padding:6px 0}
.ends dd{margin:0;white-space:nowrap;font-variant-numeric:tabular-nums}
.ends ol{padding:0;list-style:none;font-variant-numeric:tabular-nums;max-height:17em;overflow:auto}
.ends summary{cursor:pointer}.ends details{padding:8px 0;border:none}
"""


def section(rows):
    cards = ''.join(detail(name,fit) for name,fit in rows if 'lap_positions' in fit)
    if not cards:
        return ''
    return ('<h2>终点核对</h2><p>末条定位取计时期间最后一个有效位置。重合要求经纬度完全一致。'
            '重复经过同一地点时可能匹配多圈。圈次从 1 开始，按文件顺序排列。</p>'
            '<p>三种位置分别核对，不能用摘要补齐缺失轨迹。只有独立实测的起终点标记能用于现场偏差检查。</p>'
            f'<div class="ends">{cards}</div>')


def render(rows, notice='本地 FIT 复核'):
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 终点核对</title><style>
*{{box-sizing:border-box}}body{{max-width:920px;margin:auto;padding:28px 16px 56px;
font:16px/1.6 system-ui,sans-serif;background:#f2f6f5;color:#183344;overflow-wrap:anywhere}}
header{{color:#176455;font-weight:700}}h2{{font-size:30px;margin:12px 0 0}}p{{margin:8px 0 16px}}
{STYLE}</style><header>FR255 Pro　/　{escape(notice)}</header>{section(rows)}</html>'''


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('activities',nargs='+',type=Path)
    parser.add_argument('--markers',action='store_true',help='用同名 .gpx 的独立实测首尾标记核对偏差')
    parser.add_argument('--html',type=Path,required=True)
    args = parser.parse_args()
    rows = []
    try:
        if args.html.suffix.lower()!='.html':
            raise ValueError('请将报告存为 .html 文件')
        for i,path in enumerate(args.activities,1):
            fit = inspect(path,markers=path.with_suffix('.gpx') if args.markers else None)
            rows.append((f'活动 {i}',fit))
        args.html.write_text(render(rows),encoding='utf-8')
    except (OSError,ValueError) as error:
        parser.error(str(error))
    if args.markers and any(marker_issues(fit) for _,fit in rows):
        parser.exit(1,'独立标记对照存在超过 30 米的偏差，详见报告。\n')
