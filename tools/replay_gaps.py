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


def candidates(route, seconds, point):
    # 不强制挑选最近点。折返时可能同时接近多个时刻。
    lo = max(0, int(seconds)-3)
    hi = min(len(route), int(seconds)+4)
    return [i for i in range(lo,hi)
           if abs(i-seconds)<=3 and distance_m(point,route[i])<=1]


def match(route, seconds, point):
    ids = candidates(route,seconds,point)
    return ids[0] if len(ids)==1 else None


def source_second(elapsed,stalls):
    return elapsed-sum(max(0,min(elapsed,hi)-lo) for lo,hi in stalls)


def motion_ranges(route, rows, gaps, *, steps=False):
    """逐秒回放的长间隔对应哪些输入变化？保留所有局部候选的上下界。"""
    by_time = defaultdict(list)
    for row in rows:
        by_time[row['elapsed_s']].append(row['candidates'])
    lengths, repeated = [0.0], [0]
    jumps = []
    for a,b in zip(route,route[1:]):
        step = distance_m(a,b)
        if steps:
            jumps.append(step)
        lengths.append(lengths[-1]+step)
        repeated.append(repeated[-1]+(a==b))
    result = []
    for gap in gaps:
        start,end = gap['start_s'],gap['end_s']
        left,right = by_time[start],by_time[end]
        if gap['paused_s'] or len(left)!=1 or len(right)!=1:
            result.append(None)
            continue
        pairs = [(a,b) for a in left[0] for b in right[0] if a<=b]
        if not pairs:
            result.append(None)
            continue
        distances = [lengths[b]-lengths[a] for a,b in pairs]
        still = [repeated[b]-repeated[a] for a,b in pairs]
        result.append(dict(pairs=len(pairs), repeated_s=[min(still),max(still)],
                           path_m=[round(min(distances),2),round(max(distances),2)]))
        if steps:
            # 索引 a 到 b 含 b-a 次逐秒变化。所有可能端点都要保留。
            peaks = [max(jumps[a:b],default=0.0) for a,b in pairs]
            changes = [b-a-(repeated[b]-repeated[a]) for a,b in pairs]
            result[-1].update(peak_step_m=[round(min(peaks),2),round(max(peaks),2)],
                              changed_s=[min(changes),max(changes)])
    return result


def report(path, route, *, timeline=False, stalls=(), explain=False, sequence=False, motion=False, steps=False, allow_repeats=False):
    """stalls 是从计时启动起算的 GPX 停播时段，独立于活动暂停。"""
    summary = inspect(path)
    _, messages, _, windows = read_activity(path,compact=True)
    previous = 0
    for lo,hi in stalls:
        if not previous<=lo<hi<=(windows[-1][1]-windows[0][0])/1000:
            raise ValueError('停播时段必须按顺序填写，在活动内且不能重叠')
        previous = hi
    records = (m for m in messages if m.name=='record')
    by_time = {}
    offsets = Counter()
    unresolved = []
    candidate_rows = []
    for m in timed_records(records,windows):
        if m.position_lat is None or m.position_long is None:
            continue
        seconds = (m.timestamp-windows[0][0])/1000
        # FIT 和间隔仍按原厂时间轴报告，只有匹配输入点时才扣除停播。
        source_time = source_second(seconds,stalls)
        ids = candidates(route,source_time,(m.position_lat,m.position_long))
        idx = ids[0] if len(ids)==1 else None
        if sequence or motion or steps:
            candidate_rows.append(dict(elapsed_s=seconds, candidates=ids))
        if explain and idx is None:
            unresolved.append(dict(elapsed_s=seconds,candidates=ids))
        if idx is not None:
            offsets[round(idx-source_time,3)] += 1
        # 同一时刻的多条位置无法唯一确定间隙端点。
        by_time[seconds] = idx if seconds not in by_time else None
    if not offsets and not (allow_repeats and candidate_rows and
                            all(row['candidates'] for row in candidate_rows)):
        raise ValueError('没有可唯一匹配的位置，请核对回放输入和启动时间')
    gaps = summary['position_gaps']
    for g in gaps:
        a,b = by_time.get(g['start_s']),by_time.get(g['end_s'])
        g['source_indices'] = [a,b]
        if a is not None and b is not None and b>a and not g['paused_s']:
            g['source_span_s'] = b-a
            g['timer_minus_source_s'] = g['timer_s']-(b-a)
    result = dict(fit_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                timer_gps=summary['timer_gps'], matched=sum(offsets.values()),
                offsets_s=dict(sorted(offsets.items())), gaps=gaps,
                source_points=sorted({i for i in by_time.values() if i is not None}))

    if motion or steps:
        for gap,limits in zip(gaps,motion_ranges(route,candidate_rows,gaps,steps=steps),strict=True):
            gap['input_motion'] = limits
    if explain:
        result['unresolved'] = unresolved
    if sequence:
        result['candidate_rows'] = candidate_rows
    if timeline:
        result['fixes'] = list(by_time.items())
        result['windows'] = [((a-windows[0][0])/1000,(b-windows[0][0])/1000) for a,b in windows]
    return result


