"""离线逐圈复核。只展示计时数据，不在 HTML 中写入位置或设备信息。"""
from html import escape


STYLE = """
*{box-sizing:border-box}
body{margin:auto;padding:24px 16px 60px;max-width:820px;color:#132f39;background:#f1f5f5;
font:16px/1.6 system-ui,sans-serif;font-variant-numeric:tabular-nums}
header{color:#246b63;font-weight:bold;letter-spacing:.08em;font-size:14px}
h1,h2,p{margin:10px 0}h1{font-size:27px}h2{font-size:19px}
aside{background:#ffeed7;border-left:4px solid #aa5015;padding:10px 16px;color:#77370e}
section{border:1px solid #d4e1e0;border-radius:12px;padding:12px 18px;background:white;margin:16px 0}
table{width:100%;border-collapse:collapse;text-align:right}
th,td{padding:8px 4px;border-bottom:1px solid #e6eded}
th:first-child,td:first-child{text-align:left}thead{color:#425e66;background:#f1f5f5}
td:last-child{font-weight:700;color:#12635c}
summary{cursor:pointer;padding:12px 0;color:#12534d;font-weight:bold}
small,footer{display:block;color:#425e66;margin-top:12px;font-size:14px}
@media(max-width:560px){body{padding:16px 10px}section{padding:8px}
td,th{padding:7px 1px}table{font-size:clamp(11px,3.4vw,15px)}h1{font-size:23px}}
@media print{section{break-inside:avoid}details>*{display:block}}
"""


def table(labels, rows):
    heading = ''.join(f'<th scope="col">{s}</th>' for s in labels)
    body = ''.join('<tr>'+''.join(f'<td>{value}</td>' for value in row)+'</tr>' for row in rows)
    return f'<table><thead><tr>{heading}</tr></thead><tbody>{body}</tbody></table>'


def block(label, clock, data):
    result = f'<section><h2>{escape(label)}</h2>'
    if not clock:
        return result+'缺少可比较的操作表或有效计时区间。</section>'
    delta = clock['summary_minus_observed']
    result += (f'<p>净计时相差 <b>{delta["timer_s"]:+.3f} 秒</b>，'
               f'经过时间相差 {delta["elapsed_s"]:+.3f} 秒（FIT 减操作表）。</p>')
    if data['reason']:
        return result+'无法拆分到各圈，'+escape(data['reason'])+'。</section>'
    rows = data['laps']
    result += table(['圈','次数','操作','事件','圈摘要','少计','累计'],[
        [r['lap'],r['count'],f"{r['observed_s']:.3f}",f"{r['events_s']:.0f}",
         f"{r['lap_s']:.3f}",f"{r['shortfall_s']:+.3f}",f"{r['cumulative_s']:+.3f}"]
        for r in rows])
    result += '<details><summary>查看整场计时来源</summary>'
    result += table(['来源','经过','暂停','净计时'],[
        [label]+[f'{clock[k][field]:.3f}' for field in ('elapsed_s','paused_s','timer_s')]
        for label,k in [('操作表','observed'),('整秒事件','events'),('活动摘要','summary')]])
    return result+'</details></section>'


def screen_table(run):
    spans = run['screen']['paused']
    if len(spans)!=8:
        return ''
    rows = []
    for i,span in enumerate(spans,1):
        act = run['actions_ms']
        if not act[f'lap{i}']<span['entry_ms'][0]<span['exit_ms'][1]<act[f'lap{i+1}']:
            return ''
        def lag(edge,action):
            return ' 至 '.join(str(t-act[f'{action}{i}']) for t in span[edge+'_ms'])
        rows.append([i+1,lag('entry','pause'),lag('exit','resume'),
                     f"{span['min_ms']/1000:.3f}–{span['max_ms']/1000:.3f}"])
    return ('<section><details><summary>查看地图 PAUSED 字样的出现与消失</summary>'
            +table(['圈','出现 / ms','消失 / ms','可见时长 / s'],rows)
            +'<small>相对暂停或恢复按键，按前后两帧给出范围。假定两帧之间至多一次切换。'
             '画面刷新时间不能代表内部计时器生效时间。</small></details></section>')


