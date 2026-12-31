"""香港样本按 50 公里用时 10 小时的速度回放。核对暂停、恢复和手动圈。"""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from bundle import digest
from tools.activity_fit import distance_m, inspect
from tools.fit_crosscheck import check
from tools.outdoor import compare_actions
from tools.pause_trials import SAMPLE, START
from tools.replay_gaps import classify, playback, report

# 输入保持 1 Hz。第一段暂停期间站定，第二段仍沿原路线移动。
SCHEDULE = [('manual', 29), ('pause', 36), ('resume', 48), ('manual', 55),
            ('manual', 88), ('pause', 94), ('resume', 106), ('manual', 114), ('stop', 152)]


def generate(source, target):
    if digest(source) != SAMPLE:
        raise ValueError('需要固定香港路线')
    points = ET.parse(source).findall('.//{*}trkpt')
    coords = np.array([(float(p.get('lat')), float(p.get('lon')), float(p.findtext('{*}ele')))
                       for p in points])
    along = np.r_[0, np.cumsum([distance_m(a[:2], b[:2]) for a, b in zip(coords, coords[1:])])]
    ticks = np.arange(161)
    steps = START + (ticks - np.clip(ticks-33, 0, 18)) * (50000/36000)
    locations = np.array([np.interp(steps, along, col) for col in coords.T]).T
    root = ET.Element('gpx', version='1.1', creator='FR255Pro synthetic',
                      xmlns='http://www.topografix.com/GPX/1/1')
    segment = ET.SubElement(ET.SubElement(root, 'trk'), 'trkseg')
    epoch = datetime(2025, 1, 1, tzinfo=timezone.utc)
    for i, (lat, lon, ele) in enumerate(locations):
        pt = ET.SubElement(segment, 'trkpt', lat=f'{lat:.8f}', lon=f'{lon:.8f}')
        ET.SubElement(pt, 'ele').text = f'{ele:.2f}'
        ET.SubElement(pt, 'time').text = (epoch+timedelta(seconds=i)).isoformat().replace('+00:00', 'Z')
    target.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(target, encoding='utf-8', xml_declaration=True)
    return digest(target)


SLOW_SHA = 'a22f7b6675ab5e4d87854b28e4a42cc19f02ab9154e941d167781b48fe112d5e'
KEYS = ('lap1', 'pause1', 'resume1', 'lap2', 'lap3', 'pause2', 'resume2', 'lap4', 'stop')


def commands(raw, *, names=KEYS, schedule=SCHEDULE):
    """主机发出操作的时刻，不把指令当成设备已完成的事件。"""
    keys = ('start', 'play', *names, 'save')
    if set(raw) != set(keys) or any(type(raw[k]) is not int for k in keys):
        raise ValueError('需提供全部操作相对于同一时钟的毫秒数')
    if any(raw[a] >= raw[b] for a, b in zip(keys, keys[1:])):
        raise ValueError('操作顺序错误')
    times = [(raw[k]-raw['start'])/1000 for k in keys]
    if times[1] > 1 or times[-1]-times[-2] > 2:
        raise ValueError('回放启动或保存过迟')
    expected = []
    for (kind, wanted), actual in zip(schedule, times[2:-1], strict=True):
        if abs(wanted-actual) > 1:
            raise ValueError('主机操作与回放计划相差超过一秒')
        expected.append(dict(kind=kind, at_s=actual))
    return expected


def issues(fit, operations, trace):
    problems = list(fit['timeline']['issues'])
    if operations['missing'] or operations['extra']:
        problems.append('FIT 操作与发出的指令不一致')
    if abs(fit['elapsed_s']-152) > 2:
        problems.append('总时长与 152 秒计划相差超过 2 秒')
    if abs(fit['timer_s']-128) > 2:
        problems.append('净计时与 128 秒计划相差超过 2 秒')
    if any(row['window'] is None for row in fit['event_samples']):
        problems.append('有操作无法唯一对应计时段')
    checks = fit['lap_check']
    if (checks['observed'] != 5 or
            not all(checks[k] for k in ('count_ok', 'ordered', 'timer_s_ok', 'distance_m_ok'))):
        problems.append('分圈数量、顺序或合计不符')
    if any(not row['candidates'] for row in trace['unresolved']):
        problems.append('有位置在时间和距离范围内找不到输入候选点')
    return problems


