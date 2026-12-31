"""复核香港环线附近路段。两条十小时合成轨迹使用相同的逐秒噪声。"""
import argparse
import json
from pathlib import Path

import numpy as np

from bundle import digest
from tools.activity_fit import reference_points,timed_records,timer_windows
from tools.ahead_trial import reference
from tools.course_check import active_fixes,assess
from tools.fit_crosscheck import decode_checked
from tools.nav_trials import JUMPS
from tools.route_jumps import CourseIndex,screen


def trajectory(source,inject):
    route,_,distance = reference(source)
    clock = np.arange(36001)
    along = np.linspace(0,distance[-1],len(clock))
    targets = []
    for start,other in JUMPS:
        t = round(start/along[1])
        targets.append(dict(start_m=start,other_m=other,first_s=t,return_s=t+6))
        if inject:
            along[t:t+6] = other+along[:6]
    xs = np.interp(along,distance,route[:,0])
    ys = np.interp(along,distance,route[:,1])
    xs += 6*np.sin(clock*.17)/(111320*np.cos(np.radians(route[:,1].mean())))
    ys += 6*np.cos(clock*.23)/111320
    return np.stack([ys,xs],axis=1),targets


def write_fit(path,points):
    from garmin_fit_sdk import Encoder,Profile
    writer = Encoder()
    start = 1104624000
    def send(kind,**kwargs):
        writer.on_mesg(Profile['mesg_num'][kind],kwargs)
    send('FILE_ID',manufacturer='development',product=0,time_created=start,type='activity')
    send('EVENT',timestamp=start,event=0,event_type=0)
    for i,(lat,lon) in enumerate(points):
        send('RECORD',timestamp=start+i,position_lat=round(lat*2**31/180),
             position_long=round(lon*2**31/180))
    total = len(points)-1
    end = start+total
    send('EVENT',timestamp=end,event=0,event_type=4)
    common = dict(timestamp=end,start_time=start,total_timer_time=total,total_elapsed_time=total)
    send('LAP',message_index=0,lap_trigger=7,**common)
    send('SESSION',num_laps=1,**common)
    send('ACTIVITY',timestamp=end,num_sessions=1,total_timer_time=total)
    path.write_bytes(writer.close())


def archive():
    def saved(name):
        return json.loads(Path('docs/measurements',name,'report.json').read_text())
    for name,row in saved('positions').items():
        if row['group'] in ('laps','lap-clock','branch','drift'):
            yield name,row['sha256']
    for name,row in saved('turn')['runs'].items():
        yield 'turn/'+name,row['decoded']['sha256']
    yield 'ahead/field',saved('ahead')['fit']['crosscheck']['sha256']


def read(path,expected=None):
    key,messages,events,_ = decode_checked(path)
    if expected and key!=expected:
        raise ValueError('与存档的模拟器 FIT 不一致')
    windows = timer_windows(events)
    active = timed_records((m for m in messages if m.name=='record'),windows)
    return key,active_fixes(active,windows[0][0]),windows


def review(folder,source):
    reference(source)
    route = reference_points(source)
    index = CourseIndex(route)
    summary = {}
    for mode in ('clean','injected'):
        key,fixes,windows = read(folder/(mode+'.fit'))
        points,targets = trajectory(source,mode=='injected')
        if (len(fixes)!=len(points) or len(windows)!=1 or windows[0][1]-windows[0][0]!=36000000 or
                any(t!=i or max(abs(a-b) for a,b in zip(p,points[i]))>180/2**32
                    for i,(t,p) in enumerate(fixes))):
            raise ValueError('合成定位或时间与预设不一致')
        order = assess(route,fixes,bends=True)
        summary[mode] = dict(sha256=key,stations=order['stations'],matched=order['matched_prefix'],
                             issues=order['issues'],branches=screen(index,fixes,windows))
    trials = {}
    for name,expected in archive():
        key,fixes,windows = read(folder/(name+'.fit'),expected)
        trials[name] = dict(sha256=key,branches=screen(index,fixes,windows))
    return dict(course=digest(source),targets=targets,synthetic=summary,simulator=trials)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--source',type=Path,default=Path('build/hk/route.gpx'))
    parser.add_argument('--generate',action='store_true',help='在新目录中生成两份合成 FIT')
    parser.add_argument('--html',type=Path,help='输出固定香港试验的离线图示')
    args = parser.parse_args()
    if args.html and (args.generate or args.html.suffix.lower()!='.html'):
        parser.error('复核时请使用 .html 文件名')
    if args.generate:
        args.folder.mkdir(parents=True)
        for mode in ('clean','injected'):
            write_fit(args.folder/(mode+'.fit'),trajectory(args.source,mode=='injected')[0])
    else:
        result = review(args.folder,args.source)
        if args.html:
            from tools.route_jump_report import render
            page = render(result,args.source,trajectory(args.source,False)[0],trajectory(args.source,True)[0])
            args.html.write_text(page,encoding='utf-8')
        print(json.dumps(result,ensure_ascii=False,indent=2))
