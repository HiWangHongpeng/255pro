"""配对比较两种字段在相同位置停留不同时长时的原厂 FIT 记录。"""
import argparse
from collections import Counter
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from tools.paired_fields import paired_replay

SCENARIOS = {'still': (15, 15), 'moving': (0, 0), 'short': (5, 25), 'long': (25, 5)}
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


def review(folder, scenarios=SCENARIOS):
    inputs = {name: trajectory(SCENARIOS[name]) for name in scenarios}
    report = paired_replay(folder, inputs, 84)
    for name, runs in report['runs'].items():
        for row in runs.values():
            row.update(passages(row.pop('matches'), SCENARIOS[name]))
        report['pairs'][name]['comparisons'] = compare(runs['map'], runs['control'])
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--generate', action='store_true')
    args = parser.parse_args()
    if args.generate:
        generate(args.folder)
    else:
        print(json.dumps(review(args.folder), ensure_ascii=False, indent=2))