def common_spans(traces):
    """用各组都只出现一次的相邻公共点，查找包含长间隔的路段。仅限短回放。"""
    from collections import Counter

    indexes = {}
    for name, trace in traces.items():
        counts = Counter(i for _, i in trace['fixes'])
        indexes[name] = {i: n for n, (_, i) in enumerate(trace['fixes'])
                         if i is not None and counts[i] == 1}
    if len(indexes)<2:
        raise ValueError('公共点对照至少需要两组回放')
    anchors = sorted(set.intersection(*(set(index) for index in indexes.values())))
    result = []
    for a, b in zip(anchors, anchors[1:]):
        row = dict(indices=[a, b])
        for name, trace in traces.items():
            i, j = indexes[name][a], indexes[name][b]
            segment = trace['fixes'][i:j+1]
            if i >= j or not any(lo <= segment[0][0] and segment[-1][0] <= hi
                                 for lo, hi in trace['windows']):
                break
            if any(k is None for _, k in segment) or any(
                    x[1] >= y[1] or x[0] >= y[0] for x, y in zip(segment, segment[1:])):
                break
            row[name] = dict(inside=[k for _, k in segment[1:-1]],
                             intervals_s=[round(y[0]-x[0], 3) for x, y in zip(segment, segment[1:])])
        else:
            if any(max(row[name]['intervals_s']) > 5 for name in traces):
                result.append(row)
    return result


def timing(expected, decoded, fit):
    """分别保留计划、发出指令、整秒事件和 FIT 毫秒级摘要的差异。"""
    host = [r['at_s'] for r in expected]
    sent = [round(host[2]-host[1], 3), round(host[6]-host[5], 3)]
    actions = decoded['actions']
    pauses = [round(b-a, 3) for a, b in zip(actions['pause'], actions['resume'], strict=True)]
    return dict(sent_pause_s=sent, sent_timer_s=round(host[-1]-sum(sent), 3),
                event_pause_s=pauses, event_timer_s=fit['timer_window_s'],
                summary_pause_s=round(fit['elapsed_s']-fit['timer_s'], 3),
                summary_minus_plan_s=round(fit['timer_s']-128, 3))


def review(folder):
    gpx = folder/'slow.gpx'
    if digest(gpx) != SLOW_SHA:
        raise ValueError('请使用固定的 5 公里每小时回放')
    fields = ('map', 'control')
    files = {name: folder/f'slow-{name}.fit' for name in fields}
    if digest(files['map']) == digest(files['control']):
        raise ValueError('地图和纯计时不能使用同一份 FIT')
    track = playback(gpx)
    trials = {}
    traces = {}
    for name, path in files.items():
        raw = json.loads((folder/f'{name}.json').read_text())
        expected = commands(raw)
        decoded = check(path)
        fit = inspect(path, replay=gpx)
        ops = compare_actions(expected, fit['timeline']['actions'])
        trace = report(path, track, timeline=True, explain=True)
        traces[name] = trace
        trials[name] = dict(decoded=decoded, commands_ms=raw, operations=ops,
                            timing=timing(expected, decoded, fit), finish=fit['finish'],
                            issues=issues(fit, ops, trace), matched=trace['matched'],
                            unmatched=trace['unresolved'], samples=fit['event_samples'],
                            gaps=trace['gaps'], fixes=trace['fixes'],
                            **{k: fit[k] for k in ('elapsed_s', 'timer_s', 'distance_m', 'timer_gps',
                                                 'lap_check', 'recording_seconds', 'gap_context', 'replay')})
    for a, b in (fields, fields[::-1]):
        trials[a]['comparison'] = classify(traces[a], traces[b])
    return dict(input_sha256=SLOW_SHA, route_sha256=SAMPLE, trials=trials,
                common_spans=common_spans(traces))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--generate', action='store_true', help='由香港路线生成 slow.gpx')
    args = parser.parse_args()
    if args.generate:
        if generate(Path('build/hk/route.gpx'), args.folder/'slow.gpx') != SLOW_SHA:
            parser.error('输入轨迹与存档不一致')
    else:
        data = review(args.folder)
        print(json.dumps(data, indent=2, ensure_ascii=False))
        if any(r['issues'] or r['gaps'] for r in data['trials'].values()):
            parser.exit(1, '存在未通过项或超过 5 秒的定位间隔，请复核两组记录。\n')
