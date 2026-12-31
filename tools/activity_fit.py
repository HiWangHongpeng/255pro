"""读入单活动 FIT，核对原厂计时事件并统计计时期间的位置间隙。依赖 fit-tool==0.10.0。"""
import argparse
import json
from pathlib import Path


def timer_windows(events):
    if not events or len(events)%2:
        raise ValueError('计时事件缺失或不成对')
    windows = []
    for i in range(0,len(events),2):
        start,on = events[i]
        end,off = events[i+1]
        if on!=0 or off not in (1,4) or start>=end or (windows and windows[-1][1]>start):
            raise ValueError('计时事件顺序异常')
        windows.append((start,end))
    return windows


def coverage(times,windows):
    if any(b<a for a,b in zip(times,times[1:])):
        raise ValueError('位置时间倒序')
    # 将时间投影到仅含计时期间的轴，暂停中取得的位置不参与计算。
    cursor = 0
    elapsed = 0
    timeline = [0]
    for start,end in windows:
        while cursor<len(times) and times[cursor]<=end:
            if times[cursor]>=start:
                timeline.append(elapsed+times[cursor]-start)
            cursor+=1
        elapsed+=end-start
    timeline.append(elapsed)
    gaps = [b-a for a,b in zip(timeline,timeline[1:])]
    return dict(timer_gps=len(timeline)-2,max_gap_s=max(gaps)/1000,
                over_5s=sum(g>5000 for g in gaps))


def inspect(path):
    from fit_tool.fit_file import FitFile
    from fit_tool.utils.crc import crc16
    data = path.read_bytes()
    if len(data)<14 or crc16(data)!=0:
        raise ValueError('FIT CRC 校验失败')
    messages = [r.message for r in FitFile.from_bytes(data).records if not r.is_definition]
    sessions = [m for m in messages if m.name=='session']
    if len(sessions)!=1 or sum(m.name=='activity' for m in messages)!=1:
        raise ValueError('仅支持包含一个 session 的单次活动')
    events = [(m.timestamp,m.event_type) for m in messages if m.name=='event' and m.event==0]
    windows = timer_windows(events)
    laps = [m.lap_trigger for m in messages if m.name=='lap']
    records = [m for m in messages if m.name=='record']
    times = [m.timestamp for m in records if m.position_lat is not None and m.position_long is not None]
    session = sessions[0]
    result = dict(bytes=len(data),crc=True,elapsed_s=session.total_elapsed_time,
                  timer_s=session.total_timer_time,timer_events=len(events),pauses=len(windows)-1,
                  manual_laps=laps.count(0),distance_laps=laps.count(2),records=len(records),
                  hr_samples=sum((m.heart_rate or 0)>0 for m in records),
                  **coverage(times,windows))
    if not result['timer_gps'] or not 0<result['timer_s']<=result['elapsed_s']:
        raise ValueError('计时或有效坐标缺失')
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fit',type=Path)
    parser.add_argument('--pause',action='store_true',help='本次手动执行了暂停并恢复')
    parser.add_argument('--lap',action='store_true',help='本次手动分圈')
    args = parser.parse_args()
    result = inspect(args.fit)
    print(json.dumps(result,indent=2))
    if args.pause and not result['pauses']:
        parser.exit(1,'未检出预期的暂停与恢复事件\n')
    if args.lap and not result['manual_laps']:
        parser.exit(1,'未检出预期的手动分圈\n')
