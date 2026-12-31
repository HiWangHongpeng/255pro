"""同一段香港往返 GPX，分别在靠近终点、远离终点时按一次手动分圈。"""
import argparse
from datetime import datetime,timedelta
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from tools.ahead_trial import reference,screenshot

TAGS = ('near-map','far-map','near-control','far-control')
SECONDS = 88
SHOTS = (7,13,22,36,46,58,72,85)


def plan(kind):
    return dict(start=-400,play=0,lap={'near':13000,'far':46000}[kind],
                stop=SECONDS*1000,save=SECONDS*1000+400)


def trajectory(source):
    route,_,distance = reference(source)
    root = ET.Element('gpx',version='1.1',creator='FR255Pro synthetic',
                      xmlns='http://www.topografix.com/GPX/1/1')
    seg = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    along = np.interp(np.arange(SECONDS+8),[0,8,18,43,49,82],[351,375,375,450,450,351])
    for i,x in enumerate(along):
        lon,lat = [np.interp(x,distance,v) for v in route.T]
        p = ET.SubElement(seg,'trkpt',lat=f'{lat:.10f}',lon=f'{lon:.10f}')
        ET.SubElement(p,'ele').text = '200'
        ET.SubElement(p,'time').text = (datetime(2025,1,1)+timedelta(seconds=i)).isoformat()+'Z'
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


NAMES = dict(zip(TAGS,('近处分圈 · 地图','远处分圈 · 地图','近处分圈 · 计时','远处分圈 · 计时'),strict=True))


def review(folder,source,screens):
    from tools.activity_fit import end_issues,marker_issues
    from tools.arrival_trial import recorded_run
    from tools.field_memory import measure
    if screens:
        screens.mkdir(parents=True,exist_ok=True)
    raw = trajectory(source)
    issues,runs,starts,programs = [],{},{},{}
    for tag in TAGS:
        kind,field = tag.split('-')
        if (folder/(kind+'.gpx')).read_bytes()!=raw:
            raise ValueError('输入与预设往返路线不符')
        start,times,run = recorded_run(folder,tag,plan(kind),SECONDS,issues,include_end=True)
        starts[tag] = start
        if programs.setdefault(field,run['program'])!=run['program']:
            raise ValueError('同组程序不同')
        fit = run['fit']
        run['input_checks'] = [s.replace('独立标记','输入端点') for s in marker_issues(fit)]
        issues.extend(tag+' '+s for s in end_issues(fit))
        if any(not run['decoded'][k]['positive'] for k in ('heart_rate','cadence')):
            issues.append(tag+' 缺少有效心率或步频')
        red = []
        for i in range(SECONDS):
            im = screenshot(folder,tag,i)
            if im.getpixel((130,130))==(255,0,0):
                red.append(i)
            if screens and i in SHOTS:
                im.save(screens/f'{tag}-{i}.png')
        if (field=='map' and not set(range(4,SECONDS)).issubset(red)) or (field=='control' and red):
            issues.append(tag+' 红点状态与字段类型不符')
        run['screen'] = dict(red=red,screens_ms={str(i):times[4*i] for i in SHOTS})
        runs[tag] = run
    skew = max(starts.values())-min(starts.values())
    if (skew>250 or programs['map']==programs['control'] or
            len({r['decoded']['sha256'] for r in runs.values()})!=len(TAGS)):
        raise ValueError('起播不同步或重复使用程序或活动文件')
    memory = measure(folder,TAGS,SECONDS,screens)
    for tag,m in memory.items():
        if m['unknown']:
            issues.append(tag+' 含未核对的内存读数')
    return dict(skew_ms=skew,runs=runs,memory=memory,issues=issues)


