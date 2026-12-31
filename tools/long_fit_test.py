"""生成临时合成 FIT，端到端检查十小时记录分析链路。无真机、无实际运动或耗电。"""
import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.fit_crosscheck import check
from tools.outdoor import audit
from tools.power import COLUMNS


def generate(folder,*,gaps=False,repeats=False,jumps=False,endpoint=None,excursion=False):
    from garmin_fit_sdk import Encoder, Profile

    if endpoint not in (None,'last','first') or endpoint and (gaps or jumps or repeats or excursion):
        raise ValueError('终点对照请单独运行')
    if excursion and (gaps or jumps):
        raise ValueError('折返间隔样本不可同时注入其他间隔或跳变')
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
    def longitude(pos):
        if excursion and pos>=6060:
            # 在第 6000 秒之后折返，60 秒后回到原处，里程继续累加。
            pos -= 60
        if endpoint:
            # 去程 25,488 米后折返，终点位于第一个自动圈终点附近。
            meters = 50000*pos/total
            return round(min(meters,50976-meters)/111320*(2**31/180))
        return round(end_lon*pos/total*(2**31/180))

    lateral = round(35/111320*(2**31/180))
    last = 0
    for i in range(total+1):
        t = i+10*(i>pause)
        # 故障样本在中途连续漏写七条记录，起点、跨暂停和终点只缺位置。
        if not ((gaps and 6000<i<6008) or (excursion and 6000<i<6060)):
            # 第九小时末连续重复同一坐标，计时、传感器和累计里程继续更新。
            pos = 32400 if repeats and 32400<=i<=32418 else i
            record = dict(timestamp=start+t,position_lat=0,
                          position_long=longitude(pos),
                          distance=50000*i/total,heart_rate=110+i%40,cadence=80+i%7)
            if jumps and i==18001:
                record['position_lat'] = lateral
            if gaps and (i<7 or abs(i-pause)<4 or i>total-6):
                del record['position_lat'],record['position_long']
            send('RECORD',**record)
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
            coords = {}
            if jumps or endpoint:
                # 第 25 圈手动分圈后，下一圈起点和首条定位向北偏移 35 米。
                coords = dict(start_position_lat=lateral if jumps and i==18720 else 0,
                              start_position_long=longitude(i-720),
                              end_position_lat=0,end_position_long=longitude(i))
            send('LAP',**coords,timestamp=start+t,start_time=start+last,message_index=i//720-1,
                 lap_trigger=trigger,total_elapsed_time=t-last,total_timer_time=720,
                 total_distance=1000,event=9,event_type=1)
            last = t
    summary = {}
    if endpoint:
        end_lon = 976/111320
        summary = dict(end_position_lat=0,end_position_long=longitude(720 if endpoint=='first' else total))
    send('SESSION',**summary,timestamp=start+t,start_time=start,total_elapsed_time=t,total_timer_time=total,
         total_distance=50000,num_laps=50,first_lap_index=0,sport=1,event=8,event_type=1)
    send('ACTIVITY',timestamp=start+t,total_timer_time=total,num_sessions=1,event=26,event_type=1)
    path = folder/'synthetic.fit'
    path.write_bytes(encoder.close())
    if excursion:
        end_lon *= (total-60)/total
    (folder/'synthetic.gpx').write_text('<gpx><trk><trkseg><trkpt lat="0" lon="0"/>'
        f'<trkpt lat="0" lon="{end_lon}"/></trkseg></trk></gpx>')
    with (folder/'synthetic.events.csv').open('w',newline='') as out:
        csv.writer(out).writerows([('kind','at_s'),*operations])
    return path


