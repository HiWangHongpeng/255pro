"""核对同一轨迹 的两个断网实例所用程序、回放时刻、屏幕采样和独立保存的 FIT。"""
import re

from bundle import digest
from tools.replay_gaps import playback
from tools.stationary import recording, screen

FIELDS = ('map', 'control')


def observations(path, field, seconds):
    lines = path.read_text().splitlines()
    zero, changes, gap = screen(lines, True, control=field == 'control', seconds=seconds)
    actions = {k: int(t)-zero for k, t, *_ in map(str.split, lines) if k != 'sample'}
    if (abs(actions['start']+400) > 250 or abs(actions['stop']-1000*seconds) > 250 or
            abs(actions['save']-actions['stop']-400) > 250):
        raise ValueError('计时操作偏离计划超过 250 毫秒')
    return zero, dict(actions_ms=actions, red_ms=changes, max_sample_gap_ms=gap)


def paired_replay(folder, inputs_by_name, seconds, *, fit_route=None):
    ext = "fit" if fit_route is not None else "gpx"
    runs, pairs, seen, programs, inputs = {}, {}, set(), {}, {}
    for name, expected in inputs_by_name.items():
        source = folder/f'{name}.{ext}'
        if source.read_bytes() != expected:
            raise ValueError('回放轨迹与实验计划不符')
        inputs[name] = digest(source)
        route = playback(source) if fit_route is None else fit_route
        runs[name] = {}
        clocks = []
        for field in FIELDS:
            base = folder/f'{name}-{field}'
            hashes = base.with_suffix('.sha256').read_text().splitlines()
            if (len(hashes) != 2 or hashes[1] != inputs[name]+f'  /tmp/a.{ext}' or
                    not re.fullmatch(r'[0-9a-f]{64}  /tmp/f\.prg', hashes[0])):
                raise ValueError(f'{base.name} 模拟器输入校验不符')
            prg = hashes[0][:64]
            if programs.setdefault(field, prg) != prg or len(set(programs.values())) != len(programs):
                raise ValueError('两组必须使用不同程序，同组各轮保持不变')
            zero, ui = observations(base.with_suffix('.ui'), field, seconds)
            clocks.append(zero)
            fit = recording(base.with_suffix('.fit'), route, include_gaps=True)
            cross = fit['crosscheck']
            if (cross['issues'] or cross['pauses'] or cross['timer_events'] != 2 or
                    cross['laps'] != 1 or abs(fit['timer_s'] - (seconds+0.4)) > 1):
                raise ValueError('计时、分圈或保存时长与试验不符')
            if cross['sha256'] in seen:
                raise ValueError('不同组出现相同 FIT，需核查来源')
            seen.add(cross['sha256'])
            matches = fit.pop('matches')
            first, last = matches[0], matches[-1]
            stop, = cross['actions']['stop']
            boundary = [first[0], stop-last[0]]
            all_gaps = [*boundary, *(b[0]-a[0] for a, b in zip(matches, matches[1:]))]
            if (sum(g > 5 for g in all_gaps) != fit['over_5s'] or
                    sorted(g for g in all_gaps if g > 5) !=
                    sorted(row['timer_s'] for row in fit['position_gaps'])):
                raise ValueError('逐条统计与 FIT 时间窗统计不一致')
            runs[name][field] = dict(ui=ui, fit=fit, boundary_s=boundary, matches=matches)
        if abs(clocks[0]-clocks[1]) > 250:
            raise ValueError('两组开始回放相差超过 250 毫秒')
        pairs[name] = dict(play_skew_ms=abs(clocks[0]-clocks[1]))
    return dict(programs=programs, inputs=inputs, pairs=pairs, runs=runs)
