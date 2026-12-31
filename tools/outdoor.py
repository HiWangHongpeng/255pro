"""用本地原厂 FIT 和独立起终点标记复核耗电表。仅列出待核查项，不自动判定真机通过。"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re

from tools.activity_fit import inspect
from tools.power import analyze


def review(row, fit):
    issues = []
    if abs(float(row['timer_s'])-fit['timer_s'])>1:
        issues.append('表格计时与 FIT 差异超过 1 秒')
    if fit['distance_m'] is None or abs(float(row['distance_km'])*1000-fit['distance_m'])>10:
        issues.append('表格距离与 FIT 不符或 FIT 缺少距离')
    if row['mode']=='long' and (fit['timer_s']<36000 or (fit['distance_m'] or 0)<50000):
        issues.append('FIT 单次活动不足 10 小时或 50 公里')
    if row['mode']!='long' and fit['timer_s']<3600:
        issues.append('FIT 短测不足 1 小时')
    if not fit['ends_ok']:
        issues.append('起点或终点偏差超过 30 米')
    if fit['over_5s']:
        issues.append('有超过 5 秒的位置间隙，请结合失锁记录和对照活动核查')
    if not fit['hr_samples']:
        issues.append('计时期间无有效心率')
    else:
        heart = fit['sensors']['heart_rate']
        if heart['missing_records']:
            issues.append('部分计时记录缺少正值心率，请核对传感器和采样设置')
        if heart['over_5s']:
            issues.append('计时期间心率样本间隔超过 5 秒，请对照原厂无字段记录')
    checks = fit['lap_check']
    if not (checks['count_ok'] and checks['ordered']):
        issues.append('圈次声明缺失、数量不一致或圈次时间异常')
    if not (checks['timer_s_ok'] and checks['distance_m_ok']):
        issues.append('分圈计时或距离合计不符，或缺少必要字段')
    for key,name in [('manual_laps','手动分圈'),('distance_laps','距离自动分圈'),('pauses','暂停恢复')]:
        if not fit[key]:
            issues.append('未检出'+name)
    # FIT 事件时间戳通常仅精确到秒，每段分别留出量化误差。
    if abs(fit['timer_window_s']-fit['timer_s'])>1+fit['pauses']:
        issues.append('计时事件与总计时不符')
    return issues


def audit(rows,folder):
    power = analyze(rows)
    seen = set()
    runs = []
    for row in rows:
        name = row['run_id']
        if not re.fullmatch(r'[a-zA-Z0-9_-]+',name):
            raise ValueError('活动编号只支持字母、数字、下划线和短横线')
        path = folder/(name+'.fit')
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in seen:
            raise ValueError('同一个 FIT 文件不能作为两次测试')
        seen.add(digest)
        fit = inspect(path,markers=folder/(name+'.gpx'))
        runs.append(dict(run_id=name,mode=row['mode'],sha256=digest,fit=fit,review=review(row,fit)))
    return dict(power=power,runs=runs)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('table',type=Path)
    args = parser.parse_args()
    with args.table.open(encoding='utf-8-sig',newline='') as src:
        result = audit(list(csv.DictReader(src)),args.table.parent)
    print(json.dumps(result,indent=2,ensure_ascii=False))
    if any(run['review'] for run in result['runs']):
        parser.exit(1,'有待复核的活动，详见 review 列表。\n')
