"""在本地按 GPX 顺序核查 FIT 中的计时定位，不用活动摘要坐标补点。"""
import argparse
from bisect import bisect_left,bisect_right
import json
import math
from pathlib import Path
from xml.etree.ElementTree import ParseError

from tools.activity_fit import distance_m, read_activity, reference_points, timed_records

RADIUS_M = 30
SPACING_M = 250


def interpolate(a,b,t):
    delta_lon = (b[1]-a[1]+180)%360-180
    return a[0]+t*(b[0]-a[0]),(a[1]+t*delta_lon+180)%360-180


def stations(route):
    """沿 GPX 等分抽查。保留首末点，避免末段过短产生紧挨着的两个检查点。"""
    lengths = [distance_m(a,b) for a,b in zip(route,route[1:])]
    total = math.fsum(lengths)
    if not 4*RADIUS_M<=total<=1_000_000:
        raise ValueError('抽查工具适用于 120 米至 1,000 公里的单段路线')
    count = max(2,math.ceil(total/SPACING_M))
    step = total/count
    points = [route[0]]
    start = 0
    for a,b,span in zip(route,route[1:],lengths):
        if span==0:
            continue
        while len(points)<count and step*len(points)<=start+span:
            t = (step*len(points)-start)/span
            points.append(interpolate(a,b,t))
        start += span
    points.append(route[-1])
    if len(points)!=count+1:
        raise ValueError('无法生成路线抽查点')
    return total,points


def refine(route,marks):
    """按里程在弦上插值，优先加入与弦上对应点相差最大的 GPX 顶点。"""
    offsets = [0.0]
    for a,b in zip(route,route[1:]):
        offsets.append(offsets[-1]+distance_m(a,b))
    work = list(zip(marks,marks[1:]))
    extra = []
    while work:
        left,right = work.pop()
        start,a = left
        end,b = right
        peak = RADIUS_M
        split = None
        for i in range(bisect_right(offsets,start),bisect_left(offsets,end)):
            expected = interpolate(a,b,(offsets[i]-start)/(end-start))
            error = distance_m(route[i],expected)
            if error>peak:
                peak = error
                split = offsets[i],route[i]
        if split is not None:
            extra.append(split)
            work.extend(((left,split),(split,right)))
    return sorted(marks+extra)


def assess(route, fixes, *, bends=False):
    """只核查有序前缀。首末分别使用第一条和最后一条定位，内部取最早的合格样本。"""
    total,points = stations(route)
    if len(fixes)<2:
        raise ValueError('至少需要两条计时内定位')
    start = distance_m(fixes[0][1],points[0])
    end = distance_m(fixes[-1][1],points[-1])
    separation = distance_m(points[0],points[-1])
    matched = []
    step = total/(len(points)-1)
    marks = [(i*step,point) for i,point in enumerate(points)]
    details = {}
    if bends:
        refined = refine(route,marks)
        regular = {k for k,_ in marks}
        details['added_stations_m'] = [round(m,2) for m,_ in refined if m not in regular]
        marks = refined
        points = [p for _,p in marks]
    for i,(when,fix) in enumerate(fixes):
        if matched and when<=matched[-1]['at_s']:
            continue
        n = len(matched)
        if (i==0)!=(n==0) or (i==len(fixes)-1)!=(n==len(points)-1):
            continue
        d = distance_m(fix,points[n])
        if d<=RADIUS_M:
            matched.append(dict(at_s=when,course_m=round(marks[n][0],2),offset_m=round(d,2)))
    issues = []
    if start>RADIUS_M or end>RADIUS_M:
        issues.append('首条或末条定位距 GPX 对应端点超过 30 米')
    first_missing = None
    if len(matched)!=len(points):
        first_missing = round(marks[len(matched)][0],2)
        issues.append(f'从 {first_missing:g} 米处起，缺少可按顺序核实的定位')
    if all(distance_m(points[0],p)<=2*RADIUS_M for p in points):
        issues.append('抽查位置都在起点附近，无法区分停留与绕圈')
    return dict(route_m=round(total,2),radius_m=RADIUS_M,spacing_m=round(step,2),
                endpoints_m=round(separation,2),endpoint_zones_overlap=separation<=2*RADIUS_M,
                first_m=round(start,2),last_m=round(end,2),positions=len(fixes),
                stations=len(points),matched_prefix=len(matched),first_missing_m=first_missing,
                matched=matched,issues=issues,**details)


def read_fixes(activity):
    _,messages,_,windows = read_activity(activity,compact=True)
    records = (m for m in messages if m.name=='record')
    return active_fixes(timed_records(records,windows),windows[0][0]),windows


def fixes_from_fit(activity):
    return read_fixes(activity)[0]


def active_fixes(records,start_ms):
    fixes = []
    for m in records:
        lat,lon = m.position_lat,m.position_long
        if lat is None or lon is None:
            continue
        if not (-90<=lat<=90 and -180<=lon<=180):
            raise ValueError('FIT 计时定位超出坐标范围')
        fixes.append(((m.timestamp-start_ms)/1000,(lat,lon)))
    return fixes


def check_fixes(course,fixes,*,bends=False,branch_windows=None):
    try:
        route = reference_points(course)
    except (ParseError,KeyError,ValueError) as exc:
        raise ValueError('规划路线须为有完整经纬度的单段 GPX') from exc
    result = assess(route,fixes,bends=bends)
    if branch_windows is not None:
        from tools.route_jumps import CourseIndex,screen
        result['branches'] = screen(CourseIndex(route),fixes,branch_windows)
        count = len(result['branches']['jumps'])
        if count:
            result['issues'].append(f'{count} 对相邻定位对应的路线里程差过大，请复核定位、捷径或绕行')
    return result


def check(course,activity,*,bends=False,branches=False):
    fixes,windows = read_fixes(activity)
    return check_fixes(course,fixes,bends=bends,branch_windows=windows if branches else None)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('course',type=Path,help='已规划的单段 GPX')
    parser.add_argument('activity',type=Path,help='原始 FIT 活动')
    parser.add_argument('--bends',action='store_true',help='在弯道和折返处增加按序核查点')
    parser.add_argument('--branches',action='store_true',help='检查相邻定位在规划 GPX 上的里程跳变')
    args = parser.parse_args()
    try:
        result = check(args.course,args.activity,bends=args.bends,branches=args.branches)
    except (OSError,ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if result['issues']:
        parser.exit(1,'路线抽查未通过，请复核原始轨迹和暂停区间。\n')
