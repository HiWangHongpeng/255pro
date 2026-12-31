"""控制暂停前的跨块移动和暂停期间的步长，核对 FR255 模拟器事件。"""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from bundle import digest
from tools.activity_fit import distance_m, inspect
from tools.boundary_trial import commands
from tools.fit_crosscheck import check, timer_audit
from tools.outdoor import compare_clocks
from tools.pause_trials import SAMPLE
from tools.replay_gaps import playback, report

# 前缀大幅跳点、首次暂停附近连续跳点。四种组合其余时段使用相同坐标。
CASES = {'burst': (False,True), 'prior': (True,False),
         'both': (True,True), 'steady': (False,False)}
INPUTS = {
    'burst': '222b3833e8001a992c7179a5ce2939533e157181539d3b422f6151e4acb3c801',
    'prior': '84d9982e2792648f5ec4582dff5928bf86cecc5c2d9c66c30c45df4ed4ce7619',
    'both': 'fe05c59085024ed8bde8909db687493c5bffb3342f9ea57e29d90f802105a347',
    'steady': 'ffa0994e7d2066e2ce3aa59160e277b92c5077eb88e1eb5b636fbe6eed3567a3',
}
KEYS = ('pause1','resume1','pause2','resume2','stop')
SCHEDULE = [('pause',24),('resume',32),('pause',44),('resume',52),('stop',61)]


def offsets(case):
    prior,burst = CASES[case]
    ticks = np.arange(71)
    along = ticks*3
    if prior:
        along[1:9:2] += 465
    if burst:
        along[22:34:2] += 100
    return along


def generate(source,folder):
    if digest(source)!=SAMPLE:
        raise ValueError('需要香港固定路线')
    pts = ET.parse(source).findall('.//{*}trkpt')[50:90]
    data = np.array([(float(p.get('lat')),float(p.get('lon')),float(p.findtext('{*}ele')))
                     for p in pts])
    distances = np.r_[0,np.cumsum([distance_m(a[:2],b[:2]) for a,b in zip(data,data[1:])])]
    folder.mkdir(parents=True,exist_ok=True)
    if any((folder/(case+'.gpx')).exists() for case in CASES):
        raise ValueError('输出目录已有同名轨迹，请另选目录')
    result = {}
    for case in CASES:
        steps = offsets(case)
        line = np.array([np.interp(steps,distances,v) for v in data.T]).T
        root = ET.Element('gpx',version='1.1',creator='FR255Pro synthetic',
                          xmlns='http://www.topografix.com/GPX/1/1')
        seg = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
        epoch = datetime(2025,1,1,tzinfo=timezone.utc)
        for i,(lat,lon,ele) in enumerate(line):
            pt = ET.SubElement(seg,'trkpt',lat=f'{lat:.8f}',lon=f'{lon:.8f}')
            ET.SubElement(pt,'ele').text = f'{ele:.2f}'
            ET.SubElement(pt,'time').text = (epoch+timedelta(seconds=i)).isoformat().replace('+00:00','Z')
        target = folder/(case+'.gpx')
        ET.ElementTree(root).write(target,encoding='utf-8',xml_declaration=True)
        result[case] = digest(target)
    if result!=INPUTS:
        raise ValueError('生成的轨迹与冻结输入不符')
    return result


def compare(expected, fit):
    """保留实测自动圈时刻，按键只与对应的手动操作配对。"""
    actions = fit['timeline']['actions']
    distance = [r['at_s'] for r in actions if r['kind']=='distance']
    timed = dict(fit,timeline=dict(actions=[r for r in actions if r['kind']!='distance']))
    operations,clock = compare_clocks(expected,timed)
    pairs = []
    pauses = [r['at_s'] for r in actions if r['kind']=='pause']
    resumes = [r['at_s'] for r in actions if r['kind']=='resume']
    actual = list(zip(pauses,resumes,strict=True))
    for start,end in ((expected[0]['at_s'],expected[1]['at_s']),
                      (expected[2]['at_s'],expected[3]['at_s'])):
        spans = [(a,b) for a,b in actual if a<end and b>start]
        found = (len(spans)==1 and abs(start-spans[0][0])<=operations['tolerance_s']
                 and abs(end-spans[0][1])<=operations['tolerance_s'])
        pairs.append(dict(request_s=[start,end],overlap_s=spans,within_tolerance=found,
                          auto_before=sum(t<start for t in distance),
                          auto_during=sum(start<=t<end for t in distance)))
    return dict(operations=operations,clock=clock,pauses=pairs)