def visibility_block(result):
    view = result.get('map_visibility')
    if not view:
        return ''
    labels = {'shown':'可见','away':'不可见','unknown':'未确认'}
    colors = {'shown':'#147663','away':'#ccd7d8','unknown':'#efae53'}
    status = {'below':'低于 80%','at_least':'至少 80%','unconfirmed':'无法确定'}
    rows = []
    for label,key in [('操作表','observer'),('FIT 事件','fit')]:
        counts = view[key]
        rows.append([label]+[f"{counts[k+'_s']:.3f}" for k in labels]+[status[counts['threshold']]])
    spans = result['observer']['map_spans']
    end = spans[-1]['end_ms']
    bar = ''.join(f'<rect x="{s["start_ms"]}" width="{s["end_ms"]-s["start_ms"]}" '
                  f'height="20" fill="{colors[s["view"]]}"/>'
                  for s in spans)
    detail = [[labels[s['view']],f'{s["start_ms"]/1000:.3f}',f'{s["end_ms"]/1000:.3f}']
              for s in spans]
    return ('<section><h2>地图页可见时长</h2><p>同一份现场观察，分别扣除两套计时中的暂停。'
            '只将确定可见的秒数填入耗电表。未确认的时段可能影响 80% 判断。</p>'
            +table(['计时','可见','不可见','未确认','占比判断'],rows)
            +'<small>下图按现场经过时间排列，含暂停。绿色为可见，灰色为不可见，橙色为未确认。</small>'
            +f'<svg width="100%" height="20" viewBox="0 0 {max(1,end)} 20" preserveAspectRatio="none" '
            +f'role="img" aria-label="地图页观察时间轴">{bar}</svg>'
            +'<details><summary>查看每次页面切换</summary>'
            +table(['观察','开始 / 秒','结束 / 秒'],detail)
            +'</details><small>仅代表人工观察。请另行核对地图内容、供电和活动记录。</small></section>')


def render(result):
    trial = 'runs' in result
    if trial:
        caption = 'FR255 · 断网模拟器 / 十圈回放'
        groups = result['runs']
        content = ''.join(block(label,groups[tag]['clocks'],groups[tag]['lap_clock'])
                          for tag,label in [('laps-map','地图字段'),('laps-control','纯计时字段')])
        content += screen_table(groups['laps-map'])
        content += '<section><h2>保存的活动</h2>'
        content += table(['字段','配对数','定位点','最长间隔 / s','终点差 / m'],[
            [label,len(run['operations']['matched']),run['fit']['timer_gps'],
             run['fit']['max_gap_s'],run['finish']['lap_to_session_m']]
            for label,run in zip(('地图','纯计时'),(groups['laps-map'],groups['laps-control']),strict=True)])
        content += ('<small>终点差为活动摘要与最后一圈终点的直线距离。'
                    '纯计时字段也运行 Connect IQ，真机无字段基线需单独测试。</small></section>')
    else:
        caption = 'FR255 · 单次活动 / 操作表与 FIT'
        content = visibility_block(result)+block('分圈记录',result.get('clock_check'),result.get('lap_clock'))
    warnings = ''
    if result['issues']:
        warnings = '<aside><strong>待核查</strong><br>'+'<br>'.join(map(escape,result['issues']))+'</aside>'
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>逐圈核对暂停时长</title><style>{STYLE}</style><body>
<header>{caption}</header><h1>逐圈核对暂停时长</h1>
<p>每圈以秒为单位。少计量等于操作表暂停减去 FIT 圈摘要暂停。正值表示少计暂停，负值表示多计。累计值从第一圈起算。</p>
{warnings}{content}
<footer>整场时长允许相差 2 秒。整秒事件只供交叉检查。操作记录可能包含反应或调度延迟。核对结果不能单独证明原厂记录完整。没有修改原始 FIT。</footer></body></html>
"""
