"""在同一路线构造持续移动及两次原地停留的 1 Hz 对照，不暂停运动计时。"""
import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from bundle import digest
from maps import tracks
from tools.activity_fit import distance_m, inspect, read_activity, timed_records
from tools.fit_crosscheck import check
from tools.replay_gaps import playback
from tools.nav_trials import geometry

STOPS = ((12, 27), (39, 54))
N = 72


def generate(source, folder):
    segments = list(tracks(source))
    if len(segments) != 1:
        raise ValueError('需要一条单段路线')
    route = np.asarray(segments[0])
    distance = np.r_[0., np.cumsum(np.linalg.norm(np.diff(geometry(route), axis=0), axis=1))]
    if distance[-1] < 300 + 2*(N-1):
        raise ValueError('路线长度不足')
    folder.mkdir(parents=True, exist_ok=True)
    for name, stops in [('moving', ()), ('still', STOPS)]:
        root = ET.Element('gpx', version='1.1', creator='FR255 Pro synthetic',
                          xmlns='http://www.topografix.com/GPX/1/1')
        segment = ET.SubElement(ET.SubElement(root, 'trk'), 'trkseg')
        meters = 300
        for i in range(N):
            if i and not any(a <= i < b for a, b in stops):
                meters += 2
            lon, lat = [np.interp(meters, distance, axis) for axis in route.T]
            point = ET.SubElement(segment, 'trkpt', lat=f'{lat:.10f}', lon=f'{lon:.10f}')
            ET.SubElement(point, 'ele').text = '100'
            stamp = datetime(2025, 1, 1) + timedelta(seconds=i)
            ET.SubElement(point, 'time').text = stamp.strftime('%Y-%m-%dT%H:%M:%SZ')
        ET.ElementTree(root).write(folder/f'{name}.gpx', encoding='utf-8', xml_declaration=True)


def screen(lines, field, *, control=False, seconds=84):
    commands, samples = {}, []
    for line in lines:
        key, stamp, *values = line.split()
        if key == 'sample' and values in (['0'], ['1']):
            samples.append((int(stamp), int(values[0])))
        elif values or key in commands:
            raise ValueError('屏幕记录格式异常')
        else:
            commands[key] = int(stamp)
    if list(commands) != (['start', 'play', 'stop', 'save'] if field else ['play']):
        raise ValueError('播放操作不完整')
    zero = commands['play']
    if field and not (commands['start'] < zero < commands['stop'] < commands['save']):
        raise ValueError('原厂计时操作顺序异常')
    if (len(samples) != 4*seconds or samples[0][0] < zero or samples[-1][0]-zero < (seconds-1)*1000
            or any(b[0] < a[0] for a, b in zip(samples, samples[1:]))):
        raise ValueError(f'需要完整的 {seconds} 秒屏幕采样')
    if control:
        if not field or any(red for _, red in samples):
            raise ValueError('纯计时组意外出现定位红点或未开启计时')
    elif not any(red for _, red in samples) or samples[-1][1]:
        raise ValueError('缺少屏幕定位红点或输入结束后红点仍未消失')
    changes = []
    for ms, red in samples:
        if not changes or changes[-1][1] != red:
            changes.append([ms-zero, red])
    return zero, changes, max(b[0]-a[0] for a, b in zip(samples, samples[1:]))


def trace(lines, zero):
    # 主机收到日志的时间用于和画面粗略对齐。超时使用设备计时器直接相减。
    fixes, expired, snapshots, draws = [], [], [], []
    last_valid = None
    for line in lines:
        host, _, entry = line.strip().partition(' ')
        kind, *values = entry.split(',')
        if kind not in ('FIX49', 'EXP49', 'PEEK49', 'DRAW49'):
            continue
        at = int(host)-zero
        if not 0 <= at < 84000:
            continue
        tick, *args = [None if v == 'null' else int(v) for v in values]
        if kind == 'FIX49':
            quality, present, same, accepted = args
            if (quality not in (None, 0, 1, 2, 3, 4) or present not in (0, 1)
                    or same not in (0, 1) or same > present
                    or accepted != int(present and quality not in (0, 1))):
                raise ValueError('定位质量或接收结果异常')
            last_valid = tick if accepted else None
            fixes.append([at, quality, present, same, accepted])
        elif kind == 'EXP49':
            age, = args
            if last_valid is None or age != tick-last_valid or age < 5000:
                raise ValueError('过期事件没有对应的有效回调或过早触发')
            expired.append([at, age])
            last_valid = None
        elif kind == 'PEEK49':
            quality, present, delta = args
            snapshots.append([at, quality, present, delta])
        else:
            valid, = args
            draws.append([at, valid])
    if not any(row[-1] for row in fixes) or not any(row[-1] for row in draws):
        raise ValueError('未观察到有效定位和绘制')
    return dict(accepted=sum(row[-1] for row in fixes),
                repeated=sum(row[-1] and row[-2] for row in fixes),
                expiry_ms=expired, fixes=fixes, snapshots=snapshots, draws=draws)


def recording(path, route, *, include_gaps=False):
    cross = check(path)
    result = inspect(path)
    _, messages, _, windows = read_activity(path)
    records = (m for m in messages if m.name == 'record')
    matches = []
    for row in timed_records(records, windows):
        if row.position_lat is not None and row.position_long is not None:
            point = (row.position_lat, row.position_long)
            # 空间匹配保留所有候选。重复记录无法说明最后一次接收 GPS 的时间。
            matches.append([(row.timestamp-windows[0][0])/1000,
                            [i for i, p in enumerate(route) if distance_m(p, point) <= 1]])
    extra = dict(position_gaps=result['position_gaps']) if include_gaps else {}
    return dict(crosscheck=cross, matches=matches, **extra, **{k: result[k] for k in
                ('crc', 'timer_s', 'timer_gps', 'max_gap_s', 'over_5s', 'distance_m')})


def review(folder, ordinary=False):
    groups = {}
    comparison = 'positions' if (folder/'positions.gpx').exists() else 'moving'
    names = ('runapp', 'runfield') if ordinary else ('app', 'field', 'runapp', 'runfield')
    for name in names:
        field = name.endswith('field')
        input_name = comparison if not ordinary and name.startswith('run') else 'still'
        gpx = folder/f'{input_name}.gpx'
        zero, changes, gap = screen((folder/f'{name}.ui').read_text().splitlines(), field)
        if ordinary:
            prg_hash, track_hash = [line.split()[0] for line in
                                    (folder/f'{name}.sha256').read_text().splitlines()]
            if track_hash != digest(gpx):
                raise ValueError('模拟器中的路线与目标不符')
            data = dict(program=prg_hash)
        else:
            data = trace((folder/f'{name}.log').read_text().splitlines(), zero)
            if bool(data['snapshots']) != (comparison == 'positions' and not field):
                raise ValueError('按需查询日志与诊断程序不符')
        if field:
            data['fit'] = recording(folder/f'{name}.fit', playback(gpx))
        groups[name] = dict(track=input_name, gpx=digest(gpx), red_ms=changes, sample_gap_ms=gap, **data)
    return groups


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--generate', type=Path)
    parser.add_argument('--ordinary', action='store_true')
    options = parser.parse_args()
    if options.generate:
        generate(options.generate, options.folder)
    else:
        print(json.dumps(review(options.folder, options.ordinary), ensure_ascii=False))
