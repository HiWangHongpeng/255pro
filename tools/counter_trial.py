"""断网模拟器专用。核对累计定位回调、原厂 FIT 写入和逐秒输入的差别。"""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from tools.activity_fit import read_activity, timed_records
from tools.fit_source import has_counter
from tools.pulse_trial import TAGS, review
from tools.replay_gaps import playback, report


def publications(text):
    """按有效定位序号检查每一次计数更新，初始和活动重置写入零。"""
    ticks = []
    seq = last = 0
    ready = closed = False
    for line in text.splitlines():
        if line.startswith('ERROR:'):
            raise ValueError('诊断字段报告异常')
        if line.startswith('STATE59,'):
            _,n,t,state,waiting,paused,*_ = line.split(',')
            if last!=len(ticks) or int(n)!=seq+1:
                raise ValueError('定位序号与写入顺序不匹配')
            seq = int(n)
            if (state,waiting,paused)==('3','0','0'):
                if closed or not ready:
                    raise ValueError('计数器未初始化、被重置或漏写')
                ticks.append(int(t))
        elif line.startswith('COUNT60,'):
            _,n,count = line.split(',')
            if int(n)!=seq:
                raise ValueError('计数写入与回调序号不符')
            if int(count)==0:
                ready = True
                closed = bool(ticks)
            else:
                if closed or int(count)!=last+1 or int(count)!=len(ticks):
                    raise ValueError('累计定位回调数未按顺序写入')
                last = int(count)
    if not ticks or last!=len(ticks):
        raise ValueError('缺少计数日志或末次计数')
    return ticks


def field_keys(decoded):
    """按开发者索引和字段号查找键。SDK 的键取决于描述消息的出现顺序。"""
    expected = {0:'fr255_fixes',1:'fr255_total'}
    keys = {}
    for desc in decoded.get('field_description_mesgs',[]):
        n = desc['field_definition_number']
        if desc.get('field_name') not in expected.values():
            continue
        if (desc['field_name']!=expected.get(n) or n in keys
                or desc.get('native_mesg_num')!={0:20,1:18}[n]
                or desc.get('fit_base_type_id') not in (6,134) or desc.get('units')!='count'):
            raise ValueError('定位计数器的 FIT 声明不符')
        keys[n] = (desc['developer_data_index'],desc['key'])
    if set(keys)!={0,1} or keys[0][0]!=keys[1][0] or keys[0][1]==keys[1][1]:
        raise ValueError('FIT 中缺少同一来源的记录或摘要计数器')
    return keys


def decoded_counts(path):
    """原生消息由 pulse_trial 双解码。此处另核对两套解码器的开发者值。"""
    from garmin_fit_sdk import Decoder,Stream
    raw,errors = Decoder(Stream.from_byte_array(bytearray(path.read_bytes()))).read(
        convert_datetimes_to_dates=False,convert_types_to_strings=False)
    if errors:
        raise ValueError('计数诊断 FIT 官方解码失败')
    keys = field_keys(raw)
    _,messages,_,windows = read_activity(path)
    records = []
    for n,name in enumerate(('record','session')):
        index,key = keys[n]
        values = []
        for m,original in zip((m for m in messages if m.name==name),raw[name+'_mesgs'],strict=True):
            field = m.get_developer_field(index,n)
            value = original.get('developer_fields',{}).get(key)
            if (field is not None and field.size!=4) or value!=(field.get_value() if field else None):
                raise ValueError('两套解码器的累计定位回调数不一致')
            if value is not None and (type(value)!=int or not 0<=value<4294967295):
                raise ValueError('累计定位回调数无效')
            values.append(value)
            if n==0:
                records.append(m)
    total, = values
    positions = []
    active = timed_records(records,windows)
    for m in active:
        if m.position_lat is not None and m.position_long is not None:
            field = m.get_developer_field(keys[0][0],0)
            positions.append([(m.timestamp-windows[0][0])/1000,field.get_value() if field else None])
    return total,positions


def deltas(positions,gaps):
    """仅报告同一计时段、两端有唯一定位记录且均含计数器的差值。"""
    by_time = defaultdict(list)
    previous = 0
    for t,value in positions:
        if value is not None:
            if value<previous:
                raise ValueError('累计定位回调数回退')
            previous = value
        by_time[t].append(value)
    result = []
    for gap in gaps:
        a,b = [by_time[gap[k]] for k in ('start_s','end_s')]
        if gap['paused_s'] or len(a)!=1 or len(b)!=1 or None in (a[0],b[0]):
            result.append(None)
        else:
            result.append(b[0]-a[0])
    return result


