"""将四种写入方式的 FIT 位置时间轴、诊断回调和未决问题保存在一个离线页面。"""
from html import escape

from tools.diagnostic_build import WRITE_MODES
from tools.lap_clock_report import STYLE,table

LABELS = dict(zip(('pulse-'+mode for mode in WRITE_MODES),
                  ('仅权限','仅注册','只写摘要','逐条写入'),strict=True))


def timeline(result,lo=0,hi=None):
    runs = result['runs']
    hi = hi or max(run['windows'][-1][1] for run in runs.values())
    tick = 20 if hi-lo>80 else 5

    def x(t):
        return round(130+(t-lo)*630/(hi-lo),2)

    out = ['<svg viewBox="0 0 800 260" xmlns="http://www.w3.org/2000/svg" role="img" '
           'font-size="17" font-family="sans-serif" fill="#163b41">',
           f'<title>FIT 第 {lo:g} 至 {hi:g} 秒的原厂位置记录</title>',
           '<rect width="800" height="260" fill="white"/>',
           '<text x="8" y="25">经过秒数</text>']
    for t in range(lo,int(hi)+1,tick):
        out.append(f'<path stroke="#d3e1e0" d="M{x(t)} 36V250"/>'
                   f'<text x="{x(t)}" text-anchor="middle" y="25">{t}</text>')
    for i,(tag,label) in enumerate(LABELS.items()):
        y = 64+i*53
        run = runs[tag]
        out.append(f'<text x="8" y="{y+5}">{label}</text>')
        for (a,b),(c,d) in zip(run['windows'],run['windows'][1:]):
            if c>lo and b<hi:
                out.append(f'<rect x="{x(max(b,lo))}" y="{y-19}" height="38" '
                           f'width="{x(min(c,hi))-x(max(b,lo)):.2f}" fill="#d5dde5"/>')
        out.append(f'<path stroke="#799d9d" d="M{x(lo)} {y}H{x(min(hi,run["windows"][-1][1]))}"/>')
        for gap in run['fit']['position_gaps']:
            a,b = max(lo,gap['start_s']),min(hi,gap['end_s'])
            if b>a and not gap['paused_s']:
                out.append(f'<rect x="{x(a)}" y="{y-17}" width="{x(b)-x(a):.2f}" '
                           'height="34" fill="#ffe2b3"/>')
        for t in run['position_s']:
            if lo<=t<=hi:
                out.append(f'<path d="M{x(t)} {y-13}v26" stroke="#006860" stroke-width="2.5">'
                           f'<title>{label} · {t:g} 秒</title></path>')
    return ''.join(out)+'</svg>\n'


