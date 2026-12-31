"""在香港固定路线起点向西离图并返回，核对四组模拟器 FIT 和普通预算诊断日志。"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from bundle import digest,verify_archive,verify_copy
from maps import cells,tracks
from tools.pause_trials import SAMPLE

EDGE_SHA = '0093b2787e965875c7d2db23baca9c21f29640d1de72a3bc428906a5cc640331'
SCHEDULE = [('pause',23),('resume',33),('manual',61),('stop',115)]


def generate(source,path):
    if digest(source)!=SAMPLE:
        raise ValueError('请使用 make hk 获取固定香港 GPX')
    route = next(tracks(source))
    lon,lat = route[0]
    root = ET.Element('gpx',version='1.1',creator='FR255Pro synthetic',
                      xmlns='http://www.topografix.com/GPX/1/1')
    segment = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    origin = datetime(2025,1,1,tzinfo=timezone.utc)
    for i in range(121):
        # 8 米/秒快速跨过边缘，90 秒回到起点，之后在原路线首段内移动。
        west = max(0,45-abs(i-45))*8
        ratio = max(0,i-90)/30
        x = lon-west/(111320*math.cos(math.radians(lat)))+ratio*(route[1][0]-lon)
        y = lat+ratio*(route[1][1]-lat)
        point = ET.SubElement(segment,'trkpt',lat=f'{y:.10f}',lon=f'{x:.10f}')
        ET.SubElement(point,'ele').text = '10'
        ET.SubElement(point,'time').text = (origin+timedelta(seconds=i)).isoformat().replace('+00:00','Z')
    ET.ElementTree(root).write(path,encoding='utf-8',xml_declaration=True)
    return digest(path)


def footprint(route,corridor):
    """按走廊编译规则重建索引键。只判断位置所属块，不把它当成绘制证据。"""
    xs,ys = zip(*route)
    lon,lat = (min(xs)+max(xs))/2,(min(ys)+max(ys))/2
    sy = 111320/4
    sx = sy*math.cos(math.radians(lat))

    def project(x,y):
        return 128+(x-lon)*sx,128+(lat-y)*sy

    tiles = set()
    for a,b in zip(route,route[1:]):
        tiles.update(cells(project(*a),project(*b),corridor*1.01/4))

    def inside(lon,lat):
        x,y = project(lon,lat)
        return (math.floor(x/64),math.floor(y/64)) in tiles

    return len(tiles),inside


def near_input(track,point,elapsed,stalls=((68,78),)):
    from tools.activity_fit import distance_m
    from tools.replay_gaps import source_second
    center = source_second(elapsed,stalls)
    return any(abs(i-center)<=3 and distance_m(point,p)<=1 for i,p in enumerate(track))


def recorded_coverage(path,inside,track,stalls=((68,78),)):
    from tools.activity_fit import read_activity,timed_records
    _,messages,_,windows = read_activity(path)
    records = (m for m in messages if m.name=='record')
    points = []
    for m in timed_records(records,windows):
        if m.position_lat is not None and m.position_long is not None:
            t = (m.timestamp-windows[0][0])/1000
            if not near_input(track,(m.position_lat,m.position_long),t,stalls):
                raise ValueError('FIT 位置与离图试验 GPX 或停播时间不符')
            points.append([t,inside(m.position_long,m.position_lat)])
    if not points or not points[0][1] or not points[-1][1] or all(v for _,v in points):
        raise ValueError('FIT 未记录完整的离图与回图过程')
    return points


def build(folder,source,archive):
    import shutil
    import zipfile
    from tools.diagnostic_build import build_profiles

    spec = verify_archive(archive,source)
    if spec['gpx']!=SAMPLE or 'field.prg' not in spec['programs']:
        raise ValueError('需要固定香港路线的数据字段安装包')
    build_profiles(folder,source,spec,with_fault=True)
    shutil.copyfile(archive,folder/'FR255-Pro.zip')
    with zipfile.ZipFile(archive) as package:
        (folder/'map.prg').write_bytes(package.read('field.prg'))
    generate(source,folder/'edge.gpx')


def profile_stats(text,expected,waiting=()):
    from tools.field_stats import summarize
    stats = summarize(text,expected)
    if 'quality_counts' not in stats:
        raise ValueError('缺少定位日志')
    states = []
    times = []
    held, uninitialized, prompts = set(), set(), set()
    for line in text.splitlines():
        if line.startswith('FIX19,') and line.endswith(',1'):
            times.append(int(line.split(',')[1]))
        if line.startswith('NAV25,'):
            # 字段在暂停中途加载时可能尚未读取导航页。
            _,seq,key,count,progress,uncertain,off = line.split(',')
            seq,count,progress,uncertain,off = map(int,(seq,count,progress,uncertain,off))
            if key=='null':
                uninitialized.add(seq)
                if count or progress!=-1 or not uncertain or off:
                    raise ValueError('未载入导航页时不应有进度或偏航')
            else:
                int(key)
            if seq!=len(times) or seq!=len(states)+1 or off not in (0,1) or uncertain not in (0,1):
                raise ValueError('导航状态或顺序错误')
            states.append((off,uncertain))
        elif line.startswith('HOLD35,'):
            _,seq,label = line.split(',')
            n = int(seq)
            if (not states or n!=len(states) or n in held or label!='PAUSED'
                    or not states[-1][1]):
                raise ValueError('暂停状态或回调顺序错误')
            held.add(n)
        elif line.startswith('RET31,'):
            prompts.add(int(line.split(',')[1]))
    preview = set(waiting)
    if preview-uninitialized or preview & (held | prompts):
        raise ValueError('等待计时状态与导航页或暂停记录矛盾')
    if uninitialized-held-preview or held & prompts:
        raise ValueError('暂停与返回方向或导航页状态矛盾')
    if held:
        stats['paused_fixes'] = sorted(held)
    if len(states)!=expected:
        raise ValueError('导航状态数量不符')
    stats['transitions'] = [dict(seq=i+1,elapsed_ms=times[i]-times[0],off=bool(off),
                                 uncertain=bool(uncertain))
                            for i,(off,uncertain) in enumerate(states)
                            if not i or states[i]!=states[i-1]]
    return stats


def review(folder,source,expected):
    from tools.activity_fit import inspect
    from tools.fit_crosscheck import check
    from tools.replay_gaps import playback
    from tools.outdoor import compare_actions

    path = folder/'edge.gpx'
    if digest(path)!=EDGE_SHA:
        raise ValueError('试验 GPX 不符')
    archive = folder/'FR255-Pro.zip'
    package = verify_archive(archive,source)
    if package['gpx']!=SAMPLE or verify_copy(package,folder/'map.prg')!='field.prg':
        raise ValueError('普通字段必须来自香港固定路线安装包')
    count,inside = footprint(next(tracks(source)),package['corridor_m'])
    if count!=package['tiles'] or package['scale_m']!=4 or package['corridor_m']!=250:
        raise ValueError('分块范围与试验条件不符')
    outside = [i for i,p in enumerate(next(tracks(path))) if not inside(*p)]
    if not outside:
        raise ValueError('轨迹没有离开地图')
    variants = {name:digest(folder/(name+'.prg')) for name in ('fault','probe','control')}
    programs = [item['sha256'] for item in package['programs'].values()]
    if len(set(programs+list(variants.values())))!=len(programs)+len(variants):
        raise ValueError('不同组不得复用程序')
    log = folder/'profile.csv'
    result = dict(gpx=digest(path),archive=digest(archive),programs=package['programs'],
                  variants=variants,tiles=count,outside_indices=outside,
                  profile_sha256=digest(log),profile=profile_stats(log.read_text(),expected))
    track = playback(path)
    names = ('map','fault','probe','control')
    if len({digest(folder/(name+'.fit')) for name in names})!=len(names):
        raise ValueError('不能复用同一份 FIT')
    for name in names:
        actions = [dict(kind=k,at_s=t) for k,t in SCHEDULE]
        fit = folder/(name+'.fit')
        decoded = check(fit)
        # 两次人为暂停相互独立。10 秒 GPX 停播期间仍在原厂计时。
        summary = inspect(fit,after=18)
        if abs(summary['elapsed_s']-SCHEDULE[-1][1])>2:
            raise ValueError('活动时长不符合回放安排')
        result[name] = dict(decoded=decoded,position_coverage=recorded_coverage(fit,inside,track),
                            operations=compare_actions(actions,summary['timeline']['actions']),
                            **{k:summary[k] for k in ('elapsed_s','timer_s','distance_m','timer_gps',
                               'position_gaps','recording_seconds','after','lap_check')})
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--review',action='store_true')
    mode.add_argument('--build',type=Path,metavar='ZIP')
    parser.add_argument('--expected',type=int,help='诊断字段有效回调数')
    args = parser.parse_args()
    if args.build:
        build(args.folder,Path('build/hk/route.gpx'),args.build)
    elif args.review:
        if args.expected is None:
            parser.error('复核需要 --expected')
        print(json.dumps(review(args.folder,Path('build/hk/route.gpx'),args.expected),ensure_ascii=False,indent=2))
    else:
        args.folder.mkdir(exist_ok=True,parents=True)
        print(generate(Path('build/hk/route.gpx'),args.folder/'edge.gpx'))
