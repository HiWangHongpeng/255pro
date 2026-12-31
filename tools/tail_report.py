"""固定时间尺度比较原厂 FIT 的尾段，支持离线展开每条定位。"""
from tools.lap_report import STYLE, TAIL_STYLE, section


LABELS = {'prior': '上轮 · 地图字段',
          'ended-map': '提前结束 · 地图字段', 'ended-control': '提前结束 · 纯计时',
          'continuous-map': '持续输入 · 地图字段', 'continuous-control': '持续输入 · 纯计时'}


def series(key, row, left, right):
    end = row['tail']
    last = end['last_s']
    stop = last+end['until_stop_s']

    def pos(t):
        return 100*(t-left)/(right-left)

    dots = ''.join(f'<i style="left:{pos(t):.3f}%" title="{t:g} 秒 · 点序 {i}"></i>'
                   for t,i in end['fixes'] if t >= left)
    bands = []
    warnings = []
    for gap in row['fit']['position_gaps']:
        a, b = gap['start_s'], gap['end_s']
        if a < row['gap_context']['edges']['first_s'] or b > last or b <= left:
            continue
        x = pos(max(left, a))
        bands.append(f'<span class="between" style="left:{x:.3f}%;width:{pos(b)-x:.3f}%"></span>')
        warnings.append(f'<small>第 {a:g}–{b:g} 秒，两次定位相隔 {gap["timer_s"]:g} 秒计时</small>')
    cells = ''.join(f'<li>{t:g} 秒 → {i}</li>' for t,i in end['fixes'])
    lap = row['indices']['lap']
    lap = '未知' if lap is None else str(lap)
    return f'''<div class="line"><div class="title"><b>{LABELS[key]}</b>
<strong>{end['until_stop_s']:g} 秒</strong></div>
<div class="track">{"".join(bands)}<span style="left:{pos(last):.3f}%;width:{pos(stop)-pos(last):.3f}%"></span>
{dots}<u style="left:{pos(stop):.3f}%"></u></div>
<div class="scale"><span>{left:g} 秒</span><span>{right:g} 秒</span></div>
{"".join(warnings)}<details><summary>最后定位 {last:g} 秒 · 点序 {end['last_index']}　末圈点序 {lap}</summary>
<p>停止 {stop:g} 秒，共 {len(end['fixes'])} 个计时内定位。下表从 FIT 相对秒数指向 GPX 点序。</p>
<ul>{cells}</ul></details></div>'''


def render(data):
    rows = dict(data['runs'])
    if 'prior' in data:
        rows['prior'] = data['prior']
    if set(rows) not in (set(LABELS), set(LABELS)-{'prior'}):
        raise ValueError('末段对照需要两种输入和两种字段')
    left = min(60, min(r['tail']['last_s'] for r in rows.values()))
    right = max(85, max(r['tail']['last_s']+r['tail']['until_stop_s'] for r in rows.values()))
    chart = ''.join(series(k, rows[k], left, right) for k in LABELS if k in rows)
    cards = section((LABELS[k],dict(rows[k],position_gaps=rows[k]['fit']['position_gaps']))
                    for k in LABELS if k in rows)
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 末条定位距停表多久</title><style>
*{{box-sizing:border-box}}body{{max-width:920px;margin:0 auto;padding:28px 16px 56px;
font:16px/1.6 system-ui,sans-serif;color:#17354a;background:#f1f6f5}}
header{{color:#11695e;font-weight:bold;letter-spacing:.08em}}h1{{font-size:clamp(24px,5vw,34px);
line-height:1.3;margin:12px 0}}p{{margin:10px 0}}h2{{margin:32px 0 8px}}
main{{border:1px solid #d4dfe0;border-radius:14px;background:white;margin:18px 0;overflow:hidden}}
.line{{padding:12px 20px}}.line+.line{{border-top:1px solid #d4dfe0}}
.title,.scale{{display:flex;justify-content:space-between}}strong{{color:#a7430b}}
.track{{height:8px;position:relative;background:#dae5e6;border-radius:4px;margin:13px 6px 5px}}
.track>*{{position:absolute}}.track span{{background:#ec984d;height:100%}}.track i{{background:#097567;
width:12px;height:12px;top:-2px;border-radius:50%;margin-left:-6px;border:1px solid white}}
.line small{{color:#7b2974;display:block;font-weight:600}}
.track .between{{background:repeating-linear-gradient(120deg,#923778 0 4px,#e0b9d9 4px 7px)}}
.track u{{height:18px;top:-5px;border-left:2px solid #142d44}}.scale{{color:#557180;font-size:13px}}
summary{{cursor:pointer}}.line details{{font-size:14px}}ul{{list-style:none;padding:0;display:grid;
grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:4px;font-variant-numeric:tabular-nums}}
li{{background:#f0f6f5;padding:4px}}aside{{background:#fff1d6;padding:12px;border-left:4px solid #cc7300}}
{STYLE}{TAIL_STYLE}</style><header>FR255 PRO　/　断网模拟器 · 香港弯道</header>
<h1>末条定位距停表多久？</h1>
<p>两种输入共用前 72 个点。提前结束组在点序 71 后不再提供新点，持续输入组沿同一路线再给 20 个点。两组都计划在播放第 84 秒停表。</p>
<p>绿点代表 FIT 已写入的定位，竖线表示停止计时。橙条表示末次定位到停止的间隔。紫色条纹标出两次定位之间超过 5 秒的计时间隔。各行使用相同的 FIT 时间尺度。点击下方点序可展开全部记录。</p>
<main>{chart}</main>
<aside>FIT 时间从活动计时启动算起，GPX 点序从 0 开始。两者不一定同步。间隔包含等待，不能直接当作定位丢失时长。纯计时字段也运行 Connect IQ，真机无字段对照仍待完成。</aside>
{cards}</html>'''
