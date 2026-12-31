"""将 FIT 的逐点、末圈、活动摘要和实测终点距离输出到本地复核页。"""
import argparse
from html import escape
from pathlib import Path

from tools.activity_fit import inspect, end_issues, marker_issues, observed_parts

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


def tail_parts(fit):
    """末次有效位置起算，保留跨暂停或观察边界的所有分段。"""
    context = fit['gap_context']
    start = context['edges']['last_s']
    running = [(r['start_s'], r['end_s']) for r in fit['timer_segments']]
    parts = []
    cursor = start
    for a, b, observed in observed_parts(running, context['observed_losses_s']):
        if b <= start:
            continue
        if cursor < a:
            parts.append(('pause', cursor, a))
        parts.append(('loss' if observed else 'other', max(a, start), b))
        cursor = b
    stop = running[-1][1]
    if cursor < stop:
        parts.append(('pause', cursor, stop))
    active = sum(b-a for kind,a,b in parts if kind != 'pause')
    if abs(active-context['edges']['tail_timer_s']) > 0.0001:
        raise ValueError('末段计时与定位间隔不一致')
    return parts


def before_last(fit):
    """末条定位可能恰在停止秒。独立提示其与上一条定位之间的长间隔。"""
    context = fit.get('gap_context')
    if not context:
        return ''
    last = context['edges']['last_s']
    for gap in reversed(fit.get('position_gaps', ())):
        if gap['end_s'] != last:
            continue
        if gap['start_s'] < context['edges']['first_s']:
            return ''
        return (f'<p class="alert">最后两次定位相隔 {gap["timer_s"]:g} 秒计时'
                f'（第 {gap["start_s"]:g}–{last:g} 秒，扣除暂停 {gap["paused_s"]:g} 秒）。</p>')
    return ''


def tail_detail(fit):
    if 'gap_context' not in fit or not fit.get('timer_segments'):
        return ''
    edges = fit['gap_context']['edges']
    start, stop = edges['last_s'], fit['timer_segments'][-1]['end_s']
    delta = fit['finish']['distance_after_fix_m']
    timing = f'末条定位 {start:g} 秒 · 停止 {stop:g} 秒'
    message = f'活动总里程减去末条定位的累计里程为 {delta:+.2f} 米。' if delta is not None else '缺少里程，无法核对差值。'
    parts = tail_parts(fit)
    if not parts:
        return f'<p>{timing}</p><small>两者在同一秒。{message}</small>'
    labels = {'pause': '暂停', 'loss': '已标失锁', 'other': '其余计时'}
    bar, steps = [], []
    for kind, a, b in parts:
        desc = f'{a:g}–{b:g} 秒　{labels[kind]} {b-a:g} 秒'
        bar.append(f'<i class="tail-{kind}" style="flex:{b-a:g}" title="{desc}"></i>')
        steps.append(f'<li>{desc}</li>')
    active = edges['tail_timer_s']
    loss = sum(b-a for kind,a,b in parts if kind == 'loss')
    flag = ' class="alert"' if active > 5 else ''
    return (f'<p{flag}>{timing}</p><span class="tail-bar" aria-hidden="true">{"".join(bar)}</span>'
            f'<small>计时 {active:g} 秒，其中已标失锁 {loss:g} 秒。另有暂停 {stop-start-active:g} 秒。</small>'
            f'<details><summary>末段时间与里程</summary><ol>{"".join(steps)}</ol>'
            f'<p>{message}里程差不代表缺失的轨迹长度。未标失锁的时段也可能没有信号。</p></details>')


def step_detail(fit):
    data = fit.get('position_steps')
    if not data:
        return ''
    jumps,splits = data['jumps'],data['splits']
    checked = sum(r['status'] in ('jump','within') for r in splits)
    flagged = sum(r['status']=='jump' for r in splits)
    items = []
    for r in jumps:
        delta = r.get('recorded_delta_m')
        text = '累计里程差无法核对' if delta is None else f'累计里程增加 {delta:.2f} 米'
        items.append(f'<li>第 {r["start_s"]:g}–{r["end_s"]:g} 秒 · 位移 {r["displacement_m"]:.2f} 米'
                     f'，筛查线 {r["limit_m"]:g} 米，{text}</li>')
    statuses = dict(time='时间不连续或缺失',pause='跨暂停或在计时段外',missing='坐标缺失',
                    jump='位移较大',within='未超筛查线')
    for r in splits:
        kind = {0:'手动',2:'距离自动'}.get(r['trigger'],'其他')
        at = '' if r['end_s'] is None else f' · 第 {r["end_s"]:g} 秒'
        limit = '' if 'limit_m' not in r else f'，筛查线 {r["limit_m"]:g} 米'
        items.append(f'<li>第 {r["lap"]} 圈 → 下一圈（{kind}）{at} · {meters(r["displacement_m"])}'
                     f'{limit} · {statuses[r["status"]]}</li>')
    count = len(jumps)+flagged
    return (f'<details{" open" if count else ""}><summary>短时大位移 · 定位 {len(jumps)} 处'
            f'，分圈 {flagged} 处</summary><p>检查相邻定位 {data["checked_pairs"]} 对，'
            f'分圈衔接 {checked}/{len(splits)} 处。同秒多定位 {data["duplicate_fix_seconds"]} 秒。</p>'
            f'<ol>{"".join(items)}</ol><small>同一计时段内，相邻定位间隔 1–5 秒，分圈衔接 0–1 秒。'
            f'筛查线按每秒 {data["reference_mps"]} 米加 {data["margin_m"]} 米余量，同秒按一秒算。'
            '仅供复核，不能据此判定漂移、补轨迹或认定记录完整。</small></details>')


