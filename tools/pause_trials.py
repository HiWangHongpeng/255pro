"""生成含一次受控跳点的香港路线片段，仅供模拟器复核暂停事件。"""
import argparse
import hashlib
import json
from datetime import datetime,timedelta,timezone
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from tools.activity_fit import distance_m
from tools.replay_gaps import paired_gaps

SAMPLE = 'a668f55a2fa09d29874fcf240446669654ebf19829b794fc550fa29d4c2158b1'
START = 44763
JUMP = 18
COUNT = 61


def generate(folder):
    src = folder/'route.gpx'
    if hashlib.sha256(src.read_bytes()).hexdigest()!=SAMPLE:
        raise ValueError('请先用 make hk 获取固定香港 GPX')
    pts = ET.parse(src).findall('.//{*}trkpt')
    data = np.array([(float(p.get('lat')),float(p.get('lon')),float(p.findtext('{*}ele'))) for p in pts])
    distances = np.r_[0,np.cumsum([distance_m(a[:2],b[:2]) for a,b in zip(data,data[1:])])]
    result = {}
    for name,index in [('short',1011),('mile',1368),('smooth',None)]:
        # 三组共享前 18 秒。跳转组从指定原始轨迹点继续按每秒 3 米前进。
        steps = START+np.arange(COUNT)*3.0
        if index is not None:
            steps[JUMP:] += distances[index]-steps[JUMP]
        line = np.array([np.interp(steps,distances,v) for v in data.T]).T
        root = ET.Element('gpx',version='1.1',creator='FR255Pro simulation',
                          xmlns='http://www.topografix.com/GPX/1/1')
        seg = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
        for i,(lat,lon,alt) in enumerate(line):
            pt = ET.SubElement(seg,'trkpt',lat=f'{lat:.8f}',lon=f'{lon:.8f}')
            ET.SubElement(pt,'ele').text = f'{alt:.2f}'
            t = datetime(2025,1,1,tzinfo=timezone.utc)+timedelta(seconds=i)
            ET.SubElement(pt,'time').text = t.isoformat().replace('+00:00','Z')
        path = folder/f'pause-{name}.gpx'
        ET.ElementTree(root).write(path,encoding='utf-8',xml_declaration=True)
        result[name]=round(distance_m(line[JUMP-1,:2],line[JUMP,:2]),1)
    return result


def in_window(actions,pause_s,elapsed_s):
    if (len(actions['stop'])!=1 or abs(actions['stop'][0]-40)>2 or
        abs(elapsed_s-40)>2 or actions['manual']):
        raise ValueError('停止时间、活动时长或手动圈不符合试验安排，请从零重新回放')
    if pause_s is None:
        return not actions['pause'] and not actions['resume']
    return (len(actions['pause'])==len(actions['resume'])==1 and
            abs(actions['pause'][0]-pause_s)<=2 and abs(actions['resume'][0]-pause_s-11)<=2)


def review(path,pause_s,track):
    from tools.activity_fit import inspect
    from tools.fit_crosscheck import check
    decoded = check(path)
    fit = inspect(path,replay=track)
    actions = decoded['actions']
    # 只对照实际操作的暂停和恢复，距离触发的分圈单独列出。
    paired = in_window(actions,pause_s,fit['elapsed_s'])
    result = dict(sha256=decoded['sha256'],timing_agrees=decoded['timing_agrees'],
                timer_events=decoded['timer_events'],actions=actions,issues=decoded['issues'],
                elapsed_s=fit['elapsed_s'],timer_s=fit['timer_s'],
                paused_s=round(fit['elapsed_s']-fit['timer_s'],3),
                pause_pair_in_window=paired,distance_m=fit['distance_m'],
                replay=fit['replay'],positive_hr=decoded['heart_rate']['positive'],
                gps_samples=fit['timer_gps'],max_gap_s=fit['max_gap_s'])
    if pause_s is None:
        result['continuous_as_planned'] = result.pop('pause_pair_in_window')
    if track.name=='stress.gpx':
        # 密集跳点特意按序另算一次，保留原始按秒误差，禁止以重排消除偏差。
        from tools.activity_fit import read_activity, reference_points
        _,messages,events,_ = read_activity(path)
        pts = [m for m in messages if m.name=='record' and
               m.position_lat is not None and m.position_long is not None]
        route = reference_points(track)
        if len(pts)>len(route):
            raise ValueError('定位点数超过压力路线长度')
        errors = [distance_m((m.position_lat,m.position_long),pt) for m,pt in zip(pts,route)]
        result['ordinal'] = dict(samples=len(pts),max_m=round(max(errors),3),
            offsets_s=[(m.timestamp-events[0][0])/1000-i for i,m in enumerate(pts)])
    return result


