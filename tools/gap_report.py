"""将 outdoor 的短测位置对照导出为无外部依赖的中文复核页。"""
from html import escape

from tools import lap_report

GROUPS = {
    'check_first': '优先核查',
    'nearby_gap': '基线也有间隔',
    'unresolved': '证据不足',
    'one_control': '只有一趟基线',
}
REASONS = {
    'missing':'找不到两侧参照位置', 'ambiguous':'重复经过或久停',
    'order':'行进顺序或方向不明', 'pause':'跨越暂停', 'loss':'与失锁观察重叠',
    'duplicate':'同秒有多个位置', 'edge':'起点或终点缺少定位', 'short':'两侧定位范围不足',
    'near_static':'间隔两端过近', 'ambiguous_inside':'区间内位置重复',
    'missing_inside':'无法确认经过间隔两端', 'continuous':'未见超过 5 秒的间隔',
    'nearby_gap':'附近也有超过 5 秒的间隔',
    'jump':'相邻定位、分圈衔接或路线里程出现跳变',
    'repeat':'逐秒坐标相同超过 5 秒且里程增加',
}


def clock(seconds):
    h,rem = divmod(int(seconds),3600)
    m,s = divmod(rem,60)
    return f'{h:02}:{m:02}:{s:02}'


def span(row):
    return clock(row['start_s'])+' – '+clock(row['end_s'])


def card(row, fit):
    gap = fit['position_gaps'][row['gap']-1]
    label = GROUPS[row['status']]
    title = escape(row['run_id'])+' · #'+str(row['gap'])
    text = [f'<details class="{row["status"]}"><summary><b>{label}</b> <strong>{title}</strong> '
            f'<time>{span(row)}</time> <em>{row["timer_s"]:g} 秒</em></summary>',
            f'<p>间隔内部有 {gap["records_inside"]} 条运动记录，其中 {gap["heart_inside"]} 条含心率，'
            f'{gap["cadence_inside"]} 条含步频。已扣除暂停 {gap["paused_s"]:g} 秒。</p>']
    if 'displacement_m' in gap:
        movement = f'两端直线距离 {gap["displacement_m"]:.1f} 米'
        if 'recorded_delta_m' in gap:
            movement += f'，FIT 累计里程增加 {gap["recorded_delta_m"]:.1f} 米'
        text.append('<p>'+movement+'。两端接近也可能是折返，无法单凭距离确认静止。</p>')
    if 'reason' in row:
        text.append('<p>地图组或两侧参照区域'+REASONS[row['reason']]+'，未配对。</p>')
    for name,item in row.get('controls',{}).items():
        line = f'<div><strong>{escape(name)}</strong>　{REASONS[item["status"]]}'
        if 'max_gap_s' in item:
            line += f'　<time>{span(item)}</time>　最长 {item["max_gap_s"]:g} 秒 · {item["fixes"]} 个定位'
        text.append(line+'</div>')
    return ''.join(text)+'</details>'


def repeat_section(records):
    rows = [(name, row) for name,run in records.items()
            for row in run['fit'].get('repeated_positions',())]
    if not rows:
        return ''
    rising = sum((row['recorded_delta_m'] or 0)>0 for _,row in rows)
    lines = []
    for name,row in rows:
        delta = row['recorded_delta_m']
        movement = ('里程无法核对' if delta is None else
                    '里程不变' if delta==0 else f'里程增加 {delta:.2f} 米')
        lines.append(f'<div><strong>{escape(name)}</strong>　<time>{span(row)}</time>　'
                     f'{row["timer_s"]:g} 秒 · {row["records"]} 条　{movement}</div>')
    return (f'<details class="repeats"><summary>逐秒坐标相同超过 5 秒 · {len(rows)} 段'
            f'，其中 {rising} 段里程增加</summary>'
            '<p>这里每秒都有位置，单独列出。请结合现场停留、传感器和失锁记录复核。'
            '里程增加的区段不能作为连续定位的依据。</p>'+''.join(lines)+'</details>')


