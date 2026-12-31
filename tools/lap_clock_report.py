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
        content = block('分圈记录',result.get('clock_check'),result.get('lap_clock'))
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
