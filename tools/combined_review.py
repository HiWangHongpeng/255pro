"""从全市图块复核画面，从同一条输入轨迹分别复核两组原厂 FIT。不修改活动。"""
import argparse
from collections import defaultdict
import json
from hashlib import sha256
from pathlib import Path

import numpy as np

from bundle import digest
from maps import tracks
from tools.activity_fit import distance_m,end_point,inspect,read_activity,timed_records
from tools.ahead_trial import read_schedule,screenshot
from tools.beijing import Grid
from tools.beijing_trial import expected_view,simulated_pixel
from tools.combined_trial import inputs,SECONDS
from tools.beijing_route_trial import PLAN
from tools.combined_build import coverage,compatible
from tools.beijing_resources import check as check_base
from tools.field_memory import measure
from tools.fit_crosscheck import check
from tools.lap_clock_trial import windows
from tools.pulse_trial import label,templates,mask

SLOTS=('control','map')


def hits(position,route):
    if position is None:
        return []
    return [i for i,p in enumerate(route) if distance_m(position,p[::-1])<=1]


def activity(path,route):
    decoded=check(path)
    stats=inspect(path)
    _,messages,_,timers=read_activity(path)
    laps=[m for m in messages if m.name=='lap']
    session,=[m for m in messages if m.name=='session']
    fixes=[]
    for r in timed_records((m for m in messages if m.name=='record'),timers):
        if r.position_lat is not None and r.position_long is not None:
            candidates=hits((r.position_lat,r.position_long),route)
            fixes.append([(r.timestamp-timers[0][0])/1000,candidates])
    windows_s=[[(start-timers[0][0])/1000,(end-timers[0][0])/1000] for start,end in timers]
    return dict(decoded=decoded,fixes=fixes,timers=windows_s,lap_inputs=[hits(end_point(m),route) for m in laps],
                summary_input=hits(end_point(session),route),
                end_trace=stats.get('end_trace'),
                **{key:stats[key] for key in ('crc','timer_s','timer_gps','distance_m','max_gap_s',
                  'over_5s','finish','lap_check','lap_positions','hr_samples')})


def region(image):
    # 字段上方为状态和坡度，下方为剖面。中心有箭头和定位点。
    pixels=np.asarray(image)[76:156,34:226,:3].astype(np.uint32)
    rgb=(pixels[:,:,0]<<16)|(pixels[:,:,1]<<8)|pixels[:,:,2]
    rgb[24:,65:127]=0
    return rgb


def references(base,data,route):
    grid=Grid(4)
    points=defaultdict(list)
    images={}
    for sec,p in enumerate(route):
        key=simulated_pixel(grid,*p)
        points[key].append(sec)
        if key not in images:
            images[key]=region(expected_view(base,data,*p))
    return list(points.values()),np.stack(list(images.values()))


def identify(image,reference,*,exclude_text=False,exclude_memory=False):
    # 剔除青色规划线和浅蓝轨迹。先比较抽行图案，再核对胜出候选的完整区域。
    # 重复位置保留全部输入秒，不按墙钟猜测是哪一次。
    seconds,images=reference
    observed=region(image)
    usable=(observed!=0x00ffff)&(observed!=0x55aaff)
    if exclude_memory:
        # 暂停内存框从 y=146 开始，仅使用其上方的地图。
        usable[146-76:] = False
    if exclude_text:
        # SDK 9.3.0 的橙色高程数字与百米线同色。字缘的两种抗锯齿色均不在
        # 北京底图调色板内。只剔除这些字缘及其邻近字符和黑底，不按候选位置挑像素。
        full=np.asarray(image)
        roi=full[62:170,20:240].astype(np.uint32)
        rgb=(roi[:,:,0]<<16)|(roi[:,:,1]<<8)|roi[:,:,2]
        edge=(rgb==0x555500)|(rgb==0xaa5555)
        if edge.any():
            # 每处字缘周围各 6 像素即可覆盖字号和标签边距。
            pad=np.pad(edge.astype(np.int32),((1,0),(1,0))).cumsum(0).cumsum(1)
            occupied=pad[13:,13:]+pad[:-13,:-13]-pad[13:,:-13]-pad[:-13,13:]
            usable &= occupied[8:-8,8:-8]==0
    strip=observed[::4,::2]
    delta=np.count_nonzero((images[:,::4,::2]!=strip)&usable[::4,::2],axis=(1,2))
    winner=int(delta.argmin())
    if np.count_nonzero(delta==delta[winner])!=1:
        return [],None
    ref=images[winner]
    mask=((observed!=0)|(ref!=0))&usable
    if mask.sum()<100:
        return [],None
    ratio=round(float(np.mean(observed[mask]==ref[mask])),4)
    return (seconds[winner] if ratio>=.9 else []),ratio


