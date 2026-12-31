"""核对停止事件、最后定位和分圈终点。试验用香港起点后 30 秒的合成直线。"""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from bundle import digest
from tools.edge_trial import EDGE_SHA


def generate(folder):
    path = folder/'edge.gpx'
    if digest(path)!=EDGE_SHA:
        raise ValueError('请使用离图试验 GPX')
    doc = ET.parse(path)
    segment = doc.find('.//{*}trkseg')
    segment[:] = segment[90:]
    ET.register_namespace('','http://www.topografix.com/GPX/1/1')
    out = folder/'finish.gpx'
    doc.write(out,encoding='utf-8',xml_declaration=True)
    return digest(out)


FINISH_SHA = '740bb1d6bb176f391deebbfcde3417105d2b0ab23498d0fdeafd076552dc5a18'
# 每行的最后一项为先保存的字段，另一个字段在同一停止指令后多等 2 秒。
PLAN = {'a':(21500,'map'),'b':(21500,'control'),
        'c':(24500,'control'),'d':(24500,'map')}


def command_times(data,stop,fast):
    expected = dict(start=0,play=250,lap=9250,stop=stop,save=stop+(250 if fast else 2250))
    if (not isinstance(data,dict) or data.keys()!=expected.keys() or any(type(data[k]) is not int or
            abs(data[k]-v)>200 for k,v in expected.items()) or data['save']<=data['stop']):
        raise ValueError('指令日志缺失或超出计划时刻 200 毫秒')
    return data['save']-data['stop']


def finish_points(path,route):
    """只对唯一映射到输入轨迹的坐标给出点序，折返处多解则留空。"""
    from tools.activity_fit import read_activity,timed_records,distance_m
    _,messages,_,windows = read_activity(path)
    records = [m for m in timed_records((m for m in messages if m.name=='record'),windows)
               if m.position_lat is not None and m.position_long is not None]
    laps = [m for m in messages if m.name=='lap']
    if not laps:
        raise ValueError('缺少分圈')
    lap = laps[-1]
    session = next(m for m in messages if m.name=='session')

    def locate(lat,lon):
        if lat is None or lon is None:
            return None
        candidates = [i for i,p in enumerate(route) if distance_m(p,(lat,lon))<=1]
        return candidates[0] if len(candidates)==1 else None

    return dict(first=locate(records[0].position_lat,records[0].position_long),
                lap_start=locate(laps[0].start_position_lat,laps[0].start_position_long),
                session_start=locate(session.start_position_lat,session.start_position_long),
                record=locate(records[-1].position_lat,records[-1].position_long),
                lap=locate(lap.end_position_lat,lap.end_position_long),
                session=locate(session.end_position_lat,session.end_position_long))


def summarize(path,route):
    from tools.activity_fit import inspect
    from tools.fit_crosscheck import check
    decoded = check(path)
    row = inspect(path)
    return dict(sha256=decoded['sha256'],actions=decoded['actions'],issues=decoded['issues'],
                positions=row['timer_gps'],timer_s=row['timer_s'],elapsed_s=row['elapsed_s'],
                hr_positive=decoded['heart_rate']['positive'],cadence_positive=decoded['cadence']['positive'],
                edges=row['gap_context']['edges'],finish=row['finish'],
                indices=finish_points(path,route),lap_check=row['lap_check'])


def review(folder):
    from bundle import verify_archive,verify_copy
    from tools.edge_trial import SAMPLE
    archive = folder/'FR255-Pro.zip'
    package = verify_archive(archive)
    if package['gpx']!=SAMPLE or verify_copy(package,folder/'map.prg')!='field.prg':
        raise ValueError('需要原香港路线安装包及对应的普通字段')
    control = digest(folder/'control.prg')
    if control in [p['sha256'] for p in package['programs'].values()]:
        raise ValueError('请单独编译纯计时字段')
    trials = paired_trials(folder)
    return dict(gpx=FINISH_SHA,archive=digest(archive),map_sha256=digest(folder/'map.prg'),
                control_sha256=control,groups=group_stats(trials),trials=trials)


def verify_input(summary,playback_data,*,reused):
    """记录重新加载时首点仍落在上一轮终点的异常，不把它算作已匹配。"""
    unmatched = [t for t,index in playback_data['fixes'] if index is None]
    missing = summary['positions']-playback_data['matched']
    if missing or unmatched:
        if not (reused and missing==1 and unmatched==[0] and summary['indices']['first']==30):
            raise ValueError('有位置无法匹配回放输入')
    summary.update(matched=playback_data['matched'],unmatched_s=unmatched)


