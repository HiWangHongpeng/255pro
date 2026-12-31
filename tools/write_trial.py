"""四组模拟器回放，区分权限、注册、摘要赋值和逐条记录赋值。"""
import argparse
import json
from pathlib import Path

from tools.activity_fit import read_activity, timed_records
from tools.arrival_trial import recorded_run
from tools.diagnostic_build import WRITE_MODES
from tools.edge_trial import profile_stats
from tools.field_memory import measure
from tools.fit_source import developer_summary
from tools.pulse_trial import (PLAN, SECONDS, frames, running_times, screen_issues,
                               state_changes, trajectory)


def calls(log,mode):
    """必须能把每次运行中的有效定位与同一序号的操作日志一一配对。"""
    identifier = str(WRITE_MODES.index(mode))
    sent = mode in ('session','record')
    expected = [('0', identifier, '0', 'none' if mode=='permission' else 'created')]
    actual = []
    for line in log.splitlines():
        if line.startswith('STATE59,'):
            _,seq,_,state,waiting,paused,*_ = line.split(',')
            if (state,waiting,paused)==('3','0','0'):
                expected.append((seq,identifier,str(len(expected)),'sent' if sent else 'skip'))
        elif line.startswith('MODE61,'):
            actual.append(tuple(line.split(',')[1:]))
            if len(actual)!=len(expected):
                raise ValueError('写入标记未与定位回调同步')
        elif line.startswith('ERROR:'):
            raise ValueError('诊断程序出现异常')
    if len(actual)<2 or actual!=expected:
        raise ValueError('缺少定位回调或写入操作与组别不符')
    return dict(fixes=len(actual)-1,created=mode!='permission',updates=len(actual)-1 if sent else 0)


def contributor(decoded,messages,mode):
    """仅分析本轮四种受控程序。空值保留为缺测，不当作零。"""
    rows = decoded.get('field_description_mesgs',[])
    if not rows:
        if any(m.get('developer_fields') for key in ('record_mesgs','session_mesgs') for m in decoded[key]):
            raise ValueError('无字段声明却存在开发者数据')
        return None
    if len(rows)!=1 or mode=='permission':
        raise ValueError('开发者字段数与实验不符')
    desc, = rows
    kind,n,name,mesg = (('session',1,'fr255_total',18) if mode=='session' else
                        ('record',0,'fr255_fixes',20))
    if (desc['field_definition_number']!=n or desc['field_name']!=name or
            desc.get('fit_base_type_id') not in (6,134) or desc.get('units')!='count'
            or desc.get('native_mesg_num')!=mesg):
        raise ValueError('FIT 声明与回放组别不符')
    values = []
    for msg,raw in zip((m for m in messages if m.name==kind),decoded[kind+'_mesgs'],strict=True):
        field = msg.get_developer_field(desc['developer_data_index'],n)
        value = raw.get('developer_fields',{}).get(desc['key'])
        if value==0xffffffff:  # UINT32 的 FIT 无效值
            value = None
        if (field is not None and field.size!=4) or value!=(field.get_value() if field is not None else None):
            raise ValueError('两个解码器的开发者字段不一致')
        if value is not None and (type(value)!=int or not 0<=value<0xffffffff):
            raise ValueError('开发者计数超出范围')
        values.append(value)
    return dict(kind=kind,values=values)


