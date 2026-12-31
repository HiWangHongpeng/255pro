"""沿 GPX 连续路段模拟定位和一次受控偏移。仅供模拟器，不代表现场通行路线。"""
from datetime import datetime,timedelta
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from bundle import digest
from maps import tracks
from tools.nav_trials import geometry,nearest

SECONDS=140
PLAN=dict(start=-400,play=0,lap=13000,pause=26000,resume=35000,stop=140000,save=140400)


def trajectory(gpx,goal):
    route=np.array(next(tracks(gpx)))
    xy=geometry(route)
    delta=np.diff(xy,axis=0)
    lengths=np.linalg.norm(delta,axis=1)
    along=np.r_[0,np.cumsum(lengths)]
    mid=along[1:]-lengths/2
    t=np.arange(SECONDS+6)
    offsets=3*np.maximum(0,np.minimum(24,np.minimum(t-46,106-t)))
    for i in np.argsort(abs(mid-goal)):
        if lengths[i]<10 or mid[i]<150 or mid[i]>along[-1]-150:
            continue
        base=(xy[i]+xy[i+1])/2
        normal=np.array([-delta[i,1],delta[i,0]])/lengths[i]
        if np.allclose(nearest(base+np.arange(25)[:,None]*3*normal,xy),np.arange(25)*3,atol=.01):
            break
    else:
        raise ValueError('未找到独立的偏航路段')
    along_t=mid[i]+3*(np.minimum(t-46,0)+np.maximum(0,t-106))
    path=np.stack([np.interp(along_t,along,v) for v in xy.T],axis=1)+offsets[:,None]*normal
    if not np.allclose(nearest(path,xy),offsets,atol=.01):
        raise ValueError('偏航距离与 GPX 投影不符')
    center=(route.max(axis=0)+route.min(axis=0))/2
    degrees=path/[111320*np.cos(np.radians(center[1])),-111320]+center
    root=ET.Element('gpx',version='1.1',creator='FR255 Pro simulator',
                    xmlns='http://www.topografix.com/GPX/1/1')
    segment=ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    for j,(lon,lat) in enumerate(degrees):
        p=ET.SubElement(segment,'trkpt',lat=f'{lat:.10f}',lon=f'{lon:.10f}')
        ET.SubElement(p,'time').text=(datetime(2025,1,1)+timedelta(seconds=j)).isoformat()+'Z'
    return ET.tostring(root,encoding='utf-8',xml_declaration=True),round(float(mid[i]),2)


def generate(folder,gpx,goal):
    from bundle import verify_archive
    report=verify_archive(folder/'FR255-Pro.zip',gpx)
    if (digest(folder/'field.prg')!=report['programs']['field.prg']['sha256'] or
            digest(folder/report['beta']['filename'])!=report['beta']['sha256']):
        raise ValueError('测试文件与安装包不符')
    playback,base=trajectory(gpx,goal)
    (folder/'run/bj.gpx').write_bytes(playback)
    print('偏移起点',base,'米',flush=True)


def review(folder,gpx,goal,out):
    from bundle import verify_archive
    from tools.ahead_trial import read_schedule,screenshot
    from tools.activity_fit import inspect
    from tools.fit_crosscheck import check
    from tools.field_memory import measure
    from tools.lap_clock_trial import windows
    from tools.pulse_trial import label,templates
    run=folder/'run'
    out.mkdir(exist_ok=True,parents=True)
    meta=verify_archive(folder/'FR255-Pro.zip',gpx)
    playback,base=trajectory(gpx,goal)
    if (run/'bj.gpx').read_bytes()!=playback:
        raise ValueError('回放轨迹与计划不符')
    if (run/'bj-map.sha256').read_text().splitlines()!=[
            meta['programs']['field.prg']['sha256']+'  /tmp/f.prg',digest(run/'bj.gpx')+'  /tmp/a.gpx']:
        raise ValueError('模拟器程序或回放内容已改变')
    _,actions,stamps=read_schedule(run/'bj-map.ui','field',plan=PLAN,seconds=SECONDS)
    masks=templates()
    flags=[]
    lost=[]
    route_pixels=[]
    for i,t in enumerate(stamps):
        frame=screenshot(run,'bj-map',i)
        flags.append(label(frame,*masks))
        if frame.getpixel((130,130))!=(255,0,0):
            lost.append(i)
        route_pixels.append(int(np.all(np.asarray(frame)==[0,255,255],axis=2).sum()))
        if i in (40,80,120,164,340,364,448,460,532):
            frame.save(out/f'{i}.png')
    states={k:windows([f==k for f in flags],stamps) for k in ('pause','off','back')}
    raw=run/'bj-map.fit'
    fit=inspect(raw)
    decoded=check(raw)
    result=dict(gpx=digest(gpx),playback=digest(run/'bj.gpx'),offset_at_m=base,
                prg=meta['programs']['field.prg']['sha256'],iq=meta['beta']['sha256'],
                actions=actions,frames=len(stamps),missing_red=lost,states=states,
                min_route_pixels=min(route_pixels[16:]),memory=measure(run,['bj-map'],SECONDS,out)['bj-map'],
                log_empty=not (run/'bj-map.log').read_text().strip(),decoded=decoded,
                fit={key:fit.get(key) for key in ('crc','timer_s','distance_m','timer_gps','max_gap_s',
                   'over_5s','lap_positions','end_trace','finish','lap_check')})
    (out/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    (out/'frames.json').write_text(json.dumps(list(zip(stamps,flags,route_pixels)))+'\n')
    print(result['states'],result['missing_red'][:10],result['min_route_pixels'],result['memory'])
    return result


def verify(row):
    d=row['decoded']
    if (not row['fit']['crc'] or d['issues'] or not d['timing_agrees'] or d['pauses']!=1
            or len(d['actions']['manual'])!=1 or not row['log_empty'] or row['memory']['unknown']
            or row['memory']['samples']!=row['frames'] or not row['fit']['lap_check']['count_ok']
            or row['frames']!=4*SECONDS or any(i>=16 for i in row['missing_red'])
            or row['min_route_pixels']==0):
        raise ValueError('FIT、状态或地图需复核')
    for label in ('pause','off','back'):
        if len(row['states'][label])!=1:
            raise ValueError(f'{label} 窗口需复核')

    if not (row['states']['pause'][0]['last'] < row['states']['off'][0]['first']
            and row['states']['off'][0]['last'] < row['states']['back'][0]['first']):
        raise ValueError('暂停、偏航、返回次序需复核')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('gpx',type=Path)
    parser.add_argument('goal',type=int)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    verify(review(args.folder,args.gpx,args.goal,args.out))
