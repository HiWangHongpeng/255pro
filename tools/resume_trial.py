"""四组断网模拟器回放。在第二次暂停前后对照 FIT 定位间隔。"""
import argparse
import json
from pathlib import Path

from bundle import digest
from tools.activity_fit import inspect
from tools.boundary_trial import commands, common_spans
from tools.fit_crosscheck import check
from tools.hold_trial import KEYS, SCHEDULE
from tools.offset_trial import BEND_SHA
from tools.outdoor import compare_clocks
from tools.replay_gaps import classify, playback, report
from tools.resume_report import render

GROUPS = {'one-map':'一次暂停 · 地图', 'one-control':'一次暂停 · 纯计时',
          'two-map':'两次暂停 · 地图', 'two-control':'两次暂停 · 纯计时'}


def expected(name, raw):
    n = {'one':3,'two':5}[name.split('-')[0]]
    return commands(raw,names=(*KEYS[:n],'stop'),schedule=(*SCHEDULE[:n],('stop',119)))


def two_lap_issues(fit,actions,clock,trace):
    """两圈短回放的通用检查。计时对照、定位和摘要告警分别保留。"""
    problems = list(fit['timeline']['issues']) + fit['duration_sources']['issues']
    if actions['missing'] or actions['extra'] or actions.get('order_conflicts'):
        problems.append('FIT 事件与主机指令未按时依序配对')
    if clock['outside_tolerance']:
        problems.append('净计时、累计暂停或经过时间与主机指令相差超过 2 秒')
    if trace['matched']<.95*trace['timer_gps']:
        problems.append('输入点唯一配对不足 95%')
    if fit['lap_positions']['status']=='earlier':
        problems.append('活动摘要终点只与较早一圈重合')
    laps = fit['lap_check']
    if (laps['observed']!=2 or
            not all(laps[k] for k in ('count_ok','ordered','timer_s_ok','distance_m_ok'))):
        problems.append('圈次、时序或合计异常')
    return problems


def review(folder):
    gpx = folder/'bend.gpx'
    if digest(gpx)!=BEND_SHA:
        raise ValueError('需要固定的错开折返回放')
    track = playback(gpx)
    files = {key:folder/f'{key}.fit' for key in GROUPS}
    if len({digest(path) for path in files.values()})!=len(files):
        raise ValueError('每组都需要单独保存的 FIT')
    trials, traces = {}, {}
    for name,path in files.items():
        sent = json.loads((folder/f'{name}.json').read_text())
        decoded = check(path)
        fit = inspect(path)
        actions,clock = compare_clocks(expected(name,sent),fit)
        trace = report(path,track,timeline=True,explain=True)
        traces[name] = trace
        problems = two_lap_issues(fit,actions,clock,trace)
        trials[name] = dict(decoded=decoded,commands_ms=sent,operations=actions,clock=clock,
                            issues=problems,matched=trace['matched'],unresolved=trace['unresolved'],
                            gaps=trace['gaps'],fixes=trace['fixes'],
                            **{k:fit[k] for k in ('timer_segments','timer_gps','over_5s','lap_check',
                                                  'recording_seconds','finish','distance_m')})
    for key,trace in traces.items():
        pause,field = key.split('-')
        other_field = pause+('-map' if field=='control' else '-control')
        other_pause = ('two-' if pause=='one' else 'one-')+field
        trials[key]['compare_field'] = classify(trace,traces[other_field])
        trials[key]['compare_pause'] = classify(trace,traces[other_pause])
    return dict(input_sha256=BEND_SHA,trials=trials,common_spans=common_spans(traces))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--html', type=Path)
    args = parser.parse_args()
    if args.html and args.html.suffix.lower()!='.html':
        parser.error('请使用 .html 扩展名')
    data = review(args.folder)
    print(json.dumps(data,indent=2,ensure_ascii=False))
    if args.html:
        rows = [(label,data['trials'][key]) for key,label in GROUPS.items()]
        args.html.write_text(render(rows,'模拟器对照 · 合成移动 · 未做真机验证'),encoding='utf-8')
    if any(r['issues'] or r['gaps'] for r in data['trials'].values()):
        parser.exit(1,'存在告警或超过 5 秒的间隔，详见报告。\n')
