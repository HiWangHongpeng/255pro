"""复核人工观察的连续有效时间窗口，无法替代真机定位和屏幕证据。"""
import argparse
import csv
import json
import math
from pathlib import Path


def review(rows):
    windows = {}
    hits = attempts = normal = lost = 0
    issues = []
    vibration = []
    for i, row in enumerate(rows, 2):
        def require(condition, message):
            if not condition:
                raise ValueError(f'第 {i} 行{message}')

        def seconds(name):
            value = float(row[name])
            require(math.isfinite(value) and value >= 0, '时间无效')
            return value

        run, kind = row['run_id'].strip(), row['kind']
        require(run and kind in ('detour','normal','lost'), '活动或类型无效')
        start, end = seconds('start_s'), seconds('end_s')
        count = int(row['new_alerts'])
        require(count >= 0 and end > start, '时段或次数无效')
        require(all(end <= a or start >= b for a,b in windows.get(run, [])), '与同一活动其他时段重叠')
        windows.setdefault(run, []).append((start,end))
        # 手腕感受和屏幕提示单独计数。未观察时不把空格当作零次。
        setting,number,first = ((row.get(k) or '').strip() for k in
                                ('vibration_setting','vibrations','first_vibration_s'))
        if setting or number or first:
            require(setting in ('on','off','dnd') and number.isascii() and number.isdecimal(),
                    '需填写振动模式 on、off 或 dnd 以及非负整数次数')
            n = int(number)
            require(bool(first)==(n>0),'首次振动时间与次数矛盾')
            at = seconds('first_vibration_s') if first else None
            require(at is None or start<=at<=end,'振动时间越界')
            notes = []
            if setting!='on' and n:
                notes.append('关闭振动或勿扰时仍观察到振动')
            if kind!='detour' and n:
                notes.append('沿线或失锁期间观察到振动')
            if kind=='detour' and setting=='on':
                if n!=1:
                    notes.append('未感到振动或振动重复')
                if n!=count:
                    notes.append('振动与视觉提示次数不同')
                if at is not None and not 15<=at-start<=20:
                    notes.append('首次振动落在偏航提示观察窗之外')
            vibration.append(dict(line=i,run_id=run,kind=kind,setting=setting,count=n,
                                  first_s=at,issues=notes))
        if kind != 'detour':
            require(not any(row[k] for k in ('alert_s','return_s','clear_s')), '只需填写时段与次数')
            if kind == 'normal':
                if end-start >= 36000:
                    normal += 1
                    if count > 1:
                        issues.append(f'第 {i} 行沿线误报超过一次')
            else:
                lost += 1
                if count:
                    issues.append(f'第 {i} 行失锁期间新增告警')
            continue
        back = seconds('return_s')
        require(back-start >= 20 and end-back >= 15, '未留足观察时间')
        require(bool(row['alert_s']) == (count > 0), '提示时间与次数矛盾')
        attempts += 1
        if not count:
            require(not row['clear_s'], '未提示却有解除时间')
            issues.append(f'第 {i} 行漏报')
            continue
        alert = seconds('alert_s')
        require(start <= alert <= end, '提示时间越界')
        if count == 1 and 15 <= alert-start <= 20:
            hits += 1
        else:
            issues.append(f'第 {i} 行提示过早、过晚或重复')
        if not row['clear_s']:
            issues.append(f'第 {i} 行未解除')
        else:
            clear = seconds('clear_s')
            require(alert <= clear <= end, '解除时间越界')
            if not 10 <= clear-back <= 15:
                issues.append(f'第 {i} 行解除过早或过晚')
    if attempts < 10 or hits*10 < attempts*9:
        issues.append('不足十次或按时识别比例低于 90%')
    if not normal:
        issues.append('缺少连续十小时沿线观察')
    if not lost:
        issues.append('缺少失锁观察')
    result = dict(attempts=attempts, timely=hits, long_windows=normal, lost_windows=lost, issues=issues)
    if vibration:
        result['vibration'] = vibration
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv',type=Path)
    args = parser.parse_args()
    try:
        with args.csv.open(encoding='utf-8-sig',newline='') as f:
            print(json.dumps(review(csv.DictReader(f)),ensure_ascii=False,indent=2))
    except (KeyError,AttributeError,TypeError,ValueError,OSError) as exc:
        parser.error(f'请检查记录表 {exc}')
