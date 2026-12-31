"""核对普通字段暂停页的人工抄录。只要有一个读数超限就告警，不推算瞬时峰值。"""
import argparse
import csv
import json
import math
from pathlib import Path
import re

from tools.activity_fit import inspect

LIMIT = 205*1024
COLUMNS = ['at_s','used_bytes','samples']


def analyze(rows, segments):
    """时间从首次启动计时起算，暂停期间继续走。只认 FIT 里有恢复事件的暂停。"""
    pauses = [(a['end_s'], b['start_s']) for a,b in zip(segments,segments[1:])]
    readings, issues = [], []
    previous = None
    for n, row in enumerate(rows, 2):
        if set(row) != set(COLUMNS) or any(row[k] is None for k in COLUMNS):
            raise ValueError(f'内存表第 {n} 行列数不符')
        at = float(row['at_s'])
        if not math.isfinite(at) or at < 0 or (readings and at <= readings[-1]['at_s']):
            raise ValueError(f'内存表第 {n} 行须按经过时间严格递增')
        value, count = row['used_bytes'].strip(), row['samples'].strip()
        if (not re.fullmatch(r'[0-9]+',count) or
                (value != '--' and not re.fullmatch(r'[0-9]+',value))):
            raise ValueError(f'内存表第 {n} 行应填写字节数与采样次数，读数不可用时填 --')
        used = None if value == '--' else int(value)
        count = int(count)
        if used is not None and (used == 0 or count == 0):
            raise ValueError(f'内存表第 {n} 行的有效读数和次数必须为正整数')
        matches = [i for i,(a,b) in enumerate(pauses,1) if a-2 <= at <= b+2]
        pause = matches[0] if len(matches)==1 else None
        if pause is None:
            issues.append(f'第 {n} 行无法唯一对应一次 FIT 暂停')
        if used is None:
            issues.append(f'第 {n} 行字段未提供有效读数')
        if readings and count <= readings[-1]['samples']:
            issues.append(f'第 {n} 行采样次数未增加，检查重复抄录或字段重载')
        if used is not None and previous is not None and used < previous:
            issues.append(f'第 {n} 行最高读数下降，检查抄录或字段重载')
        if used is not None:
            previous = used
        readings.append(dict(at_s=at, used_bytes=used, samples=count, pause=pause))
    if not readings:
        raise ValueError('内存表没有任何抄录')
    maximum = max((r['used_bytes'] for r in readings if r['used_bytes'] is not None),default=None)
    if maximum is not None and maximum > LIMIT:
        issues.append('已观察到字段内存超过 205 KiB')
    return dict(readings=readings, max_observed_bytes=maximum, limit_bytes=LIMIT,
                pause_tolerance_s=2, issues=issues)


def read(path, fit):
    with path.open(encoding='utf-8-sig',newline='') as src:
        rows = csv.DictReader(src)
        if rows.fieldnames != COLUMNS:
            raise ValueError('内存表列名应为 at_s,used_bytes,samples')
        return analyze(rows,fit['timer_segments'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fit',type=Path)
    args = parser.parse_args()
    try:
        report = read(args.fit.with_suffix('.ram.csv'), inspect(args.fit))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if report['issues']:
        parser.exit(1, '有内存读数需要复核。\n')
