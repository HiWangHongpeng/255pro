"""按文件名匹配一次现场操作与原厂 FIT，区分计时事件缺失、操作次序和累计时长偏差。"""
import argparse
import json
from pathlib import Path

from tools.lap_clock import compare_laps
from tools import visibility
from tools.activity_fit import inspect
from tools.fit_crosscheck import timer_audit
from tools.outdoor import compare_clocks, read_observations


def compare(path):
    if path.suffix.lower()!='.fit':
        raise ValueError('需要单次活动 FIT 文件')
    observed,log = read_observations(path)
    raw = timer_audit(path)
    issues = log['issues']+raw['issues']
    result = dict(timer_audit=raw,observer=log,issues=issues)
    if observed is None:
        issues.append('没有可配对的同名 .events.csv 操作表')
        return result
    if raw['issues']:
        issues.append('无法建立有效计时区间，未计算暂停和净计时差')
        return result
    fit = inspect(path)
    operations,clocks = compare_clocks(observed,fit)
    result.update(action_check=operations,clock_check=clocks,
                  lap_clock=compare_laps(observed,fit,operations))
    view = visibility.compare(log,observed,fit)
    if view:
        result['map_visibility'] = view
        issues.extend(view['issues'])
    issues.extend(fit['timeline']['issues'])
    issues.extend(fit['duration_sources']['issues'])
    if operations['missing']:
        issues.append('部分现场操作在容差内没有对应的 FIT 事件')
    if operations['extra']:
        issues.append('部分 FIT 事件在容差内没有对应的现场操作')
    if operations.get('order_conflicts'):
        issues.append('已配对事件先后顺序相反')
    if clocks['outside_tolerance']:
        issues.append('活动摘要与现场记录的时长差超过两秒')
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('activity',type=Path)
    parser.add_argument('--html',type=Path,help='另存离线逐圈复核页')
    args = parser.parse_args()
    if args.html and args.html.suffix.lower()!='.html':
        parser.error('复核页请使用 .html 扩展名')
    try:
        result = compare(args.activity)
    except (ValueError,OSError) as error:
        parser.error(str(error))
    if args.html:
        from tools.lap_clock_report import render
        args.html.write_text(render(result),encoding="utf-8")
    print(json.dumps(result,indent=2,ensure_ascii=False))
    if result['issues']:
        parser.exit(1,'操作或计时待复核，详见 issues。\n')
