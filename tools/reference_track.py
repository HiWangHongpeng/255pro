"""用同时记录的带时区 GPX 复核原厂 FIT 的长定位间隔与逐秒重复坐标。"""
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import datetime, timezone
import math
import re
import xml.etree.ElementTree as ET

from tools.activity_fit import distance_m

EPOCH = datetime(1970,1,1,tzinfo=timezone.utc)
SECOND = 1_000_000  # GPX 时刻保留到微秒，FIT 解码器输出 Unix 毫秒。
STAMP = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)')


def read(path):
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        raise ValueError('参考 GPX 无法解析') from exc
    tracks = root.findall('{*}trk')
    if len(tracks)!=1:
        raise ValueError('参考 GPX 需包含一条带时区的实测轨迹')
    times,points,segments = [],[],[]
    for seg,group in enumerate(tracks[0].findall('{*}trkseg')):
        for p in group.findall('{*}trkpt'):
            stamps = p.findall('{*}time')
            stamp = (stamps[0].text or '').strip() if len(stamps)==1 else ''
            if not STAMP.fullmatch(stamp):
                raise ValueError('每个参考位置需要一个含时区的时间戳，最多六位小数')
            try:
                point = float(p.get('lat','')),float(p.get('lon',''))
                dt = datetime.fromisoformat(stamp.replace('Z','+00:00'))-EPOCH
            except (ValueError,OverflowError) as exc:
                raise ValueError('参考 GPX 坐标或时间格式异常') from exc
            if not (-90<=point[0]<=90 and -180<=point[1]<=180):
                raise ValueError('参考 GPX 坐标越界')
            t = (dt.days*86400+dt.seconds)*SECOND+dt.microseconds
            if times and t<=times[-1]:
                raise ValueError('参考 GPX 时间必须严格递增，不能重复或倒序')
            times.append(t)
            points.append(point)
            segments.append(seg)
    if len(times)<2:
        raise ValueError('参考 GPX 至少需要两个实测位置')
    return times,points,segments


def paired(times, points, active, windows):
    """比较同时刻的定位，仅接受相差小于半秒、最近且唯一的采样。"""
    fixes = [(r.timestamp*1000,(r.position_lat,r.position_long)) for r in active
             if r.position_lat is not None and r.position_long is not None]
    counts = Counter(t for t,_ in fixes)
    distances,offsets = [],[]
    window = 0
    for t,point in fixes:
        if counts[t]!=1:
            continue
        while t>windows[window][1]:
            window += 1
        left,right = windows[window]
        i = bisect_left(times,t)
        candidates = [(abs(times[k]-t),k) for k in (i-1,i) if 0<=k<len(times)
                      and left<=times[k]<=right and abs(times[k]-t)<SECOND//2]
        if not candidates or len(candidates)==2 and candidates[0][0]==candidates[1][0]:
            continue
        delta,k = min(candidates)
        offsets.append(delta)
        distances.append(distance_m(points[k],point))
    if not distances:
        raise ValueError('没有能按绝对时间配对的定位，请检查活动、时区、时钟与采样频率')
    distances.sort()
    return dict(fixes=len(fixes),matched=len(distances),max_offset_ms=max(offsets)/1000,
                p95_m=round(distances[math.ceil(.95*len(distances))-1],2),
                max_m=round(distances[-1],2),over_30m=sum(d>30 for d in distances))


def section(track, left, right, starts, windows):
    """只看闭区间内原始样本。跨暂停、GPX 分段或缺测时不连线。"""
    times,points,segments = track
    k = bisect_right(starts,left)-1
    if k<0 or right>windows[k][1]:
        return dict(status='pause')
    lo,hi = bisect_left(times,left),bisect_right(times,right)
    if hi-lo<2:
        return dict(status='insufficient',samples=hi-lo)
    result = dict(samples=hi-lo,head_ms=(times[lo]-left)/1000,
                  tail_ms=(right-times[hi-1])/1000)
    if segments[lo]!=segments[hi-1]:
        return dict(result,status='segment')
    interval = max(times[j]-times[j-1] for j in range(lo+1,hi))
    result['max_interval_ms'] = interval/1000
    if times[lo]-left>SECOND or right-times[hi-1]>SECOND or interval>2*SECOND:
        return dict(result,status='sparse')
    first = points[lo]
    steps = [distance_m(points[j-1],points[j]) for j in range(lo+1,hi)]
    offsets = [distance_m(first,points[j]) for j in range(lo,hi)]
    # 只保留相对秒数和距离。长区间按时间分桶取最远点，首尾原样保留。
    buckets = {}
    for j in range(1,len(offsets)-1):
        slot = (times[lo+j]-left)*60//(right-left)
        if slot not in buckets or offsets[j]>offsets[buckets[slot]]:
            buckets[slot] = j
    profile = [[(times[lo+j]-left)/SECOND,round(offsets[j],2)]
               for j in (0,*buckets.values(),len(offsets)-1)]
    return dict(result,status='sampled',profile=profile,path_m=round(math.fsum(steps),2),
                displacement_m=round(offsets[-1],2),farthest_m=round(max(offsets),2),
                peak_step_m=round(max(steps),2),changes=sum(d>0 for d in steps))


def compare(path, active, windows, fit):
    track = read(path)
    windows = [(a*1000,b*1000) for a,b in windows]
    starts = [a for a,_ in windows]
    origin = starts[0]
    alignment = paired(*track[:2],active,windows)
    rows = []
    for kind,key in [('gap','position_gaps'),('repeat','repeated_positions')]:
        for i,row in enumerate(fit[key],1):
            a,b = row['start_s'],row['end_s']
            details = section(track,origin+round(a*SECOND),origin+round(b*SECOND),starts,windows)
            rows.append(dict(kind=kind,number=i,start_s=a,end_s=b,
                             fit_displacement_m=0 if kind=='repeat' else row.get('displacement_m'),
                             fit_delta_m=row.get('recorded_delta_m'),**details))
    issues = []
    if alignment['over_30m']:
        issues.append('部分同时刻定位与参考轨迹相差超过 30 米，请核对时钟和轨迹来源')
    if any(r['status']!='sampled' for r in rows):
        issues.append('部分区间跨暂停、跨轨迹段或参考采样不足，未计算参考位移')
    if any(r['kind']=='gap' and r.get('changes',0) for r in rows):
        issues.append('FIT 定位间隔内参考位置变化，请核对移动和定位漂移')
    if any(r['kind']=='repeat' and r.get('changes',0) for r in rows):
        issues.append('FIT 逐秒坐标重复时参考位置变化，请核对移动和定位漂移')
    return dict(alignment=alignment,sections=rows,issues=issues)
