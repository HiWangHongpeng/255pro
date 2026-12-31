"""将模拟器 FIT 的定位间隙两端对应到同一条逐秒回放 GPX。仅供模拟器复核。"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from tools.activity_fit import distance_m, inspect, read_activity, reference_points, timed_records


def playback(path):
    route = reference_points(path)
    points = ET.parse(path).findall('.//{*}trkseg/{*}trkpt')
    times = [datetime.fromisoformat(p.findtext('{*}time','').replace('Z','+00:00')) for p in points]
    if any(b-a != timedelta(seconds=1) for a,b in zip(times,times[1:])):
        raise ValueError('仅支持每秒一条的回放 GPX')
    return route


def match(route, seconds, point):
    # 不强制挑选最近点。折返时可能同时接近多个时刻。
    lo = max(0, int(seconds)-3)
    hi = min(len(route), int(seconds)+4)
    ids = [i for i in range(lo,hi)
           if abs(i-seconds)<=3 and distance_m(point,route[i])<=1]
    return ids[0] if len(ids)==1 else None


def report(path, route):
    summary = inspect(path)
    _, messages, _, windows = read_activity(path)
    records = (m for m in messages if m.name=='record')
    by_time = {}
    offsets = Counter()
    for m in timed_records(records,windows):
        if m.position_lat is None or m.position_long is None:
            continue
        seconds = (m.timestamp-windows[0][0])/1000
        idx = match(route,seconds,(m.position_lat,m.position_long))
        if idx is not None:
            offsets[round(idx-seconds,3)] += 1
        # 同一时刻的多条位置无法唯一确定间隙端点。
        by_time[seconds] = idx if seconds not in by_time else None
    if not offsets:
        raise ValueError('没有可唯一匹配的位置，请核对回放输入和启动时间')
    gaps = summary['position_gaps']
    for g in gaps:
        a,b = by_time.get(g['start_s']),by_time.get(g['end_s'])
        g['source_indices'] = [a,b]
        if a is not None and b is not None and b>a and not g['paused_s']:
            g['source_span_s'] = b-a
            g['timer_minus_source_s'] = g['timer_s']-(b-a)
    return dict(fit_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                timer_gps=summary['timer_gps'], matched=sum(offsets.values()),
                offsets_s=dict(sorted(offsets.items())), gaps=gaps,
                source_points=sorted({i for i in by_time.values() if i is not None}))


def compare(gpx, paths):
    route = playback(gpx)
    reports = [report(p,route) for p in paths]
    if len({r['fit_sha256'] for r in reports})!=len(paths):
        raise ValueError('对照不能复用同一份 FIT')
    if len(reports)<2:
        raise ValueError('需要至少一个对照')
    common = set.intersection(*(set(r['source_points']) for r in reports[1:]))
    controls = []
    for other in reports[1:]:
        index = defaultdict(list)
        for g in other['gaps']:
            if 'source_span_s' in g:
                index[tuple(g['source_indices'])].append(g)
        controls.append(index)
    for gap in reports[0]['gaps']:
        matches = []
        if 'source_span_s' in gap:
            a,b = gap['source_indices']
            gap['all_controls_inside'] = [j for j in range(a+1,b) if j in common]
            for i, index in enumerate(controls,1):
                candidates = index.get(tuple(gap['source_indices']),[])
                if len(candidates)==1:
                    ref = candidates[0]
                    matches.append(dict(run=i,start_s=ref['start_s'],end_s=ref['end_s'],
                                        timer_delta_s=round(gap['timer_s']-ref['timer_s'],3)))
        gap['same_endpoints'] = matches
    return dict(gpx_sha256=hashlib.sha256(gpx.read_bytes()).hexdigest(),runs=reports)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gpx',type=Path)
    parser.add_argument('field',type=Path)
    parser.add_argument('controls',nargs='+',type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.gpx,[args.field,*args.controls]),indent=2))
