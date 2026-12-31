"""暂停横跨偏航和返回阈值时，核对新旧普通字段的原厂 FIT。"""
import argparse
import json
from pathlib import Path

from bundle import digest
from tools.activity_fit import inspect
from tools.boundary_trial import commands
from tools.fit_crosscheck import check
from tools.offset_trial import BEND_SHA
from tools.outdoor import compare_actions
from tools.replay_gaps import classify, playback, report

KEYS = ('pause1', 'resume1', 'lap', 'pause2', 'resume2', 'stop')
SCHEDULE = (('pause', 15), ('resume', 36), ('manual', 65),
            ('pause', 92), ('resume', 103), ('stop', 122.5))


def verify_timing(raw, fit):
    expected = commands(raw, names=KEYS, schedule=SCHEDULE)
    events = compare_actions(expected, fit['timeline']['actions'])
    checks = fit['lap_check']
    problems = list(fit['timeline']['issues'])
    if events['missing'] or events['extra']:
        problems.append('原厂计时事件或手动圈偏离操作记录')
    if (checks['observed'] != 2 or
            not all(checks[k] for k in ('count_ok', 'ordered', 'timer_s_ok', 'distance_m_ok'))):
        problems.append('分圈数量、顺序或合计异常')
    if abs(fit['elapsed_s']-122.5) > 2:
        problems.append('经过时长与计划相差超过 2 秒')
    if abs(fit['timer_s']-90.5) > 2:
        problems.append('净计时与计划相差超过 2 秒')
    return events, problems


def review(folder):
    path = folder/'bend.gpx'
    if digest(path) != BEND_SHA:
        raise ValueError('请使用香港错开折返回放')
    track = playback(path)
    names = ('old', 'new')
    if digest(folder/'old.fit') == digest(folder/'new.fit'):
        raise ValueError('两个版本不能复用同一份 FIT')
    traces, trials = {}, {}
    for name in names:
        raw = json.loads((folder/f'{name}.json').read_text())
        activity = folder/f'{name}.fit'
        decoded = check(activity)
        fit = inspect(activity)
        events, problems = verify_timing(raw, fit)
        trace = report(activity, track, timeline=True, explain=True)
        traces[name] = trace
        if trace['matched'] < .95*trace['timer_gps']:
            problems.append('FIT 位置与输入唯一匹配不足 95%')
        trials[name] = dict(commands_ms=raw, decoded=decoded, operations=events,
                            issues=problems, matched=trace['matched'], unresolved=trace['unresolved'],
                            gaps=trace['gaps'], fixes=trace['fixes'],
                            **{k: fit[k] for k in ('elapsed_s', 'timer_s', 'distance_m',
                                                 'timer_gps', 'lap_check', 'finish', 'event_samples')})
    for name, other in (names, names[::-1]):
        trials[name]['comparison'] = classify(traces[name], traces[other])
    return dict(input_sha256=BEND_SHA, trials=trials)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    data = review(args.folder)
    print(json.dumps(data, indent=2, ensure_ascii=False))
    if any(t['issues'] or t['gaps'] for t in data['trials'].values()):
        parser.exit(1, '存在检查失败或超过 5 秒的定位间隔，详见报告。\n')
