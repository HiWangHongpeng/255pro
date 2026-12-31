"""用 Garmin 官方 FIT SDK 和 fit-tool 独立检查单次活动，不输出坐标与传感器原值。"""
import argparse
import hashlib
import json
from pathlib import Path

from tools.activity_fit import event_timeline, read_activity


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


def check(path):
    from garmin_fit_sdk import Decoder, Stream
    data = path.read_bytes()
    # 完整性检查会移动读取位置，正式解码时使用独立的流。
    if not Decoder(Stream.from_byte_array(bytearray(data))).check_integrity():
        raise ValueError('Garmin FIT SDK 完整性检查未通过')
    decoded,errors = Decoder(Stream.from_byte_array(bytearray(data))).read(
        convert_datetimes_to_dates=False,convert_types_to_strings=False)
    if errors:
        raise ValueError(f'Garmin FIT SDK 报告 {len(errors)} 个解码错误')
    _,messages,events,windows = read_activity(path)
    check_timing(decoded,messages)
    check_source_fields(decoded,messages)
    records = [m for m in messages if m.name=='record']
    raw = decoded.get('record_mesgs',[])
    lap_count = len(decoded.get('lap_mesgs',[]))
    if not raw or len(records)!=len(raw) or lap_count!=sum(m.name=='lap' for m in messages):
        raise ValueError('两套解码器记录数、圈数不一致或无记录')
    result = dict(sha256=hashlib.sha256(data).hexdigest(),records=len(raw),laps=lap_count,
                  timer_events=len(events),pauses=len(windows)-1,timing_agrees=True)
    timeline = event_timeline([m for m in messages if m.name=='lap'],windows)
    result['issues'] = timeline['issues']
    result['actions'] = {kind:[item['at_s'] for item in timeline['actions'] if item['kind']==kind]
                         for kind in ('pause','resume','manual','distance','stop')}
    for name in ('heart_rate','cadence'):
        values = [m.get(name) for m in raw]
        if values!=[getattr(m,name) for m in records]:
            raise ValueError('两套解码器数值不一致 '+name)
        result[name] = dict(present=sum(v is not None for v in values),
                            positive=sum((v or 0)>0 for v in values))
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('activities',type=Path,nargs='+')
    args = parser.parse_args()
    results = [check(p) for p in args.activities]
    print(json.dumps(results,indent=2,ensure_ascii=False))
    if any(row['issues'] for row in results):
        parser.exit(1,'分圈时间有待复核，详见 issues。\n')
