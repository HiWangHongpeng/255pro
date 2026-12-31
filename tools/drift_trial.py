"""固定香港环线，持续漂移到终点附近，再返回去程。"""
import argparse
import json
from pathlib import Path

from tools.branch_trial import generate
from tools.pulse_trial import PLAN as BASE

SECONDS = 119
PLAN = dict(BASE,stop=SECONDS*1000,save=SECONDS*1000+400)
TAGS = ('drift-old','drift-new')
SHOTS = (10,20,30,65,78,86,97,113)


def marker(image):
    """仅读取剖面上的竖线。1× 香港图中去程在左端，终点附近在右端。"""
    import numpy as np
    rgb = np.asarray(image)
    marked = np.all(rgb[162:188]==[255,170,0],axis=2)
    columns = np.flatnonzero(marked.all(axis=0)).tolist()
    if not columns:
        return 'hidden'
    if len(columns)==1 and 50<=columns[0]<=52:
        return 'start'
    if len(columns)==1 and 207<=columns[0]<=210:
        return 'end'
    return 'other'


def stored_drift(folder,tag,gpx,first):
    from tools.activity_fit import read_activity,reference_points,timed_records,distance_m
    # GPX 反复经过 6 个位置。这里只检查 FIT 是否包含漂移坐标，不指定第几次经过。
    targets = reference_points(folder/gpx)[first:first+6]
    _,messages,_,windows = read_activity(folder/(tag+'.fit'),compact=True)
    samples = timed_records((m for m in messages if m.name=='record'),windows)
    return [(m.timestamp-windows[0][0])/1000 for m in samples
              if m.position_lat is not None and m.position_long is not None and
              min(distance_m((m.position_lat,m.position_long),target) for target in targets)<=1]


def evidence(folder,tag,times,screens):
    from tools.ahead_trial import screenshot
    states = []
    red_missing = []
    for i in range(SECONDS):
        image = screenshot(folder,tag,i)
        states.append(marker(image))
        if image.getpixel((130,130))!=(255,0,0):
            red_missing.append(i)
        if screens and i in SHOTS:
            image.save(screens/f'{tag}-{i}.png')
    stored = stored_drift(folder,tag,'drift.gpx',13)
    return dict(states=states,red_missing=red_missing,frame_ms=times[::4],
                screens_ms={str(i):times[4*i] for i in SHOTS},stored_drift_s=stored)


def checks(tag,screen):
    states = screen['states']
    issues = []
    if any(i>3 for i in screen['red_missing']):
        issues.append(tag+' 稳定画面缺少红点')
    if any(s!='start' for s in states[6:12]+states[96:]):
        issues.append(tag+' 漂移前或返回后未稳定显示去程进度')
    if tag=='drift-new' and ('end' in states or any(s!='hidden' for s in states[17:90])):
        issues.append(tag+' 漂移期间出现不可信的进度标线')
    if tag=='drift-old' and 'end' not in states[75:90]:
        issues.append(tag+' 没有复现旧版跳变')
    if not screen['stored_drift_s']:
        issues.append(tag+' FIT 未找到漂移坐标')
    return issues


def review(folder,source,screens=None):
    from tempfile import TemporaryDirectory
    from tools.arrival_trial import recorded_run
    from tools.field_memory import measure
    with TemporaryDirectory() as directory:
        expected = generate(source,Path(directory)/'expected.gpx',sustained=True)
    if screens:
        screens.mkdir(parents=True,exist_ok=True)
    starts,runs,issues = [],{},[]
    for tag in TAGS:
        start,times,run = recorded_run(folder,tag,PLAN,SECONDS,issues)
        if run['gpx']!=expected:
            raise ValueError('请使用香港持续漂移测试输入')
        starts.append(start)
        if any(not run['decoded'][k]['positive'] for k in ('heart_rate','cadence')):
            issues.append(tag+' 缺少有效心率或步频')
        run['screen'] = evidence(folder,tag,times,screens)
        issues.extend(checks(tag,run['screen']))
        runs[tag] = run
    skew = max(starts)-min(starts)
    if (skew>250 or len({r['program'] for r in runs.values()})!=2 or
            len({r['decoded']['sha256'] for r in runs.values()})!=2):
        raise ValueError('起播不同步或程序与活动文件重复')
    memory = measure(folder,TAGS,SECONDS,screens)
    for tag,result in memory.items():
        if result['unknown']:
            issues.append(tag+' 含未核对的内存读数')
    return dict(skew_ms=skew,runs=runs,memory=memory,issues=issues)


