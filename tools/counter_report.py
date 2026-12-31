"""生成断网可选中每个长间隔的 FIT 计数核对页。"""
from html import escape

from tools.lap_clock_report import table
from tools.pulse_trial import SECONDS,TAGS

LABELS = ('普通地图','动态计数','纯计时')
EXPERIMENT = ('无计数','动态计数','固定值')


def interval(pair):
    a,b = pair
    return f'{a:g}' if a==b else f'{a:g}–{b:g}'


def timeline(runs,gaps,labels):
    # 横轴只使用保存下来的 FIT 时间，不把回调序号当作秒数。
    end = max(SECONDS,max(runs[t]['decoded']['actions']['stop'][0] for t in TAGS))
    def x(s):
        return 112+690*s/end
    pieces = ['<svg viewBox="0 0 820 228" role="img" xmlns="http://www.w3.org/2000/svg">'
              '<title>三组原厂 FIT 计时内含坐标的记录，按经过秒数排列</title>']
    for i,g in enumerate(gaps):
        a,b = map(x,(g['start_s'],g['end_s']))
        pieces.append(f'<rect class="mark m{i}" x="{a:.2f}" y="30" width="{b-a:.2f}" height="188" fill="#ffd798"/>')
    for tick in range(0,int(end)+1,20):
        pos = x(tick)
        pieces.append(f'<path d="M{pos:.2f} 30v188" stroke="#c6d4d8"/>'
                      f'<text x="{pos:.2f}" y="20" text-anchor="middle">{tick}</text>')
    for i,(tag,name) in enumerate(zip(TAGS,labels,strict=True)):
        run = runs[tag]
        y = 63+i*61
        a, = run['decoded']['actions']['pause']
        b, = run['decoded']['actions']['resume']
        pieces.append(f'<text x="7" y="{y+6}">{name}</text>'
                      f'<rect x="{x(a):.2f}" y="{y-21}" width="{x(b)-x(a):.2f}" height="42" fill="#ccd5dc"/>'
                      f'<path d="M112 {y}H{x(run["decoded"]["actions"]["stop"][0]):.2f}" stroke="#9fb3ba"/>')
        colour = '#ba4317' if i==1 else '#006961'
        for t in run['position_s']:
            pieces.append(f'<path d="M{x(t):.2f} {y-14}v28" stroke="{colour}" stroke-width="3">'
                          f'<title>{name} · FIT 第 {t:g} 秒</title></path>')
    return ''.join(pieces)+'</svg>'


