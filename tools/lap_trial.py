"""交换首圈时刻，检查四圈活动的摘要终点对应哪一个分圈。"""
import argparse
import json
from pathlib import Path

from bundle import digest
from tools.activity_fit import inspect, read_activity, end_point, distance_m
from tools.boundary_trial import commands
from tools.finish_trial import finish_points
from tools.fit_crosscheck import check
from tools.lap_report import render
from tools.outdoor import compare_clocks
from tools.replay_gaps import playback, report

MILE = '207fb2b8e98f91a8bdafa261357f30290cdb14af4c78053a50fef730fe3f3a07'
FIRST = {'a-map':8,'a-control':18,'b-map':18,'b-control':8}


def schedule(name,raw):
    return commands(raw,names=('lap1','lap2','lap3','stop'),
                    schedule=(('manual',FIRST[name]),('manual',30),('manual',42),('stop',55)))


def examine(name,folder,track):
    path = folder/(name+'.fit')
    raw = json.loads((folder/(name+'.json')).read_text())
    expected = schedule(name,raw)
    decoded = check(path)
    fit = inspect(path)
    trace = report(path,track,timeline=True,explain=True)
    ops,clock = compare_clocks(expected,fit)
    indices = finish_points(path,track)
    _,messages,_,_ = read_activity(path)
    laps = [end_point(m) for m in messages if m.name=='lap']
    indices['laps'] = []
    for point in laps:
        ids = [i for i,p in enumerate(track) if point and distance_m(point,p)<=1]
        indices['laps'].append(ids[0] if len(ids)==1 else None)

    issues = decoded['issues']+fit['duration_sources']['issues']
    if ops['missing'] or ops['extra'] or ops.get('order_conflicts'):
        issues.append('操作和 FIT 事件未按序完整配对')
    if clock['outside_tolerance']:
        issues.append('摘要时间与操作表偏差超过 2 秒')
    checks = fit['lap_check']
    if (checks['observed']!=4 or fit['manual_laps']!=3 or
            not all(checks[k] for k in ('count_ok','ordered','timer_s_ok','distance_m_ok'))):
        issues.append('分圈数、顺序或合计不符')
    if trace['matched']!=trace['timer_gps'] or any(i is None for i in indices['laps']):
        issues.append('部分定位或圈末无法唯一配对到 GPX')
    if trace['gaps']:
        issues.append('计时内存在超过 5 秒的定位间隔')
    if fit['lap_positions']['status']!='last':
        issues.append('摘要终点未唯一对应末圈，需核对分圈坐标')
    return dict(commands_ms=raw,decoded=decoded,operations=ops,clock=clock,
                indices=indices,issues=issues,matched=trace['matched'],gaps=trace['gaps'],
                **{k:fit[k] for k in ('timer_gps','finish','lap_positions','lap_check')})


def review(folder):
    gpx = folder/'mile.gpx'
    if digest(gpx)!=MILE:
        raise ValueError('需要固定香港路线 5 m/s 输入')
    track = playback(gpx)
    trials = {name:examine(name,folder,track) for name in FIRST}
    if len({r['decoded']['sha256'] for r in trials.values()})!=len(trials):
        raise ValueError('不得复用同一份 FIT')
    return dict(gpx=MILE,trials=trials)


def page(data):
    names = {'map':'地图字段','control':'纯计时字段'}
    return render(((f'{key[0].upper()} 轮 · {names[key[2:]]} · {FIRST[key]} 秒分圈',row)
                   for key,row in data['trials'].items()),
                  'fr255 模拟器 · 四圈对照 · 非真机成绩')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--html',type=Path)
    args = parser.parse_args()
    try:
        result = review(args.folder)
        if args.html:
            if args.html.suffix.lower()!='.html':
                raise ValueError('报告应使用 .html 扩展名')
            args.html.write_text(page(result),encoding='utf-8')
    except (ValueError,OSError,KeyError) as error:
        parser.error(str(error))
    print(json.dumps(result,indent=2,ensure_ascii=False))
    if any(r['issues'] for r in result['trials'].values()):
        parser.exit(1,'存在分圈、定位或计时待复核项，详见报告。\n')