def render(result):
    controls,views,rules = [],[],[]
    for i,(label,start,end) in enumerate([('全程',0,None),('20–65 秒',20,65),('100–145 秒',100,145)]):
        checked = ' checked' if i==0 else ''
        controls.append(f'<input type="radio" name="window" id="w{i}"{checked}>'
                        f'<label for="w{i}">{label}</label>')
        views.append(f'<div class="view v{i}">{timeline(result,start,end)}</div>')
        rules.append(f'#w{i}:checked~.v{i}{{display:block}}')
    density,fields,performance,details = [],[],[],[]
    for tag,label in LABELS.items():
        run = result['runs'][tag]
        stats,fit,layout = run['performance'],run['fit'],run['layout']
        density.append([label,run['calls']['fixes'],run['decoded']['records'],
                        fit['timer_gps'],fit['over_5s'],f"{fit['max_gap_s']:g}"])
        fields.append([label,run['calls']['updates'],layout['descriptions'],f"{layout['record_with_value']} / {layout['record']}",
                       layout['session'],f"{run['bytes']:,}"])
        ram = result['memory'][tag]['max_displayed_kB']
        performance.append([label,stats['running']['p95_ms'],stats['running']['max_ms'],
                            '待核' if ram is None else ram,fit['finish']['lap_to_session_m']])
        times = '、'.join(f'{t:g}' for t in run['position_s'])
        data = run['contribution']
        if data:
            values = '、'.join('缺值' if v is None else str(v) for v in data['values'])
            note = ('活动摘要' if data['kind']=='session' else '全部 record 中')+'的附加值'
            details.append(f'<details><summary>{label}的原始时刻及附加值</summary>'
                           f'<p>含坐标的计时记录，单位为秒</p><small>{times}</small>'
                           f'<p>{note}</p><small>{values}</small></details>')
        else:
            details.append(f'<details><summary>{label}的位置记录时刻</summary><small>{times}</small></details>')
    warnings = []
    for msg in result['issues']:
        for tag,label in LABELS.items():
            msg = msg.replace(tag,label)
        warnings.append('<li>'+escape(msg)+'</li>')
    return f'''<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · FIT 写入方式对照</title>
<style>{STYLE}
input{{position:absolute;opacity:0;width:1px;height:1px;pointer-events:none;margin:0}}
label{{display:inline-block;padding:5px 9px;border:1px solid #98b6b6;border-radius:6px;
cursor:pointer;font-size:14px;margin:0 3px 5px 0}}
input:checked+label{{background:#006860;color:white}}input:focus-visible+label{{outline:3px solid #a85412}}
.view{{display:none;overflow:auto}}{''.join(rules)}
svg{{width:100%;min-width:590px;display:block}}
td:first-child{{white-space:nowrap}}td,th{{font-variant-numeric:tabular-nums}}
details small{{overflow-wrap:anywhere}}li{{margin-bottom:4px}}ul{{padding-left:20px}}
@media(max-width:380px){{label{{font-size:12px;padding:5px}}}}
</style><body><header>FR255 PRO　/　断网模拟器　/　四组配对回放</header>
<h1>改变 FIT 写入方式后，定位记录有多密？</h1>
<p>四组使用相同地图、权限和输入轨迹。只在原厂活动计时运行时统计有效定位回调。重复坐标也可对应多次回调。</p>
<section><h2>原厂 FIT 的位置记录</h2>
{''.join(controls)}{''.join(views)}
<small>每条绿色竖线代表一条含位置的计时记录。灰色为暂停，浅橙色为超过 5 秒且未跨暂停的间隔。横轴按各组 FIT 启动时刻对齐，窄屏可横向滚动。</small>
{table(['方式','回调数','记录数','位置数','超过 5 秒','最长 / 秒'],density)}
<small>记录数包含全部 record，位置数仅统计计时窗口内带经纬度的记录。边界处也可能有记录。</small></section>
<section><h2>调用和文件内容</h2>
<p>仅权限组未创建字段。仅注册组创建逐条记录字段，始终不赋值。其余两组分别只向活动摘要或逐条记录写入累计回调数。</p>
{table(['方式','赋值次数','声明数','有值 / 附加记录','附加摘要','文件 / B'],fields)}
<small>附加记录和附加摘要统计带开发者字段的消息数。有值指其中至少有一个附加字段包含数据，零也计入。赋值次数只来自程序日志。</small>
{''.join(details)}</section>
<section><h2>地图绘制与原厂终点</h2>
{table(['方式','P95 / ms','最长 / ms','内存 / kB','摘要距末圈 / 米'],performance)}
<small>耗时从计时中的有效定位回调开始算到绘制结束。内存为模拟器状态栏采样最高值，可能漏掉瞬时峰值。</small></section>
<aside><strong>仍需复核</strong><ul>{''.join(warnings)}</ul></aside>
<footer>仅供模拟器比较。四组都加载诊断地图字段，真机无字段基线、心率、自动分圈、同步和续航另测。输入源自 TrailArc 香港 HK100 The Half，人工生成两次偏航、时间和海拔。请勿依此轨迹实地行走。</footer></body></html>'''