def render(result):
    runs = result['runs']
    data = result['counter']
    gaps = result['intervals']
    labels = EXPERIMENT if result['isolate'] else LABELS
    names = dict(zip(TAGS,labels,strict=True))
    selected = max(range(len(gaps)),key=lambda i:gaps[i]['end_s']-gaps[i]['start_s'],default=None)
    buttons,panels,styles = [],[],[]
    for i,g in enumerate(gaps):
        start,end = g['start_s'],g['end_s']
        checked = ' checked' if i==selected else ''
        buttons.append(f'<input type="radio" name="interval" id="g{i}"{checked}>'
                       f'<label for="g{i}">{start:g}–{end:g} 秒</label>')
        styles.append(f'#g{i}:checked~.selection .m{i}{{display:block}}')
        tag = next(iter(g['sources']))
        src = g['sources'][tag]
        owners = '、'.join(names[k] for k in g['sources'])
        motion = (f"{names[tag]}对应的 GPX 共 {src['pairs']} 种候选配对，沿输入路径移动 {interval(src['path_m'])} 米，"
                  f"其中相邻坐标完全相同的时长为 {interval(src['repeated_s'])} 秒。"
                  if src else '未能核实对应的 GPX 路段。')
        delta = g['fix_delta']
        changes = (f'动态计数组两端累计值相差 {delta} 次，区间内另有 {g["inside"]} 条位置记录。'
                   if delta is not None else '动态计数组缺少可直接比对的两个端点。')
        panels.append(f'<div class="mark m{i}"><b>{start:g}–{end:g} 秒　{owners}出现长间隔</b>'
                      f'<div>{changes}{motion}</div></div>')
    stats = []
    warnings = []
    for tag,name in zip(TAGS,labels,strict=True):
        run = runs[tag]
        fit = run['fit']
        peak = result['memory'][tag]['max_displayed_kB']
        stats.append([name,fit['timer_gps'],fit['over_5s'],fit['max_gap_s'],fit['finish']['lap_to_session_m'],
                      peak if peak is not None else '待核'])
    for msg in result['issues']:
        for tag,name in zip(TAGS,labels,strict=True):
            msg = msg.replace(tag,name)
        warnings.append('<li>'+escape(msg)+'</li>')
    snapshots = table(['FIT 经过秒数','累计有效定位回调数'],
                      [(f'{t:g}',v if v is not None else '待核') for t,v in data['positions']])
    title = '选择一段超过 5 秒的记录间隔' if gaps else '三组都没有超过 5 秒的间隔'
    caution = ('三组都在地图上输出诊断日志。动态计数与固定值组的摘要均累计定位回调。'
               '固定值组每次向记录字段写入零。' if result['isolate'] else '纯计时字段同样运行在 Connect IQ 中。')
    total = data['session'] if data['session'] is not None else '待核'
    return f'''<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 定位回调与 FIT 记录</title>
<style>
*{{box-sizing:border-box}}body{{font:16px/1.65 system-ui,sans-serif;font-variant-numeric:tabular-nums;
max-width:934px;margin:auto;padding:28px 16px 60px;background:#eff4f4;color:#173244}}
header{{color:#006961;font-weight:bold;letter-spacing:.07em;font-size:14px}}
h1{{font-size:clamp(24px,4vw,34px);line-height:1.3;margin:12px 0}}h2{{font-size:20px;margin:20px 0 8px}}
section,details{{background:white;border:1px solid #dae5e5;border-radius:14px;padding:16px;margin:12px 0}}
input{{opacity:0;position:absolute;width:1px;height:1px;margin:0;pointer-events:none}}
label{{display:inline-block;border:1px solid #abc5c5;padding:5px 10px;margin:2px;border-radius:7px;
font-size:14px;cursor:pointer}}input:checked+label{{background:#006961;color:white}}
input:focus-visible+label{{outline:3px solid #ac541b}}.mark{{display:none}}{''.join(styles)}
div.mark{{background:#fff2dc;border-left:4px solid #cf630b;padding:10px 14px;margin-top:12px}}
b{{font-size:18px;color:#8c3905}}svg{{width:100%;min-width:620px;display:block;fill:#163549;font-size:18px}}
.scroll{{overflow-x:auto;margin:10px 0}}small{{color:#405c69}}summary{{cursor:pointer;font-weight:600}}
table{{border-collapse:collapse;width:100%;font-size:15px}}td,th{{padding:8px;text-align:right;border-bottom:1px solid #dae6e9}}
td:first-child,th:first-child{{text-align:left;white-space:nowrap}}th{{background:#e1eded}}
@media(max-width:600px){{body{{padding:16px 10px}}section,details{{padding:10px}}td,th{{padding:4px 2px;font-size:12px}}}}
</style><body><header>FR255 PRO　/　断网模拟器　/　原厂活动</header>
<h1>附加计数后，FIT 记录有多密？</h1>
<p>在同一条人工偏航轨迹上比较三种字段。橙色竖线对应动态计数组。按各自活动开始后的秒数对齐，计数只属于动态计数组，不能用于补齐其他组的轨迹。</p>
<section><h2>{title}</h2>
{''.join(buttons)}
<div class="selection">{''.join(panels)}
<div class="scroll">{timeline(runs,gaps,labels)}</div></div>
<small>横轴为各自从首次启动起算的 FIT 经过秒数。竖线为含坐标的记录，灰色为暂停，橙色为选中的时间段。窄屏可横向滚动。GPX 端点允许前后 3 秒、1 米内匹配，列出所有顺序配对的范围。</small></section>
<section><h2>三组保存结果</h2>
{table(['字段','位置数','超过 5 秒','最长 / 秒','摘要距末圈 / 米','内存 / kB'],stats)}
<p>动态计数组的诊断日志共计 {data['logged']} 次运行中的有效定位回调，FIT 摘要中的累计值为 {total}。计数差反映两次写入之间的更新，无法判定每秒都有新卫星定位。内存列为模拟器状态栏采样最高读数。</p>
<small>{caution}当前数据无法替代真机无字段对照，不能用于确认心率、同步或十小时续航。</small></section>
<details><summary>动态计数组的各条位置记录</summary>{snapshots}</details>
<details open><summary>仍需复核</summary><ul>{''.join(warnings)}</ul></details>
<small>原路线来自 TrailArc 香港 HK100 The Half，偏移、速度和时间为人工生成。请勿按这些位置实地行走。</small></body></html>'''


def standalone(result):
    """供仓库文档直接查看的静态时间轴。"""
    labels = EXPERIMENT if result['isolate'] else LABELS
    svg = timeline(result['runs'],[],labels)
    return svg.replace('</title>', '</title><rect width="820" height="228" fill="white"/>',1)+'\n'
