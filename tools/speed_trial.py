"""在同一段南北直线上按相反顺序切换速度，对照 FIT 记录时间和空间间隔。"""
import argparse
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
import statistics
from collections import Counter
import xml.etree.ElementTree as ET

from tools.field_memory import measure
from tools.paired_fields import FIELDS, paired_replay

ORDERS = {'accelerate': (1.5, 4.5), 'decelerate': (4.5, 1.5)}
PHASE = 75
STOP = 160
TRIM = 5


def trajectory(order):
    """以香港样本路线上一点为中心，海拔恒定。两种输入首尾及时间戳逐点对齐。"""
    root = ET.Element('gpx', version='1.1', creator='FR255 Pro synthetic',
                      xmlns='http://www.topografix.com/GPX/1/1')
    segment = ET.SubElement(ET.SubElement(root, 'trk'), 'trkseg')
    slow_or_fast, other = ORDERS[order]
    for t in range(2*PHASE+1):
        offset = min(t, PHASE)*slow_or_fast + max(t-PHASE, 0)*other - 225
        lat = 22.39449+math.degrees(offset/6371000)
        point = ET.SubElement(segment, 'trkpt', lat=f'{lat:.10f}', lon='114.3624300000')
        ET.SubElement(point, 'ele').text = '190'
        stamp = datetime(2025, 1, 1)+timedelta(seconds=t)
        ET.SubElement(point, 'time').text = stamp.strftime('%Y-%m-%dT%H:%M:%SZ')
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def generate(folder):
    for order in ORDERS:
        (folder/f'{order}.gpx').write_bytes(trajectory(order))


def distance_at(index, speeds):
    return min(index, PHASE)*speeds[0]+max(index-PHASE, 0)*speeds[1]


def intervals(matches, order):
    """先按 GPX 唯一位置配准，再分段。位置重复或无法判断的间隔不跨越拼接。"""
    speeds = ORDERS[order]
    fixes = []
    for time, ids in matches:
        if len(ids) != 1 or type(ids[0]) is not int or not 0 <= ids[0] <= 2*PHASE:
            raise ValueError('需要唯一的输入位置')
        i = ids[0]
        if fixes and (time < fixes[-1][0] or i < fixes[-1][1]):
            raise ValueError('位置或计时时间倒序')
        fixes.append([time, i])
    counts = Counter(time for time, _ in fixes)
    spans = []
    for (a, i), (b, j) in zip(fixes, fixes[1:]):
        # 匹配只用坐标。播放结束时模拟器可能用新的时间重复写入最后一处坐标。
        row = dict(at_s=[a, b], indices=[i, j], gap_s=b-a, input_s=j-i,
                   span_m=distance_at(j, speeds)-distance_at(i, speeds))
        if i == j:
            row['exclude'] = 'repeat'
        elif counts[a] > 1 or counts[b] > 1:
            row['exclude'] = 'same_second'
        else:
            for k, speed in enumerate(speeds):
                if k*PHASE+TRIM <= i < j <= (k+1)*PHASE-TRIM:
                    row['speed_mps'] = speed
                    break
            else:
                row['exclude'] = 'edge_or_switch'
        spans.append(row)
    return fixes, spans


def summary(spans):
    result = []
    for speed in (1.5, 4.5):
        selected = [row for row in spans if row.get('speed_mps') == speed]
        if not selected:
            raise ValueError(f'{speed} m/s 段没有可复核的相邻记录')
        seconds = [row['gap_s'] for row in selected]
        result.append(dict(speed_mps=speed, count=len(selected),
                           median_s=statistics.median(seconds),
                           median_input_s=statistics.median(r['input_s'] for r in selected),
                           median_m=statistics.median(r['span_m'] for r in selected),
                           min_s=min(seconds), max_s=max(seconds),
                           over_5s=sum(s > 5 for s in seconds)))
    return result


def review(folder, screens=None):
    report = paired_replay(folder, {name: trajectory(name) for name in ORDERS}, STOP)
    for order, runs in report['runs'].items():
        for row in runs.values():
            fixes, spans = intervals(row.pop('matches'), order)
            row.update(fixes=fixes, spans=spans, by_speed=summary(spans))
        report['pairs'][order]['matched_indices'] = sorted(
            set(i for _, i in runs['map']['fixes']) & set(i for _, i in runs['control']['fixes']))
    names = [f'{name}-{field}' for name in ORDERS for field in FIELDS]
    report['memory'] = measure(folder, names, STOP, screens)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--generate', action='store_true')
    parser.add_argument('--screens', type=Path, help='另存内存状态栏图及每次采样的相对时刻')
    args = parser.parse_args()
    if args.generate:
        generate(args.folder)
    else:
        print(json.dumps(review(args.folder, args.screens), ensure_ascii=False, indent=2))
