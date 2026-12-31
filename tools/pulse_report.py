"""生成完全离线的偏航试验记录，分开表示原图、API 诊断和 FIT。"""
from html import escape

from tools.arrival_report import STYLE, gallery
from tools.lap_clock_report import table

NAMES = ('普通字段','诊断字段','纯计时')
STATES = (('pause','暂停'),('off','偏航'),('back','返回'))
RESULT = {'returned':'振动请求已返回','silent':'按设置静默','unconfirmed':'调用情况待查'}


def timeline(screen,name,seconds):
    bars = []
    for state,label in STATES:
        for span in screen[state]:
            start = span['entry_ms'][1]/1000
            end = span['exit_ms'][1]/1000
            bars.append(f'<span class="{state}" style="left:{100*start/seconds:.3f}%;'
                        f'width:{100*(end-start)/seconds:.3f}%" '
                        f'title="{label} {start:.2f}–{end:.2f} 秒"></span>')
    return f'<div class="row"><b>{name}</b><div class="track">{"".join(bars)}</div></div>'


def render(folder,result,tags,shots):
    runs = result['runs']
    names = dict(zip(tags,NAMES,strict=True))
    pictures,rules = gallery(folder,runs,shots,tags[:2],56,lambda tag,t:names[tag]+f' · {t} 秒')
    lines = []
    onsets = []
    records = []
    for tag,name in names.items():
        run = runs[tag]
        if 'screen' in run:
            screen = run['screen']
            lines.append(timeline(screen,name,163))
            onsets.append([name]+['、'.join(f"{r['entry_ms'][1]/1000:.2f}" for r in screen[k]) or '未检出'
                                  for k in ['off','back']])
        data = run['fit']
        mem = result['memory'][tag]['max_displayed_kB']
        records.append([data['timer_gps'],data['max_gap_s'],data['distance_m'],
                        f"{run['clocks']['summary_minus_observed']['timer_s']:+.3f}",
                        data['finish']['lap_to_session_m'],'待核' if mem is None else mem])
    trace = []
    for event in result['trace']['changes']:
        duration = event['confirmation_ms']
        trace.append(['偏航' if event['off'] else '返回',event['seq'],
                      '待查' if duration is None else f'{duration/1000:.3f}',
                      RESULT[event['vibration']] if event['off'] else '仅显示文字'])
    warnings = []
    for msg in result['issues']:
        for key,name in names.items():
            msg = msg.replace(key,name)
        warnings.append('<li>'+escape(msg)+'</li>')
    perf = result['performance']
    perf_note = '诊断采样未核实。'
    if perf:
        perf_note = (f"诊断字段在原厂计时运行时收到 {perf['running']['fixes']} 个有效定位回调。"
                     f"从进入回调到绘制结束的 P95 为 {perf['running']['p95_ms']} 毫秒，"
                     f"整个回放期间采样最高内存 {perf['used_max_bytes']/1024:.1f} KiB。")
    labels = ('计时内定位数','最长间隔 / 秒','里程 / 米','净计时差 / 秒','摘要距末圈 / 米','最高读数 / kB')
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 偏航与短振动</title>
<style>{STYLE}{rules}
input{{width:1px;height:1px;margin:0;pointer-events:none}}
.row{{display:flex;align-items:center;gap:.7em;font-size:14px;margin:8px 0}}
.track{{height:17px;position:relative;background:#d7e3e3;flex:1;border-radius:4px;overflow:hidden}}
.track span{{position:absolute;height:100%}}.pause{{background:#657896}}.back{{background:#047862}}
.off{{background:#c55a14}}.key{{font-size:14px;margin-top:17px}}.key i{{display:inline-block;
width:12px;height:12px;border-radius:3px;margin-right:5px}}h2{{margin:24px 0 10px}}
</style><body><header>FR255 PRO　/　断网模拟器</header>
<h1>两次偏航，中途暂停一次</h1>
<p>在香港路线同一位置模拟两次离开和返回，最远偏移 72 米。第 26 秒暂停，第 35 秒恢复。点击时间查看实际画面。诊断字段额外输出日志。</p>
{pictures}
<div class="key">起播后 0–163 秒　<i class="pause"></i>暂停　<i class="off"></i>偏航　<i class="back"></i>返回</div>
{''.join(lines)}
<h2>屏幕何时出现提示</h2>
{table(['地图','偏航 / 秒','返回 / 秒'],onsets)}
<p>按主机时钟每秒比对一帧。色条从首次识别到第一帧不再显示。首次偏航的确认时间从恢复计时后重新累计。</p>
<h2>诊断字段的振动请求</h2>
{table(['事件','定位序号','确认约用时 / 秒','处理'],trace)}
<p>此处只读诊断日志。序号从首次有效定位开始，确认时长按字段内部时钟估算。接口正常返回无法证明马达实际振动，仍需真机核实。</p>
<h2>原厂活动与内存采样</h2>
{table(['检查项',*NAMES],zip(labels,*records,strict=True))}
<p>净计时差取活动摘要减操作表。最高读数来自模拟器状态栏，可能遗漏瞬时峰值。纯计时对照也加载了 Connect IQ 字段。</p>
<p>{perf_note} 这些采样无法确认手表的实际显示延迟和长时间运行峰值。</p>
<aside><h2>需要复核</h2><ul>{''.join(warnings)}</ul></aside>
<footer>GPX 基于 TrailArc 的香港 HK100 The Half 公开轨迹，偏移与时间为人工生成。请勿按偏航点实地行走。道路及山径 © OpenStreetMap contributors，ODbL。高程来自 AWS Terrain Tiles Skadi。</footer></body></html>
"""
