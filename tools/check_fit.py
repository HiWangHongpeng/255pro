"""核对模拟器输出 FIT 与输入 GPX，需 fit-tool==0.10.0。"""
from collections import Counter
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from fit_tool.fit_file import FitFile
from fit_tool.utils.crc import crc16


def verify(path, gpx, offset=False):
    data = path.read_bytes()
    if crc16(data[:-2]) != int.from_bytes(data[-2:], 'little'):
        raise ValueError('FIT CRC 校验失败')
    messages = [r.message for r in FitFile.from_bytes(data).records if not r.is_definition]
    print('CRC 通过', Counter(m.name for m in messages))
    points = [(float(p.get('lat')), float(p.get('lon')))
              for p in ET.parse(gpx).findall('.//{*}trkpt')]
    records = []
    for m in messages:
        if m.name == 'event':
            print(m.timestamp, m.event, m.event_type)
        if m.name == 'session':
            print('总秒数、计时秒数', m.total_elapsed_time, m.total_timer_time)
        if m.name == 'record' and m.position_lat is not None and m.position_long is not None:
            records.append((m.timestamp, m.position_lat, m.position_long))
    timers = [m.event_type for m in messages if m.name == 'event' and m.event == 0]
    sessions = [m for m in messages if m.name == 'session']
    if len(sessions) != 1 or not (sessions[0].total_elapsed_time > sessions[0].total_timer_time > 0):
        raise ValueError('缺少包含暂停的单次活动')
    if len(timers) < 4 or len(timers)%2 or any(
            kind not in ((1, 4) if i%2 else (0,)) for i, kind in enumerate(timers)):
        raise ValueError('未检测到完整的开始、暂停、恢复、停止序列')
    if not any(m.name == 'lap' and m.lap_trigger == 0 for m in messages):
        raise ValueError('缺少手动分圈')
    if len(records) < 2:
        raise ValueError('未找到连续位置记录')
    if offset:
        # 偏航样本来回经过相同坐标。按时间核对两个平台的转换，不能用最近点索引。
        if len(points)!=95 or len(records)<3:
            raise ValueError('仅支持 hk_offset.py 的 95 秒回放')
        start = next(m.timestamp for m in messages if m.name=='event' and m.event==0)
        changes = []
        prior = None
        gap = 0
        for ts,lat,lon in records:
            distances = [math.hypot((lat-y)*111320,(lon-x)*111320*math.cos(math.radians(lat)))
                         for y,x in (points[0],points[12])]
            if min(distances)>5:
                raise ValueError('偏航回放坐标超出测试位置')
            state = distances[1]<distances[0]
            if prior is not None:
                gap = max(gap,ts-prior)
                if ts<=prior:
                    raise ValueError('记录时间顺序异常')
            if not changes or changes[-1][0]!=state:
                changes.append((state,(ts-start)/1000))
            prior=ts
        print('偏航状态与活动秒数',changes,'最大坐标间隔(ms)',gap)
        if ([s for s,_ in changes]!=[False,True,False] or
                any(abs(t-ref)>5 for (_,t),ref in zip(changes,[0,12,54])) or
                (records[-1][0]-start)<90000 or gap>5000):
            raise ValueError('偏航测试未完整覆盖预定时段或转换异常')
        return
    errors = []
    indices = []
    for ts, lat, lon in records:
        distance, index = min((math.hypot((lat-y)*111320, (lon-x)*111320*math.cos(math.radians(lat))), i)
                              for i, (y, x) in enumerate(points))
        errors.append(distance)
        indices.append(index)
    print('位置数、首末索引、最大最近点误差(m)', len(records), indices[0], indices[-1], max(errors))
    print('相邻轨迹索引差', Counter(b-a for a,b in zip(indices,indices[1:])))
    if (not points or max(errors)>10 or indices[0]!=0 or indices[-1]!=len(points)-1
            or any(b<a for a,b in zip(indices,indices[1:]))
            or any(b[0]<a[0] for a,b in zip(records,records[1:]))):
        raise ValueError('坐标或时间顺序异常')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path',type=Path)
    parser.add_argument('gpx',type=Path)
    parser.add_argument('--offset',action='store_true',help='仅检查 hk_offset.py 固定偏航场景')
    verify(**vars(parser.parse_args()))
