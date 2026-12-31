"""用三条等长 GPX 核对 fr255 模拟器 FIT 记录的里程与方向、纬度的关系。"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from bundle import digest
from tools.activity_fit import distance_m
from tools.replay_gaps import playback

LATITUDES = {'equator':0, 'hk':22.39456, 'north':60}
CASES = {'equator':'equator', 'hk':'hk', 'north':'north', 'field':'hk'}
DIRECTIONS = ('east','north','west','south')
BLOCK = 24
LEAD = 8
DURATION = LEAD*2+4*BLOCK
STOP = DURATION-3
STEP_M = 3
ANGLE = math.degrees(STEP_M/6371000)


def generate(path,lat):
    lon = 114.36230
    origin = datetime(2025,1,1,tzinfo=timezone.utc)
    root = ET.Element('gpx',version='1.1',creator='FR255Pro synthetic',
                      xmlns='http://www.topografix.com/GPX/1/1')
    segment = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    for t in range(DURATION+1):
        pt = ET.SubElement(segment,'trkpt',lat=f'{lat:.10f}',lon=f'{lon:.10f}')
        ET.SubElement(pt,'ele').text = '190'
        ET.SubElement(pt,'time').text = (origin+timedelta(seconds=t)).isoformat().replace('+00:00','Z')
        i = max(0,min(3,(t-LEAD)//BLOCK))
        if i in (0,2):
            lon += (1 if i==0 else -1)*ANGLE/math.cos(math.radians(lat))
        else:
            lat += (1 if i==1 else -1)*ANGLE
    ET.ElementTree(root).write(path,encoding='utf-8',xml_declaration=True)
    return digest(path)


def cumulative(route):
    """比较球面距离、FR255 Pro 的局部投影与不区分经纬度的对照公式。"""
    from navigation import plan
    from itertools import accumulate
    from math import cos,radians,hypot
    lats,lons = zip(*route)
    lat = (min(lats)+max(lats))/2
    lon = (min(lons)+max(lons))/2
    params = (lon,lat,27830*cos(radians(lat)),27830)
    _,projected,_ = plan(params,list(zip(lons,lats)))
    geodesic = list(accumulate((distance_m(a,b) for a,b in zip(route,route[1:])),initial=0))
    equal = list(accumulate((111320*hypot(a[0]-b[0],a[1]-b[1])
                             for a,b in zip(route,route[1:])),initial=0))
    return dict(sphere_m=geodesic,projected_m=projected,equal_angle_m=equal)


def compare(points,models):
    """同一对输入序号之间比较累计差，避免起点迟到或结束截断影响。"""
    if len(points)<2:
        raise ValueError('至少需要两个有效位置')
    for i,(idx,distance) in enumerate(points):
        if (idx is None or not 0<=idx<len(models['sphere_m']) or distance is None
                or not math.isfinite(distance) or distance<0):
            raise ValueError('缺少唯一对应点或有效累计距离')
        if i and (idx<=points[i-1][0] or distance<points[i-1][1]):
            raise ValueError('输入点序重复、倒退或累计距离回退')
    start,base = points[0]
    end,finish = points[-1]
    errors = {}
    for key,values in models.items():
        errors[key] = round(max(abs(d-base-(values[i]-values[start])) for i,d in points),3)
    return dict(first_index=start,last_index=end,observations=len(points),
                fit_m=round(finish-base,3),max_abs_error_m=errors,
                **{k:round(v[end]-v[start],3) for k,v in models.items()})


def analyse(path,route):
    from tools.fit_crosscheck import check
    from tools.activity_fit import read_activity, timed_records
    from tools.replay_gaps import match
    decoded = check(path)
    _,messages,_,windows = read_activity(path)
    if (len(windows)!=1 or decoded['laps']!=1 or decoded['issues']
            or decoded['actions']['manual'] or decoded['actions']['distance']):
        raise ValueError('需全程连续计时且没有额外分圈')
    records = (m for m in messages if m.name=='record')
    points = []
    for m in timed_records(records,windows):
        if m.position_lat is None or m.position_long is None:
            continue
        seconds = (m.timestamp-windows[0][0])/1000
        idx = match(route,seconds,(m.position_lat,m.position_long))
        points.append((idx,m.distance))
    models = cumulative(route)
    result = compare(points,models)
    session = next(m for m in messages if m.name=='session')
    if session.total_distance is None or session.total_distance<points[-1][1]:
        raise ValueError('活动总里程缺失或小于最后一个匹配点的累计里程')
    result.update(decoded=decoded,session_m=session.total_distance,points=points)
    return result


def directional(points,models):
    rows = {}
    for index,key in enumerate(DIRECTIONS):
        start = LEAD+index*BLOCK
        segment = [row for row in points if start<=row[0]<=start+BLOCK]
        row = compare(segment,models)
        (i,a),(j,b) = segment[0],segment[-1]
        row['fit_to_sphere'] = round((b-a)/(models['sphere_m'][j]-models['sphere_m'][i]),4)
        rows[key] = row
    return rows


def paired(field,control):
    # 两个输入均已通过 compare 的点序及距离检查。
    left,right = dict(field),dict(control)
    common = left.keys() & right.keys()
    if len(common)<2:
        raise ValueError('地图与纯计时字段的共同输入点不足')
    return dict(common_points=len(common),field_only=sorted(left.keys()-common),
                control_only=sorted(right.keys()-common),
                max_distance_delta_m=round(max(abs(left[i]-right[i]) for i in common),3))


def review(folder,previous=None):
    from tempfile import TemporaryDirectory
    routes = {}
    result = dict(gpx={},programs={},runs={})
    with TemporaryDirectory() as tmp:
        for name,lat in LATITUDES.items():
            path = folder/(name+'.gpx')
            if digest(path)!=generate(Path(tmp)/'reference.gpx',lat):
                raise ValueError(f'输入轨迹不匹配 {name}')
            routes[name] = playback(path)
            result['gpx'][name] = digest(path)
    for name in ('control','field'):
        result['programs'][name] = digest(folder/(name+'.prg'))
    if len(set(result['programs'].values()))!=2:
        raise ValueError('地图和纯计时程序必须不同')
    for tag,source in CASES.items():
        route = routes[source]
        row = analyse(folder/(tag+'.fit'),route)
        if abs(row['decoded']['actions']['stop'][0]-STOP)>2:
            raise ValueError(f'停止时间超出试验安排 {tag}')
        row['directions'] = directional(row['points'],cumulative(route))
        result['runs'][tag] = row
    hashes = {row['decoded']['sha256'] for row in result['runs'].values()}
    if len(hashes)!=len(CASES):
        raise ValueError('重复的 FIT 文件')
    result['hk_pair'] = paired(result['runs']['field']['points'],result['runs']['hk']['points'])
    if previous:
        from tools.recording_trial import GPX_SHA
        track = previous/'turns.gpx'
        if digest(track)!=GPX_SHA:
            raise ValueError('请使用上一轮等速直行与转弯输入')
        prior = {}
        for name in ('probe','control'):
            row = analyse(previous/(name+'.fit'),playback(track))
            key = row['decoded']['sha256']
            if key in hashes:
                raise ValueError('重复的 FIT 文件')
            hashes.add(key)
            prior[name] = row
        result['previous'] = prior
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--review',action='store_true')
    parser.add_argument('--previous',type=Path,help='顺带复核上次的等速转弯实验')
    args = parser.parse_args()
    if args.review:
        print(json.dumps(review(args.folder,args.previous),indent=2,ensure_ascii=False))
    else:
        args.folder.mkdir(parents=True,exist_ok=True)
        for name,lat in LATITUDES.items():
            print(name,generate(args.folder/(name+'.gpx'),lat))