def trace_fit(path,mode,fixes,issues):
    from garmin_fit_sdk import Decoder,Stream
    raw,errors = Decoder(Stream.from_byte_array(bytearray(path.read_bytes()))).read(
        convert_datetimes_to_dates=False,convert_types_to_strings=False)
    if errors:
        raise ValueError('Garmin FIT SDK 解码失败')
    size,messages,_,windows = read_activity(path)
    layout = developer_summary(messages)
    if layout!=developer_summary(read_activity(path,compact=True)[1]):
        raise ValueError('流式与完整解码的开发者字段统计不同')
    data = contributor(raw,messages,mode)
    if data is None:
        if mode in ('session','record') or any(layout.values()):
            issues.append('开发者字段缺少声明或未写入')
    elif mode=='session' and data['values']!=[fixes]:
        issues.append('摘要计数与有效回调数不符')
    elif mode=='record':
        valid = [v for v in data['values'] if v is not None]
        if not valid or valid!=sorted(valid) or valid[-1]!=fixes:
            issues.append('逐条计数为空、发生回退或末值与有效回调数不符')
    origin = windows[0][0]
    positions = [(m.timestamp-origin)/1000 for m in
                 timed_records((m for m in messages if m.name=='record'),windows)
                 if m.position_lat is not None and m.position_long is not None]
    return dict(bytes=size,layout=layout,contribution=data,position_s=positions,
                windows=[[(a-origin)/1000,(b-origin)/1000] for a,b in windows])


def analyze(folder,source,screens=None):
    if (folder/'pulse.gpx').read_bytes()!=trajectory(source):
        raise ValueError('GPX 与规定的两次偏航输入不符')
    if screens:
        screens.mkdir(exist_ok=True,parents=True)
    starts,issues,runs = [],[],{}
    for mode in WRITE_MODES:
        tag = 'pulse-'+mode
        start,times,run = recorded_run(folder,tag,PLAN,SECONDS,issues)
        starts.append(start)
        warnings = []
        log = (folder/(tag+'.log')).read_text()
        trace = state_changes(log)
        warnings.extend(trace['issues'])
        run['trace'] = trace
        run['calls'] = calls(log,mode)
        stats = profile_stats(log,trace['valid'],trace['waiting'])
        stats['running'] = running_times(log)
        if stats['running']['fixes']!=run['calls']['fixes']:
            raise ValueError('绘制与写入日志中的有效回调数不同')
        if not stats['within_memory'] or stats['running']['fixes']<100 or stats['running']['p95_ms']>2000:
            warnings.append('内存、采样数量或回调耗时未达目标')
        run['performance'] = stats
        run['screen'] = frames(folder,tag,times,screens)
        issues.extend(screen_issues(tag,run['screen']))
        run.update(trace_fit(folder/(tag+'.fit'),mode,run['calls']['fixes'],warnings))
        if len(run['position_s'])!=run['fit']['timer_gps']:
            raise ValueError('计时中的有效位置记录数量不同')
        if any(not run['decoded'][k]['positive'] for k in ('heart_rate','cadence')):
            warnings.append('缺少有效心率或步频')
        issues.extend(tag+' '+msg for msg in warnings)
        runs[tag] = run
    skew = max(starts)-min(starts)
    if (skew>250 or len({r['program'] for r in runs.values()})!=len(runs) or
            len({r['decoded']['sha256'] for r in runs.values()})!=len(runs)):
        raise ValueError('起播不同步或程序与活动文件重复')
    memory = measure(folder,runs,SECONDS,screens)
    for tag,result in memory.items():
        if result['unknown']:
            issues.append(tag+' 含未核对的内存读数')
    return dict(skew_ms=skew,runs=runs,memory=memory,issues=issues)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--source',type=Path,default=Path('build/hk/route.gpx'))
    parser.add_argument('--screens',type=Path)
    parser.add_argument('--html',type=Path)
    parser.add_argument('--timeline',type=Path)
    args = parser.parse_args()
    if args.html and args.html.suffix.lower()!='.html' or args.timeline and args.timeline.suffix.lower()!='.svg':
        parser.error('请使用 .html 和 .svg 文件名')
    result = analyze(args.folder,args.source,args.screens)
    if args.html or args.timeline:
        from tools.write_report import render, timeline
        if args.html:
            args.html.write_text(render(result),encoding='utf-8')
        if args.timeline:
            args.timeline.write_text(timeline(result),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if result['issues']:
        parser.exit(1,'存在待复核项，详见报告。\n')
