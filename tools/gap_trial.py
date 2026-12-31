"""按香港路线生成四次不同配速的合成 FIT。仅验证对照工具，不是设备活动。"""
import argparse
from bisect import bisect_left
import csv
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.activity_fit import distance_m, reference_points
from tools.outdoor import audit
from tools.pause_trials import SAMPLE
from tools.power import COLUMNS

# 活动编号、模式、5 公里净计时、恒定南北偏移米数。
RUNS = [('s1','stock',3600,-2), ('f1','field',3900,1),
        ('f2','field',3750,-1), ('s2','stock',4050,2)]


def course(gpx):
    if hashlib.sha256(gpx.read_bytes()).hexdigest() != SAMPLE:
        raise ValueError('需使用已核对散列的香港路线')
    points = reference_points(gpx)
    meters = [0.]
    for a,b in zip(points,points[1:]):
        meters.append(meters[-1]+distance_m(a,b))

    def point(d):
        i = max(1,bisect_left(meters,d))
        w = (d-meters[i-1])/(meters[i]-meters[i-1])
        return tuple(a+w*(b-a) for a,b in zip(points[i-1],points[i]))
    return point


def generate(folder, point, n, *, repeats=False):
    from garmin_fit_sdk import Encoder, Profile

    name,mode,total,offset = RUNS[n]
    encoder = Encoder()
    origin = 1104624000+n*86400
    field = mode=='field'
    def send(kind, t, **values):
        encoder.on_mesg(Profile['mesg_num'][kind],dict(timestamp=origin+t,**values))

    encoder.on_mesg(Profile['mesg_num']['FILE_ID'],dict(manufacturer='development',product=0,
                    time_created=origin,type='activity'))
    send('EVENT',0,event=0,event_type=0)
    pause = round(total*.55)
    centers = [round(total*d/5000) for d in ([600,1450,2300,3100,4650] if field else [1450,4650])]
    if field:
        centers.append(pause)
    laps = {round(total*f/5):f for f in range(1,6)}
    last = last_t = 0
    # 在第二趟基线的首个对照区间和第一趟地图的另一处连续重复坐标，保持原里程。
    anchor = {'s2':585,'f1':3900}.get(name) if repeats else None
    first = round(total*anchor/5000) if anchor is not None else None
    for i in range(total+1):
        t = i+10*(i>pause)
        meters = 5000*i/total
        held = first is not None and first<=i<=first+8
        lat,lon = point(5000*first/total if held else meters)
        # 仅去掉经纬度，保留心率、步频和累计里程。共七条，形成八秒间隔。
        data = dict(distance=meters,heart_rate=110+i%15,cadence=80+i%7)
        if not any(abs(i-c)<4 for c in centers):
            data.update(position_lat=round((lat+offset/111320)*2**31/180),
                        position_long=round(lon*2**31/180))
        send('RECORD',t,**data)
        if i==pause:
            send('EVENT',t,event=0,event_type=4)
            send('EVENT',t+10,event=0,event_type=0)
        if i==total:
            send('EVENT',t,event=0,event_type=4)
        if i in laps:
            k = laps[i]
            send('LAP',t,start_time=origin+last_t,message_index=k-1,
                 lap_trigger=7 if k==5 else (0 if k==2 else 2),
                 total_timer_time=i-last,total_elapsed_time=t-last_t,total_distance=1000,
                 event=9,event_type=1)
            last, last_t = i,t
    send('SESSION',total+10,start_time=origin,total_elapsed_time=total+10,total_timer_time=total,
         total_distance=5000,num_laps=5,first_lap_index=0,sport=1,event=8,event_type=1)
    send('ACTIVITY',total+10,total_timer_time=total,num_sessions=1,event=26,event_type=1)
    (folder/f'{name}.fit').write_bytes(encoder.close())
    ends = ''.join(f'<trkpt lat="{lat}" lon="{lon}"/>' for lat,lon in (point(0),point(5000)))
    (folder/f'{name}.gpx').write_text('<gpx><trk><trkseg>'+ends+'</trkseg></trk></gpx>')
    return dict(zip(COLUMNS,map(str,[name,'fixture','fixture','test','hk5',mode,total,
                                      total if field else 0,100,100,5,20,'fixture'])))


