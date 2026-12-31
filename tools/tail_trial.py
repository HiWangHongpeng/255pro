"""固定原厂停止时间，仅改变 GPX 在接近终点时是否仍有输入。"""
import argparse
import json
from pathlib import Path

from tools.ahead_trial import trajectory

LENGTHS = {'ended': 72, 'continuous': 92}


def inputs(source):
    return {name: trajectory(source, count) for name, count in LENGTHS.items()}


def tail(matches, stop, resume, points):
    """按位置匹配，不将输入点序当成 FIT 时间。只比较两个时间轴的末段。"""
    fixes = []
    for at, ids in matches:
        if len(ids) != 1 or not 0 <= ids[0] < points:
            raise ValueError('定位无法唯一对应输入位置')
        i = ids[0]
        if not 0 <= at <= stop or (fixes and (at < fixes[-1][0] or i < fixes[-1][1])):
            raise ValueError('位置或时间顺序异常')
        fixes.append([at, i])
    if not fixes or fixes[-1][0] < resume:
        raise ValueError('恢复后未记录有效位置')
    at, index = fixes[-1]
    return dict(fixes=fixes, last_s=at, last_index=index, until_stop_s=stop-at,
                after_index_71=[i for t, i in fixes if i > 71],
                index_gap_to_71=71-index if index <= 71 else None)


def analyze(folder, name, route, field):
    from tools.ahead_trial import read_schedule, screenshot

    base = folder/name
    ui = base.with_suffix('.ui')
    zero, actions, times = read_schedule(ui, 'field')
    reds = [row.split()[2:] for row in ui.read_text().splitlines() if row.startswith('sample ')]
    if len(reds) != len(times) or any(x not in (['0'], ['1']) for x in reds):
        raise ValueError('屏幕采样记录异常')
    flags = [r == ['1'] for r in reds]
    changes = [[times[i], v] for i, v in enumerate(flags) if i == 0 or v != flags[i-1]]
    if any(flags) != (field == 'map'):
        raise ValueError('屏幕定位指示与字段种类不符')
    for i, expected in enumerate(flags[::4]):
        if (screenshot(folder, name, i).getpixel((130, 130)) == (255, 0, 0)) != expected:
            raise ValueError('屏幕与采样记录不一致')

    data = activity(base.with_suffix('.fit'), route)
    events = data['fit']['crosscheck']['actions']
    errors = {k: events[key][0] - (actions[k]-actions['start'])/1000
              for k, key in [('lap','manual'),('pause','pause'),('resume','resume'),('stop','stop')]}
    if any(abs(t)>2 for t in errors.values()):
        raise ValueError('计时事件与指令相差超过 2 秒')
    return zero, dict(commands_ms=actions, red_changes_ms=changes,
                      max_sample_gap_ms=max(b-a for a,b in zip(times,times[1:])), **data)


def activity(path, route):
    from tools.activity_fit import inspect
    from tools.finish_trial import finish_points
    from tools.stationary import recording

    fit = recording(path, route, include_gaps=True)
    checked = fit['crosscheck']
    events = checked['actions']
    if (checked['issues'] or checked['laps'] != 2 or checked['pauses'] != 1 or
            any(len(events[k]) != 1 for k in ('manual', 'pause', 'resume', 'stop'))):
        raise ValueError('分圈或暂停恢复事件不完整')
    summary = inspect(path)
    end = tail(fit.pop('matches'), events['stop'][0], events['resume'][0], len(route))
    indices = finish_points(path, route)
    if (end['last_index'] != indices['record'] or
            end['until_stop_s'] != summary['timer_segments'][-1]['last_delay_s']):
        raise ValueError('末条位置或时间不一致')
    return dict(fit=fit, tail=end, indices=indices, finish=summary['finish'],
                lap_positions=summary['lap_positions'], lap_check=summary['lap_check'],
                gap_context=summary['gap_context'], timer_segments=summary['timer_segments'])


def review(folder, tracks, screens=None, prior=None):
    import re
    from bundle import digest
    from tools.field_memory import measure
    from tools.paired_fields import FIELDS
    from tools.replay_gaps import playback

    hashes, programs, runs, clocks, seen = {}, {}, {}, [], set()
    for mode, expected in tracks.items():
        track = folder/f'{mode}.gpx'
        if track.read_bytes() != expected:
            raise ValueError('回放轨迹与计划不符')
        hashes[mode] = digest(track)
        route = playback(track)
        for field in FIELDS:
            name = f'{mode}-{field}'
            files = (folder/f'{name}.sha256').read_text().splitlines()
            if (len(files) != 2 or not re.fullmatch(r'[0-9a-f]{64}  /tmp/f\.prg', files[0])
                    or files[1] != hashes[mode]+'  /tmp/a.gpx'):
                raise ValueError('容器输入校验失败')
            program = files[0][:64]
            if programs.setdefault(field, program) != program or len(set(programs.values())) != len(programs):
                raise ValueError('字段程序不一致或对照程序重复')
            zero, row = analyze(folder, name, route, field)
            key = row['fit']['crosscheck']['sha256']
            if key in seen:
                raise ValueError('不同组共用了同一份 FIT')
            seen.add(key)
            runs[name] = row
            clocks.append(zero)
    skew = max(clocks)-min(clocks)
    if skew > 250:
        raise ValueError('四组开始回放相差超过 250 毫秒')
    memory = measure(folder, runs, 84, screens)
    data = dict(programs=programs, inputs=hashes, play_skew_ms=skew, runs=runs, memory=memory)
    if prior is not None:
        ref = json.loads(Path('docs/measurements/ahead/report.json').read_text())
        if (hashes['ended'] != ref['gpx'] or programs['map'] != ref['programs']['field.prg']['sha256']
                or digest(prior) != ref['fit']['crosscheck']['sha256'] or digest(prior) in seen):
            raise ValueError('上轮 FIT、地图程序或 GPX 不匹配')
        data['prior'] = activity(prior, playback(folder/'ended.gpx'))
    return data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--source', type=Path, default=Path('build/hk/route.gpx'))
    parser.add_argument('--generate', action='store_true')
    parser.add_argument('--screens', type=Path)
    parser.add_argument('--prior', type=Path, help='上轮方向箭头正式回放的 field.fit')
    parser.add_argument('--html', type=Path)
    args = parser.parse_args()
    tracks = inputs(args.source)
    if args.generate:
        for name, data in tracks.items():
            (args.folder/f'{name}.gpx').write_bytes(data)
    else:
        report = review(args.folder, tracks, args.screens, args.prior)
        if args.html:
            from tools.tail_report import render
            if args.html.suffix.lower() != '.html':
                parser.error('请将复核页存为 .html 文件')
            args.html.write_text(render(report), encoding='utf-8')
        print(json.dumps(report, indent=2, ensure_ascii=False))
