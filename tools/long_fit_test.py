"""生成临时合成 FIT，端到端检查十小时记录分析链路。无真机、无实际运动或耗电。"""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.fit_crosscheck import check
from tools.outdoor import audit
from tools.power import COLUMNS


def generate(folder):
    from garmin_fit_sdk import Encoder, Profile

    encoder = Encoder()
    start = 1104624000  # FIT 纪元秒，固定时间便于复算
    pause = 15000
    total = 36000
    operations = []
    def send(kind, **values):
        encoder.on_mesg(Profile['mesg_num'][kind],values)

    def event(t,kind):
        send('EVENT',timestamp=start+t,event=0,event_type=kind)

    send('FILE_ID',manufacturer='development',product=0,time_created=start,type='activity')
    event(0,0)
    end_lon = 50000/111320
    last = 0
    for i in range(total+1):
        t = i+10*(i>pause)
        send('RECORD',timestamp=start+t,position_lat=0,
             position_long=round(end_lon*i/total*(2**31/180)),
             distance=50000*i/total,heart_rate=110+i%40,cadence=80+i%7)
        if i==pause:
            event(i,4)
            event(i+10,0)
            operations.extend([('pause',i),('resume',i+10)])
        if i==total:
            event(t,4)
            operations.append(('stop',t))
        if i and i%720==0:
            trigger = 7 if i==total else (0 if i==18000 else 2)
            if trigger!=7:
                operations.append(('manual' if trigger==0 else 'distance',t))
            send('LAP',timestamp=start+t,start_time=start+last,message_index=i//720-1,
                 lap_trigger=trigger,total_elapsed_time=t-last,total_timer_time=720,
                 total_distance=1000,event=9,event_type=1)
            last = t
    send('SESSION',timestamp=start+t,start_time=start,total_elapsed_time=t,total_timer_time=total,
         total_distance=50000,num_laps=50,first_lap_index=0,sport=1,event=8,event_type=1)
    send('ACTIVITY',timestamp=start+t,total_timer_time=total,num_sessions=1,event=26,event_type=1)
    path = folder/'synthetic.fit'
    path.write_bytes(encoder.close())
    (folder/'synthetic.gpx').write_text('<gpx><trk><trkseg><trkpt lat="0" lon="0"/>'
        f'<trkpt lat="0" lon="{end_lon}"/></trkseg></trk></gpx>')
    with (folder/'synthetic.events.csv').open('w',newline='') as out:
        csv.writer(out).writerows([('kind','at_s'),*operations])
    return path


def run():
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        path = generate(folder)
        decoded = check(path)
        # 耗电字段仅填占位值，不将电量结果列入报告。
        row = dict(zip(COLUMNS,map(str,['synthetic','fixture','fixture','test','line','long',
                                       36000,36000,100,100,50,20,'fixture'])))
        result = audit([row],folder)['runs'][0]
        fit = result['fit']
        counts = dict(timer_gps=36001,hr_samples=36001,manual_laps=1,distance_laps=48,
                      pauses=1,elapsed_s=36010,timer_s=36000,distance_m=50000,
                      over_5s=0,max_gap_s=1)
        for key,value in counts.items():
            if fit[key]!=value:
                raise ValueError(f'{key} 实际 {fit[key]}，预期 {value}')
        seconds = fit['recording_seconds']
        if seconds!=dict(interior_s=35998,recorded_s=35998,missing_record_s=0,
                         recorded_without_position_s=0,recorded_without_hr_s=0,
                         duplicate_records=0,boundary_records=3,outside_records=0):
            raise ValueError(f'合成活动逐秒统计异常 {seconds}')
        # 该文件由开发编码器生成，不应作为真机来源通过。
        source = fit['source']
        if (not source['issues'] or source['has_serial'] or source['creator_messages'] or
                result['review']!=source['issues'] or len(fit['action_check']['matched'])!=52):
            raise ValueError(f'合成活动核查异常 {result["review"]}')
        return dict(source='synthetic',source_check=source,decoded=decoded,activity={k:fit[k] for k in counts},
                    recording_seconds=seconds,matched_actions=len(fit['action_check']['matched']),review=result['review'])


if __name__=='__main__':
    print(json.dumps(run(),indent=2,ensure_ascii=False))