def render(data,folder):
    from html import escape
    from tools.arrival_report import gallery,STYLE
    from tools.lap_clock_report import table
    from tools.lap_report import meters,trace_detail

    runs = data['runs']
    pictures,rules = gallery(folder,runs,SHOTS,TAGS[:2],46,lambda name,t:NAMES[name])
    rows,articles = [],[]
    for tag in TAGS:
        run = runs[tag]
        fit = run['fit']
        finish = fit['finish']
        matches = fit['lap_positions']['matching_laps']
        at = run['decoded']['actions']['manual']
        rows.append([NAMES[tag],'、'.join(map(str,matches)) or '无',meters(fit['last_m']),
                     meters(finish['lap_to_marker_m']),meters(finish['session_to_marker_m'])])
        head = '、'.join(f'{t:g}' for t in at) if at else '未记录'
        marker = '。'.join(run['input_checks']) or '未检出超过 30 米的偏差'
        articles.append(f'<article><h3>{NAMES[tag]}</h3><p>手动分圈秒数　{head} · {marker}</p>'
                        f'{trace_detail(fit)}<p>全程 {fit["timer_gps"]} 条计时内位置，'
                        f'最长定位间隔 {fit["max_gap_s"]:g} 秒。状态栏最高读数 '
                        f'{data["memory"][tag]["max_displayed_kB"]} kB。</p></article>')
    summary = table(['组别','重合圈号','末条定位','末圈终点','活动摘要'],rows)
    warnings = []
    for msg in data['issues']:
        for tag,label in NAMES.items():
            msg = msg.replace(tag,label)
        warnings.append('<li>'+escape(msg)+'</li>')
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FR255 Pro · 终点与分圈</title><style>{STYLE}{rules}
input{{width:1px;height:1px;margin:0}}td,th{{overflow-wrap:anywhere}}
article{{background:white;padding:12px 16px;border-radius:10px;margin:10px 0}}
h3{{margin:0 0 6px}}.alert{{font-weight:bold;color:#a0421c}}article small{{color:#496771}}
</style><header>FR255 PRO · 香港往返 · 四台断网 fr255 模拟器</header>
<h1>离终点不到 30 米，摘要就正确吗？</h1>
<p>同一条往返轨迹，一组在起播后第 13 秒手动分圈，另一组在第 46 秒分圈。第 88 秒同时停止。两种分圈时刻各配一个纯计时字段。</p>
<h2>三个位置离 GPX 终点有多远</h2>
<p>重合圈号表示活动摘要终点与该圈终点的原始坐标完全相同。距离只与合成输入的终点比较，不代表实测误差。</p>
{summary}
<h2>屏幕上的实际位置</h2><p>选择时刻对照两个普通地图字段。画面时刻从 GPX 起播算起，FIT 秒数从约早 0.4 秒的首次开始计时算起。</p>
{pictures}
<h2>最后一次重合之后还有多少记录</h2>{''.join(articles)}
<aside><strong>待复核项</strong><ul>{''.join(warnings)}</ul></aside>
<footer>每组各一次。纯计时字段同样使用 Connect IQ。此处为模拟器回放，仍需真机与实地标记验证。
TrailArc 香港 GPX · AWS Terrain Tiles Skadi · 道路及山径 © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap 贡献者</a>，ODbL。</footer></html>"""


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--source',type=Path,default=Path('build/hk/route.gpx'))
    parser.add_argument('--generate',action='store_true')
    parser.add_argument('--screens',type=Path)
    parser.add_argument('--html',type=Path)
    args = parser.parse_args()
    if args.generate:
        raw = trajectory(args.source)
        for name in ('near','far'):
            (args.folder/(name+'.gpx')).write_bytes(raw)
    else:
        data = review(args.folder,args.source,args.screens)
        if args.html:
            if args.html.suffix.lower()!='.html':
                parser.error('请使用 .html 文件名')
            args.html.write_text(render(data,args.folder),encoding='utf-8')
        print(json.dumps(data,ensure_ascii=False,indent=2))
        if data['issues']:
            parser.exit(1,'存在待复核项，详见报告。\n')
