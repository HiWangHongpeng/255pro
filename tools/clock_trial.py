"""保持暂停总时长，交替改变暂停次数和分圈设置，对照两组模拟器 FIT。"""
import argparse
import json
from pathlib import Path

from bundle import digest
from tools.activity_fit import inspect
from tools.boundary_trial import commands
from tools.finish_trial import finish_points
from tools.fit_crosscheck import check
from tools.offset_trial import BEND_SHA
from tools.outdoor import compare_clocks
from tools.replay_gaps import playback, report

# 暂停区间、手动圈。首次启动为零，所有轮次均于第 50 秒停止。
CASES = {'zero': ((), True), 'one': (((9, 21),), True),
         'two': (((9, 15), (31, 37)), True), 'single': (((9, 15), (31, 37)), False)}


def schedule(case, raw):
    pauses, manual = CASES[case]
    plan = [('stop', 'stop', 50)]
    if manual:
        plan.append(('lap', 'manual', 25))
    for n, (a, b) in enumerate(pauses, 1):
        plan.extend([(f'pause{n}', 'pause', a), (f'resume{n}', 'resume', b)])
    plan.sort(key=lambda item: item[2])
    expected = commands(raw, names=[key for key, _, _ in plan],
                        schedule=[(kind, t) for _, kind, t in plan])
    return expected, 50-sum(b-a for a, b in pauses)


def examine(case, raw, path, track):
    expected, planned = schedule(case, raw)
    decoded = check(path)
    fit = inspect(path)
    operations, clock = compare_clocks(expected, fit)
    trace = report(path, track, timeline=True, explain=True)
    clock['planned_timer_s'] = planned
    clock['summary_minus_plan_s'] = round(fit['timer_s']-planned, 3)
    problems = decoded['issues'] + fit['duration_sources']['issues']
    if operations['missing'] or operations['extra']:
        problems.append('计时事件或手动圈未逐一配对')
    if abs(clock['summary_minus_plan_s']) > 2:
        problems.append('净计时与计划相差超过 2 秒')
    if clock['outside_tolerance']:
        problems.append('活动摘要与操作表时长差超过 2 秒')
    laps = fit['lap_check']
    if (laps['observed'] != 1+int(CASES[case][1]) or
            not all(laps[k] for k in ('count_ok', 'ordered', 'timer_s_ok', 'distance_m_ok'))):
        problems.append('分圈数量、顺序或合计不符')
    if trace['matched'] != trace['timer_gps']:
        problems.append('部分定位与输入不能唯一配对')
    if trace['gaps']:
        problems.append('计时期间有超过 5 秒的定位间隔')
    distance = fit['finish']['lap_to_session_m']
    if distance is None or distance > 30:
        problems.append('末圈与活动摘要终点缺失或相距超过 30 米')
    return dict(commands_ms=raw, decoded=decoded, operations=operations, clock=clock,
                issues=problems, lap_check=laps, finish=fit['finish'],
                duration_sources=fit['duration_sources'],
                indices=finish_points(path, track), edges=fit['gap_context']['edges'],
                matched=trace['matched'], timer_gps=trace['timer_gps'],
                unresolved=trace['unresolved'], gaps=trace['gaps'])


def review(folder):
    gpx = folder/'bend.gpx'
    if digest(gpx) != BEND_SHA:
        raise ValueError('请使用固定的错开折返 GPX')
    track = playback(gpx)
    seen, trials = set(), {}
    for case in CASES:
        trials[case] = {}
        for field in ('map', 'control'):
            name = f'{case}-{field}'
            path = folder/(name+'.fit')
            key = digest(path)
            if key in seen:
                raise ValueError('不同试验不能共用 FIT')
            seen.add(key)
            raw = json.loads((folder/(name+'.json')).read_text())
            trials[case][field] = examine(case, raw, path, track)
    return dict(input_sha256=BEND_SHA, trials=trials)


def history(folder):
    """复核四批历史 FIT。只有后两批附有毫秒操作时间表。"""
    from tools.hold_trial import KEYS, SCHEDULE
    from tools.coexist_trial import SCENARIOS
    from tools.finish_trial import PLAN

    pairs = [f'coexist29/{name}' for name in SCENARIOS]
    pairs += [f'finish30/{name}' for name in (*PLAN, 'cold/b', 'cold/c', 'cold/d')]
    pairs.append('boundary34/slow')
    paths = [f'{name}-{field}.fit' for name in pairs for field in ('map','control')]
    paths.extend(['hold35/old.fit', 'hold35/new.fit'])
    result = {}
    for name in sorted(paths):
        path = folder/name
        decoded = check(path)
        if decoded['sha256'] in result:
            raise ValueError('历史样本不能复用同一份 FIT')
        fit = inspect(path)
        row = dict(trial=name, durations=fit['duration_sources'], issues=decoded['issues'])
        if name.startswith(('boundary34/', 'hold35/')):
            log = path.with_name(path.stem.removeprefix('slow-')+'.json')
            raw = json.loads(log.read_text())
            expected = (commands(raw) if name.startswith('boundary34/') else
                        commands(raw, names=KEYS, schedule=SCHEDULE))
            row['comparison'] = compare_clocks(expected, fit)[1]
        result[decoded['sha256']] = row
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--history', action='store_true', help='复核历史数据目录下的 26 份 FIT')
    args = parser.parse_args()
    if args.history:
        rows = history(args.folder)
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        if any(r['issues'] or r['durations']['issues'] or
               r.get('comparison', {}).get('outside_tolerance') for r in rows.values()):
            parser.exit(1, '历史活动有待复核项。\n')
        parser.exit()
    results = review(args.folder)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    if any(row['issues'] for pair in results['trials'].values() for row in pair.values()):
        parser.exit(1, '存在计时、分圈或定位待复核项，详见各组 issues。\n')
