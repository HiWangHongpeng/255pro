"""用 Garmin 官方 FIT SDK 和 fit-tool 独立检查单次活动，不输出坐标与传感器原值。"""
import argparse
import hashlib
import json
from pathlib import Path

from tools.activity_fit import TimerSequenceError, decode_activity, event_timeline, timer_windows


def check_timing(decoded, messages):
    """官方 SDK 返回 FIT 纪元秒，fit-tool 返回 Unix 纪元毫秒。"""
    def timestamp(value):
        return None if value is None else (value+631065600)*1000

    coordinates = ('position_lat','position_long')
    endpoints = tuple(prefix+name for prefix in ('start_','end_') for name in coordinates)
    for kind in ('record','event','lap','session','activity'):
        left = decoded.get(kind+'_mesgs',[])
        right = [m for m in messages if m.name==kind]
        if len(left)!=len(right):
            raise ValueError(f'两套解码器 {kind} 条数不一致')
        fields = {'record':(*coordinates,'distance'),
                  'event':('event','event_type'), 'activity':('total_timer_time',),
                  'session':('total_distance','start_time','total_elapsed_time','total_timer_time',*endpoints),
                  'lap':('start_time','lap_trigger','message_index','total_elapsed_time',
                         'total_timer_time','total_distance',*endpoints)}[kind]
        for n,(raw,msg) in enumerate(zip(left,right),1):
            for name in ('timestamp',*fields):
                value = raw.get(name)
                if name in ('timestamp','start_time'):
                    value = timestamp(value)
                if value is not None and (name in coordinates or name in endpoints):
                    # FIT 原始单位是 semicircle，fit-tool 返回度数。
                    value = value*180/(2**31)
                if value!=getattr(msg,name):
                    raise ValueError(f'两套解码器第 {n} 条 {kind} 的 {name} 不一致')


def check_summary_fields(decoded,messages):
    """摘要和圈次的平均、最大心率与地理范围在两套解码器中应一致。"""
    for kind in ('session','lap'):
        left = decoded.get(kind+'_mesgs',[])
        right = [m for m in messages if m.name==kind]
        for i,(raw,msg) in enumerate(zip(left,right,strict=True),1):
            for name in ('avg_heart_rate','max_heart_rate','nec_lat','nec_long','swc_lat','swc_long'):
                value = raw.get(name)
                if value is not None and name.endswith(('_lat','_long')):
                    value = value*180/(2**31)
                if value!=getattr(msg,name):
                    raise ValueError(f'两套解码器第 {i} 条 {kind} 的 {name} 不一致')


def check_source_fields(decoded, messages):
    """来源字段只核对一致性，不把原始序列号写入错误信息。"""
    for kind,fields in [('file_id',('type',)),('device_info',('device_index','software_version'))]:
        left = decoded.get(kind+'_mesgs',[])
        right = [m for m in messages if m.name==kind]
        if len(left)!=len(right):
            raise ValueError(f'两套解码器 {kind} 条数不一致')
        for n,(raw,msg) in enumerate(zip(left,right),1):
            for field in ('manufacturer','product','serial_number',*fields):
                if raw.get(field)!=getattr(msg,field):
                    raise ValueError(f'两套解码器第 {n} 条 {kind} 的 {field} 不一致')


def decode_checked(path):
    from garmin_fit_sdk import Decoder, Stream
    data = path.read_bytes()
    # 完整性检查会移动读取位置，正式解码时使用独立的流。
    if not Decoder(Stream.from_byte_array(bytearray(data))).check_integrity():
        raise ValueError('Garmin FIT SDK 完整性检查未通过')
    decoded,errors = Decoder(Stream.from_byte_array(bytearray(data))).read(
        convert_datetimes_to_dates=False,convert_types_to_strings=False)
    if errors:
        raise ValueError(f'Garmin FIT SDK 报告 {len(errors)} 个解码错误')
    messages,events = decode_activity(data,compact=True)
    check_timing(decoded,messages)
    check_source_fields(decoded,messages)
    check_summary_fields(decoded,messages)
    records = [m for m in messages if m.name=='record']
    raw = decoded.get('record_mesgs',[])
    lap_count = len(decoded.get('lap_mesgs',[]))
    if not raw or len(records)!=len(raw) or lap_count!=sum(m.name=='lap' for m in messages):
        raise ValueError('两套解码器记录数、圈数不一致或无记录')
    sensors = {}
    for name in ('heart_rate','cadence'):
        values = [m.get(name) for m in raw]
        if values!=[getattr(m,name) for m in records]:
            raise ValueError('两套解码器数值不一致 '+name)
        sensors[name] = dict(present=sum(v is not None for v in values),
                            positive=sum((v or 0)>0 for v in values))
    return hashlib.sha256(data).hexdigest(),messages,events,sensors


def timer_details(messages,events):
    """保留事件原顺序，只显示相对时刻。停止后又停止时不推测缺失的开始时间。"""
    session = next(m for m in messages if m.name=='session')
    origin = events[0][0] if events and events[0][0] is not None else session.start_time

    def offset(t):
        return (t-origin)/1000 if t is not None and origin is not None else None

    issues = []
    try:
        timer_windows(events)
    except TimerSequenceError as error:
        issues.append(str(error))
    raw = []
    for i,(stamp,kind) in enumerate(events):
        raw.append(dict(at_s=offset(stamp),event_type=kind))
        if i and kind in (1,4) and events[i-1][1] in (1,4):
            issues.append(f'第 {i} 和 {i+1} 条计时事件连续停止，中间没有启动')
    laps = [dict(at_s=offset(m.timestamp),trigger=m.lap_trigger)
            for m in messages if m.name=='lap']
    return dict(events=raw,laps=laps,issues=issues,session_end_s=offset(session.timestamp),
                elapsed_s=session.total_elapsed_time,timer_s=session.total_timer_time)


def timer_audit(path):
    key,messages,events,_ = decode_checked(path)
    return dict(sha256=key,timing_agrees=True,**timer_details(messages,events))


def check(path):
    key,messages,events,sensors = decode_checked(path)
    windows = timer_windows(events)
    laps = [m for m in messages if m.name=='lap']
    result = dict(sha256=key,records=sum(m.name=='record' for m in messages),laps=len(laps),
                  timer_events=len(events),pauses=len(windows)-1,timing_agrees=True)
    timeline = event_timeline(laps,windows)
    result['issues'] = timeline['issues']
    result['actions'] = {kind:[item['at_s'] for item in timeline['actions'] if item['kind']==kind]
                         for kind in ('pause','resume','manual','distance','stop')}
    result.update(sensors)
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timer-events',action='store_true',
                        help='只列出计时和分圈原始事件，保留无法严格配对的计时序列')
    parser.add_argument('activities',type=Path,nargs='+')
    args = parser.parse_args()
    analyze = timer_audit if args.timer_events else check
    try:
        results = [analyze(p) for p in args.activities]
    except TimerSequenceError as error:
        parser.error(f'{error}。可加 --timer-events 查看原始事件')
    except (ValueError,OSError) as error:
        parser.error(str(error))
    print(json.dumps(results,indent=2,ensure_ascii=False))
    if any(row['issues'] for row in results):
        parser.exit(1,'计时或分圈有待复核，详见 issues。\n')
