"""两版普通字段的提示时序，含偏航后错误支路与真正返回。"""
from html import escape

from tools.arrival_report import STYLE,gallery
from tools.lap_clock_report import table
from tools.return_guard_trial import SECONDS,SHOTS,TAGS

LABELS = {'off':('OFF 偏航','#ae4a23'),'back':('ON ROUTE 已返回','#007565'),
          'hold':('黄色 ROUTE ?','#df9800'),'unsure':('白色 ROUTE ?','#75639d'),
          'pause':('PAUSED 暂停','#536272'),'other':('其余画面','#cfdbdd')}


def render(data,folder):
    runs = data['runs']
    names = dict(zip(TAGS,('旧版','新版')))
    def caption(tag,i):
        return names[tag]+' · '+LABELS[runs[tag]['screen']['states'][i]][0]
    pictures,rules = gallery(folder,runs,SHOTS,TAGS,89,caption)
    rows,tracks = [],[]
    for tag,r in runs.items():
        screen = r['screen']
        states = screen['states']
        frames = ''.join(f'<rect x="{i*5}" width="5" height="18" fill="{LABELS[key][1]}">'
                         f'<title>{t/1000:.3f} 秒 · {LABELS[key][0]}</title></rect>'
                         for i,(t,key) in enumerate(zip(screen['frame_ms'],states,strict=True)))
        tracks.append(f'<b>{names[tag]}</b><svg viewBox="0 0 {SECONDS*5} 18" width="100%" '
                      f'preserveAspectRatio="none" aria-label="{names[tag]}提示时序" role="img">{frames}</svg>')
        fit = r['fit']
        rows.append([states[76:99].count('back'),states[99:].count('back'),fit['timer_gps'],len(r['stored_drift_s']),
                     fit['max_gap_s'],fit['finish']['lap_to_session_m'],
                     f"{r['clocks']['summary_minus_observed']['timer_s']:+.3f}",
                     data['memory'][tag]['max_displayed_kB']])
    keys = ['错误路段显示已返回 / 帧','回到去程显示已返回 / 帧','计时内定位 / 条','其中与错误支路坐标相符 / 条',
            '最长定位间隔 / 秒','摘要与末圈终点差 / 米','净计时与操作表差 / 秒','最高内存读数 / kB']
    summary = table(['检查项','旧版','新版'],zip(keys,*rows,strict=True))
    legend = ''.join(f'<span><i style="background:{color}"></i>{text}</span>' for text,color in LABELS.values())
    notes = ''.join('<li>'+escape(item.replace(TAGS[0],'旧版').replace(TAGS[1],'新版'))+'</li>'
                    for item in data['issues'])
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 偏航后的返回确认</title><style>{STYLE}{rules}
input{{width:1px;height:1px;margin:0}}
.track{{display:grid;grid-template-columns:auto minmax(0,1fr);gap:8px;padding:14px;background:white}}
.legend{{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:14px;margin:10px 0}}
i{{display:inline-block;width:12px;height:12px;margin-right:6px}}
</style><header>FR255 PRO · 香港环线 · 两台断网 fr255 模拟器</header>
<h1>偏航后，靠近终点路段就算返回了吗？</h1>
<p>从去程第 375 米处向南偏离 60 米。第 76 秒起模拟定位跳到另一段 GPX 上，
第 99 秒才回到去程。选择第 89 秒和第 113 秒，比较两次返回判断。</p>
{pictures}
<h2>屏幕提示 · 每秒一帧</h2><div class="track">{''.join(tracks)}</div><div class="legend">{legend}</div>
<p>黄色 ROUTE ? 表示仍处于偏航状态，暂不能确认返回。白色 ROUTE ? 表示未确认进度。
定位红点跟随模拟输入。横条从第 0 秒到第 118 秒，悬停可看实际采样时刻。</p>
<h2>原厂记录和内存</h2>{summary}
<p>定位距任一错误支路输入点不超过 1 米即计入。画面按固定镜像字形识别，帧数不能替代准确的提示时长。内存从模拟器状态栏每秒采四次，可能漏掉瞬时峰值。</p>
<aside><strong>仍需复核</strong><ul>{notes}</ul></aside>
<footer>两个版本各一轮。TrailArc 香港公开 GPX，时间和偏移为合成，不能用于实地导航或真机验收。
道路与山径 © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap 贡献者</a>，ODbL。
地形来自 AWS Terrain Tiles Skadi。</footer></html>"""