def classify(target, reference):
    """对每个长间隙核查另一侧同一对端点之间的实际采样时刻。"""
    counts = Counter(point for _,point in target['fixes'])
    fixes = reference['fixes']
    indices = defaultdict(list)
    for i,(_,point) in enumerate(fixes):
        if point is not None:
            indices[point].append(i)
    rows = []
    for gap in target['gaps']:
        a,b = gap['source_indices']
        row = dict(source_indices=[a,b],timer_s=gap['timer_s'],kind='unresolved')
        rows.append(row)
        if ('source_span_s' not in gap or counts[a]!=1 or counts[b]!=1 or
                len(indices[a])!=1 or len(indices[b])!=1):
            continue
        start,end = indices[a][0],indices[b][0]
        if end<=start:
            continue
        segment = fixes[start:end+1]
        if not any(lo<=segment[0][0] and segment[-1][0]<=hi for lo,hi in reference['windows']):
            continue
        points = [j for _,j in segment]
        if None in points or any(x>=y for x,y in zip(points,points[1:])):
            continue
        durations = [round(y[0]-x[0],3) for x,y in zip(segment,segment[1:])]
        row.update(other_inside=points[1:-1],other_intervals_s=durations)
        if len(durations)==1:
            row['kind'] = 'shared' if durations[0]>5 else 'timing_only'
        else:
            row['kind'] = 'split' if max(durations)<=5 else 'still_long'
    return rows


def paired_gaps(gpx, field, control):
    route = playback(gpx)
    left,right = [report(p,route,timeline=True) for p in (field,control)]
    if left['fit_sha256']==right['fit_sha256']:
        raise ValueError('对照不能复用同一份 FIT')
    return dict(map=classify(left,right),timer=classify(right,left))


def compare(gpx, paths, *, motion=False, steps=False):
    route = playback(gpx)
    reports = [report(p,route,motion=motion,steps=steps) for p in paths]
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


def single(gpx,path):
    """单次模拟器回放的长间隔。没有末条定位时保留空端点，不据停止时刻补点。"""
    route = playback(gpx)
    data = report(path,route,sequence=True,steps=True,allow_repeats=True)
    times = defaultdict(list)
    for row in data['candidate_rows']:
        times[row['elapsed_s']].append(row['candidates'])
    intervals = []
    for g in data['gaps']:
        ends = [times[g[key]] for key in ('start_s','end_s')]
        possible = None
        if g['input_motion'] is not None:
            left,right = ends
            possible = [j for j in range(min(left[0])+1,max(right[0])+1)
                        if route[j]!=route[j-1]]
        intervals.append(dict(gap=g,end_candidates=ends,possible_changes=possible))
    return dict(gpx_sha256=hashlib.sha256(gpx.read_bytes()).hexdigest(),
                fit_sha256=data['fit_sha256'],intervals=intervals)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gpx',type=Path)
    parser.add_argument('field',type=Path)
    parser.add_argument('controls',nargs='*',type=Path)
    parser.add_argument('--single',action='store_true',help='仅列出单份模拟器活动的长间隔及端点候选')
    parser.add_argument('--motion',action='store_true',help='保留所有候选输入段的路径长度和重复坐标秒数范围')
    parser.add_argument('--steps',action='store_true',help='在移动范围中增加最大单秒位移和坐标变化秒数')
    args = parser.parse_args()
    if args.single:
        if args.controls or args.motion or args.steps:
            parser.error('--single 已包含位移与步长，不能同时提供对照或其他选项')
        result = single(args.gpx,args.field)
    else:
        if not args.controls:
            parser.error('需要对照活动，单份回放请使用 --single')
        result = compare(args.gpx,[args.field,*args.controls],motion=args.motion,steps=args.steps)
    print(json.dumps(result,indent=2))