def run(*,gaps=False,repeats=False,jumps=False,endpoint=None):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        path = generate(folder,gaps=gaps,repeats=repeats,jumps=jumps,endpoint=endpoint)
        decoded = check(path)
        # 耗电字段仅填占位值，不将电量结果列入报告。
        row = dict(zip(COLUMNS,map(str,['synthetic','fixture','fixture','test','line','long',
                                       36000,36000,100,100,50,20,'fixture'])))
        notes = [dict(run_id='synthetic',kind='lost',start_s='14998',end_s='15012',
                      new_alerts='0',alert_s='',return_s='',clear_s='')] if gaps else None
        result = audit([row],folder,notes)['runs'][0]
        fit = result['fit']
        counts = dict(timer_gps=36001,hr_samples=36001,manual_laps=1,distance_laps=48,
                      pauses=1,elapsed_s=36010,timer_s=36000,distance_m=50000,
                      over_5s=0,max_gap_s=1)
        if gaps:
            counts.update(timer_gps=35974,hr_samples=35994,over_5s=4,max_gap_s=8)
        for key,value in counts.items():
            if fit[key]!=value:
                raise ValueError(f'{key} 实际 {fit[key]}，预期 {value}')
        clock = fit['clock_check']
        if (clock['outside_tolerance'] or clock['pause_deltas_s'] != [0]
                or clock['observed'] != clock['events']
                or clock['observed']['timer_s'] != counts['timer_s']
                or any(clock['summary_minus_observed'].values())):
            raise ValueError('合成 FIT 的操作表、事件和活动摘要计时不一致')
        first,second = fit['timer_segments']
        if (first['last_delay_s']!=(4 if gaps else 0) or
                second['first_delay_s']!=(4 if gaps else 1) or
                [first['over_5s'],second['over_5s']]!=([2,1] if gaps else [0,0]) or
                [first['max_gap_s'],second['max_gap_s']]!=([8,6] if gaps else [1,1])):
            raise ValueError('合成 FIT 的分段首尾或连续定位间隔不符')
        samples = fit['event_samples']
        pause, resume = [s for s in samples if s['kind'] in ('pause', 'resume')]
        delay = 4 if gaps else 1
        if (len(samples)!=53 or any(s['window'] is None for s in samples)
                or pause['position'] != dict(before_s=delay, at_count=int(not gaps), after_s=None)
                or resume['position'] != dict(before_s=None, at_count=0, after_s=delay)
                or pause['heart_rate']['at_count']!=1 or resume['heart_rate']['after_s']!=1
                or not all(s['cadence']['at_count']==1 for s in samples
                           if s['kind'] in ('manual','distance'))):
            raise ValueError('合成活动的操作前后采样不符')
        seconds = fit['recording_seconds']
        missing = 7 if gaps else 0
        if seconds!=dict(interior_s=35998,recorded_s=35998-missing,missing_record_s=missing,
                         recorded_without_position_s=17 if gaps else 0,recorded_without_hr_s=0,
                         duplicate_records=0,boundary_records=3,outside_records=0):
            raise ValueError(f'合成活动逐秒统计异常 {seconds}')
        # 该文件由开发编码器生成，不应作为真机来源通过。
        source = fit['source']
        if (not source['issues'] or source['has_serial'] or source['creator_messages'] or
                len(fit['action_check']['matched'])!=52 or
                (not any((gaps,repeats,jumps,endpoint)) and result['review']!=source['issues'])):
            raise ValueError(f'合成活动核查异常 {result["review"]}')
        report = dict(source='synthetic',source_check=source,decoded=decoded,
                      activity={k:fit[k] for k in counts},recording_seconds=seconds,
                      matched_actions=len(fit['action_check']['matched']),review=result['review'])
        expected = [dict(window=2,start_s=32410,end_s=32428,timer_s=18,records=19,
                         recorded_delta_m=25)] if repeats else []
        if (fit['repeated_positions']!=expected or
                any('逐秒坐标相同' in r for r in result['review'])!=repeats):
            raise ValueError('逐秒重复位置与预设不符')
        if endpoint:
            from tools.activity_fit import end_issues,marker_issues
            trace = fit.get('end_trace')
            early = endpoint=='first'
            if (marker_issues(fit) or fit['lap_positions']['matching_laps']!=([1] if early else [50])
                    or bool(trace)!=early or result['review']!=source['issues']+end_issues(fit)
                    or early and (trace['timer_s']!=35280 or trace['elapsed_s']!=35290
                                  or trace['positions']!=35280 or trace['lap_distance_m']!=49000)):
                raise ValueError('合成往返路线摘要与预设不符')
            report.update(end_trace=trace,lap_positions=fit['lap_positions'],finish=fit['finish'],
                          ends_ok=fit['ends_ok'],marker_exceeded=fit['marker_exceeded'])
        if repeats:
            report.update(repeated_positions=fit['repeated_positions'])
        if jumps:
            steps = fit['position_steps']
            if ([(r['start_s'],r['end_s']) for r in steps['jumps'] if 34<r['displacement_m']<36]
                    !=[(18010,18011),(18011,18012)] or
                    [r['lap'] for r in steps['splits'] if r['status']=='jump']!=[25] or
                    sum(r['status']=='within' for r in steps['splits'])!=48 or
                    not all(any(word in msg for msg in result['review'])
                            for word in ('相邻定位','下一圈起点'))):
                raise ValueError('短间隔位移或分圈位置与注入条件不符')
            report['position_steps'] = steps
        if gaps:
            verify_gaps(fit,result['review'])
            report.update(gap_context=fit['gap_context'],position_gaps=fit['position_gaps'])
        return report


def verify_gaps(fit,issues):
    if fit['gap_context']['edges']!=dict(first_s=7,last_s=36004,head_timer_s=7,tail_timer_s=6):
        raise ValueError('合成 FIT 首尾位置与计时边界不符')
    expected = [('start_to_fix',0,7,7,0,7,6),
                ('between_fixes',6000,6008,8,0,8,0),
                ('between_fixes',14996,15014,8,4,2,7),
                ('fix_to_stop',36004,36010,6,0,6,5)]
    actual = [(d['kind'],d['start_s'],d['end_s'],g['timer_s'],d['loss_overlap_s'],
               d['longest_other_s'],g['heart_inside'])
              for d,g in zip(fit['gap_context']['details'],fit['position_gaps'],strict=True)]
    if actual!=expected or not all(any(word in issue for issue in issues)
                                    for word in ('整秒未写入','没有位置','位置间隙','心率样本间隔')):
        raise ValueError(f'故障样本未正确报告间隙 {actual} {issues}')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gaps',action='store_true',help='注入四段已知缺测并复核')
    parser.add_argument('--repeats',action='store_true',help='第九小时后重复同一坐标 18 秒并核对')
    parser.add_argument('--jumps',action='store_true',help='手动分圈后短时横移 35 米，核对相邻记录和分圈坐标')
    parser.add_argument('--endpoints',action='store_true',help='往返路线只改变摘要终点，对照首圈与末圈')
    args = parser.parse_args()
    if args.endpoints:
        if args.gaps or args.repeats or args.jumps:
            parser.error('终点对照请单独运行')
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=2) as pool:
            tasks = {mode:pool.submit(run,endpoint=mode) for mode in ('last','first')}
            data = {mode:task.result() for mode,task in tasks.items()}
    else:
        data = run(gaps=args.gaps,repeats=args.repeats,jumps=args.jumps)
    print(json.dumps(data,indent=2,ensure_ascii=False))
