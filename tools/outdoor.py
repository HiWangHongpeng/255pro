"""用本地原厂 FIT 和独立起终点标记复核耗电表。仅列出待核查项，不自动判定真机通过。"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re

from tools.lap_clock import compare_laps
from tools.course_check import active_fixes, check_fixes
from tools.activity_fit import end_issues, marker_issues, TimerSequenceError, inspect
from tools.power import analyze
from tools import visibility
from tools.gap_compare import Track, compare_runs
from tools.fit_source import SourceBatch, firmware_issue


def compare_actions(rows, actions, tolerance=2):
    """逐种事件按经过时间顺序一对一配对，未配对项保留供复核。"""
    expected = []
    paused = False
    for line,row in enumerate(rows,2):
        kind = row.get('kind')
        if kind not in ('pause','resume','manual','distance','stop'):
            raise ValueError(f'操作表第 {line} 行类型无效')
        try:
            t = float(row.get('at_s'))
        except (TypeError,ValueError):
            raise ValueError(f'操作表第 {line} 行时间无效') from None
        if not math.isfinite(t) or t<0 or (expected and (t<expected[-1][1] or expected[-1][0]=='stop')):
            raise ValueError(f'操作表第 {line} 行时间或顺序异常')
        if paused != (kind=='resume'):
            raise ValueError(f'操作表第 {line} 行暂停与恢复顺序异常')
        paused = kind=='pause'
        expected.append((kind,t))
    if not expected or expected[-1][0]!='stop':
        raise ValueError('操作表须以 stop 结束')
    missing,extra,matched = [],[],[]
    for kind in ('pause','resume','manual','distance','stop'):
        wanted = [t for k,t in expected if k==kind]
        found = [m['at_s'] for m in actions if m['kind']==kind]
        i = 0
        for t in wanted:
            while i<len(found) and found[i]<t-tolerance:
                extra.append(dict(kind=kind,fit_s=found[i]))
                i += 1
            if i==len(found) or found[i]>t+tolerance:
                missing.append(dict(kind=kind,observed_s=t))
            else:
                matched.append(dict(kind=kind,observed_s=t,fit_s=found[i]))
                i += 1
        extra.extend(dict(kind=kind,fit_s=t) for t in found[i:])
    result = dict(tolerance_s=tolerance,matched=matched,missing=missing,extra=extra)
    # 各种操作单独命中容差时，分圈与暂停仍可能前后倒置。
    # 同一观察时刻按 FIT 时间排序，整秒相同不推断先后。
    latest = None
    for row in sorted(matched,key=lambda r:(r['observed_s'],r['fit_s'])):
        if latest and row['fit_s']<latest['fit_s']:
            result.setdefault('order_conflicts',[]).append([latest,row])
        else:
            latest = row
    return result


def compare_clocks(rows, fit):
    """将独立操作表、FIT 整秒事件、活动摘要分别折算为经过、暂停、净计时。"""
    observed = list(rows)
    events = fit['timeline']['actions']
    matched = compare_actions(observed, events)

    def totals(actions):
        times = {kind: [float(r['at_s']) for r in actions if r['kind']==kind]
                 for kind in ('pause','resume','stop')}
        pauses = [end-start for start,end in zip(times['pause'],times['resume'],strict=True)]
        elapsed, = times['stop']
        paused = math.fsum(pauses)
        return dict(elapsed_s=elapsed, paused_s=paused, timer_s=elapsed-paused,
                    pauses_s=pauses)

    def delta(a,b):
        return {key:round(a[key]-b[key],3) for key in ('elapsed_s','paused_s','timer_s')}

    def display(values):
        return {k: [round(t,3) for t in v] if k=='pauses_s' else round(v,3)
                for k,v in values.items()}

    host, timer = totals(observed), totals(events)
    summary = dict(elapsed_s=fit['elapsed_s'], timer_s=fit['timer_s'],
                   paused_s=fit['elapsed_s']-fit['timer_s'])
    diff = delta(summary,host)
    report = dict(observed=display(host), events=display(timer), summary=display(summary),
                  summary_minus_observed=diff, summary_minus_events=delta(summary,timer))
    # 未配对时不能按序号把不同的暂停相减。
    if not any(r['kind'] in ('pause','resume') for r in matched['missing']+matched['extra']):
        report['pause_deltas_s'] = [round(b-a,3) for a,b in
                                    zip(host['pauses_s'],timer['pauses_s'],strict=True)]
    report['outside_tolerance'] = [k for k,v in diff.items() if abs(v)>matched['tolerance_s']]
    return matched,report


def review(row, fit):
    issues = list(fit['timeline']['issues'])
    issues.extend(fit.get('duration_sources',{}).get('issues',[]))
    if 'source' not in fit:
        issues.append('缺少 FIT 来源核查结果')
    else:
        source = fit['source']
        issues.extend(source['issues'])
        if source.get('developer',{}).get('record'):
            issues.append('逐条运动记录含开发者字段，请对照两组加载的扩展及记录设置，单独核查写入频率')
        issue = firmware_issue(row['firmware'],source['software_versions'])
        if issue:
            issues.append(issue)
    comparison = fit.get('action_check')
    if comparison and (comparison['missing'] or comparison['extra']):
        issues.append('现场操作与 FIT 未逐一对应，请核对 action_check')
    if comparison and comparison.get('order_conflicts'):
        issues.append('已配对的操作顺序与 FIT 相反，请核对 order_conflicts')
    issues.extend(fit.get('observer',{}).get('issues',[]))
    issues.extend(fit.get('map_visibility',{}).get('issues',[]))
    if row['mode']=='long':
        if float(row['map_s'])*5<4*float(row['timer_s']):
            issues.append('耗电表中长测地图可见时间不足净计时的 80%')
        if float(row['start_pct'])!=100 or float(row['end_pct'])<20:
            issues.append('耗电表中长测未满电出发或结束电量低于 20%')
    issues.extend(fit.get('field_memory',{}).get('issues',[]))
    for obs in fit.get('vibration',[]):
        issues.extend(f"偏航观察表第 {obs['line']} 行"+msg for msg in obs['issues'])
    issues.extend('规划路线抽查未通过，'+msg for msg in fit.get('course',{}).get('issues',[]))
    for key in fit.get('clock_check',{}).get('outside_tolerance',[]):
        label = {'elapsed_s':'经过时长','paused_s':'累计暂停','timer_s':'净计时'}[key]
        issues.append('活动摘要与现场操作表的'+label+'相差超过 2 秒，请核对 clock_check')
    if abs(float(row['timer_s'])-fit['timer_s'])>1:
        issues.append('表格计时与 FIT 差异超过 1 秒')
    if fit['distance_m'] is None or abs(float(row['distance_km'])*1000-fit['distance_m'])>10:
        issues.append('表格距离与 FIT 不符或 FIT 缺少距离')
    if row['mode']=='long' and (fit['timer_s']<36000 or (fit['distance_m'] or 0)<50000):
        issues.append('FIT 单次活动不足 10 小时或 50 公里')
    if row['mode']!='long' and fit['timer_s']<3600:
        issues.append('FIT 短测不足 1 小时')
    issues.extend(marker_issues(fit))
    issues.extend(end_issues(fit))
    issues.extend(fit.get('reference',{}).get('issues',[]))
    seconds = fit.get('recording_seconds')
    if seconds is not None:
        if seconds['missing_record_s']:
            issues.append('计时段内有整秒未写入 record，请核实每秒记录设置并对照原厂活动')
        if seconds['recorded_without_position_s']:
            issues.append('部分整秒有运动记录但没有位置，请核实卫星定位状态')
    if any((r['recorded_delta_m'] or 0)>0 for r in fit.get('repeated_positions',())):
        issues.append('连续超过 5 秒逐秒坐标相同且里程增加，请核对停留、定位及里程来源')
    steps = fit.get('position_steps',{})
    if steps.get('jumps'):
        issues.append('短间隔内相邻定位位移较大，请核对实地速度和定位漂移')
    if any(s['status']=='jump' for s in steps.get('splits',())):
        issues.append('分圈终点与下一圈起点相距较远，请核对分圈附近的原始位置')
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


def read_observations(path):
    """操作表独立于 FIT。可选日志只能核对操作表，不能用来补齐缺失的记录。"""
    csv_path = path.with_suffix('.events.csv')
    backup = path.with_suffix('.observer.json')
    pending = path.with_suffix('.review.csv').exists()
    issues = ['存在待核查操作表，请保留原件并核对时钟和现场记录'] if pending else []
    rows = None
    if csv_path.exists():
        with csv_path.open(encoding='utf-8-sig',newline='') as src:
            rows = list(csv.DictReader(src))
        compare_actions(rows,[])  # 在接触 FIT 事件前验证独立操作表
    result = dict(issues=issues)
    if backup.exists():
        log = json.loads(backup.read_text(encoding='utf-8-sig'))
        if (not isinstance(log,dict) or type(log.get('version')) is not int or
                log.get('version') not in (1,2) or log.get('run_id')!=path.stem or
                not all(isinstance(log.get(k),list) for k in ('events','undo','warnings'))):
            raise ValueError('观察日志格式或活动编号不符')
        events = log['events']
        valid = ('start','pause','resume','manual','distance','stop','save')
        if log['version']==2:
            valid += visibility.VIEWS
        if (not events or events[0]!=dict(kind='start',ms=0) or
                any(not isinstance(e,dict) or type(e.get('ms')) is not int or e['ms']<0 or
                    e.get('kind') not in valid
                    for e in events) or any(a['ms']>b['ms'] for a,b in zip(events,events[1:]))):
            raise ValueError('观察日志操作或时间异常')
        if log['version']==2:
            events,spans = visibility.split(log)
        saved = events[-1]['kind']=='save'
        body = events[1:-1] if saved else events[1:]
        if (not body or body[-1]['kind']!='stop' or log.get('state')!=('saved' if saved else 'stopped')
                or any(e['kind'] in ('start','save') for e in body)):
            issues.append('观察日志未完整记录本次停止，请核对活动状态')
        if rows is None:
            issues.append('缺少独立操作表，不能仅凭观察日志验收')
        elif [(r['kind'],float(r['at_s'])) for r in rows]!=[(e['kind'],e['ms']/1000) for e in body]:
            issues.append('观察日志与操作表不一致，请核对是否选错文件或曾撤销')
        if log['warnings']:
            issues.append('观察日志有计时或记录提示，请复核原始日志')
        if not saved:
            issues.append('观察日志没有记录 FIT 保存时刻')
        elif body and body[-1]['kind']=='stop':
            result['stop_to_save_s'] = (events[-1]['ms']-body[-1]['ms'])/1000
        if log['version']==2 and not issues:
            result['map_spans'] = spans
        result['undo_count'] = len(log['undo'])
        result['warning_count'] = len(log['warnings'])
    return rows,result


def audit(rows,folder,observations=None):
    power = analyze(rows)
    losses = {row['run_id']:[] for row in rows}
    vibration = {name:[] for name in losses}
    if observations is not None:
        from tools.detour_review import review as check_observations
        notes = list(observations)
        if not notes:
            raise ValueError('观察表没有数据')
        # 复用现场表的结构和重叠检查。偏航检出率由 detour_review 单独核对。
        observed = check_observations(notes)
        for note in notes:
            name = note['run_id'].strip()
            if name not in losses:
                raise ValueError('观察表活动编号不在本次复核表内')
            if note['kind']=='lost':
                losses[name].append((float(note['start_s']),float(note['end_s'])))
        for obs in observed.get('vibration',[]):
            vibration[obs['run_id']].append(obs)
    compare_short = {'field','stock'} <= set(power['short_order'])
    tracks = {}
    batch = SourceBatch()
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
        if compare_short and row['mode'] in ('field','stock'):
            tracks[name] = Track(losses[name])
        course = path.with_suffix('.course.gpx')
        check_course = course.exists()
        reference = path.with_suffix('.reference.gpx')
        order = {}

        def capture(records,windows):
            if name in tracks:
                tracks[name].capture(records,windows)
            if check_course:
                try:
                    fixes = active_fixes(records,windows[0][0])
                    order.update(check_fixes(course,fixes,bends=True,branch_windows=windows))
                except ValueError as exc:
                    raise ValueError(f'{name} 规划路线核查失败，{exc}') from exc

        try:
            fit = inspect(path,markers=folder/(name+'.gpx'),source_batch=batch,losses=losses[name],
                          capture=capture if check_course or name in tracks else None,
                          reference=reference if reference.exists() else None)
            if check_course:
                fit['course'] = order
        except TimerSequenceError as error:
            raise TimerSequenceError(f'{name} {error}。可用 python -m tools.fit_crosscheck '
                                     f'--timer-events 复核该活动的原始事件') from error
        if name in tracks:
            tracks[name].mark_steps(fit.get('position_steps',{}))
            tracks[name].jumps.extend((r['start_s'],r['end_s'])
                                      for r in order.get('branches',{}).get('jumps',()))
            tracks[name].repeats = [(r['start_s'], r['end_s'])
                                    for r in fit.get('repeated_positions',())
                                    if (r['recorded_delta_m'] or 0)>0]
        ram_path = path.with_suffix('.ram.csv')
        if ram_path.exists():
            if row['mode']=='stock':
                raise ValueError('原厂无字段基线不应有地图字段内存表')
            from tools.ram_check import read as read_ram
            fit['field_memory'] = read_ram(ram_path,fit)
        if vibration[name]:
            fit['vibration'] = vibration[name]
        actions,observer = read_observations(path)
        if actions is not None:
            fit['action_check'],fit['clock_check'] = compare_clocks(actions,fit)
            view = visibility.compare(observer,actions,fit,row)
            if view:
                fit['map_visibility'] = view
            if 'duration_sources' in fit:
                fit['lap_clock'] = compare_laps(actions,fit,fit['action_check'])
        if observer['issues'] or 'undo_count' in observer:
            fit['observer'] = observer
        runs.append(dict(run_id=name,mode=row['mode'],sha256=digest,fit=fit,review=review(row,fit)))
    result = dict(power=power,runs=runs)
    if compare_short:
        result['gap_comparison'] = compare_runs(runs,tracks)
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('table',type=Path)
    parser.add_argument('--observations',type=Path,help='可选的现场观察表，使用 lost 行核对失锁时段')
    parser.add_argument('--gap-report',type=Path,help='另存短测位置间隔对照网页（.html）')
    args = parser.parse_args()
    try:
        observations = None
        if args.observations:
            with args.observations.open(encoding='utf-8-sig',newline='') as src:
                observations = list(csv.DictReader(src))
        with args.table.open(encoding='utf-8-sig',newline='') as src:
            result = audit(list(csv.DictReader(src)),args.table.parent,observations)
        if args.gap_report:
            from tools.gap_report import render
            if args.gap_report.suffix.lower() != '.html':
                raise ValueError('对照网页请使用 .html 扩展名')
            args.gap_report.write_text(render(result),encoding='utf-8')
    except (KeyError,AttributeError,TypeError,ValueError,OSError) as error:
        parser.error(f'无法复核，请检查文件与记录表 {error}')
    print(json.dumps(result,indent=2,ensure_ascii=False))
    if any(run['review'] for run in result['runs']):
        parser.exit(1,'有待复核的活动，详见 review 列表。\n')