def delay(rows,seconds):
    # 只计算整段输入唯一的屏幕网格。重复点、暂停和开始四秒单独排除。
    first={}
    for i,ms,candidates,*_ in rows:
        if len(candidates)==1:
            first.setdefault(candidates[0],ms)
    eligible=[group[0] for group in seconds if len(group)==1 and
              4<=group[0]<SECONDS-2 and not 25<=group[0]<=36]
    samples=[first[i]-1000*i for i in eligible if i in first]
    return dict(eligible=len(eligible),matched=len(samples),
                missing=[i for i in eligible if i not in first],
                first_ms=[[i,first[i]] for i in eligible if i in first],
                p95_ms=int(np.percentile(samples,95,method='higher')) if samples else None,
                min_ms=min(samples,default=None),max_ms=max(samples,default=None))


def screen(run,stamps,base,data,route,out,*,exclude_text=False):
    reference=references(base,data,route)
    masks=templates()
    rows=[]
    flags=[]
    no_red=[]
    last=None
    for i,t in enumerate(stamps):
        frame=screenshot(run,'map',i)
        flag=label(frame,*masks)
        # SDK 9.3.0 · 260 像素整页，BJ MAP 白色标题的 68×11 布尔掩码。
        if sha256(mask(frame,255).tobytes()).hexdigest()=='17cf5a7cf9491acc4201effb04879024775beeec38a7414ec2c0de05c3a517fa':
            flag='free'
        flags.append(flag)
        red=frame.getpixel((130,130))==(255,0,0)
        if not red:
            no_red.append(i)
        raw=frame.tobytes()
        if raw!=last:
            last=raw
            candidates,score=identify(frame,reference,exclude_text=exclude_text)
            cyan=int(np.all(np.asarray(frame)==[0,255,255],axis=2).sum())
            trail=int(np.all(np.asarray(frame)==[85,170,255],axis=2).sum())
        rows.append([i,t,candidates,score,flag,red,cyan,trail])
        if i in (32,80,120,168,220,256,288,340,480,580,620,676,688,740,780):
            frame.save(out/f'{i}.png')
    (out/'frames.json').write_text(json.dumps(rows)+'\n')
    states={k:windows([f==k for f in flags],stamps) for k in ('pause','off','back')}
    free=[r for r in rows if 4000<=r[1]<25000 or 39000<=r[1]<48000]
    fingerprint=sha256(''.join(digest(run/'map'/f'{i}.z') for i in range(len(rows))).encode()).hexdigest()
    return dict(screens_sha256=fingerprint,free_frames=len(free),free_title=sum(r[4]=='free' for r in free),
                columns=['frame','ms','possible_input_s','match','label','red','route_pixels','trail_pixels'],
                frames=len(rows),missing_red=no_red,states=states,delay=delay(rows,reference[0]),
                matched=sum(bool(r[2]) for r in rows[16:]),min_cyan=min(r[6] for r in rows[16:]),
                max_trail=max(r[7] for r in rows[16:]))


def long_gaps(row,other_inputs,displayed):
    """只对两端定位唯一且计时未中断的长间隔逐个比较，避免把折返两次的定位混用。"""
    gaps=[]
    for (t,a),(u,b) in zip(row['fixes'],row['fixes'][1:]):
        if u-t<=5 or not any(start<=t<u<=end for start,end in row['timers']):
            continue
        if len(a)!=1 or len(b)!=1 or a[0]>=b[0]:
            continue
        inside=set(range(a[0]+1,b[0]))
        gaps.append(dict(start_s=t,end_s=u,seconds=u-t,input_s=[a[0],b[0]],
                         other_fit=sorted(inside & other_inputs),screen=sorted(inside & displayed)))
    return gaps


