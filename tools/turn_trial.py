"""在香港环线末点原地停留或往返 100 米，比较屏幕和原厂记录。"""
import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from tools.arrival_trial import ARRIVAL, PLAN as BASE_PLAN, SPEED, trajectories

DEPART = ARRIVAL + 5
TURN = DEPART + 20
SECONDS = TURN + 20
PLAN = dict(BASE_PLAN, stop=SECONDS*1000, save=SECONDS*1000+400)
TAGS = ('stay-map','turn-map','stay-control','turn-control')


def index(name, t):
    if t <= ARRIVAL:
        return t
    if name == 'stay':
        return ARRIVAL
    return ARRIVAL - max(0, 20-abs(t-TURN))


def inputs(source):
    original = dict(trajectories(source))['end']
    points = ET.fromstring(original).findall('.//{*}trkpt')
    for name in ('stay','turn'):
        root = ET.Element('gpx',version='1.1',creator='FR255 Pro synthetic',
                          xmlns='http://www.topografix.com/GPX/1/1')
        segment = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
        for i in range(SECONDS+8):
            pt = ET.SubElement(segment,'trkpt',points[index(name,i)].attrib)
            ET.SubElement(pt,'ele').text = '200'
            ET.SubElement(pt,'time').text = (datetime(2025,1,1)+timedelta(seconds=i)).isoformat()+'Z'
        yield name, ET.tostring(root,encoding='utf-8',xml_declaration=True)


SHOTS = (94,108,112,119,125,131,137,143,148,150)


def map_frames(folder,tag,times,xy,distance,template,screens):
    from tools.arrival_trial import frames
    name = tag.split('-')[0]
    return frames(folder,tag,times,xy,distance,template,screens,seconds=SECONDS,
                  offset=lambda t: SPEED*(index(name,t)-ARRIVAL),shots=SHOTS)


def screen_issues(tag,result):
    from tools.arrival_trial import screen_issues as arrival_issues
    # 两组在起播后 111 秒内输入一致。两次到达之间应能解除接近提示。
    issues = arrival_issues(tag,result,seconds=SECONDS,near_until=DEPART)
    near = set(result['near'])
    if not set(range(ARRIVAL+2,DEPART))<=near:
        issues.append(f'{tag} 首次抵达后未稳定显示接近提示')
    if tag=='turn-map':
        if any(t in near for t in range(DEPART+9,SECONDS-5)):
            issues.append('折返离开后仍显示接近提示')
        if not near.intersection(range(SECONDS-3,SECONDS)):
            issues.append('再次接近终点时未观察到接近提示')
    elif not set(range(DEPART,SECONDS))<=near:
        issues.append('留在终点时接近提示中断')
    return issues


def review(folder,source,screens=None):
    from tools.arrival_trial import compare_runs
    from tools.course_check import assess,fixes_from_fit
    from tools.activity_fit import distance_m,reference_points
    result = compare_runs(folder,source,screens,inputs,TAGS,PLAN,SECONDS,map_frames,screen_issues)
    turn = reference_points(folder/'turn.gpx')
    for tag,run in result['runs'].items():
        fixes = fixes_from_fit(folder/f'{tag}.fit')
        run['tail'] = [dict(at_s=t,from_end_m=round(distance_m(p,turn[ARRIVAL]),2),
                            from_turn_m=round(distance_m(p,turn[TURN]),2))
                       for t,p in fixes if t>=ARRIVAL]
        # 两种输入都与同一条含折返的 GPX 比较。停留组是刻意缺段的反例。
        for key in ('regular','bends'):
            check = assess(turn,fixes,bends=key=='bends')
            run[key] = check
        if tag.startswith('turn-') and run['bends']['issues']:
            result['issues'].append(f'{tag} 未能按序核实折返')
        if tag.startswith('stay-') and not run['bends']['issues']:
            result['issues'].append(f'{tag} 停留被误判为折返')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--source',type=Path,default=Path('build/hk/route.gpx'))
    parser.add_argument('--generate',action='store_true')
    parser.add_argument('--screens',type=Path)
    parser.add_argument('--html',type=Path)
    args = parser.parse_args()
    if args.html and args.html.suffix.lower()!='.html':
        parser.error('请使用 .html 文件名')
    if args.generate:
        for name,data in inputs(args.source):
            (args.folder/f'{name}.gpx').write_bytes(data)
    else:
        result = review(args.folder,args.source,args.screens)
        if args.html:
            from tools.turn_report import render
            args.html.write_text(render(args.folder,result,SHOTS,TAGS),encoding='utf-8')
        print(json.dumps(result,ensure_ascii=False,indent=2))
        if result['issues']:
            parser.exit(1,'存在待复核项，详见报告。\n')