def course_section(records):
    items = []
    for name,run in records.items():
        check = run['fit'].get('course')
        if not check:
            continue
        summary = (f'<strong>{escape(name)}</strong>　按序核实 {check["matched_prefix"]} / '
                   f'{check["stations"]} 点，含弯道和折返加查点 {len(check["added_stations_m"])} 个')
        notes = ''.join(f'<p>{escape(msg)}</p>' for msg in check['issues'])
        branches = check.get('branches')
        if branches:
            jumps = branches['jumps']
            checked = branches['checked_pairs']
            notes += f'<p>路线里程跳变 {len(jumps)} 处 · 已检查 {checked} 对，跳过 {sum(branches["skipped"].values())} 对。</p>'
            if jumps:
                notes += '<ol>'+''.join(
                    f'<li>第 {r["start_s"]:g}–{r["end_s"]:g} 秒 · 直线 {r["move_m"]:.2f} 米，'
                    f'沿规划路线至少约 {r["min_course_m"]:,.2f} 米</li>' for r in jumps)+'</ol>'
            notes += '<small>仅检查同一计时段、短时间且靠近 GPX 的定位对。请结合实地绕行和定位误差复核。</small>'
        items.append(f'<div>{summary}{notes}</div>')
    if not items:
        return ''
    return ('<details><summary>规划路线与 FIT 经过顺序</summary>'
            '<p>每个抽查点需在 30 米内找到时间递增的位置。遇到首个缺口后停止配对。'
            '暂停、失锁或走了另一条路都可能导致缺口。全部匹配仍可能漏掉短距离绕行。</p>'
            +''.join(items)+'</details>')


def developer_section(records):
    if not any(r['fit'].get('source',{}).get('developer') for r in records.values()):
        return ''
    lines = []
    for name,run in records.items():
        source = run['fit'].get('source')
        if source is None:
            note = '缺少来源检查结果'
        else:
            counts = source.get('developer',{})
            note = (f"逐条记录 {counts.get('record',0)} 条，其中有值 {counts.get('record_with_value',0)} 条，"
                    f"圈 {counts.get('lap',0)} 条，"
                    f"活动摘要 {counts.get('session',0)} 条，字段声明 {counts.get('descriptions',0)} 个")
        lines.append(f'<li><strong>{escape(name)}</strong>　{note}</li>')
    return ('<details open><summary>FIT 附加字段对照</summary>'
            '<p>数字是带开发者字段的消息条数，缺值也计入。请核对各组的记录设置和已加载扩展。'
            '零条无法证明没有加载 Connect IQ 字段。</p><ul>'+''.join(lines)+'</ul></details>')


def ram_section(records):
    tables = []
    for name,run in records.items():
        data = run['fit'].get('field_memory')
        if not data:
            continue
        high = data['max_observed_bytes']
        status = '没有有效读数' if high is None else f'最高读数 {high:,} B'
        title = f'<strong>{escape(name)}</strong>　{status}'
        lines = []
        for r in data['readings']:
            match = '无法配对' if r['pause'] is None else f'暂停 {r["pause"]}'
            used = '--' if r['used_bytes'] is None else f'{r["used_bytes"]:,} B'
            lines.append(f'<li>第 {r["at_s"]:g} 秒 · {match} · RAM {used} · N {r["samples"]}</li>')
        issues = ''.join(f'<p>{escape(text)}</p>' for text in data['issues'])
        tables.append(f'<div>{title}<ul>{"".join(lines)}</ul>{issues}</div>')
    if not tables:
        return ''
    return ('<details><summary>地图字段暂停页内存读数</summary>'
            '<p>RAM 是字段加载或重置后采样的最高已用字节数，N 是采样次数。'
            '按启动后的经过秒数与 FIT 暂停配对。超过 209,920 B 时告警，'
            '采样可能漏掉瞬时峰值。没有抄录的活动不列入本表。</p>'
            +''.join(tables)+'</details>')


