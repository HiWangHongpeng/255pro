"""核对模拟器输出 FIT 与输入 GPX，需 fit-tool==0.10.0。"""
from collections import Counter
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from fit_tool.fit_file import FitFile
from fit_tool.utils.crc import crc16


def verify(path, gpx):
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
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
