"""由香港 GPX 生成一段含短时或持续漂移的模拟器输入，并对照两版普通地图字段的 FIT。"""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from bundle import digest
from tools.activity_fit import inspect
from tools.boundary_trial import commands
from tools.fit_crosscheck import check
from tools.nav_trials import geometry, JUMPS
from tools.outdoor import compare_clocks
from tools.pause_trials import SAMPLE
from tools.replay_gaps import playback, report
from tools.resume_trial import two_lap_issues

KEYS = ('lap','pause','resume','stop')
SCHEDULE = (('manual',26),('pause',34),('resume',43),('stop',59))


def generate(path,target,*,extended=False,sustained=False):
    if digest(path)!=SAMPLE:
        raise ValueError('需要固定的香港 GPX')
    pts = ET.parse(path).findall('.//{*}trkpt')
    coords = np.array([(float(p.get('lon')),float(p.get('lat')),float(p.findtext('{*}ele'))) for p in pts])
    route = geometry(coords[:,:2])
    distances = np.r_[0,np.cumsum(np.linalg.norm(np.diff(route,axis=0),axis=1))]
    start,other = JUMPS[0]
    # 第 12 秒位于 375 米处。漂移时沿终点附近的 10 米短段来回，结束后回到 377 米。
    duration = 78 if sustained else 6
    seconds = np.arange(128 if sustained else (85 if extended else 65))
    along = start+2*(seconds-12)-2*np.clip(seconds-12,0,duration)
    along[13:13+duration] = other+2*(5-np.abs(np.arange(duration)%10-5))
    points = np.stack([np.interp(along,distances,col) for col in coords.T],axis=1)
    root = ET.Element('gpx',version='1.1',creator='FR255Pro synthetic',
                      xmlns='http://www.topografix.com/GPX/1/1')
    segment = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    epoch = datetime(2025,1,1,tzinfo=timezone.utc)
    for i,(lon,lat,ele) in enumerate(points):
        p = ET.SubElement(segment,'trkpt',lat=f'{lat:.9f}',lon=f'{lon:.9f}')
        ET.SubElement(p,'ele').text = f'{ele:.2f}'
        ET.SubElement(p,'time').text = (epoch+timedelta(seconds=i)).isoformat().replace('+00:00','Z')
    target.parent.mkdir(parents=True,exist_ok=True)
    ET.ElementTree(root).write(target,encoding='utf-8',xml_declaration=True)
    return digest(target)


DRIFT = 'c88232f4ad8ca23f4476c3d090f074685c9cf321fe7e66daf86d3dadda0ba499'


def analyze_run(fit_path,track,schedule):
    raw = json.loads(fit_path.with_suffix('.json').read_text())
    expected = commands(raw,names=KEYS,schedule=schedule)
    decoded = check(fit_path)
    fit = inspect(fit_path)
    ops,clock = compare_clocks(expected,fit)
    trace = report(fit_path,track,timeline=True,explain=True)
    issues = two_lap_issues(fit,ops,clock,trace)
    drift = [i for i in trace['source_points'] if 13<=i<=18]
    return dict(commands_ms=raw,decoded=decoded,operations=ops,clock=clock,
                matched=trace['matched'],unresolved=trace['unresolved'],
                fixes=trace['fixes'],gaps=trace['gaps'],drift_indices=drift,issues=issues,
                **{k:fit[k] for k in ('finish','timer_gps','distance_m','timer_segments',
                                      'lap_check','recording_seconds')})


def review(folder):
    path = folder/'drift.gpx'
    if digest(path)!=DRIFT:
        raise ValueError('请使用固定的六秒漂移回放')
    track = playback(path)
    if digest(folder/'old.fit')==digest(folder/'new.fit'):
        raise ValueError('不能将同一份 FIT 作为两个版本')
    trials = {}
    for key in ('old','new'):
        fit_path = folder/f'{key}.fit'
        trials[key] = analyze_run(fit_path,track,SCHEDULE)
    return dict(input_sha256=DRIFT,route_sha256=SAMPLE,trials=trials)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--generate',type=Path,metavar='GPX',help='从固定香港 GPX 生成漂移回放')
    args = parser.parse_args()
    if args.generate:
        key = generate(args.generate,args.folder/'drift.gpx')
        if key!=DRIFT:
            parser.error('生成的漂移样本与存档不符')
        print(key)
    else:
        data = review(args.folder)
        print(json.dumps(data,indent=2,ensure_ascii=False))
        if any(r['issues'] or r['gaps'] for r in data['trials'].values()):
            parser.exit(1,'存在记录告警或超过 5 秒的定位间隔，请查看报告。\n')