def compare(folder,gpx,goal,base,out,*,elevation=False):
    meta,raw,at,gap=inputs(folder,gpx,goal)
    data=json.loads((base/'report.json').read_text())
    compatible(data,meta)
    if check_base(base,data)!=meta['basemap']['resource_sha256']:
        raise ValueError('参考底图与安装包不一致')
    if elevation:
        from tools.sim_elevation import with_heights
        raw=with_heights(raw,meta,Path('build/cache'))
    root=folder/('height' if elevation else 'paired')
    run=root/'combined'
    src=root/'bj.gpx'
    if src.read_bytes()!=raw:
        raise ValueError('输入与回放计划不符')
    route=next(tracks(src))
    out.mkdir(exist_ok=True,parents=True)
    mem=measure(run,SLOTS,SECONDS,out)
    result=dict(iq=meta['beta']['sha256'],route=digest(gpx),base=meta['basemap'],
                city_tiles_in_bounds=coverage(base,meta['bounds']),playback=digest(src),
                gap_m=gap,offset_at_m=at)
    starts=[]
    for slot in SLOTS:
        prg=digest(folder/'field.prg' if slot=='map' else root/'control.prg')
        if (run/f'{slot}.sha256').read_text().splitlines()!=[
                prg+'  /tmp/f.prg',result['playback']+'  /tmp/a.gpx']:
            raise ValueError('程序或回放发生变化')
        start,actions,ms=read_schedule(run/f'{slot}.ui','field',
                                      plan=dict(PLAN,stop=SECONDS*1000,save=SECONDS*1000+400),seconds=SECONDS)
        starts.append(start)
        row=result[slot]=activity(run/f'{slot}.fit',route)
        row.update(prg=prg,actions_ms=actions,memory=mem[slot],log_empty=not (run/f'{slot}.log').read_text().strip())
        if slot=='map':
            row['screen']=screen(run,ms,base,data,route,out)
        else:
            screenshot(run,slot,340).save(out/'control.png')
    result['play_skew_ms']=abs(starts[0]-starts[1])
    a,b=({c[0] for _,c in result[k]['fixes'] if len(c)==1} for k in SLOTS)
    displayed={i for i,_ in result['map']['screen']['delay']['first_ms']}
    result['map']['compared_gaps']=long_gaps(result['map'],a,displayed)
    result['control']['compared_gaps']=long_gaps(result['control'],b,displayed)
    result['unique_inputs']=dict(shared=sorted(a&b),only_control=sorted(a-b),only_map=sorted(b-a))
    (out/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def verify(result):
    if result['play_skew_ms']>500 or result['control']['prg']==result['map']['prg']:
        raise ValueError('对照起播时差或程序异常')
    for slot in SLOTS:
        row=result[slot]
        d=row['decoded']
        if (not row['crc'] or not row['log_empty'] or d['issues'] or not d['timing_agrees']
                or d['pauses']!=1 or d['laps']!=2 or len(d['actions']['manual'])!=1
                or row['timer_gps']!=len(row['fixes']) or any(not c for _,c in row['fixes'])
                or row['memory']['unknown'] or row['memory']['samples']!=4*SECONDS):
            raise ValueError(f'{slot} 记录、内存或日志需复核')
    screen=result['map']['screen']
    if screen['frames']!=4*SECONDS or any(i>=16 for i in screen['missing_red']) or not screen['max_trail']:
        raise ValueError('地图画面需复核')
    if screen['free_title']!=screen['free_frames'] or screen['free_frames']<100:
        raise ValueError('首次进线前自由看图状态需复核')
    if not screen['min_cyan'] or screen['matched'] < (4*SECONDS-16)*.90:
        raise ValueError('路线或北京底图匹配需复核')
    for name,lo,hi in [('pause',25,32),('off',137,150),('back',166,180)]:
        event=screen['states'][name]
        if len(event)!=1 or not lo*1000<=event[0]['entry_ms'][1]<=hi*1000:
            raise ValueError(f'{name} 起止窗口需复核')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('gpx',type=Path)
    p.add_argument('goal',type=int)
    p.add_argument('base',type=Path)
    p.add_argument('out',type=Path)
    verify(compare(**vars(p.parse_args())))