def paired_trials(folder):
    from tools.replay_gaps import playback,report
    if digest(folder/'finish.gpx')!=FINISH_SHA:
        raise ValueError('请先生成固定的终点试验 GPX')
    route = playback(folder/'finish.gpx')
    seen = set()
    trials = {}
    for name in (*PLAN,'cold/b','cold/c','cold/d'):
        stop,fast = PLAN[name.split('/')[-1]]
        pair = {}
        for field in ('map','control'):
            key = name+'-'+field
            times = json.loads((folder/(key+'.json')).read_text())
            delay = command_times(times,stop,fast==field)
            path = folder/(key+'.fit')
            summary = summarize(path,route)
            playback_data = report(path,route,timeline=True)
            verify_input(summary,playback_data,reused=name in ('b','c','d'))
            actions = summary['actions']
            if summary['sha256'] in seen:
                raise ValueError('不得复用同一份 FIT')
            seen.add(summary['sha256'])
            if (len(actions['stop'])!=1 or summary['lap_check']['observed']!=2 or
                    len(actions['manual'])!=1 or abs(actions['manual'][0]-9.25)>2 or
                    actions['distance'] or actions['pause'] or abs(actions['stop'][0]-stop/1000)>2
                    or abs(summary['elapsed_s']-stop/1000)>2 or summary['indices']['lap'] is None
                    or summary['finish']['lap_minus_stop_s'] is None):
                raise ValueError(f'{key} 计时、分圈或末圈位置与试验不符')
            pair[field] = dict(commands_ms=times,save_delay_ms=delay,**summary)
        trials[name] = pair
    return trials


def group_stats(trials):
    """按计划保存时机汇总，保留第一轮和全部重测样本。"""
    groups = {}
    for name,pair in trials.items():
        _,fast = PLAN[name.split('/')[-1]]
        for field,row in pair.items():
            key = 'early' if field==fast else 'late'
            group = groups.setdefault(key,[])
            group.append(row)
    result = {}
    for key,rows in groups.items():
        delays = [r['save_delay_ms'] for r in rows]
        result[key] = dict(
            count=len(rows),delay_ms=[min(delays),max(delays)],
            lap_minus_stop_s=sorted(r['finish']['lap_minus_stop_s'] for r in rows),
            tail_timer_s=sorted(r['edges']['tail_timer_s'] for r in rows),
            same_endpoint=sum(r['indices']['record']==r['indices']['lap'] for r in rows),
            timeline_warnings=sum(bool(r['issues']) for r in rows))
    return result


def recheck(folder):
    # 下载包只含回放和日志。程序来源须在运行试验时另行核查。
    saved = json.loads(Path('docs/measurements/finish.json').read_text())
    trials = paired_trials(folder)
    if (trials!=saved['trials'] or group_stats(trials)!=saved['groups']
            or saved['gpx']!=FINISH_SHA):
        raise ValueError('终点复算与存档不一致')
    return dict(verified_trials=len(saved['trials']),gpx=FINISH_SHA)


def previous(folder):
    """复核上轮八份原始 FIT。只接受与存档同一份文件。"""
    from tools.replay_gaps import playback
    report = json.loads(Path('docs/measurements/coexist.json').read_text())
    if digest(folder/'edge.gpx')!=EDGE_SHA:
        raise ValueError('回放输入与上轮不符')
    route = playback(folder/'edge.gpx')
    result = {}
    for name,pair in report['trials'].items():
        for field,archive in pair.items():
            key = name+'-'+field
            path = folder/(key+'.fit')
            if digest(path)!=archive['decoded']['sha256']:
                raise ValueError(f'{key} 与存档不符')
            result[key] = summarize(path,route)
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument('--review',action='store_true')
    choice.add_argument('--previous',action='store_true')
    choice.add_argument('--recheck',action='store_true')
    args = parser.parse_args()
    if args.recheck:
        print(json.dumps(recheck(args.folder)))
    elif args.review or args.previous:
        result = previous(args.folder) if args.previous else review(args.folder)
        print(json.dumps(result,indent=2,ensure_ascii=False))
    else:
        print(generate(args.folder))