def trace_detail(fit):
    row = fit.get('end_trace')
    if row is None:
        return ''
    head = f'<p class="alert">摘要未与末圈重合。最后一次匹配为第 {row["last_match"]} 圈，此后还有 {row["remaining_laps"]} 圈。</p>'
    if row['timer_s'] is None:
        return head+'<p>圈数或时序不足以核对后续定位。</p>'
    distance = meters(row['lap_distance_m']) if row['lap_distance_m'] is not None else '无法核对'
    far = meters(row['max_departure_m']) if row['positions'] else '无后续位置'
    return (head+f'<p>到停止经过 {row["elapsed_s"]:g} 秒，扣除暂停后 {row["timer_s"]:g} 秒。'
            f'此后计时内有 {row["positions"]} 条位置，最远距该圈终点 {far}。后续分圈里程合计 {distance}。</p>'
            '<small>不计分圈同秒位置。重合只说明坐标相同，需结合实际路线核对，不据此断定丢点。</small>')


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
    parts = [f'<article><h3>{escape(name)}</h3><p{flag}>活动摘要{label}</p>{trace_detail(fit)}{tail_detail(fit)}{before_last(fit)}<dl>']
    parts.extend(f'<div><dt>{k}</dt><dd>{meters(v)}</dd></div>' for k,v in items)
    parts.append('</dl>')
    if 'ends_ok' in fit:
        parts.extend(f'<p class="alert">{escape(x)}</p>' for x in marker_issues(fit))
    if not fit['lap_check']['ordered'] or not fit['lap_check']['count_ok']:
        parts.append('<p class="alert">请核对分圈数量和顺序，以下序号只表示文件中的排列。</p>')
    parts.append(step_detail(fit))
    parts.append('<details><summary>各圈终点到活动摘要终点</summary><ol>')
    matched = set(matches)
    for n,dist in enumerate(data['session_distances_m'],1):
        desc = '坐标相同' if n in matched else ('少于 0.01 m' if dist==0 else meters(dist))
        parts.append(f'<li>第 {n} 圈　{desc}</li>')
    parts.append('</ol></details></article>')
    return ''.join(parts)


TAIL_STYLE = """
.ends .tail-bar{display:flex;width:100%;height:10px;overflow:hidden;border-radius:4px;margin:8px 0}
.tail-other{background:#16756b}.tail-loss{background:#d47923}.tail-pause{background:#93a3b8}
.ends small{font-size:14px;display:block}.ends details p{font-size:14px}
"""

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
    rows = [(name,fit) for name,fit in rows if 'lap_positions' in fit]
    cards = ''.join(detail(name,fit) for name,fit in rows)
    legend = ''
    if any('gap_context' in fit and fit.get('timer_segments') for _,fit in rows):
        legend = ('<p>末段色条从最后一条定位画到停止，按各自时长等比例分段。'
                  '橙色为计时中已标注的失锁，灰色为暂停，绿色为其余计时。'
                  '时间从启动算起。展开末段可核对每段秒数。</p>')
    if not cards:
        return ''
    return ('<h2>终点核对</h2><p>末条定位取计时期间最后一个有效位置。重合要求经纬度完全一致。'
            '重复经过同一地点时可能匹配多圈。圈次从 1 开始，按文件顺序排列。</p>'
            '<p>三种位置分别核对，不能用摘要补齐缺失轨迹。只有独立实测的起终点标记能用于现场偏差检查。</p>'
            f'{legend}<div class="ends">{cards}</div>')


def render(rows, notice='本地 FIT 复核'):
    rows = list(rows)
    style = STYLE
    if any('gap_context' in fit and fit.get('timer_segments') for _,fit in rows):
        style += TAIL_STYLE
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 终点核对</title><style>
*{{box-sizing:border-box}}body{{max-width:920px;margin:auto;padding:28px 16px 56px;
font:16px/1.6 system-ui,sans-serif;background:#f2f6f5;color:#183344;overflow-wrap:anywhere}}
header{{color:#176455;font-weight:700}}h2{{font-size:30px;margin:12px 0 0}}p{{margin:8px 0 16px}}
{style}</style><header>FR255 Pro　/　{escape(notice)}</header>{section(rows)}</html>'''


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('activities',nargs='+',type=Path)
    parser.add_argument('--check-summary',action='store_true',help='摘要终点只匹配较早分圈时提示复核并返回 1')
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
    alerts = []
    if args.markers and any(marker_issues(fit) for _,fit in rows):
        alerts.append('独立标记对照存在超过 30 米的偏差')
    if args.check_summary and any(end_issues(fit) for _,fit in rows):
        alerts.append('活动摘要终点仅重合于较早分圈')
    if alerts:
        parser.exit(1,'。'.join(alerts)+'，详见报告。\n')