def summarize(folder,cases,source):
    data = {}
    seen = set()
    for name,(track,pause_s) in cases.items():
        data[name] = {}
        for kind in ('map','timer'):
            row = review(folder/f'{name}-{kind}.fit',pause_s,source/track)
            if row['sha256'] in seen:
                raise ValueError(f'{name} {kind} 重复使用了已检查的 FIT')
            seen.add(row['sha256'])
            data[name][kind] = row
    return data


# 文件名、回放输入和相对计时开始的暂停操作秒数。恢复安排在 11 秒后。
TRIALS = {'before':('mile',24),'during':('mile',12),'short':('short',12),'smooth':('smooth',12)}


def report(source,folder):
    jumps = generate(source)
    cases = {name:(f'pause-{track}.gpx',pause) for name,(track,pause) in TRIALS.items()}
    cases['stress'] = ('stress.gpx',12)
    stress = source/'stress.gpx'
    if hashlib.sha256(stress.read_bytes()).hexdigest()!='d1d0a814c31c345941def44592a93f4f8db0a3893802629b2978fc65c5b7280d':
        raise ValueError('请先运行 python -m tools.stress_gpx')
    pairs = summarize(folder,cases,source)
    pairs['stress']['input'] = dict(track='stress',sha256=hashlib.sha256(stress.read_bytes()).hexdigest(),
                                    pause_s=12,resume_s=23,stop_s=40)
    for name,(track,pause) in TRIALS.items():
        path = source/f'pause-{track}.gpx'
        pairs[name]['input'] = dict(track=track,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                                    step_18_m=jumps[track],pause_s=pause,resume_s=pause+11,stop_s=40)
    for name,(track,_) in cases.items():
        pairs[name]['gaps'] = paired_gaps(source/track,folder/f'{name}-map.fit',folder/f'{name}-timer.fit')
    return pairs


def recheck(source,folder):
    """重放同一个跳点，分别重复原暂停操作和全程计时。"""
    from tools.replay_gaps import playback, report as match_report
    track = source/'pause-mile.gpx'
    digest = hashlib.sha256(track.read_bytes()).hexdigest()
    if digest!='0f406fd63ae6f788e4ab47c64af7a23ec63827a3e3c8e0850c75bf9b3a2b124e':
        raise ValueError('回放路线版本不符，请先运行 python -m tools.pause_trials')
    route = playback(track)
    cases = {name:(track.name,pause) for name,pause in [('before',24),('repeat1',24),('continuous',None)]}
    pairs = summarize(folder,cases,source)
    for name,pair in pairs.items():
        paths = [folder/f'{name}-{kind}.fit' for kind in ('map','timer')]
        for kind,path in zip(('map','timer'),paths):
            detail = match_report(path,route,timeline=True)
            pair[kind]['fixes'] = detail['fixes']
            pair[kind]['matched'] = detail['matched']
        pair['gaps'] = paired_gaps(track,*paths)
    return dict(gpx_sha256=digest,runs=pairs)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=Path('build/hk'))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--recheck',type=Path,help='复测第 19 至 25 秒间隙的三组 FIT 目录')
    mode.add_argument('--review',type=Path,help='存放各组 map 和 timer FIT 文件的目录')
    args = parser.parse_args()
    if args.recheck:
        print(json.dumps(recheck(args.source,args.recheck),ensure_ascii=False,indent=2))
    elif args.review:
        print(json.dumps(report(args.source,args.review),ensure_ascii=False,indent=2))
    else:
        print('第 18 秒位置变化量（米）',generate(args.source))