def render(data,folder):
    from html import escape
    from tools.arrival_report import STYLE,gallery
    from tools.lap_clock_report import table
    runs = data['runs']
    names = dict(zip(TAGS,('旧版','新版')))
    labels = dict(start='去程',end='终点附近',hidden='未显示',other='待复核')
    colors = dict(start='#007361',end='#bd4814',hidden='#ccd6da',other='#543d84')
    def caption(tag,i):
        return names[tag]+' · 剖面标线'+labels[runs[tag]['screen']['states'][i]]
    pictures,rules = gallery(folder,runs,SHOTS,TAGS,78,caption)
    series = []
    rows = []
    for tag,run in runs.items():
        screen = run['screen']
        fit = run['fit']
        counts = screen['states']
        rects = ''.join(f'<rect x="{i*5}" width="5" height="16" fill="{colors[state]}">'
                        f'<title>{i} 秒 · {labels[state]}</title></rect>' for i,state in enumerate(counts))
        series.append(f'<b>{names[tag]}</b><svg viewBox="0 0 {SECONDS*5} 16" width="100%" preserveAspectRatio="none" '
                      f'aria-label="{names[tag]}逐帧标线" role="img">{rects}</svg>')
        mem = data['memory'][tag]['max_displayed_kB']
        rows.append([counts.count('end'),fit['timer_gps'],len(screen['stored_drift_s']),
                     fit['max_gap_s'],fit['finish']['lap_to_session_m'],
                     f"{run['clocks']['summary_minus_observed']['timer_s']:+.3f}",
                     '待核对' if mem is None else f'{mem:.1f}'])
    keys = ['终点附近标线 / 帧','计时内定位 / 条','含漂移坐标 / 条','最长定位间隔 / 秒',
            '摘要与末圈终点差 / 米','净计时与操作表差 / 秒','最高内存读数 / kB']
    summary = table(['检查项','旧版','新版'],zip(keys,*rows,strict=True))
    notes = ''.join('<li>'+escape(item.replace(TAGS[0],'旧版').replace(TAGS[1],'新版'))+'</li>'
                    for item in data['issues'])
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 持续定位漂移</title><style>{STYLE}{rules}
input{{width:1px;height:1px;margin:0}}
.track{{display:grid;grid-template-columns:auto minmax(0,1fr);align-items:center;gap:8px;padding:14px;background:white}}
</style><header>FR255 PRO · 香港 51.71 km · 断网模拟器</header>
<h1>出发不到半公里，定位跳到终点附近</h1>
<p>第 13 至 90 秒输入终点附近的坐标，直线偏移约 34 米，沿路线却相隔约 51 公里。第 91 秒回到去程。切换时刻，比较上方剩余距离和下方剖面标线。地图红点跟随输入，不能独立判断真实位置。</p>
{pictures}
<h2>剖面标线出现在哪里</h2>
<div class="track">{''.join(series)}</div>
<p>从第 0 到 118 秒，每秒一帧。绿色为去程，橙色为终点附近，灰色为没有标线，紫色待核对。暂停期间也会隐藏剖面。</p>
<h2>运动记录与内存</h2>{summary}
<p>FIT 含漂移坐标表示位置距任一输入漂移点不超过 1 米。地图进度保护不改写运动轨迹。内存为模拟器状态栏采样，可能漏过瞬时峰值。</p>
<aside><strong>待复核项</strong><ul>{notes}</ul></aside>
<footer>两版各一轮，路线取自 TrailArc 公开 GPX，时间与偏移为合成。请勿按漂移轨迹实地行走。道路和山径 © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>，ODbL。地形来自 AWS Terrain Tiles Skadi。尚未完成真机验收。</footer></html>"""


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--generate',action='store_true')
    parser.add_argument('--source',type=Path,default=Path('build/hk/route.gpx'))
    parser.add_argument('--screens',type=Path)
    parser.add_argument('--html',type=Path)
    args = parser.parse_args()
    if args.html and args.html.suffix.lower()!='.html':
        parser.error('请使用 .html 文件名')
    if args.generate:
        print(generate(args.source,args.folder/'drift.gpx',sustained=True))
    else:
        data = review(args.folder,args.source,args.screens)
        if args.html:
            args.html.write_text(render(data,args.folder),encoding='utf-8')
        print(json.dumps(data,indent=2,ensure_ascii=False))
        if data['issues']:
            parser.exit(1,'存在待复核项，详见报告。\n')