def render(report, *, synthetic=False):
    data = report.get('gap_comparison')
    if data is None:
        raise ValueError('位置对照需要同批 stock 和 field 短测')
    records = {r['run_id']:r for r in report['runs'] if r['mode'] in ('stock','field')}
    items = data['details']
    filters = {'all':'全部', **GROUPS}
    extra = lap_report.REFERENCE_STYLE if any('reference' in r['fit'] for r in records.values()) else ''
    style = ''.join(f'#pick-{k}:checked ~ section details:not(.{k}){{display:none}}' for k in GROUPS)
    buttons = ''.join(
        f'<input type="radio" name="status" id="pick-{k}" {"checked" if k=="all" else ""}>'
        f'<label for="pick-{k}">{name} · {len(items) if k=="all" else data["counts"].get(k,0)}</label>'
        for k,name in filters.items() if k=='all' or k in data['counts'])
    cards = ''.join(card(r,records[r['run_id']]['fit']) for k in GROUPS for r in items if r['status']==k)
    warnings = [f'<p><strong>{escape(name)}</strong>　{escape("。".join(r["review"]))}</p>'
                for name,r in records.items() if r['review']]
    notice = '合成 FIT 演示 · 不能用于真机验收' if synthetic else '本地 FIT 复核 · 不自动判定原厂记录通过'
    if not cards:
        cards = '<p>地图组未检出超过 5 秒的位置间隔。仍需核对活动来源和其他检查结果。</p>'
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 位置记录对照</title>
<style>
*{{box-sizing:border-box}}body{{margin:auto;padding:32px 16px 60px;max-width:960px;background:#f3f5f5;
color:#183344;font:16px/1.6 system-ui,sans-serif;overflow-wrap:anywhere}}
header{{font-weight:650;color:#08665f}}h1{{line-height:1.25;margin:12px 0}}p{{margin:9px 0}}
aside{{background:#fff3d8;border-left:4px solid #bc750f;padding:12px 16px;margin:20px 0}}
input{{position:absolute;opacity:0}}label{{display:inline-block;background:#e0e9ec;border-radius:6px;
cursor:pointer;margin:4px 6px 4px 0;padding:6px 10px;font-weight:600}}
input:focus-visible+label{{outline:3px solid #c45809}}input:checked+label{{background:#175465;color:white}}
section{{margin-top:18px}}details{{background:white;border:1px solid #d8e2e4;border-radius:8px;
padding:10px 14px;margin:9px 0}}summary{{cursor:pointer;font-weight:600}}
section summary{{display:grid;grid-template-columns:1.05fr .85fr 1.8fr .5fr;gap:8px;align-items:center}}
section summary:after{{display:none}}section b:before{{content:"＋ ";font-size:16px}}
details[open] b:before{{content:"− "}}details[open] summary{{margin-bottom:12px}}
time{{font-variant-numeric:tabular-nums;white-space:nowrap}}b{{font-size:15px;color:#476171}}
.check_first b{{color:#ae4108}}.nearby_gap b{{color:#116b68}}em{{font-style:normal;text-align:right}}
div{{padding:8px 0;border-top:1px solid #d8e2e4}}details p,div{{font-size:15px}}
@media(max-width:680px){{body{{padding-top:20px}}section summary{{grid-template-columns:1fr auto}}h1{{font-size:26px}}}}
{style}
{lap_report.STYLE}{lap_report.TAIL_STYLE}{extra}
</style>
<header>FR255 Pro　/　{notice}</header>
<h1>定位间隔对照</h1>
<p>地图组 {len(data["field_runs"])} 趟，原厂基线 {len(data["control_runs"])} 趟。按地点比较超过 5 秒的计时内定位间隔。</p>
<aside>优先核查表示所有可比基线在该路段都未见长间隔，仍需查明原因。基线附近有长间隔也不能排除地图组的问题。</aside>
{developer_section(records)}{repeat_section(records)}{course_section(records)}{ram_section(records)}
{buttons}<section>{cards}</section>
<p>点击条目查看各趟次的经过时间。时间从该趟启动计时算起，包含暂停。右侧秒数已扣除暂停。基线区间包含前后参照位置。</p>
{lap_report.section((name,row['fit']) for name,row in records.items())}
<details><summary>活动待核查项 · {len(warnings)} 趟</summary>{''.join(warnings)}</details>
</html>'''