def paired_intervals(runs,positions):
    """按 FIT 经过时间对齐。只用动态计数组自己的端点作差，不替其他组补点。"""
    rows = {}
    for tag in TAGS:
        for gap in runs[tag]['fit']['position_gaps']:
            a,b = gap['start_s'],gap['end_s']
            row = rows.setdefault((a,b),dict(start_s=a,end_s=b,sources={}))
            row['sources'][tag] = gap['input_motion']
    result = [rows[k] for k in sorted(rows)]
    for item in result:
        a,b = item['start_s'],item['end_s']
        if any(lo<=a<b<=hi for lo,hi in runs['pulse-probe']['windows']):
            item['inside'] = sum(a<t<b for t,_ in positions)
            item['fix_delta'], = deltas(positions,[dict(start_s=a,end_s=b,paused_s=0)])
        else:
            item.update(inside=None,fix_delta=None)
    return result


def analyze(folder,source,screens=None,*,isolate=False):
    from tools.ahead_trial import read_schedule
    from tools.edge_trial import profile_stats
    from tools.pulse_trial import PLAN,SECONDS,frames,screen_issues,state_changes,running_times

    result = review(folder,source,screens)
    result['isolate'] = isolate
    route = playback(folder/'pulse.gpx')
    issues = result['issues']
    for tag in TAGS:
        path = folder/(tag+'.fit')
        run = result['runs'][tag]
        motion = report(path,route,timeline=True,motion=True)
        if motion['fit_sha256']!=run['decoded']['sha256']:
            raise ValueError('活动输入已改变')
        run['position_s'] = [t for t,_ in motion['fixes']]
        run['windows'] = motion['windows']
        run['bytes'] = path.stat().st_size
        for gap,item in zip(run['fit']['position_gaps'],motion['gaps'],strict=True):
            if any(gap[k]!=item[k] for k in ('start_s','end_s','timer_s')):
                raise ValueError('长间隔与回放记录不符')
            gap['input_motion'] = item['input_motion']
        if isolate and tag!='pulse-probe':
            # 第二轮所有组都是地图字段，分别核查日志和画面。
            text = (folder/(tag+'.log')).read_text()
            trace = state_changes(text)
            run['trace'] = trace
            issues.extend(tag+' '+msg for msg in trace['issues'])
            stats = profile_stats(text,trace['valid'],trace['waiting'])
            stats['running'] = running_times(text)
            run['performance'] = stats
            if not stats['within_memory'] or stats['running']['fixes']<100 or stats['running']['p95_ms']>2000:
                issues.append(tag+' 诊断采样数、内存或延迟需核实')
            if tag=='pulse-control':
                _,_,times = read_schedule(folder/(tag+'.ui'),'field',plan=PLAN,seconds=SECONDS)
                run['screen'] = frames(folder,tag,times,screens)
                issues.extend(screen_issues(tag,run['screen']))
        fixed = isolate and tag=='pulse-control'
        if not fixed and tag!='pulse-probe':
            _,messages,_,_ = read_activity(path)
            if has_counter(messages):
                raise ValueError('无计数组出现了诊断字段')
            continue
        ticks = publications((folder/(tag+'.log')).read_text())
        total,positions = decoded_counts(path)
        if run['position_s']!=[t for t,v in positions]:
            raise ValueError('含计数器的记录与位置时间轴不符')
        if total!=len(ticks):
            issues.append(tag+' 摘要中的计数与运行中的有效定位回调数不同')
        if any(v is None or v>len(ticks) for _,v in positions):
            issues.append(tag+' 存在计数缺失或超出日志范围的位置记录')
        deltas(positions,[])
        if fixed and any(v!=0 for _,v in positions):
            raise ValueError('固定值对照的记录含非零值或缺值')
        if not fixed and not any(v for _,v in positions):
            raise ValueError('动态计数组缺少有效计数')
        result['constant' if fixed else 'counter'] = dict(logged=len(ticks),session=total,positions=positions)
    result['intervals'] = paired_intervals(result['runs'],result['counter']['positions'])
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--source',type=Path,default=Path('build/hk/route.gpx'))
    parser.add_argument('--screens',type=Path)
    parser.add_argument('--html',type=Path)
    parser.add_argument('--timeline',type=Path,help='保存三组位置时间轴为 SVG')
    parser.add_argument('--isolate',action='store_true',help='检查无计数、动态计数和固定值三种诊断字段')
    args = parser.parse_args()
    if args.html and args.html.suffix.lower()!='.html':
        parser.error('请使用 .html 文件名')
    if args.timeline and args.timeline.suffix.lower()!='.svg':
        parser.error('请使用 .svg 文件名')
    result = analyze(args.folder,args.source,args.screens,isolate=args.isolate)
    if args.timeline:
        from tools.counter_report import standalone
        args.timeline.write_text(standalone(result),encoding='utf-8')
    if args.html:
        from tools.counter_report import render
        args.html.write_text(render(result),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if result['issues']:
        parser.exit(1,'存在待复核项，详见报告。\n')