def align_events(expected, events):
    """只比较计划按键与原始计时事件，不能由相邻按键猜测或修补缺失事件。"""
    remaining = set(range(len(events)))
    rows = []
    for action in expected:
        t = action['at_s']
        want = (0,) if action['kind']=='resume' else (1,4)
        near = [i for i in sorted(remaining) if events[i]['at_s'] is not None and
                abs(events[i]['at_s']-t)<=2]
        # 两个按键相隔至少八秒。一个窗口出现多条事件时不自动择一。
        valid = len(near)==1 and events[near[0]]['event_type'] in want
        rows.append(dict(**action,candidates=near,matched=valid))
        if valid:
            remaining.remove(near[0])
    if events and events[0]==dict(at_s=0,event_type=0):
        remaining.remove(0)
    return dict(requests=rows,unmatched_event_indices=sorted(remaining))


def examine(raw,path,route):
    expected = commands(raw,names=KEYS,schedule=SCHEDULE)
    audit = timer_audit(path)
    paired = align_events(expected,audit['events'])
    initial = dict(commands_ms=raw,timer_audit=audit,alignment=paired)
    if audit['issues']:
        # 不把异常时序传入活动分析器，也不截掉末尾事件以强行通过。
        return dict(**initial,issues=audit['issues'],strict=False)
    decoded = check(path)
    fit = inspect(path)
    timing = compare(expected,fit)
    trace = report(path,route,timeline=True,explain=True)
    problems = decoded['issues']+fit['duration_sources']['issues']
    operations = timing['operations']
    if paired['unmatched_event_indices'] or not all(r['matched'] for r in paired['requests']):
        problems.append('按键预期与原始事件不符')
    if operations['missing'] or operations['extra'] or not all(
            p['within_tolerance'] for p in timing['pauses']):
        problems.append('计时事件与操作未逐一配对')
    if timing['clock']['outside_tolerance']:
        problems.append('活动摘要与操作表时长差超过 2 秒')
    laps = fit['lap_check']
    if (laps['observed']!=1+fit['distance_laps'] or
            not all(laps[k] for k in ('count_ok','ordered','timer_s_ok','distance_m_ok'))):
        problems.append('分圈数量、顺序或合计不符')
    if trace['matched']!=trace['timer_gps']:
        problems.append('部分定位与输入未唯一匹配')
    if trace['gaps']:
        problems.append('计时内超过 5 秒的位置间隔')
    distance = fit['finish']['lap_to_session_m']
    if distance is None or distance>30:
        problems.append('末圈与活动摘要终点缺失或相距超过 30 米')
    return dict(**initial,strict=True,decoded=decoded,**timing,issues=problems,
                distance_m=fit['distance_m'],lap_check=laps,finish=fit['finish'],
                timer_gps=trace['timer_gps'],matched=trace['matched'],fixes=trace['fixes'],
                unresolved=trace['unresolved'],gaps=trace['gaps'])


def review(folder):
    programs = json.loads((folder/'programs.json').read_text())
    if (set(programs)!={'map','control'} or programs['map']==programs['control']
            or any(not isinstance(v,str) or len(v)!=64 or set(v)-set('0123456789abcdef')
                   for v in programs.values())):
        raise ValueError('需提供两个不同程序的 SHA-256')
    trials = {}
    seen = set()
    for case in CASES:
        gpx = folder/(case+'.gpx')
        if digest(gpx)!=INPUTS[case]:
            raise ValueError(f'{case} 回放输入与固定样本不符')
        route = playback(gpx)
        trials[case] = {}
        for field in ('map','control'):
            stem = folder/f'{case}-{field}'
            path = stem.with_suffix('.fit')
            key = digest(path)
            if key in seen:
                raise ValueError('不同试验不能复用同一份 FIT')
            seen.add(key)
            raw = json.loads(stem.with_suffix('.json').read_text())
            trials[case][field] = examine(raw,path,route)
    return dict(programs=programs,inputs=INPUTS,trials=trials)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--generate',type=Path,metavar='GPX',help='从固定香港路线生成四种 1 Hz 输入')
    args = parser.parse_args()
    try:
        result = generate(args.generate,args.folder) if args.generate else review(args.folder)
    except (OSError,ValueError,ET.ParseError) as error:
        parser.error(str(error))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if not args.generate and any(r['issues'] for pair in result['trials'].values() for r in pair.values()):
        parser.exit(1,'活动存在待核查项，详见 issues。\n')