def write_csv(path, fields, rows):
    with path.open('w',newline='',encoding='utf-8') as f:
        writer = csv.DictWriter(f,fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(gpx, folder, *, repeats=False):
    point = course(gpx)
    rows = [generate(folder,point,n,repeats=repeats) for n in range(len(RUNS))]
    notes = []
    for name,mode,total,_ in RUNS:
        if mode=='field':
            center = round(total*2300/5000)
            notes.append(dict(run_id=name,kind='lost',start_s=center-4,end_s=center+4,
                              new_alerts=0,alert_s='',return_s='',clear_s=''))
    write_csv(folder/'power.csv',COLUMNS,rows)
    write_csv(folder/'notes.csv',list(notes[0]),notes)
    data = audit(rows,folder,notes)
    if repeats:
        from tools.gap_report import render
        (folder/'demo.html').write_text(render(data,synthetic=True),encoding='utf-8')
    runs = []
    for run in data['runs']:
        fit = run['fit']
        item = dict(run_id=run['run_id'],sha256=run['sha256'],timer_s=fit['timer_s'],
                    gaps=fit['over_5s'],review=run['review'])
        if repeats:
            item['repeated_positions'] = fit['repeated_positions']
        runs.append(item)
    return dict(source='synthetic',route_sha256=SAMPLE,runs=runs,
                gap_comparison=data['gap_comparison'])


def verify(report, *, repeats=False):
    if any(not r['review'] or r['gaps']!= (6 if r['run_id'].startswith('f') else 2)
           for r in report['runs']):
        raise ValueError('合成样本的记录间隙或复核信息缺失')
    expected = [('check_first',None), ('nearby_gap',None), ('unresolved','loss'),
                ('unresolved','pause'), ('check_first',None), ('nearby_gap',None)]
    if repeats:
        expected[0] = ('unresolved',None)
        for run in report['runs']:
            rows = run['repeated_positions']
            if run['run_id'] in ('s2','f1'):
                if (len(rows)!=1 or rows[0]['timer_s']!=8 or not rows[0]['recorded_delta_m']
                        or not any('逐秒坐标相同' in issue for issue in run['review'])):
                    raise ValueError('未核对重复位置的累计里程')
            elif rows:
                raise ValueError('未注入重复坐标的活动出现误报')
    details = report['gap_comparison']['details']
    if len(details)!=12:
        raise ValueError('合成样本的间隔数量不符')
    for name in ('f1','f2'):
        rows = [r for r in details if r['run_id']==name]
        if [(r['status'],r.get('reason')) for r in rows] != expected:
            raise ValueError(f'{name} 的路段对照未识别预设情况')
        if repeats and (rows[0]['controls']['s2']['status']!='repeat'
                        or rows[0]['controls']['s1']['status']!='continuous'):
            raise ValueError('基线中的重复位置未正确阻止判定')
        for row in rows:
            if row['timer_s'] != 8:
                raise ValueError('暂停时间未正确扣除')
            if row['status'] != 'unresolved':
                maximum = 1 if row['status']=='check_first' else 8
                if (set(row['controls']) != {'s1','s2'} or
                        any(r.get('max_gap_s')!=maximum for r in row['controls'].values())):
                    raise ValueError('基线路段的最长间隔不符')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gpx',type=Path)
    parser.add_argument('--export',type=Path,help='保留合成数据到新目录，仅供复测')
    parser.add_argument('--repeats',action='store_true',help='另注入两段坐标相同、里程增加的连续记录')
    args = parser.parse_args()
    if args.export:
        args.export.mkdir(parents=True,exist_ok=False)
        report = run(args.gpx,args.export,repeats=args.repeats)
    else:
        with TemporaryDirectory() as tmp:
            report = run(args.gpx,Path(tmp),repeats=args.repeats)
    print(json.dumps(report,indent=2,ensure_ascii=False))
    verify(report,repeats=args.repeats)
