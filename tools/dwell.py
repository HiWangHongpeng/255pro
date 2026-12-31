"""配对比较两种字段在相同位置停留不同时长时的原厂 FIT 记录。"""
import argparse
from collections import Counter
import json
import re
from pathlib import Path
import xml.etree.ElementTree as ET

from bundle import digest
from tools.replay_gaps import playback
from tools.stationary import recording, screen

SCENARIOS = {'still': (15, 15), 'moving': (0, 0), 'short': (5, 25), 'long': (25, 5)}
FIELDS = ('map', 'control')
SOURCE = Path('docs/measurements/stationary/moving.gpx')


def point_numbers(durations):
    first, second = durations
    return [*range(12), *([11]*first), *range(12, 24), *([23]*second),
            *range(24, 72-first-second)]


def trajectory(durations):
    # 总时长、起点、两个停留位置、移动速度、海拔和时间序列固定。
    doc = ET.parse(SOURCE)
    points = doc.findall('.//{*}trkpt')
    coords = [p.attrib.copy() for p in points]
    for point, index in zip(points, point_numbers(durations), strict=True):
        point.attrib = coords[index].copy()
    # 保持与上一轮相同的 XML 属性顺序，便于逐字节比对。
    for elem in doc.iter():
        elem.tag = elem.tag.split('}')[-1]
    doc.getroot().set('xmlns', 'http://www.topografix.com/GPX/1/1')
    return ET.tostring(doc.getroot(), encoding='utf-8', xml_declaration=True)


def generate(folder):
    for label, durations in SCENARIOS.items():
        (folder/f'{label}.gpx').write_bytes(trajectory(durations))


def passages(matches, durations):
    """只合并由同一个原始点重复产生的坐标。保留 FIT 全部时间，不给重复点指定秒数。"""
    numbers = point_numbers(durations)
    fixes = []
    for time, indices in matches:
        if not indices or any(type(i) is not int or not 0 <= i < len(numbers) for i in indices):
            raise ValueError('FIT 位置无法对应到输入路线')
        steps = {numbers[i] for i in indices}
        if len(steps) != 1:
            raise ValueError('同一位置对应多个不同的移动点，不能确定经过顺序')
        step, = steps
        if fixes and (step < fixes[-1][1] or time < fixes[-1][0]):
            raise ValueError('移动点或 FIT 时间倒序')
        fixes.append([time, step])
    if len(fixes) < 2:
        raise ValueError('位置不足以分析移动间隔')
    gaps = []
    for (start, left), (end, right) in zip(fixes, fixes[1:]):
        gaps.append(dict(start_s=start, end_s=end, gap_s=end-start,
                         steps=[left, right], advance=right-left))

    counts = Counter(t for t, _ in fixes)
    crossings = []
    for anchor, duration in zip((11, 23), durations):
        hit = next((gap for gap in gaps if gap['steps'][0] <= anchor < gap['steps'][1]), None)
        # 若没有确切记录停留处和下一步，仅注明跨越范围。
        exact = (hit is not None and hit['steps'] == [anchor, anchor+1] and
                 counts[hit['start_s']] == counts[hit['end_s']] == 1)
        crossings.append(dict(anchor=anchor, hold_s=duration, exact=exact, interval=hit))
    return dict(crossings=crossings, fixes=fixes,
                max_advance=max(g['advance'] for g in gaps),
                long=[gap for gap in gaps if gap['gap_s'] > 5])


def compare(left, right):
    """比较相同移动点对的记录间隔，不用某个组的计时轴代替另一组。"""
    rows = []
    for a, b in zip(left['crossings'], right['crossings'], strict=True):
        if a['anchor'] != b['anchor'] or a['hold_s'] != b['hold_s']:
            raise ValueError('停留条件不一致')
        row = dict(anchor=a['anchor'], hold_s=a['hold_s'], comparable=False)
        if a['exact'] and b['exact']:
            m, c = a['interval']['gap_s'], b['interval']['gap_s']
            row.update(comparable=True, map_s=m, control_s=c, delta_s=m-c)
        rows.append(row)
    return rows


def observations(path, field):
    lines = path.read_text().splitlines()
    zero, changes, gap = screen(lines, True, control=field == 'control')
    actions = {k: int(t)-zero for k, t, *_ in map(str.split, lines) if k != 'sample'}
    if (abs(actions['start']+400) > 250 or abs(actions['stop']-84000) > 250 or
            abs(actions['save']-actions['stop']-400) > 250):
        raise ValueError('计时操作偏离计划超过 250 毫秒')
    return zero, dict(actions_ms=actions, red_ms=changes, max_sample_gap_ms=gap)


def review(folder, scenarios=SCENARIOS):
    runs, pairs, seen, programs, inputs = {}, {}, set(), {}, {}
    for name in scenarios:
        durations = SCENARIOS[name]
        gpx = folder/f'{name}.gpx'
        if gpx.read_bytes() != trajectory(durations):
            raise ValueError('回放轨迹与实验计划不符')
        inputs[name] = digest(gpx)
        route = playback(gpx)
        runs[name] = {}
        clocks = []
        for field in FIELDS:
            base = folder/f'{name}-{field}'
            hashes = base.with_suffix('.sha256').read_text().splitlines()
            if (len(hashes) != 2 or hashes[1] != inputs[name]+'  /tmp/a.gpx' or
                    not re.fullmatch(r'[0-9a-f]{64}  /tmp/f\.prg', hashes[0])):
                raise ValueError(f'{base.name} 模拟器输入校验不符')
            prg = hashes[0][:64]
            if programs.setdefault(field, prg) != prg or len(set(programs.values())) != len(programs):
                raise ValueError('两组必须使用不同程序，同组各轮保持不变')
            zero, ui = observations(base.with_suffix('.ui'), field)
            clocks.append(zero)
            fit = recording(base.with_suffix('.fit'), route, include_gaps=True)
            cross = fit['crosscheck']
            if (cross['issues'] or cross['pauses'] or cross['timer_events'] != 2 or
                    cross['laps'] != 1 or not 83.4 <= fit['timer_s'] <= 85.4):
                raise ValueError('计时、分圈或保存时长与试验不符')
            if cross['sha256'] in seen:
                raise ValueError('不同组出现相同 FIT，需核查来源')
            seen.add(cross['sha256'])
            spatial = passages(fit.pop('matches'), durations)
            first, last = spatial['fixes'][0], spatial['fixes'][-1]
            stop, = cross['actions']['stop']
            boundary = [first[0], stop-last[0]]
            all_gaps = [*boundary, *(row['gap_s'] for row in spatial['long'])]
            if (sum(g > 5 for g in all_gaps) != fit['over_5s'] or
                    sorted(g for g in all_gaps if g > 5) !=
                    sorted(row['timer_s'] for row in fit['position_gaps'])):
                raise ValueError('逐条统计与 FIT 时间窗统计不一致')
            runs[name][field] = dict(ui=ui, fit=fit, boundary_s=boundary, **spatial)
        if abs(clocks[0]-clocks[1]) > 250:
            raise ValueError('两组开始回放相差超过 250 毫秒')
        pairs[name] = dict(play_skew_ms=abs(clocks[0]-clocks[1]),
                           comparisons=compare(runs[name]['map'], runs[name]['control']))
    return dict(programs=programs, inputs=inputs, pairs=pairs, runs=runs)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--generate', action='store_true')
    args = parser.parse_args()
    if args.generate:
        generate(args.folder)
    else:
        print(json.dumps(review(args.folder), ensure_ascii=False, indent=2))
